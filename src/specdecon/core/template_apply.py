"""What a template becomes on a particular spectrum.

place_template() returns the work as it would be after applying the template, or
raises TemplateError without having changed anything. It is used whole or not at all:

* The axis, Y formula, working range and saturation threshold are the template's.
* If the template asks for the lamp-change step to be corrected, this spectrum's own
  step is measured (with the template's saturation threshold) and corrected if it is
  clear; otherwise nothing is corrected. A correction the work has already stays, with
  either kind of template: a template that does not ask says nothing about it. A kept
  baseline's anchors on the curve follow a new correction (lamp_step.anchors_following).
* The peaks are the template's, with exactly its values. Nothing is fitted. Whether
  edge bands count in the percentages of the area is the template's choice too.
* The baseline is either kept as it is, or built like the template's: its anchors go
  to the same photon energies and are snapped onto this spectrum's own curve (the
  data, lamp-step correction included, through the Y formula), whatever the snap setting is, so every spectrum
  gets its own baseline. Anchors outside the data are left out and counted. With two
  or more anchors the baseline is subtracted. A template without anchors says
  nothing about the baseline, so the one there is stays.
* Where the template's baseline is a fitted background, its form is fitted to this
  spectrum at those anchors and subtracted; where it cannot be, nothing is applied.
  A kept background is fitted again if a new correction changes the data.

The spectrum must have what the template needs: a working range and peak centers
within its data, formulas that work on it, if the template's baseline can be
subtracted, two of its anchors, and for a background, what fitting it needs.
"""

from dataclasses import dataclass, replace

import numpy as np

from specdecon.core.background import BackgroundBaseline, fitted_baseline, points_needed
from specdecon.core.baseline import MIN_ANCHORS, spectrum_y_at
from specdecon.core.custom_axis import scale_of
from specdecon.core.errors import FormulaError, TemplateError, TemplateErrorReason
from specdecon.core.formula import Formula
from specdecon.core.labels import format_setting
from specdecon.core.lamp_step import (
    LampStepStatus,
    anchors_following,
    corrected_absorbance,
    measure,
)
from specdecon.core.project_file import (
    ROUNDING,
    Project,
    center_within_reach,
    within_data,
)
from specdecon.core.spectrum import Spectrum
from specdecon.core.template_file import Place, Template
from specdecon.core.units import EV_SCALE, AxisPosition, FitAxis, Scale, nm_to_ev
from specdecon.core.working_range import WorkingRange


@dataclass(frozen=True, eq=False)
class Placed:
    work: Project  # the work with the template applied
    anchors_skipped: int  # anchors of the template that lie outside the spectrum
    # Why the correction the template asks for was not made. None if it was, or the
    # template does not ask.
    lamp_step_left: LampStepStatus | None


def place_template(template: Template, work: Project, keep_baseline: bool) -> Placed:
    """What the work is with the template applied.

    With keep_baseline, or a template without anchors, the anchors, interpolation,
    snap setting and subtraction stay those of ``work``. The result says nothing of
    a fit: the session decides whether one still holds.
    """
    spectrum = work.spectrum
    wavelength = spectrum.wavelength_nm
    keep_baseline = keep_baseline or not template.anchor_energies_ev

    scale = _scale(template.axis, spectrum)
    formula = Formula(template.y_formula)
    correction, lamp_step_left = _lamp_correction(template, work)

    def curve(correction: float | None) -> np.ndarray:
        absorbance = corrected_absorbance(spectrum, correction)
        return formula.evaluate(absorbance, nm_to_ev(wavelength), wavelength)

    y = curve(correction)
    if not np.isfinite(y).any():
        raise TemplateError(TemplateErrorReason.Y_FORMULA_NO_VALUES, formula=formula.text)
    # The anchors' y are values of the formula they were drawn on.
    if keep_baseline and work.anchors and formula.text != work.y_formula:
        raise TemplateError(
            TemplateErrorReason.Y_FORMULA_DIFFERS,
            formula=formula.text,
            current=work.y_formula,
        )

    working_range = WorkingRange(
        short_end=_range_end(template.short_end, spectrum),
        long_end=_range_end(template.long_end, spectrum),
    )
    if working_range.is_set and np.count_nonzero(working_range.mask(wavelength)) < 2:
        raise TemplateError(TemplateErrorReason.RANGE_TOO_FEW_POINTS)

    outside = [
        number
        for number, peak in enumerate(template.peaks, start=1)
        if not center_within_reach(peak, spectrum, scale)
    ]
    if outside:
        raise TemplateError(
            TemplateErrorReason.PEAK_OUTSIDE_DATA,
            peaks=", ".join(map(str, outside)),
            **_data_span(spectrum),
        )

    placed = replace(
        work,
        axis=template.axis,
        y_formula=formula.text,
        working_range=working_range,
        saturation_threshold=template.saturation_threshold,
        peaks=template.peaks,
        fit=None,
        fit_out_of_date=False,
        lamp_correction=correction,
        edge_bands_in_percent=template.edge_bands_in_percent,
    )
    if keep_baseline:
        # There are anchors only if the formula is the one they were drawn on.
        if work.anchors and correction != work.lamp_correction:
            old_y = curve(work.lamp_correction)
            followed = anchors_following(work.anchors, wavelength, old_y, y)
            placed = replace(placed, anchors=followed)
            if work.background is not None:
                refitted = fitted_baseline(
                    work.background.model, work.background.constant, followed, wavelength, y
                )
                if work.subtracted and refitted.fit is None:
                    placed = replace(placed, subtracted=False)
                placed = replace(placed, background=refitted)
        if formula.text != work.y_formula:  # there are no anchors: see above
            placed = replace(placed, background=None)
        return Placed(placed, 0, lamp_step_left)

    anchors = _anchors(template.anchor_energies_ev, wavelength, y)
    total = len(template.anchor_energies_ev)
    background = _background(template, anchors, spectrum, y)
    if total >= MIN_ANCHORS > len(anchors):
        raise TemplateError(
            TemplateErrorReason.TOO_FEW_ANCHORS,
            inside=len(anchors),
            total=total,
            **_data_span(spectrum),
        )
    placed = replace(
        placed,
        interpolation=template.interpolation,
        snap_to_spectrum=template.snap_to_spectrum,
        anchors=anchors,
        subtracted=len(anchors) >= MIN_ANCHORS,
        background=background,
    )
    return Placed(placed, total - len(anchors), lamp_step_left)


def _background(
    template: Template, anchors: tuple, spectrum: Spectrum, y: np.ndarray
) -> BackgroundBaseline | None:
    """The template's background, fitted to this spectrum at the anchors placed on it."""
    if template.background is None:
        return None
    model, constant = template.background
    background = fitted_baseline(model, constant, anchors, spectrum.wavelength_nm, y)
    if background.fit is None:
        raise TemplateError(
            TemplateErrorReason.BACKGROUND_NOT_FITTED,
            inside=len(anchors),
            total=len(template.anchor_energies_ev),
            needed=points_needed(model, constant),
            **_data_span(spectrum),
        )
    return background


def _lamp_correction(
    template: Template, work: Project
) -> tuple[float | None, LampStepStatus | None]:
    """(the correction the work is to have, why one asked for is not there)."""
    if not template.correct_lamp_step or work.lamp_correction is not None:
        return work.lamp_correction, None
    step = measure(work.spectrum, template.saturation_threshold)
    if step is None:
        return None, LampStepStatus.NO_LAMP_CHANGE
    if step.status is not LampStepStatus.FOUND:
        return None, step.status
    return step.size, None


def _scale(axis: FitAxis, spectrum: Spectrum) -> Scale:
    try:
        return scale_of(axis, spectrum.wavelength_nm)
    except FormulaError as error:
        raise TemplateError(
            TemplateErrorReason.X_FORMULA_UNUSABLE, formula=axis.formula
        ) from error


def _range_end(place: Place | None, spectrum: Spectrum) -> AxisPosition | None:
    if place is None:
        return None
    scale = _scale(FitAxis(place.unit, place.formula), spectrum)
    if not within_data(place.value, spectrum, scale):
        raise TemplateError(TemplateErrorReason.RANGE_OUTSIDE_DATA, **_data_span(spectrum))
    return AxisPosition(place.value, scale)


def _anchors(
    energies: tuple[float, ...], wavelength: np.ndarray, y: np.ndarray
) -> tuple[tuple[AxisPosition, float], ...]:
    """The anchors at those of the energies that the data reach, on the curve y."""
    highest, lowest = nm_to_ev(wavelength[[0, -1]]).tolist()
    anchors = []
    for energy in energies:
        # An end of the data may have been converted from another unit and back.
        if not lowest * (1 - ROUNDING) <= energy <= highest * (1 + ROUNDING):
            continue
        energy = min(max(energy, lowest), highest)
        there = spectrum_y_at(energy, wavelength, y)
        if not np.isfinite(there):
            raise TemplateError(TemplateErrorReason.ANCHOR_NO_Y)
        anchors.append((AxisPosition(energy, EV_SCALE), there))
    return tuple(anchors)


def _data_span(spectrum: Spectrum) -> dict[str, str]:
    """What the spectrum covers, in nm, for a message."""
    low, high = spectrum.wavelength_nm[[0, -1]].tolist()
    return {"low": format_setting(low), "high": format_setting(high)}
