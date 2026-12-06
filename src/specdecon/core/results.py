"""The numbers of the peaks, ready for a thesis: per peak, and for the model as a whole.

The peaks are either fitted (build_results) or placed by hand and not fitted
(build_manual_results). Nothing here is stored: both compute everything from the peaks
as they are each time, so a result can never disagree with them.

Manual peaks have no uncertainties at all: every number that exists has Basis.MANUAL.
Their R2 and the other statistics compare them with the points a fit would use now.

Edge bands
----------
An edge band (peaks.EdgeBand) may be centred beyond the data, so most of its area is
extrapolated. It is not the area of a resolved transition. Unless the user asks to
count it in, it takes no part in the percentages: each is a share of the sum of the
other peaks' areas, which is also the total area, and the edge band has none
(Basis.LEFT_OUT). Its other numbers, the area too, are given like any peak's.

Uncertainties of a fit
-------------
An uncertainty here is one standard error. For a quantity calculated from fitted
values it is propagated to first order, with the covariances between those values:
var(f) = g^T C g, where g holds the derivatives of f and C is the fit's covariance
matrix. One rule decides whether it can be given, and Quantity.basis says which case
applies:

* A value that ended at one of Fit's limits was decided by the limit and has no
  standard error. So nothing calculated from it gets one either (AT_LIMIT).
* A locked value is the user's own number. It is taken as exact, and the result says
  so (HELD_EXACT). If a quantity is made of locked values only, it was not fitted and
  has no error (LOCKED).
* When some value of the fit ended at a limit, all other errors were computed with
  it held fixed (see fitting.py). That is said too (HELD_EXACT).

A peak's percentage of the total area is the exception to the first of these. It
depends on every peak's area, so one value at a limit would take the error away from
all of them. Instead it takes values at a limit as exact, like locked ones, and says
so (HELD_EXACT). Only a peak whose own area has no error has none for its percentage
either, with the same basis as that area.
"""

import itertools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from specdecon.core.fitting import FitResult, ParameterKey, sums_of_squares
from specdecon.core.peaks import Peak, PeakParameter, PeakShape, sum_of_peaks, unit_area
from specdecon.core.units import (
    BUILT_IN_SCALES,
    AxisUnit,
    FitAxis,
    Scale,
    convert_with_slopes,
)

# For the numerical derivative of a Voigt's area with respect to its fraction.
_FRACTION_STEP = 1e-5


class Basis(StrEnum):
    """How a quantity's uncertainty was obtained, or why there is none."""

    FIT = "fit"  # from the fit's covariances, with nothing it uses held fixed
    HELD_EXACT = "held_exact"  # computed with the values in `held` taken as exact
    LOCKED = "locked"  # no error: every value it is made of is locked
    AT_LIMIT = "at_limit"  # no error: a value in `held` that it uses ended at a limit
    NOT_ESTIMATED = "not_estimated"  # no error: the fit could not estimate one
    EXACT = "exact"  # no error: it is fixed by definition
    MANUAL = "manual"  # no error: the peaks were placed by hand, not fitted
    UNDEFINED = "undefined"  # there is no value at all
    LEFT_OUT = "left_out"  # no percentage: an edge band that is not counted in


class HeldBy(StrEnum):
    LOCK = "lock"  # the user locked it
    LIMIT = "limit"  # it ended at one of Fit's limits (or its peak has no height)


@dataclass(frozen=True)
class HeldValue:
    """A value that was not free when an uncertainty was computed."""

    peak_number: int
    parameter: PeakParameter
    by: HeldBy


@dataclass(frozen=True)
class Quantity:
    """One number of the results."""

    value: float | None  # None: it does not exist (see Basis.UNDEFINED)
    error: float | None  # one standard error in the value's units, or None
    basis: Basis
    held: tuple[HeldValue, ...] = ()  # see HELD_EXACT and AT_LIMIT


@dataclass(frozen=True)
class PeakResult:
    number: int  # "Peak 1, 2, ...": the position among the session's peaks
    peak_id: int
    shape: PeakShape
    # Center and FWHM in every built-in unit, whichever the fit axis is. In another
    # unit than the fit axis the center is converted, and the FWHM is the distance
    # between the two converted half-maximum points of the fitted curve.
    center_ev: Quantity
    center_nm: Quantity
    center_cm1: Quantity
    height: Quantity
    fwhm_ev: Quantity
    fwhm_nm: Quantity
    fwhm_cm1: Quantity
    lorentzian_fraction: Quantity | None  # None unless the peak is a Voigt
    area: Quantity  # over the whole fit axis, in units of y times the axis unit
    area_percent: Quantity  # of the sum of all the peaks' areas
    # On a custom fit axis: the fitted values on it. None on a built-in axis.
    center_custom: Quantity | None = None
    fwhm_custom: Quantity | None = None
    edge_band: bool = False  # its area is extrapolated: see the module docstring

    def center_in(self, unit: AxisUnit) -> Quantity | None:
        return getattr(self, _CENTER_FIELDS[unit])

    def fwhm_in(self, unit: AxisUnit) -> Quantity | None:
        return getattr(self, _FWHM_FIELDS[unit])


_CENTER_FIELDS = {
    AxisUnit.EV: "center_ev",
    AxisUnit.NM: "center_nm",
    AxisUnit.CM1: "center_cm1",
    AxisUnit.CUSTOM: "center_custom",
}
_FWHM_FIELDS = {
    unit: name.replace("center", "fwhm") for unit, name in _CENTER_FIELDS.items()
}


@dataclass(frozen=True)
class FitStatistics:
    """How well the model, the sum of the peaks, matches the data as a whole.

    n is point_count and p is free_parameter_count. For manual peaks nothing was
    fitted: n counts the points a fit would use now, and p the unlocked values, which
    Fit would change. The same peaks therefore have the same statistics either way.
    A statistic that cannot be computed (no more points than p, or all y alike) is NaN.
    """

    r_squared: float  # 1 - RSS / TSS
    # 1 - (RSS / (n - p)) / (TSS / (n - 1)), as Origin's "Adj. R-Square"
    adjusted_r_squared: float
    # RSS / (n - p), in units of y squared. The points have no known measurement
    # errors, so they are not weighted (lmfit's redchi, Origin's "Reduced Chi-Sqr").
    reduced_chi_squared: float
    point_count: int
    free_parameter_count: int
    # The lowest and highest x of those points, on the fit axis. None without points.
    x_range: tuple[float, float] | None


@dataclass(frozen=True)
class Results:
    manual: bool  # True: placed by hand and not fitted, so nothing has an uncertainty
    axis: FitAxis  # the fit axis, whose unit is also that of x in the areas
    peaks: tuple[PeakResult, ...]
    total_area: float  # of the peaks the percentages are shares of
    statistics: FitStatistics
    edge_bands_in_percent: bool = False  # the user's choice

    @property
    def unit(self) -> AxisUnit:
        return self.axis.unit

    @property
    def edge_band_numbers(self) -> list[int]:
        return [peak.number for peak in self.peaks if peak.edge_band]


class _Uncertainty:
    """Applies the rule in the module docstring to one fit."""

    def __init__(self, peaks: Sequence[Peak], fit: FitResult) -> None:
        self._fit = fit
        self._numbers = {peak.id: number for number, peak in enumerate(peaks, start=1)}
        self._at_limit = fit.held_at_limit
        self._locked = {(peak.id, name) for peak in peaks for name in peak.locked}

    def of(
        self,
        value: float | None,
        gradient: Mapping[ParameterKey, float],
        limits_exact: bool = False,
    ) -> Quantity:
        """The quantity with this value. gradient: its derivative by each value it uses.

        limits_exact: take the values at a limit as exact, instead of giving no error.
        """
        if value is None or not np.isfinite(value):
            return Quantity(None, None, Basis.UNDEFINED)
        limited = [key for key in gradient if key in self._at_limit]
        if limited and not limits_exact:
            return Quantity(value, None, Basis.AT_LIMIT, self._held(limited, []))
        locked = [key for key in gradient if key in self._locked]
        free = [key for key in gradient if key not in self._locked and key not in self._at_limit]
        if not free:
            return Quantity(value, None, Basis.LOCKED, self._held([], locked))
        pairs = [[self._fit.covariance(a, b) for b in free] for a in free]
        if any(entry is None for row in pairs for entry in row):
            return Quantity(value, None, Basis.NOT_ESTIMATED)
        slopes = np.array([gradient[key] for key in free])
        variance = float(slopes @ np.array(pairs) @ slopes)
        # Rounding can leave a variance that should be zero just below it.
        if not np.isfinite(variance):
            return Quantity(value, None, Basis.NOT_ESTIMATED)
        error = float(np.sqrt(max(variance, 0.0)))
        held = self._held(self._at_limit, locked)
        return Quantity(value, error, Basis.HELD_EXACT if held else Basis.FIT, held)

    def _held(self, limited, locked) -> tuple[HeldValue, ...]:
        """In the order of the peaks and of their parameters."""
        order = list(PeakParameter)
        found = [(key, HeldBy.LIMIT) for key in limited] + [(key, HeldBy.LOCK) for key in locked]
        return tuple(
            sorted(
                (HeldValue(self._numbers[peak_id], name, by) for (peak_id, name), by in found),
                key=lambda held: (held.peak_number, order.index(held.parameter)),
            )
        )


# How a number of the results becomes a Quantity: _Uncertainty.of for a fit, and
# _unfitted for manual peaks. Both take (value, gradient, limits_exact).
_Quantify = Callable[..., Quantity]


def _unfitted(
    value: float | None, gradient: Mapping[ParameterKey, float], limits_exact: bool = False
) -> Quantity:
    """A number of manual peaks: it has no uncertainty, whatever it is made of."""
    if value is None or not np.isfinite(value):
        return Quantity(None, None, Basis.UNDEFINED)
    return Quantity(value, None, Basis.MANUAL)


def _area_gradient(peak: Peak) -> dict[ParameterKey, float]:
    """The derivative of the area by each value it depends on (the center is not one)."""
    unit = unit_area(peak.shape, peak.lorentzian_fraction)
    gradient = {
        (peak.id, PeakParameter.HEIGHT): peak.fwhm * unit,
        (peak.id, PeakParameter.FWHM): peak.height * unit,
    }
    if peak.shape is PeakShape.VOIGT:
        fraction = peak.lorentzian_fraction
        low, high = max(fraction - _FRACTION_STEP, 0.0), min(fraction + _FRACTION_STEP, 1.0)
        slope = (unit_area(peak.shape, high) - unit_area(peak.shape, low)) / (high - low)
        gradient[peak.id, PeakParameter.LORENTZIAN_FRACTION] = peak.height * peak.fwhm * slope
    return gradient


def _shares(
    areas: Sequence[Quantity], gradients: Sequence[dict], quantify: _Quantify
) -> list[Quantity]:
    """Each area as a percentage of their sum. It depends on every peak's area.

    See the module docstring for its uncertainty.
    """
    # An area has no value only if a typed number is too large to calculate with.
    total = sum(np.nan if area.value is None else area.value for area in areas)
    if len(areas) == 1 and total > 0:
        return [Quantity(100.0, None, Basis.EXACT)]
    shares = []
    for i, area in enumerate(areas):
        if not total > 0:
            shares.append(quantify(None, {}))
            continue
        share = 100 * area.value / total
        if area.error is None:
            shares.append(Quantity(share, None, area.basis, area.held))
            continue
        gradient = {
            key: 100 * ((i == j) * total - area.value) / total**2 * slope
            for j, other in enumerate(gradients)
            for key, slope in other.items()
        }
        shares.append(quantify(share, gradient, limits_exact=True))
    return shares


def _parameter(peak: Peak, parameter: PeakParameter, quantify: _Quantify) -> Quantity:
    return quantify(peak.value_of(parameter), {(peak.id, parameter): 1.0})


def _converted_fwhm(peak: Peak, halves, slopes, quantify: _Quantify) -> Quantity:
    """The distance between the half-maximum points once they are on another scale:
    halves are they there, slopes the derivatives of the conversion at each.

    The conversion moves points without changing y, so the converted points are still
    where the curve is half as high. They are center -+ fwhm / 2 for every shape,
    because each shape's fwhm is the true full width of its curve. There is no value
    if one of them has no counterpart, such as a wavelength for an energy below zero.
    """
    (low, high), (low_slope, high_slope) = halves, slopes
    if not (np.isfinite(low) and np.isfinite(high)):
        return quantify(None, {})
    # On a scale that runs the other way, the two points change places.
    sign = 1.0 if high >= low else -1.0
    gradient = {
        (peak.id, PeakParameter.CENTER): float(sign * (high_slope - low_slope)),
        (peak.id, PeakParameter.FWHM): float(sign * (high_slope + low_slope) / 2),
    }
    return quantify(float(abs(high - low)), gradient)


def _peak_result(
    number: int,
    peak: Peak,
    scale: Scale,
    area: Quantity,
    share: Quantity,
    quantify: _Quantify,
) -> PeakResult:
    center = _parameter(peak, PeakParameter.CENTER, quantify)
    fwhm = _parameter(peak, PeakParameter.FWHM, quantify)
    centers, widths = {scale.unit: center}, {scale.unit: fwhm}
    others = [target for unit, target in BUILT_IN_SCALES.items() if unit is not scale.unit]
    (left, _), (right, _) = peak.half_maximum_points()
    # A width typed far too large can overflow: that leaves it without a value.
    with np.errstate(all="ignore"):
        converted = convert_with_slopes([peak.center, left, right], scale, others)
        for target, (values, slopes) in zip(others, converted):
            key = (peak.id, PeakParameter.CENTER)
            centers[target.unit] = quantify(float(values[0]), {key: float(slopes[0])})
            widths[target.unit] = _converted_fwhm(peak, values[1:], slopes[1:], quantify)
    fraction = None
    if peak.shape is PeakShape.VOIGT:
        fraction = _parameter(peak, PeakParameter.LORENTZIAN_FRACTION, quantify)
    return PeakResult(
        number=number,
        peak_id=peak.id,
        shape=peak.shape,
        height=_parameter(peak, PeakParameter.HEIGHT, quantify),
        lorentzian_fraction=fraction,
        area=area,
        area_percent=share,
        edge_band=peak.edge is not None,
        **{_CENTER_FIELDS[unit]: value for unit, value in centers.items()},
        **{_FWHM_FIELDS[unit]: value for unit, value in widths.items()},
    )


def _statistics(
    r_squared: float,
    residual_sum_squares: float,
    point_count: int,
    parameter_count: int,
    x_range: tuple[float, float] | None,
) -> FitStatistics:
    # A fit needs more points than free parameters, so only manual peaks can lack a
    # degree of freedom.
    freedom = point_count - parameter_count
    unexplained = 1 - r_squared  # RSS / TSS; NaN when the data are all alike
    adjusted, chi = float("nan"), float("nan")
    if freedom > 0:
        adjusted = 1 - unexplained * (point_count - 1) / freedom
        chi = residual_sum_squares / freedom
    return FitStatistics(
        r_squared=r_squared,
        adjusted_r_squared=adjusted,
        reduced_chi_squared=chi,
        point_count=point_count,
        free_parameter_count=parameter_count,
        x_range=x_range,
    )


def _build(
    peaks: Sequence[Peak],
    axis: FitAxis,
    scale: Scale,
    quantify: _Quantify,
    statistics: FitStatistics,
    manual: bool,
    edge_bands_in_percent: bool,
) -> Results:
    gradients = [_area_gradient(peak) for peak in peaks]
    areas = [quantify(peak.area, gradient) for peak, gradient in zip(peaks, gradients)]
    counted = [edge_bands_in_percent or peak.edge is None for peak in peaks]
    of_counted = iter(
        _shares(
            list(itertools.compress(areas, counted)),
            list(itertools.compress(gradients, counted)),
            quantify,
        )
    )
    shares = [next(of_counted) if one else Quantity(None, None, Basis.LEFT_OUT) for one in counted]
    rows = tuple(
        _peak_result(number, peak, scale, area, share, quantify)
        for number, (peak, area, share) in enumerate(zip(peaks, areas, shares), start=1)
    )
    total = float(sum(peak.area for peak in itertools.compress(peaks, counted)))
    return Results(manual, axis, rows, total, statistics, edge_bands_in_percent)


def build_results(
    peaks: Sequence[Peak],
    fit: FitResult,
    axis: FitAxis,
    scale: Scale,
    edge_bands_in_percent: bool = False,
) -> Results:
    """The results of a fit.

    axis is the fit axis, on which the centers and widths are; scale is the same axis
    as a function of the wavelength.
    """
    statistics = _statistics(
        fit.r_squared,
        fit.residual_sum_squares,
        fit.point_count,
        fit.free_parameter_count,
        fit.x_range,
    )
    quantify = _Uncertainty(peaks, fit).of
    return _build(peaks, axis, scale, quantify, statistics, False, edge_bands_in_percent)


def build_manual_results(
    peaks: Sequence[Peak],
    axis: FitAxis,
    scale: Scale,
    x: np.ndarray,
    y: np.ndarray,
    edge_bands_in_percent: bool = False,
) -> Results:
    """The results of peaks that were not fitted, without any uncertainty.

    x and y are the points a fit would use now; the statistics compare the sum of the
    peaks with them. axis and scale are as for build_results().
    """
    # Heights typed far too large can overflow: that leaves a statistic without a value.
    with np.errstate(all="ignore"):
        residual_squares, r_squared = sums_of_squares(y, sum_of_peaks(peaks, x))
    unlocked = sum(len(set(peak.parameters) - peak.locked) for peak in peaks)
    x_range = (float(x.min()), float(x.max())) if len(x) else None
    statistics = _statistics(r_squared, residual_squares, len(x), unlocked, x_range)
    return _build(peaks, axis, scale, _unfitted, statistics, True, edge_bands_in_percent)
