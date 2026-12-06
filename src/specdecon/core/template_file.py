"""The template file (.specdecon-template): how one spectrum was decomposed, to be
applied to others.

It is UTF-8 JSON, marked with "format" and "version". It holds the axis (with the
formula and labels of a custom one), Y formula, working range, saturation threshold,
the baseline's interpolation, snap setting and where its anchors are along x, the
peaks with their shapes, values and locks, and whether the lamp-change step is to be
corrected ("correct_lamp_step"). Never the correction's size: each spectrum has its own. It holds no spectrum, and nothing about
the one it was made from. The axis, range bounds and peaks are written as a project
file writes them (project_file.py).

An anchor is kept as its photon energy in eV, which is what the baseline is
interpolated against, so it is the same place whichever axis the template was saved
on. Its y is not kept: on every spectrum it comes from that spectrum's own curve.

A file is used whole or not at all: read_template() checks all that can be checked
without a spectrum, and raises TemplateError otherwise. What depends on the spectrum
is checked when the template is applied (template_apply.py). A change of the format
that this version could not read correctly must raise _VERSION, and a later version
of SpecDecon must go on reading the older ones.

Format 2 added "correct_lamp_step". Only a template that asks for the correction is
written as format 2; one that does not is written as format 1, as before.

Format 3 added edge bands: a peak's "edge_band", which an older version would drop,
and a center beyond the data. Only a template with an edge band is written as format 3.
"edge_bands_in_percent" is written only when they are counted in the percentages.

Format 4 added a fitted background as the baseline: "background" in "baseline", the
form ("model", "constant") and never its numbers, for each spectrum gets its own, fitted
at the anchors' energies. An older version would draw the manual baseline through them,
so a template with a background is format 4; one without is written as before.
"""

import json
import os
from dataclasses import dataclass

from specdecon.core.background import BackgroundModel
from specdecon.core.baseline import BaselineInterpolation
from specdecon.core.custom_axis import parse_x_formula
from specdecon.core.errors import TemplateError, TemplateErrorReason
from specdecon.core.formula import Formula
from specdecon.core.peaks import Peak
from specdecon.core.project_file import (
    DAMAGE,
    Project,
    axis_entries,
    background_choice_entry,
    check_anchor_energies,
    peak_entry,
    place_entry,
    read_axis,
    read_background_choice,
    read_document,
    read_flag,
    read_list,
    read_number,
    read_optional,
    read_peaks,
    read_place,
    read_text,
    require,
)
from specdecon.core.units import EV_SCALE, AxisPosition, AxisUnit, FitAxis

TEMPLATE_SUFFIX = ".specdecon-template"
_FORMAT = "SpecDecon template"
_VERSION = 4


@dataclass(frozen=True)
class Place:
    """A place on the x axis, on the scale it was given on.

    Unlike units.AxisPosition it belongs to no spectrum: a custom axis's formula is
    only turned into a scale on the spectrum the template is applied to.
    """

    value: float
    unit: AxisUnit
    formula: str = ""  # of a custom axis


@dataclass(frozen=True)
class Template:
    """Everything a template file holds."""

    axis: FitAxis
    y_formula: str
    short_end: Place | None  # of the working range; None: not trimmed on that side
    long_end: Place | None
    saturation_threshold: float | None
    interpolation: BaselineInterpolation
    snap_to_spectrum: bool
    anchor_energies_ev: tuple[float, ...]  # ascending
    peaks: tuple[Peak, ...]  # at least one, in the order of the session
    # Correct each spectrum's own lamp-change step, where it is clear (lamp_step.py).
    correct_lamp_step: bool = False
    edge_bands_in_percent: bool = False  # count edge bands in the percentages of area
    # The baseline is a fitted background of this form, with or without c, fitted to
    # each spectrum at the anchors' energies. None: the manual one through them.
    background: tuple[BackgroundModel, bool] | None = None


def template_of(work: Project) -> Template:
    """The template of a session's work."""

    def place(end: AxisPosition | None) -> Place | None:
        return None if end is None else Place(end.value, end.scale.unit, end.scale.formula)

    background = work.background if work.anchors else None  # anchors make a baseline
    return Template(
        axis=work.axis,
        y_formula=work.y_formula,
        short_end=place(work.working_range.short_end),
        long_end=place(work.working_range.long_end),
        saturation_threshold=work.saturation_threshold,
        interpolation=work.interpolation,
        snap_to_spectrum=work.snap_to_spectrum,
        anchor_energies_ev=tuple(sorted(at.value_in(EV_SCALE) for at, _ in work.anchors)),
        peaks=work.peaks,
        correct_lamp_step=work.lamp_correction is not None,
        edge_bands_in_percent=work.edge_bands_in_percent,
        background=None if background is None else (background.model, background.constant),
    )


def encode_template(template: Template) -> bytes:
    def place(end: Place | None) -> dict | None:
        return None if end is None else place_entry(end.value, end.unit, end.formula)

    # The oldest format that holds it.
    version = 2 if template.correct_lamp_step else 1
    if any(peak.edge is not None for peak in template.peaks):
        version = 3
    if template.background is not None:
        version = 4
    document = {
        "format": _FORMAT,
        "version": version,
        **axis_entries(template.axis),
        "y_formula": template.y_formula,
        "working_range": {
            "short_end": place(template.short_end),
            "long_end": place(template.long_end),
        },
        "saturation_threshold": template.saturation_threshold,
        "baseline": {
            "interpolation": template.interpolation,
            "snap_to_spectrum": template.snap_to_spectrum,
            "anchor_energies_ev": list(template.anchor_energies_ev),
        },
        "peaks": [peak_entry(peak) for peak in template.peaks],
    }
    if template.background is not None:
        document["baseline"]["background"] = background_choice_entry(*template.background)
    if version > 1:  # format 2 and later say whether
        document["correct_lamp_step"] = template.correct_lamp_step
    if template.edge_bands_in_percent:
        document["edge_bands_in_percent"] = True
    return json.dumps(document, ensure_ascii=False, allow_nan=False).encode("utf-8")


def read_template(path: str | os.PathLike) -> Template:
    """Read a template file. Raises TemplateError unless all of it can be used."""
    document, version = read_document(
        path, _FORMAT, _VERSION, TemplateError, TemplateErrorReason.NOT_TEMPLATE
    )
    try:
        return _read_content(document, version)
    except DAMAGE as error:
        raise TemplateError(TemplateErrorReason.DAMAGED, path) from error


def _read_content(document: dict, version: int) -> Template:
    axis = read_axis(document, _read_unit)
    if axis.is_custom:
        parse_x_formula(axis.formula)
    y_formula = read_text(document["y_formula"])
    Formula(y_formula)

    ends = document["working_range"]
    short_end, long_end = (
        read_optional(ends[name], _read_end) for name in ("short_end", "long_end")
    )

    baseline = document["baseline"]
    energies = tuple(sorted(map(read_number, read_list(baseline["anchor_energies_ev"]))))
    require(all(energy > 0 for energy in energies), "no energy is zero or less")
    check_anchor_energies(energies)
    background = None
    if "background" in baseline:
        require(version >= 4, "a background in a format without them")
        require(energies, "a background without anchors")
        background = read_background_choice(baseline["background"])

    peaks = read_peaks(document["peaks"], edge_bands=version >= 3)
    require(peaks, "no peaks")

    if version == 1:
        require("correct_lamp_step" not in document, "format 1 has no lamp step")
        correct_lamp_step = False
    else:
        correct_lamp_step = read_flag(document["correct_lamp_step"])

    return Template(
        axis=axis,
        y_formula=y_formula,
        short_end=short_end,
        long_end=long_end,
        saturation_threshold=read_optional(document["saturation_threshold"], read_number),
        interpolation=BaselineInterpolation(read_text(baseline["interpolation"])),
        snap_to_spectrum=read_flag(baseline["snap_to_spectrum"]),
        anchor_energies_ev=energies,
        peaks=peaks,
        correct_lamp_step=correct_lamp_step,
        edge_bands_in_percent=read_flag(document.get("edge_bands_in_percent", False)),
        background=background,
    )


def _read_unit(value: object) -> AxisUnit:
    return AxisUnit(read_text(value))


def _read_end(entry: dict) -> Place:
    place = Place(*read_place(entry, _read_unit(entry["unit"])))
    if place.unit is AxisUnit.CUSTOM:
        parse_x_formula(place.formula)
    return place
