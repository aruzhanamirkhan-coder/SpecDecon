"""The project file (.specdecon): the work on one spectrum, saved to be continued.

It is UTF-8 JSON, marked with "format" and "version". It holds the raw data and their
metadata, so it opens without the spectrum file, and everything the user decided: the
axis (with the formula and labels of a custom one), Y formula, working range, saturation threshold, baseline anchors, interpolation,
snap setting, a lamp-step correction (only once applied: the data stay the raw ones), whether the baseline was subtracted, the peaks with their locks, and which
of them an applied template gave ("template_peak_ids", only after a template), and
whether the user dismissed the hint about the level baseline for this project
("baseline_hint_dismissed", only once dismissed). An edge band's peak also has
"edge_band" ({"margin_ev", "max_fwhm_ev"}), and "edge_bands_in_percent" is written
only once edge bands are counted in the percentages. What
follows from these (y values, the baseline, the subtraction, results) is not stored but
computed again. Floats are written as the shortest text that reads back as exactly the
same number, so everything computed from them comes out the same. No folder of the
user's computer is written.

While a fitted background is the baseline, "baseline" also has "background": the form
("model", "constant") and its "fit" (null while it cannot be fitted to the anchors):
"parameters" as [name, value, error] and "point_count". The anchors stay there as for
the manual baseline. Like a peak fit (below), the saved numbers are shown only if they
belong to the saved anchors and data: opening fits the background again, which is
quick and needs no starting values, and takes the saved numbers if they agree with
that, else the new ones.

The fit
-------
A current fit is saved with its numbers: R², the sums of squares, the standard errors,
covariances and warnings. Opening never runs Fit again, which could end at slightly
other values. Instead the saved result is shown, exactly as saved, only if it is what
the saved peaks and data give: fitting.still_describes() works it all out again without
optimising and compares. So a reopened fit has the very results that were saved, and
numbers that do not belong to the peaks and data (a changed file, or a later version
of SpecDecon that calculates differently) are never shown. Then the project opens with
its peaks "not fitted" (AnalysisSession.fit_not_restored), which the window says, with
the hint to press Fit; results without uncertainties remain available. A fit that was
out of date when saved is not stored, only that fact.

Versions
--------
Format 2 added the wavenumber (cm⁻¹) and custom axes: "axis" may be "cm-1" or
"custom" (then "custom_axis" has the formula and labels), and a place on the x axis may
have those units (a custom one with its "formula"). A project that uses none of this is
still written as format 1, which SpecDecon 0.1.0 reads.

"template_peak_ids" and "baseline_hint_dismissed" came without a new format: an earlier
version ignores them and reads all the rest rightly (it has no such hint). It does lose
them if it saves the project again.

Format 3 added the lamp-step correction ("lamp_step_correction", in A). An older
version would show and fit the data without it, so a project with one is format 3; one
without is written as before.

Format 4 added edge bands. An older version would hold their centers to the data
(refusing the file, or for a center within the data silently dropping the flag and
counting the band's extrapolated area in the percentages), so a project with an edge
band is format 4; one without is written as before, also with
"edge_bands_in_percent", which says nothing without one.

Format 5 added the fitted background as the baseline. An older version would draw and
subtract the manual one through the anchors, so a project with a background as its
baseline is format 5; one without is written as before.

Reading
-------
A file is used whole or not at all: read_project() checks the kind of every value and
that a session could hold it, and raises ProjectError otherwise. A change of the format
that this version could not read correctly must raise _VERSION; a newer version is then
refused by name. A later version of SpecDecon must go on reading the older ones.
"""

import json
import math
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from types import MappingProxyType

import numpy as np

from specdecon.core.background import (
    BackgroundBaseline,
    BackgroundFit,
    BackgroundModel,
    BackgroundParameter,
    BackgroundValue,
    parameter_names,
    points_needed,
)
from specdecon.core.baseline import MIN_ANCHORS, BaselineInterpolation
from specdecon.core.custom_axis import MAX_LABEL_LENGTH, custom_scale, scale_of, tidy_label
from specdecon.core.edge_band import beyond_end
from specdecon.core.errors import FormulaError, ProjectError, ProjectErrorReason
from specdecon.core.fitting import FitResult, FitWarning, FitWarningReason, ParameterKey
from specdecon.core.formula import Formula
from specdecon.core.peaks import EdgeBand, Peak, PeakParameter, PeakShape
from specdecon.core.spectrum import Spectrum, SpectrumMetadata
from specdecon.core.units import (
    BUILT_IN_SCALES,
    EV_SCALE,
    AxisPosition,
    AxisUnit,
    FitAxis,
    Scale,
)
from specdecon.core.working_range import WorkingRange

PROJECT_SUFFIX = ".specdecon"
_FORMAT = "SpecDecon project"
_VERSION = 5
# What format 1 (SpecDecon 0.1.0) holds. A file that needs nothing more is still written
# as format 1, so that the earlier program can open it.
_FORMAT_1_UNITS = (AxisUnit.EV, AxisUnit.NM)
# The text entries of SpectrumMetadata.
_METADATA_TEXTS = (
    "file_name",
    "sample_name",
    "analyst",
    "instrument",
    "instrument_serial",
    "software",
)
# How far rounding can move a value that was converted from one unit to another (relative).
ROUNDING = 1e-9


@dataclass(frozen=True, eq=False)
class Project:
    """Everything a project file holds."""

    spectrum: Spectrum
    axis: FitAxis
    y_formula: str
    working_range: WorkingRange
    saturation_threshold: float | None
    interpolation: BaselineInterpolation
    snap_to_spectrum: bool
    anchors: tuple[tuple[AxisPosition, float], ...]  # (x, y)
    subtracted: bool  # the subtraction itself is computed again from the anchors
    peaks: tuple[Peak, ...]  # in the order of the session
    fit: FitResult | None  # as read, not yet checked against the peaks and data
    fit_out_of_date: bool
    # The ids of the peaks an applied template gave, in the template's order: the first
    # is its peak 1. A removed peak's id stays. Empty without a template.
    template_peak_ids: tuple[int, ...] = ()
    # What is added to A at the lamp-change wavelength and below (lamp_step.py).
    lamp_correction: float | None = None
    # "Don't show again for this project", of the hint where the baseline is held level.
    baseline_hint_dismissed: bool = False
    # Whether edge bands are counted in the percentages of the area.
    edge_bands_in_percent: bool = False
    # The fitted background that is the baseline; None: the manual one is.
    background: BackgroundBaseline | None = None


def encode_project(project: Project) -> bytes:
    spectrum = project.spectrum
    metadata = asdict(spectrum.metadata)
    if spectrum.metadata.measured_at is not None:
        metadata["measured_at"] = spectrum.metadata.measured_at.isoformat()
    document = {
        "format": _FORMAT,
        "version": _version_for(project),
        "spectrum": {
            "metadata": metadata,
            # json writes the shortest text that reads back as exactly the same float.
            "wavelength_nm": spectrum.wavelength_nm.tolist(),
            "absorbance": spectrum.absorbance.tolist(),
        },
        **axis_entries(project.axis),
        "y_formula": project.y_formula,
        "working_range": {
            "short_end": _position(project.working_range.short_end),
            "long_end": _position(project.working_range.long_end),
        },
        "saturation_threshold": project.saturation_threshold,
        "baseline": {
            "interpolation": project.interpolation,
            "snap_to_spectrum": project.snap_to_spectrum,
            "anchors": [{"x": _position(x), "y": y} for x, y in project.anchors],
            "subtracted": project.subtracted,
        },
        "peaks": [peak_entry(peak) for peak in project.peaks],
        "fit": None if project.fit is None else _fit(project.fit),
        "fit_out_of_date": project.fit_out_of_date,
    }
    if project.background is not None:  # others are written as before
        document["baseline"]["background"] = _background(project.background)
    if project.template_peak_ids:  # others are written as before
        document["template_peak_ids"] = list(project.template_peak_ids)
    if project.lamp_correction is not None:
        document["lamp_step_correction"] = project.lamp_correction
    if project.baseline_hint_dismissed:
        document["baseline_hint_dismissed"] = True
    if project.edge_bands_in_percent:
        document["edge_bands_in_percent"] = True
    return json.dumps(document, ensure_ascii=False, allow_nan=False).encode("utf-8")


def _version_for(project: Project) -> int:
    """The oldest format that holds all of the project."""
    if project.background is not None:
        return 5
    if any(peak.edge is not None for peak in project.peaks):
        return 4
    if project.lamp_correction is not None:
        return 3
    ends = (project.working_range.short_end, project.working_range.long_end)
    places = [position for position, _ in project.anchors] + [end for end in ends if end]
    units = [project.axis.unit, *(place.scale.unit for place in places)]
    return 1 if all(unit in _FORMAT_1_UNITS for unit in units) else 2


# The parts that a template file (template_file.py) holds too are written and read by
# the public functions here, so that there is one way of writing each.


def axis_entries(axis: FitAxis) -> dict:
    """"axis", and for a custom one "custom_axis"."""
    if not axis.is_custom:
        return {"axis": axis.unit}
    return {
        "axis": axis.unit,
        "custom_axis": {"formula": axis.formula, "name": axis.name, "unit": axis.unit_name},
    }


def _position(position: AxisPosition | None) -> dict | None:
    if position is None:
        return None
    return place_entry(position.value, position.scale.unit, position.scale.formula)


def place_entry(value: float, unit: AxisUnit, formula: str = "") -> dict:
    """A place on the x axis, on the scale it was given on."""
    entry = {"value": value, "unit": unit}
    if unit is AxisUnit.CUSTOM:  # it carries its formula with it
        entry["formula"] = formula
    return entry


def peak_entry(peak: Peak) -> dict:
    entry = {
        "id": peak.id,
        "shape": peak.shape,
        "center": peak.center,
        "height": peak.height,
        "fwhm": peak.fwhm,
        "lorentzian_fraction": peak.lorentzian_fraction,
        "locked": [name for name in PeakParameter if name in peak.locked],
    }
    if peak.edge is not None:  # others are written as before
        entry["edge_band"] = asdict(peak.edge)
    return entry


def _background(background: BackgroundBaseline) -> dict:
    fit = background.fit
    return {
        **background_choice_entry(background.model, background.constant),
        "fit": None
        if fit is None
        else {
            "parameters": [[each.parameter, each.value, each.error] for each in fit.parameters],
            "point_count": fit.point_count,
        },
    }


def background_choice_entry(model: BackgroundModel, constant: bool) -> dict:
    """Which background: what a template holds of it, too."""
    return {"model": model, "constant": constant}


def read_background_choice(entry: dict) -> tuple[BackgroundModel, bool]:
    """What background_choice_entry() wrote."""
    return BackgroundModel(read_text(entry["model"])), read_flag(entry["constant"])


def _read_background(entry: dict) -> BackgroundBaseline:
    model, constant = read_background_choice(entry)
    return BackgroundBaseline(
        model,
        constant,
        read_optional(entry["fit"], lambda fit: _read_background_fit(fit, model, constant)),
    )


def _read_background_fit(entry: dict, model: BackgroundModel, constant: bool) -> BackgroundFit:
    parameters = tuple(
        BackgroundValue(
            BackgroundParameter(read_text(name)),
            read_number(value),
            read_optional(error, read_number),
        )
        for name, value, error in read_list(entry["parameters"])
    )
    require(
        tuple(each.parameter for each in parameters) == parameter_names(model, constant),
        "not the values of this form",
    )
    # a, and n or E0, are positive in every fit.
    require(all(each.value > 0 for each in parameters[:2]), "an impossible background")
    point_count = _integer(entry["point_count"])
    require(point_count >= points_needed(model, constant), "too few points for a fit")
    return BackgroundFit(model, constant, parameters, point_count)


def _fit(fit: FitResult) -> dict:
    return {
        # JSON has no NaN: R² is null when the data are all alike.
        "r_squared": fit.r_squared if math.isfinite(fit.r_squared) else None,
        "point_count": fit.point_count,
        "free_parameter_count": fit.free_parameter_count,
        "residual_sum_squares": fit.residual_sum_squares,
        "x_range": list(fit.x_range),
        # [peak id, parameter, error]
        "standard_errors": [[*key, error] for key, error in fit.standard_errors.items()],
        "warnings": [[warning.peak_id, warning.reason] for warning in fit.warnings],
        # [peak id, parameter, peak id, parameter, covariance]
        "covariances": [
            [*first, *second, value] for (first, second), value in fit.covariances.items()
        ],
    }


def read_project(path: str | os.PathLike) -> Project:
    """Read a project file. Raises ProjectError unless all of it can be used."""
    document, version = read_document(
        path, _FORMAT, _VERSION, ProjectError, ProjectErrorReason.NOT_PROJECT
    )
    try:
        return _read_work(document, version)
    except DAMAGE as error:
        raise ProjectError(ProjectErrorReason.DAMAGED, path) from error


# What reading raises for a missing entry, one of the wrong kind, or one that makes no sense.
DAMAGE = (LookupError, TypeError, ValueError, ArithmeticError, FormulaError)


def read_document(
    path: str | os.PathLike, file_format: str, newest: int, error_type: type, other_kind
) -> tuple[dict, int]:
    """(the content, its version) of a file of SpecDecon's own: marked UTF-8 JSON.

    Raises error_type with the reason CANNOT_OPEN, DAMAGED or NEWER_VERSION of the
    reasons other_kind belongs to, or with other_kind for JSON of another kind.
    """
    reasons = type(other_kind)
    try:
        content = Path(path).read_bytes()
    except OSError as error:
        raise error_type(
            reasons.CANNOT_OPEN, path, system_message=error.strerror or str(error)
        ) from error
    try:
        # parse_constant: NaN and Infinity are not JSON, and are never written here.
        document = json.loads(content.decode("utf-8"), parse_constant=_refuse)
    except (ValueError, RecursionError) as error:
        raise error_type(reasons.DAMAGED, path) from error
    if not (isinstance(document, dict) and document.get("format") == file_format):
        raise error_type(other_kind, path)

    # Looked at before anything else: a newer format may differ in everything else.
    version = document.get("version")
    if type(version) is int and version > newest:
        raise error_type(reasons.NEWER_VERSION, path, version=version, supported=newest)
    if type(version) is not int or version < 1:
        raise error_type(reasons.DAMAGED, path)
    return document, version


def _refuse(constant: str):
    raise ValueError(f"{constant} is not a number")


# Reading one value of the kind that is expected. Each raises for anything else.


def require(condition: object, problem: str) -> None:
    if not condition:
        raise ValueError(problem)


def read_number(value: object) -> float:
    require(type(value) in (int, float), "not a number")  # not True, which is an int
    number = float(value)
    require(math.isfinite(number), "not a finite number")
    return number


def _integer(value: object) -> int:
    require(type(value) is int, "not a whole number")
    return value


def read_flag(value: object) -> bool:
    require(type(value) is bool, "not true or false")
    return value


def read_text(value: object) -> str:
    require(type(value) is str, "not a text")
    value.encode("utf-8")  # raises for half a character, which nothing could show
    return value


def read_list(value: object) -> list:
    require(type(value) is list, "not a list")
    return value


def read_optional(value: object, read: Callable):
    return None if value is None else read(value)


# Reading the parts of the work, and checking that a session can hold them.


def _read_work(document: dict, version: int) -> Project:
    spectrum = _read_spectrum(document["spectrum"])

    def read_unit(value: object) -> AxisUnit:
        unit = AxisUnit(read_text(value))
        require(version > 1 or unit in _FORMAT_1_UNITS, "a unit format 1 does not have")
        return unit

    def read_position(entry: dict) -> AxisPosition:
        return _read_position(entry, read_unit(entry["unit"]), spectrum)

    axis = read_axis(document, read_unit)
    scale = scale_of(axis, spectrum.wavelength_nm)  # raises if the formula will not do
    y_formula = read_text(document["y_formula"])
    Formula(y_formula)
    correction = _read_lamp_correction(document, version, spectrum)

    working_range = WorkingRange(
        short_end=read_optional(document["working_range"]["short_end"], read_position),
        long_end=read_optional(document["working_range"]["long_end"], read_position),
    )
    require(
        not working_range.is_set or working_range.mask(spectrum.wavelength_nm).sum() >= 2,
        "the working range holds fewer than two points",
    )

    baseline = document["baseline"]
    anchors = tuple(
        (read_position(anchor["x"]), read_number(anchor["y"]))
        for anchor in read_list(baseline["anchors"])
    )
    _check_anchors(anchors, spectrum)
    subtracted = read_flag(baseline["subtracted"])
    require(not subtracted or len(anchors) >= MIN_ANCHORS, "nothing to subtract")
    background = None
    if "background" in baseline:
        require(version >= 5, "a background in a format without them")
        background = _read_background(baseline["background"])

    peaks = read_peaks(document["peaks"], edge_bands=version >= 4)
    for peak in peaks:
        require(center_within_reach(peak, spectrum, scale), "a center out of reach")

    return Project(
        spectrum=spectrum,
        axis=axis,
        y_formula=y_formula,
        working_range=working_range,
        saturation_threshold=read_optional(document["saturation_threshold"], read_number),
        interpolation=BaselineInterpolation(read_text(baseline["interpolation"])),
        snap_to_spectrum=read_flag(baseline["snap_to_spectrum"]),
        anchors=anchors,
        subtracted=subtracted,
        peaks=peaks,
        fit=read_optional(document["fit"], _read_fit),
        fit_out_of_date=read_flag(document["fit_out_of_date"]),
        # Absent without a template, and in files saved before templates were numbered.
        template_peak_ids=_read_template_peak_ids(document.get("template_peak_ids", [])),
        lamp_correction=correction,
        # Absent unless dismissed, and in files saved before there was the hint.
        baseline_hint_dismissed=read_flag(document.get("baseline_hint_dismissed", False)),
        # Absent unless edge bands are counted in.
        edge_bands_in_percent=read_flag(document.get("edge_bands_in_percent", False)),
        background=background,
    )


def _read_lamp_correction(document: dict, version: int, spectrum: Spectrum) -> float | None:
    """The correction, which is taken as saved: it is what the user applied."""
    if "lamp_step_correction" not in document:
        return None
    require(version >= 3, "a correction format 1 and 2 do not have")
    require(spectrum.metadata.lamp_change_nm is not None, "no lamp change to correct")
    return read_number(document["lamp_step_correction"])


def _read_template_peak_ids(entries: object) -> tuple[int, ...]:
    ids = tuple(_integer(entry) for entry in read_list(entries))
    require(all(a < b for a, b in zip([0, *ids], ids)), "bad template peak ids")
    return ids


def _read_spectrum(entry: dict) -> Spectrum:
    wavelength, absorbance = (
        np.array([read_number(value) for value in read_list(entry[name])], dtype=float)
        for name in ("wavelength_nm", "absorbance")
    )
    require(len(wavelength) == len(absorbance) > 0, "the data are incomplete")
    require(wavelength[0] > 0 and np.all(np.diff(wavelength) > 0), "bad wavelengths")

    metadata = entry["metadata"]
    texts = {name: read_text(metadata[name]) for name in _METADATA_TEXTS}
    return Spectrum(
        wavelength,
        absorbance,
        SpectrumMetadata(
            measured_at=read_optional(
                metadata["measured_at"], lambda value: datetime.fromisoformat(read_text(value))
            ),
            lamp_change_nm=read_optional(metadata["lamp_change_nm"], read_number),
            # Absent in files saved before Excel workbooks could be opened.
            sheet_name=read_text(metadata.get("sheet_name", "")),
            sheet_count=read_optional(metadata.get("sheet_count"), _integer),
            **texts,
        ),
    )


def read_axis(document: dict, read_unit: Callable[[object], AxisUnit]) -> FitAxis:
    """What axis_entries() wrote. A custom formula is not tried on any spectrum here."""
    unit = read_unit(document["axis"])
    if unit is not AxisUnit.CUSTOM:
        return FitAxis(unit)
    entry = document["custom_axis"]
    formula, name, unit_name = (read_text(entry[key]) for key in ("formula", "name", "unit"))
    require(formula and formula == formula.strip(), "no formula")
    require(
        all(label == tidy_label(label) and len(label) <= MAX_LABEL_LENGTH
            for label in (name, unit_name)),
        "an axis label no session gives",
    )
    return FitAxis(AxisUnit.CUSTOM, formula, name, unit_name)


def read_place(entry: dict, unit: AxisUnit) -> tuple[float, AxisUnit, str]:
    """(value, unit, formula) as place_entry() wrote them; unit was read already."""
    value = read_number(entry["value"])
    if unit is not AxisUnit.CUSTOM:
        require(value > 0, "no energy, wavelength or wavenumber is zero or less")
        return value, unit, ""
    return value, unit, read_text(entry["formula"])


def _read_position(entry: dict, unit: AxisUnit, spectrum: Spectrum) -> AxisPosition:
    value, unit, formula = read_place(entry, unit)
    if unit is not AxisUnit.CUSTOM:
        return AxisPosition(value, BUILT_IN_SCALES[unit])
    scale = custom_scale(formula, spectrum.wavelength_nm)
    # Only a place within the data can be converted to another axis for certain.
    _check_within_data(value, spectrum, scale)
    return AxisPosition(value, scale)


def _check_within_data(value: float, spectrum: Spectrum, scale: Scale) -> None:
    require(within_data(value, spectrum, scale), "outside the data")


def within_data(value: float, spectrum: Spectrum, scale: Scale) -> bool:
    """Whether value, on this scale, is a place within the spectrum's data."""
    return _between(value, scale.from_nm(spectrum.wavelength_nm[[0, -1]]).tolist())


def center_within_reach(peak: Peak, spectrum: Spectrum, scale: Scale) -> bool:
    """Whether a session could hold this center: within the data, or for an edge band
    also beyond their high-energy end, by no more than its margin.
    """
    # The first is that end: wavelengths are ascending.
    places = scale.from_nm(spectrum.wavelength_nm[[0, -1]]).tolist()
    if peak.edge is not None:
        places.append(beyond_end(peak.edge.margin_ev, places[0], scale))
    return _between(peak.center, places)


def _between(value: float, places: list[float]) -> bool:
    """Between the lowest and the highest of these places on one axis."""
    low, high = min(places), max(places)
    # An end of the data may have been converted from another unit and back. (A custom
    # axis may be negative.)
    return low - abs(low) * ROUNDING <= value <= high + abs(high) * ROUNDING


def _check_anchors(anchors: tuple, spectrum: Spectrum) -> None:
    for position, _ in anchors:
        _check_within_data(position.value, spectrum, position.scale)
    check_anchor_energies(sorted(position.value_in(EV_SCALE) for position, _ in anchors))


def check_anchor_energies(ascending: list[float]) -> None:
    require(
        not any(
            math.isclose(a, b, rel_tol=ROUNDING) for a, b in zip(ascending, ascending[1:])
        ),
        "two anchors at one x",
    )


def _read_edge_band(entry: dict) -> EdgeBand:
    edge = EdgeBand(read_number(entry["margin_ev"]), read_number(entry["max_fwhm_ev"]))
    require(edge.margin_ev > 0 and edge.max_fwhm_ev > 0, "impossible edge band limits")
    return edge


def _read_peak(entry: dict, edge_bands: bool) -> Peak:
    shape = PeakShape(read_text(entry["shape"]))
    fraction = read_optional(entry["lorentzian_fraction"], read_number)
    require((fraction is not None) == (shape is PeakShape.VOIGT), "a fraction is a Voigt's")
    peak = Peak(
        id=_integer(entry["id"]),
        center=read_number(entry["center"]),
        height=read_number(entry["height"]),
        fwhm=read_number(entry["fwhm"]),
        shape=shape,
        lorentzian_fraction=fraction,
        locked=frozenset(PeakParameter(read_text(name)) for name in read_list(entry["locked"])),
        edge=_read_edge_band(entry["edge_band"]) if "edge_band" in entry else None,
    )
    require(edge_bands or peak.edge is None, "an edge band in a format without them")
    require(peak.height >= 0 and peak.fwhm > 0, "impossible height or width")
    require(fraction is None or 0 <= fraction <= 1, "a fraction outside 0 to 1")
    require(peak.locked <= set(peak.parameters), "a lock on a value the shape lacks")
    return peak


def read_peaks(entries: object, edge_bands: bool) -> tuple[Peak, ...]:
    """What peak_entry() wrote. Where the centers may lie depends on the spectrum.

    edge_bands: whether the file's format has them.
    """
    peaks = tuple(_read_peak(entry, edge_bands) for entry in read_list(entries))
    ids = [peak.id for peak in peaks]
    # A session numbers its peaks in the order they are added.
    require(all(a < b for a, b in zip([0, *ids], ids)), "bad peak ids")
    return peaks


def _read_key(peak_id: object, parameter: object) -> ParameterKey:
    return _integer(peak_id), PeakParameter(read_text(parameter))


def _read_fit(entry: dict) -> FitResult:
    errors = {
        _read_key(peak_id, name): read_optional(error, read_number)
        for peak_id, name, error in read_list(entry["standard_errors"])
    }
    covariances = {
        (_read_key(first_id, first), _read_key(second_id, second)): read_number(value)
        for first_id, first, second_id, second, value in read_list(entry["covariances"])
    }
    low, high = (read_number(value) for value in read_list(entry["x_range"]))
    r_squared = read_optional(entry["r_squared"], read_number)
    return FitResult(
        r_squared=float("nan") if r_squared is None else r_squared,
        point_count=_integer(entry["point_count"]),
        free_parameter_count=_integer(entry["free_parameter_count"]),
        residual_sum_squares=read_number(entry["residual_sum_squares"]),
        x_range=(low, high),
        standard_errors=MappingProxyType(errors),
        warnings=tuple(
            FitWarning(_integer(peak_id), FitWarningReason(read_text(reason)))
            for peak_id, reason in read_list(entry["warnings"])
        ),
        covariances=MappingProxyType(covariances),
    )
