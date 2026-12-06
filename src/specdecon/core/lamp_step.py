"""The step in a spectrum where the instrument changes lamps, and its correction.

A PerkinElmer export names the wavelength of the change in its header (326 nm for a
Lambda 35). In such files the jump lies between the points at 326 and 327 nm, so
the point at the named wavelength belongs to the short-wavelength side.

Measuring
---------
On each side of the change a straight line is fitted to the nearest points (at least
five, and all within 5 nm) and extrapolated to the middle of the gap between the two
sides. The step is what the long-wavelength line says there minus what the
short-wavelength line says. With the same number of points on both sides, a steady
curvature of the spectrum shifts both lines alike and drops out.

How sure that is follows from the scatter of the points about their lines: the
standard error of the difference. A step is reported only if it is larger than 3
standard errors and than 0.0005 A, below which it is of no consequence (and a
spectrum without any noise would make anything "clear").

Where the step cannot be measured, that is said instead of a number: where the data
beside the lamp change are saturated (at the instrument's ceiling of 10 A, or above
the user's saturation threshold), where the standard error is above 0.01 A, several
times the size of these steps (a spectrum reaches that at A above about 2),
and with fewer than five points on a side.

Correcting
----------
The step is added to the absorbance at the lamp-change wavelength and below: the
short-wavelength side moves to meet the long one. The raw data are never changed;
corrected_absorbance() puts the correction on top of them, before the Y formula.
"""

import math
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from specdecon.core.baseline import spectrum_y_at
from specdecon.core.spectrum import Spectrum
from specdecon.core.units import EV_SCALE, AxisPosition

_POINTS_PER_SIDE = 5  # at least this many on each side
_SIDE_WIDTH_NM = 5.0  # and all within this distance, where points are closer than 1 nm
_CLEARLY = 3.0  # standard errors
SMALLEST_STEP = 0.0005  # A
_LARGEST_ERROR = 0.01  # A
_CEILING = 9.999  # A: the instrument writes 10 where no light is left
_ON_CURVE = 1e-9  # how closely an anchor's y is the curve's: only rounding between


class LampStepStatus(StrEnum):
    """What measuring found. SATURATED and TOO_NOISY: it cannot be measured."""

    FOUND = "found"  # a step that clearly exceeds the noise
    NONE = "none"  # no step beyond the noise
    SATURATED = "saturated"  # the data beside the lamp change are saturated
    TOO_NOISY = "too_noisy"  # too much scatter there to tell a step
    TOO_FEW_POINTS = "too_few_points"  # the data end too close to the lamp change
    NO_LAMP_CHANGE = "no_lamp_change"  # the file names none; only a template says this


@dataclass(frozen=True)
class LampStep:
    """The measurement of the step at one spectrum's lamp change."""

    at_nm: float  # the lamp change the file names
    status: LampStepStatus
    size: float | None = None  # in A, only for FOUND: long side minus short side


def measure(spectrum: Spectrum, saturation_threshold: float | None) -> LampStep | None:
    """The step in the raw data. None if the file names no lamp change."""
    lamp = spectrum.metadata.lamp_change_nm
    if lamp is None:
        return None
    wavelength, absorbance = spectrum.wavelength_nm, spectrum.absorbance
    first_long = int(np.searchsorted(wavelength, lamp, side="right"))
    if not _POINTS_PER_SIDE <= first_long <= len(wavelength) - _POINTS_PER_SIDE:
        return LampStep(lamp, LampStepStatus.TOO_FEW_POINTS)
    middle = (wavelength[first_long - 1] + wavelength[first_long]) / 2
    short = slice(
        min(int(np.searchsorted(wavelength, lamp - _SIDE_WIDTH_NM, side="right")),
            first_long - _POINTS_PER_SIDE),
        first_long,
    )
    long = slice(
        first_long,
        max(int(np.searchsorted(wavelength, lamp + _SIDE_WIDTH_NM, side="right")),
            first_long + _POINTS_PER_SIDE),
    )
    beside = absorbance[short.start : long.stop]
    ceiling = _CEILING if saturation_threshold is None else min(_CEILING, saturation_threshold)
    if np.any(beside > ceiling):
        return LampStep(lamp, LampStepStatus.SATURATED)

    ends, squares, leverage = [], 0.0, 0.0
    for side in (short, long):
        x, y = wavelength[side] - middle, absorbance[side]
        slope, at_middle = np.polyfit(x, y, 1)
        ends.append(at_middle)
        squares += float(np.sum((y - (slope * x + at_middle)) ** 2))
        # How much the scatter of y moves the line's value at x = 0.
        leverage += 1 / len(x) + x.mean() ** 2 / float(np.sum((x - x.mean()) ** 2))
    free = (short.stop - short.start) + (long.stop - long.start) - 4
    error = float(np.sqrt(squares / free * leverage))
    size = float(ends[1] - ends[0])

    if error > _LARGEST_ERROR:
        return LampStep(lamp, LampStepStatus.TOO_NOISY)
    if abs(size) >= SMALLEST_STEP and abs(size) > _CLEARLY * error:
        return LampStep(lamp, LampStepStatus.FOUND, size)
    return LampStep(lamp, LampStepStatus.NONE)


def corrected_absorbance(spectrum: Spectrum, correction: float | None) -> np.ndarray:
    """The raw absorbance with the correction, if there is one, on top.

    All that the analysis computes from A takes it from here. correction is added at the
    lamp-change wavelength and below.
    """
    if correction is None:
        return spectrum.absorbance
    short_side = spectrum.wavelength_nm <= spectrum.metadata.lamp_change_nm
    return np.where(short_side, spectrum.absorbance + correction, spectrum.absorbance)


def anchors_following(
    anchors: tuple[tuple[AxisPosition, float], ...],
    wavelength_nm: np.ndarray,
    old_y: np.ndarray,
    new_y: np.ndarray,
) -> tuple[tuple[AxisPosition, float], ...]:
    """Baseline anchors after the data changed from old_y to new_y.

    An anchor that lay on the curve, as a snapped one does, lies on the new curve at
    the same x. One placed off the curve is the user's own point and stays. Kept in
    order.
    """
    moved = []
    for at, y in anchors:
        energy = at.value_in(EV_SCALE)
        was_there = spectrum_y_at(energy, wavelength_nm, old_y)
        if math.isclose(y, was_there, rel_tol=_ON_CURVE, abs_tol=_ON_CURVE):
            there = spectrum_y_at(energy, wavelength_nm, new_y)
            if math.isfinite(there):
                y = there
        moved.append((at, y))
    return tuple(moved)
