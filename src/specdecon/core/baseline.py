"""The baseline drawn through the user's anchor points, as in Origin's Peak Analyzer.

The curve is always built against photon energy in eV, the axis the analysis is done
on (and the one the lab uses in Origin). So the baseline belongs to the data points:
showing them against nm instead changes neither its values nor the subtraction. On
the nm axis a "Line" segment, straight in eV, therefore looks slightly curved.

Beyond the outermost anchors the baseline stays level at that anchor's y: extending
a polynomial piece there could run far away from the data. Where the anchors stop
well short of an end of the fit range, uncovered_ends() says so, for the user to see.
Anchoring both ends is a convention, not a rule (docs/research/baseline-practice.md).

A baseline should run under the spectrum. too_high() finds where one does not: where
the subtracted spectrum is below zero by more than noise explains.
"""

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from scipy.interpolate import BSpline, CubicSpline
from scipy.ndimage import median_filter

from specdecon.core.units import nm_to_ev

MIN_ANCHORS = 2

# Anchors this close to an end of the fit range, as a fraction of its width on the fit
# axis, count as reaching it.
_REACH_FRACTION = 0.03

_BSPLINE_DEGREE = 3
_BSPLINE_SAMPLES_PER_SPAN = 2000  # error of reading y off these samples: far below noise

# When the subtracted spectrum counts as clearly below zero. A point must be deeper than
# both limits, and a few neighbours must be so too: one noisy point means nothing.
_NOISE_FACTOR = 4.0  # times the noise around that point
_SPAN_FRACTION = 0.005  # of the spread of the data's y: shallower is too little to matter
_MIN_RUN = 5  # neighbouring points
_NOISE_WINDOW = 41  # points the local noise is estimated from
# The median size of a second difference y[i-1] - 2 y[i] + y[i+1] of white noise with
# standard deviation 1: its standard deviation is sqrt(6), and 0.6745 of that is the median.
_SECOND_DIFFERENCE_MEDIAN = 0.6745 * 6**0.5


class BaselineInterpolation(StrEnum):
    """How the baseline joins the anchors. The values are Origin's names."""

    LINE = "Line"  # straight segments through the anchors
    SPLINE = "Spline"  # natural cubic spline through the anchors
    BSPLINE = "BSpline"  # smooth curve near the anchors, which are its control points


@dataclass(frozen=True)
class Anchor:
    """One anchor point, with x in the axis unit it was asked for in."""

    id: int  # stays the same while the anchor is moved
    x: float
    y: float


@dataclass(frozen=True, eq=False)
class Subtraction:
    """What Subtract produced, in the order of the session's x_values(). Read-only."""

    baseline: np.ndarray
    subtracted: np.ndarray  # y_values() - baseline; NaN where y is

    def __post_init__(self) -> None:
        self.baseline.flags.writeable = False
        self.subtracted.flags.writeable = False


@dataclass(frozen=True, eq=False)
class BaselineDrawing:
    """The baseline curve in the parts it is drawn in: each an (x, y) pair of arrays.

    Neighbouring parts share the anchor between them, so the line has no break.
    """

    joined: tuple[np.ndarray, np.ndarray]  # all that is not in held
    # Level, beyond the outermost anchor towards an uncovered end: from that anchor on.
    held: tuple[tuple[np.ndarray, np.ndarray], ...]


@dataclass(frozen=True)
class UncoveredEnd:
    """An end of the fit range the anchors do not reach, x on the fit axis."""

    anchor_x: float  # the outermost anchor on that side: the baseline is level beyond it
    end_x: float  # the bound of the fit range there


def uncovered_ends(first_x: float, last_x: float, low: float, high: float) -> list[UncoveredEnd]:
    """Which ends of the range low..high anchors from first_x to last_x stop short of.

    In ascending x. An anchor beyond an end of the range reaches it.
    """
    reach = (high - low) * _REACH_FRACTION
    found = []
    if first_x - low > reach:
        found.append(UncoveredEnd(first_x, low))
    if high - last_x > reach:
        found.append(UncoveredEnd(last_x, high))
    return found


def spectrum_y_at(energy_ev: float, wavelength_nm: np.ndarray, y: np.ndarray) -> float:
    """The y of the data at a photon energy, where an anchor snaps to the spectrum.

    Between two measured points, on the straight segment joining them against eV,
    whichever axis is shown. NaN where y is. wavelength_nm is ascending.
    """
    # np.interp needs ascending energy.
    return float(np.interp(energy_ev, nm_to_ev(wavelength_nm)[::-1], y[::-1]))


def too_high(y: np.ndarray, subtracted: np.ndarray, usable: np.ndarray) -> list[slice]:
    """The stretches of points where the baseline is clearly above the data y.

    Only ``usable`` points count; ``subtracted`` is y minus the baseline. A stretch
    has _MIN_RUN or more neighbouring points below both limits. Two of them with
    nothing but points below zero between are one stretch.
    """
    if not usable.any():
        return []
    y = np.where(usable, y, np.nan)
    limit = np.maximum(
        _NOISE_FACTOR * _local_noise(y), _SPAN_FRACTION * (np.nanmax(y) - np.nanmin(y))
    )
    below_zero = usable & (subtracted < 0)

    stretches: list[slice] = []
    for run in _runs(usable & (subtracted < -limit)):
        if run.stop - run.start < _MIN_RUN:
            continue
        if stretches and below_zero[stretches[-1].stop : run.start].all():
            run = slice(stretches.pop().start, run.stop)
        stretches.append(run)
    return stretches


def _local_noise(y: np.ndarray) -> np.ndarray:
    """The standard deviation of the noise around each point of y; NaN marks gaps.

    It is read from second differences, which a smooth spectrum hardly contributes
    to, and as a running median, which a few steps or spikes do not move. It is
    local because the noise of a spectrum grows many times where A is high.
    """
    differences = np.diff(y, 2)  # differences[i] is centred on point i + 1
    found = np.flatnonzero(np.isfinite(differences))
    if not found.size:
        return np.zeros(len(y))
    sizes = np.abs(differences[found])
    medians = median_filter(sizes, size=min(_NOISE_WINDOW, found.size), mode="reflect")
    return np.interp(np.arange(len(y)), found + 1, medians) / _SECOND_DIFFERENCE_MEDIAN


def _runs(flags: np.ndarray) -> list[slice]:
    """The stretches of neighbouring True values."""
    edges = np.flatnonzero(np.diff(np.concatenate([[False], flags, [False]])))
    return [slice(int(start), int(stop)) for start, stop in zip(edges[::2], edges[1::2])]


def interpolate(
    kind: BaselineInterpolation, anchor_x: np.ndarray, anchor_y: np.ndarray, x: np.ndarray
) -> np.ndarray:
    """The baseline at x. anchor_x must be strictly ascending, with MIN_ANCHORS or more."""
    # Holding x inside the anchors keeps the curve level beyond them.
    x = np.clip(x, anchor_x[0], anchor_x[-1])
    match kind:
        case BaselineInterpolation.LINE:
            return np.interp(x, anchor_x, anchor_y)
        case BaselineInterpolation.SPLINE:
            return CubicSpline(anchor_x, anchor_y, bc_type="natural")(x)
        case BaselineInterpolation.BSPLINE:
            return _bspline(anchor_x, anchor_y, x)


def _bspline(anchor_x: np.ndarray, anchor_y: np.ndarray, x: np.ndarray) -> np.ndarray:
    """A clamped uniform B-spline with the anchors as its control points.

    It starts at the first anchor, ends at the last and stays within the others'
    reach, so it cannot overshoot. It is cubic, or of a lower degree when there are
    fewer than four anchors.
    """
    count = len(anchor_x)
    degree = min(_BSPLINE_DEGREE, count - 1)
    spans = count - degree
    knots = np.concatenate([np.zeros(degree), np.arange(spans + 1), np.full(degree, spans)])
    curve = BSpline(knots, np.column_stack([anchor_x, anchor_y]), degree)
    # The curve is parametric, (x(t), y(t)). x(t) only increases, because the control
    # points' x do, so y at a given x can be read off a fine sampling of the curve.
    samples = curve(np.linspace(0, spans, spans * _BSPLINE_SAMPLES_PER_SPAN + 1))
    return np.interp(x, samples[:, 0], samples[:, 1])
