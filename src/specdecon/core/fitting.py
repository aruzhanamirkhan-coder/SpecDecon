"""Least-squares refinement of the user's peaks with lmfit.

It gets only the points a fit may use, and either returns refined peaks or raises
FitError. The caller's peaks are never changed.

A parameter that ends at one of Fit's limits, or a height that ends near zero, was
decided by the limit and not by the data. It is reported as a FitWarning, has no
standard error and is held fixed while the other errors are computed. A peak without
height is held as a whole: its center and width mean nothing.

The covariance is computed here, at exactly the values that are reported:
C = s^2 (J^T J)^-1, where J holds the derivatives of the residuals by the free values
that are not held and s^2 = RSS / (points - their number). Without limits that is
lmfit's own estimate. (lmfit's is not used because it often gives none, or nonsense,
once a value is at a limit; and optimising again with that value fixed can end
somewhere else.) Where J^T J is singular, the data cannot determine some values, for
example the center and height of a peak that hides between two points. Those have no
standard error. The others keep theirs: an inverse that just dropped the singular
directions would give the undetermined ones falsely small errors.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType

import numpy as np
from lmfit import Model
from lmfit.minimizer import MinimizerException
from lmfit.model import ModelResult

from specdecon.core.edge_band import EdgeLimits
from specdecon.core.errors import FitError, FitErrorReason
from specdecon.core.peaks import PROFILES, Peak, PeakParameter, sum_of_peaks

# lmfit cannot move a parameter that starts exactly on one of its bounds, so a start
# on (or very near) a bound is first moved this far inside, relative to its scale.
_START_MARGIN = 1e-3
# No edge bands: every peak is held to the working range.
_NO_EDGE_BANDS: Mapping[int, EdgeLimits] = MappingProxyType({})
# How near a limit a fitted value has to end to count as being on it. lmfit
# approaches a limit closely but need not reach it.
_AT_CENTER_EDGE = 1e-4  # of the width of the allowed range of centers
_AT_MIN_WIDTH = 1e-2  # of the narrowest width
_AT_MAX_WIDTH = 1e-3  # of the widest width of an edge band
_AT_FRACTION_LIMIT = 1e-3
# A height below this fraction of the largest |y| in the fit counts as zero.
_NO_HEIGHT = 1e-3
# The step of the numerical derivatives, relative to the scale of the value.
_DERIVATIVE_STEP = 1e-6
# How closely a saved fit must agree with one worked out again from the saved peaks and
# data (see still_describes()). The room is for rounding, which differs a little between
# computers, more so in the errors. A change that matters is far larger.
_SAME_SUMS = 1e-9  # relative, for the sums of squares and R²
_SAME_ERRORS = 1e-4  # relative, for the standard errors and covariances
# For finding what the data cannot determine, each column of J is scaled to the change
# of the curve when its value moves by its natural scale (see _natural_scale), so that
# no choice of units matters. A direction whose singular value is below this fraction of
# the largest counts as singular...
_SINGULAR = 1e-9
# ...and a value takes part in it if its component of the direction is above this
# (well above the rounding noise of the components).
_IN_SINGULAR_DIRECTION = 1e-6


class FitWarningReason(StrEnum):
    """Why a fitted value cannot be trusted. One translated message per reason."""

    CENTER_AT_LOW_EDGE = "center_at_low_edge"  # of the working range: the lower x
    CENTER_AT_HIGH_EDGE = "center_at_high_edge"
    CENTER_AT_MARGIN = "center_at_margin"  # of an edge band: as far out as it may go
    FWHM_AT_MAXIMUM = "fwhm_at_maximum"  # of an edge band
    HEIGHT_ZERO = "height_zero"
    FWHM_AT_MINIMUM = "fwhm_at_minimum"
    FRACTION_AT_ZERO = "fraction_at_zero"
    FRACTION_AT_ONE = "fraction_at_one"


_WARNING_PARAMETERS = {
    FitWarningReason.CENTER_AT_LOW_EDGE: PeakParameter.CENTER,
    FitWarningReason.CENTER_AT_HIGH_EDGE: PeakParameter.CENTER,
    FitWarningReason.CENTER_AT_MARGIN: PeakParameter.CENTER,
    FitWarningReason.FWHM_AT_MAXIMUM: PeakParameter.FWHM,
    FitWarningReason.HEIGHT_ZERO: PeakParameter.HEIGHT,
    FitWarningReason.FWHM_AT_MINIMUM: PeakParameter.FWHM,
    FitWarningReason.FRACTION_AT_ZERO: PeakParameter.LORENTZIAN_FRACTION,
    FitWarningReason.FRACTION_AT_ONE: PeakParameter.LORENTZIAN_FRACTION,
}


@dataclass(frozen=True)
class FitWarning:
    peak_id: int
    reason: FitWarningReason

    @property
    def parameter(self) -> PeakParameter:
        return _WARNING_PARAMETERS[self.reason]


# One fitted value: (peak id, parameter).
ParameterKey = tuple[int, PeakParameter]


def _empty() -> Mapping:
    return MappingProxyType({})


@dataclass(frozen=True)
class FitResult:
    """What is known about a successful fit besides the refined peaks."""

    r_squared: float  # 1 - residual sum of squares / total sum of squares
    point_count: int  # how many data points took part
    free_parameter_count: int  # how many values the fit was free to change
    residual_sum_squares: float  # of data minus the sum of peaks, over those points
    x_range: tuple[float, float]  # the lowest and highest x among those points
    # (peak id, parameter) of every fitted, that is unlocked, parameter: its standard
    # error in the parameter's own units, or None where none can be given.
    standard_errors: Mapping[ParameterKey, float | None] = field(default_factory=_empty)
    warnings: tuple[FitWarning, ...] = ()  # in the order of the peaks
    # (key, key): the covariance of two values that both have a standard error, in both
    # orders. A value's covariance with itself is its standard error squared.
    covariances: Mapping[tuple[ParameterKey, ParameterKey], float] = field(
        default_factory=_empty
    )

    def covariance(self, first: ParameterKey, second: ParameterKey) -> float | None:
        """None unless both values have a standard error."""
        return self.covariances.get((first, second))

    @property
    def held_at_limit(self) -> frozenset[ParameterKey]:
        """The fitted values that the errors were computed with as fixed numbers.

        Those a warning reports, and every fitted value of a peak without height.
        """
        return _held(self.standard_errors, self.warnings)


def _held(
    keys: Collection[ParameterKey], warnings: Sequence[FitWarning]
) -> frozenset[ParameterKey]:
    """Those of keys that a warning reports, or that belong to a peak without height."""
    reported = {(warning.peak_id, warning.parameter) for warning in warnings}
    without_height = {w.peak_id for w in warnings if w.reason is FitWarningReason.HEIGHT_ZERO}
    return frozenset(key for key in keys if key in reported or key[0] in without_height)


def sums_of_squares(y: np.ndarray, model: np.ndarray) -> tuple[float, float]:
    """(the residual sum of squares, R2 = 1 - it / the total sum of squares).

    R2 is NaN when the y are all alike or there are none.
    """
    with np.errstate(all="ignore"):
        residual_squares = float(np.sum((y - model) ** 2))
    total_squares = _total_squares(y)
    if not (total_squares > 0 and np.isfinite(residual_squares)):
        return residual_squares, float("nan")
    return residual_squares, 1 - residual_squares / total_squares


def _total_squares(y: np.ndarray) -> float:
    """Of y's deviations from their mean."""
    if not len(y):
        return 0.0
    with np.errstate(all="ignore"):
        return float(np.sum((y - np.mean(y)) ** 2))


def fit_peaks(
    x: np.ndarray,
    y: np.ndarray,
    peaks: Sequence[Peak],
    center_bounds: tuple[float, float],
    min_width: float,
    max_evaluations: int | None = None,
    edge_limits: Mapping[int, EdgeLimits] = _NO_EDGE_BANDS,
) -> tuple[list[Peak], FitResult]:
    """Refine all peaks together, starting from where they are.

    Locked parameters keep their exact values. Among the others, centers stay within
    center_bounds, heights at zero or more, widths at min_width or more and
    Lorentzian fractions from 0 to 1. For the edge bands, edge_limits ({peak id: its
    limits}) says instead where the center stays and how wide the peak may get.
    max_evaluations limits how often lmfit may compute the model (None: lmfit's own,
    generous limit).
    """
    limits = _Limits(center_bounds, min_width, edge_limits)
    _check_can_fit(x, peaks, limits)
    outcome, fitted = _optimise(x, y, peaks, limits, max_evaluations)
    residual_squares, r_squared = sums_of_squares(y, outcome.best_fit)
    if not np.isfinite([residual_squares, _total_squares(y)]).all():
        raise FitError(FitErrorReason.CALCULATION)
    if not outcome.success:
        raise FitError(FitErrorReason.NOT_CONVERGED)
    if not all(np.isfinite([p.value_of(name) for name in p.parameters]).all() for p in fitted):
        raise FitError(FitErrorReason.CALCULATION)
    return fitted, _describe(x, y, fitted, limits, residual_squares, r_squared)


def _describe(
    x: np.ndarray,
    y: np.ndarray,
    fitted: Sequence[Peak],
    limits: "_Limits",
    residual_squares: float,
    r_squared: float,
) -> FitResult:
    """The result that goes with these fitted peaks. Nothing is optimised here."""
    largest_y = float(np.abs(y).max())
    warnings = _find_warnings(fitted, limits, largest_y)
    errors, covariances = _errors_at(x, residual_squares, fitted, warnings, largest_y)
    return FitResult(
        r_squared=r_squared,
        point_count=len(x),
        free_parameter_count=sum(len(_free(peak)) for peak in fitted),
        residual_sum_squares=residual_squares,
        x_range=(float(x.min()), float(x.max())),
        standard_errors=MappingProxyType(errors),
        warnings=warnings,
        covariances=MappingProxyType(covariances),
    )


def still_describes(
    saved: FitResult,
    x: np.ndarray,
    y: np.ndarray,
    peaks: Sequence[Peak],
    center_bounds: tuple[float, float],
    min_width: float,
    edge_limits: Mapping[int, EdgeLimits] = _NO_EDGE_BANDS,
) -> bool:
    """Whether a saved result is the one these fitted peaks give on this data.

    The arguments are those of fit_peaks(), with the peaks as it returned them. The
    result is worked out again from them, without optimising, and compared.
    """
    if len(x) <= sum(len(_free(peak)) for peak in peaks):
        return False
    with np.errstate(all="ignore"):
        residual_squares, r_squared = sums_of_squares(y, sum_of_peaks(peaks, x))
    limits = _Limits(center_bounds, min_width, edge_limits)
    try:
        again = _describe(x, y, peaks, limits, residual_squares, r_squared)
    except (ArithmeticError, ValueError, np.linalg.LinAlgError):
        return False
    return _agree(saved, again)


def _agree(saved: FitResult, again: FitResult) -> bool:
    def same(first, second, tolerance: float) -> bool:
        if first is None or second is None:
            return first is second
        return bool(np.isclose(first, second, rtol=tolerance, atol=0, equal_nan=True))

    if (
        saved.point_count != again.point_count
        or saved.free_parameter_count != again.free_parameter_count
        or saved.warnings != again.warnings
        or saved.standard_errors.keys() != again.standard_errors.keys()
        or saved.covariances.keys() != again.covariances.keys()
    ):
        return False
    sums = ("r_squared", "residual_sum_squares")
    if not all(same(getattr(saved, n), getattr(again, n), _SAME_SUMS) for n in sums):
        return False
    if not all(same(a, b, _SAME_SUMS) for a, b in zip(saved.x_range, again.x_range)):
        return False
    errors = again.standard_errors
    if not all(same(saved.standard_errors[key], errors[key], _SAME_ERRORS) for key in errors):
        return False
    # A covariance can be close to zero by chance, so it is compared on the scale of
    # the two errors it belongs to.
    return all(
        abs(saved.covariances[first, second] - value)
        <= _SAME_ERRORS * errors[first] * errors[second]
        for (first, second), value in again.covariances.items()
    )


def _optimise(
    x: np.ndarray,
    y: np.ndarray,
    peaks: Sequence[Peak],
    limits: "_Limits",
    max_evaluations: int | None,
) -> tuple[ModelResult, list[Peak]]:
    """One run of lmfit: its result, and the peaks with the values it ended at."""
    # lmfit reads a profile's argument names, so its parameters are the user's.
    models = [Model(PROFILES[peak.shape], prefix=f"p{i}_") for i, peak in enumerate(peaks)]
    model = sum(models[1:], models[0])
    lowest_start = float(np.abs(y).max()) * _START_MARGIN or _START_MARGIN
    params = model.make_params()
    for part, peak in zip(models, peaks):
        for name in peak.parameters:
            parameter = params[f"{part.prefix}{name.value}"]
            if name in peak.locked:
                # No bounds: lmfit would move a value that lies outside them.
                parameter.set(value=peak.value_of(name), vary=False)
            else:
                bounds = limits.bounds(peak, name)
                value = peak.value_of(name)
                start = _start(name, value, bounds, limits.min_width, lowest_start)
                parameter.set(value=start, min=bounds[0], max=bounds[1])

    # Overflow shows up as a result that is not finite, which the caller checks.
    with np.errstate(all="ignore"):
        try:
            outcome = model.fit(y, params, x=x, max_nfev=max_evaluations)
        except (ArithmeticError, TypeError, ValueError, MinimizerException) as error:
            raise FitError(FitErrorReason.CALCULATION) from error

    fitted = [
        replace(
            peak,
            **{
                name.value: float(outcome.params[f"p{i}_{name.value}"].value)
                for name in _free(peak)
            },
        )
        for i, peak in enumerate(peaks)
    ]
    return outcome, fitted


def _find_warnings(
    fitted: Sequence[Peak], limits: "_Limits", largest_y: float
) -> tuple[FitWarning, ...]:
    found = []
    for peak in fitted:
        edge_band = limits.of_edge_band(peak)
        for name in _free(peak):
            value = peak.value_of(name)
            reason = None
            match name:
                case PeakParameter.CENTER:
                    reason = _center_warning(value, limits.bounds(peak, name), edge_band)
                case PeakParameter.HEIGHT if value <= largest_y * _NO_HEIGHT:
                    reason = FitWarningReason.HEIGHT_ZERO
                case PeakParameter.FWHM if value <= limits.min_width * (1 + _AT_MIN_WIDTH):
                    reason = FitWarningReason.FWHM_AT_MINIMUM
                case PeakParameter.FWHM if edge_band and value >= limits.bounds(peak, name)[
                    1
                ] * (1 - _AT_MAX_WIDTH):
                    reason = FitWarningReason.FWHM_AT_MAXIMUM
                case PeakParameter.LORENTZIAN_FRACTION if value <= _AT_FRACTION_LIMIT:
                    reason = FitWarningReason.FRACTION_AT_ZERO
                case PeakParameter.LORENTZIAN_FRACTION if value >= 1 - _AT_FRACTION_LIMIT:
                    reason = FitWarningReason.FRACTION_AT_ONE
            if reason is not None:
                found.append(FitWarning(peak.id, reason))
    return tuple(found)


def _center_warning(
    value: float, bounds: tuple[float, float], edge_band: EdgeLimits | None
) -> FitWarningReason | None:
    """Beyond the data an edge band is where it belongs; only the end of its margin,
    or the other end of the range, is a limit for it.
    """
    low, high = bounds
    edge = (high - low) * _AT_CENTER_EDGE
    at_low, at_high = value - low <= edge, high - value <= edge
    if edge_band and (at_low if edge_band.margin_is_low else at_high):
        return FitWarningReason.CENTER_AT_MARGIN
    if at_low:
        return FitWarningReason.CENTER_AT_LOW_EDGE
    return FitWarningReason.CENTER_AT_HIGH_EDGE if at_high else None


Errors = dict[ParameterKey, float | None]
Covariances = dict[tuple[ParameterKey, ParameterKey], float]


def _errors_at(
    x: np.ndarray,
    residual_squares: float,
    fitted: Sequence[Peak],
    warnings: Sequence[FitWarning],
    largest_y: float,
) -> tuple[Errors, Covariances]:
    """Standard errors and covariances at the fitted values (see the module docstring)."""
    errors: Errors = {(peak.id, name): None for peak in fitted for name in _free(peak)}
    held = _held(errors, warnings)
    estimated = [key for key in errors if key not in held]
    if not estimated:
        return errors, {}
    by_id = {peak.id: peak for peak in fitted}
    scales = np.array(
        [_natural_scale(by_id[peak_id], name, largest_y) for peak_id, name in estimated]
    )
    with np.errstate(all="ignore"):
        # The residual is data minus model: its sign makes no difference to J^T J.
        jacobian = np.column_stack(
            [
                _derivative(by_id[peak_id], name, x, scale * _DERIVATIVE_STEP)
                for (peak_id, name), scale in zip(estimated, scales)
            ]
        )
        variance = residual_squares / (len(x) - len(estimated))
        matrix, determined = _covariance_matrix(jacobian, scales, variance)
    known = [index for index in np.flatnonzero(determined) if np.isfinite(matrix[index]).all()]
    covariances: Covariances = {}
    for row in known:
        errors[estimated[row]] = float(np.sqrt(matrix[row, row]))
        for column in known:
            covariances[estimated[row], estimated[column]] = float(matrix[row, column])
    return errors, covariances


def _natural_scale(peak: Peak, name: PeakParameter, largest_y: float) -> float:
    """A change of this value that changes the curve noticeably, whatever the units."""
    match name:
        case PeakParameter.HEIGHT:
            return largest_y or 1.0
        case PeakParameter.LORENTZIAN_FRACTION:
            return 1.0
    return peak.fwhm  # a center and a width matter on the scale of the width


def _derivative(peak: Peak, name: PeakParameter, x: np.ndarray, step: float) -> np.ndarray:
    """The central difference of the peak's curve at x by one of its values."""
    value = peak.value_of(name)
    above, below = value + step, value - step
    # A free fraction ends well inside 0 to 1 (nearer a limit, it is held).
    difference = replace(peak, **{name.value: above}).values(x) - replace(
        peak, **{name.value: below}
    ).values(x)
    return difference / (above - below)


def _covariance_matrix(
    jacobian: np.ndarray, scales: np.ndarray, variance: float
) -> tuple[np.ndarray, np.ndarray]:
    """variance * (J^T J)^-1, and for which values it holds.

    False where a value takes part in a direction in which J^T J is singular; its rows
    and columns of the matrix must not be used.
    """
    scaled = jacobian * scales
    nothing = np.zeros(len(scales), dtype=bool)
    if not np.isfinite(scaled).all():
        return np.zeros((len(scales),) * 2), nothing
    # The SVD of J avoids forming J^T J, which would lose half of the digits.
    _, singular, directions = np.linalg.svd(scaled, full_matrices=False)
    lost = singular <= singular[0] * _SINGULAR
    determined = ~(np.abs(directions[lost]) > _IN_SINGULAR_DIRECTION).any(axis=0)
    root = directions[~lost].T / singular[~lost] * scales[:, None]
    return variance * (root @ root.T), determined


def _free(peak: Peak) -> list[PeakParameter]:
    return [name for name in peak.parameters if name not in peak.locked]


@dataclass(frozen=True)
class _Limits:
    """Where one fit keeps the values that are not locked."""

    center: tuple[float, float]  # of every peak but the edge bands: the working range
    min_width: float
    edge_bands: Mapping[int, EdgeLimits]  # by peak id

    def of_edge_band(self, peak: Peak) -> EdgeLimits | None:
        return None if peak.edge is None else self.edge_bands[peak.id]

    def bounds(self, peak: Peak, name: PeakParameter) -> tuple[float, float]:
        edge_band = self.of_edge_band(peak)
        widest = np.inf
        if edge_band is not None:
            # A range widened later can raise the narrowest width above it; lmfit
            # needs the bounds apart.
            widest = max(edge_band.max_fwhm, 2 * self.min_width)
        return {
            PeakParameter.CENTER: self.center if edge_band is None else edge_band.center,
            PeakParameter.HEIGHT: (0.0, np.inf),
            PeakParameter.FWHM: (self.min_width, widest),
            PeakParameter.LORENTZIAN_FRACTION: (0.0, 1.0),
        }[name]


def _start(
    name: PeakParameter,
    value: float,
    bounds: tuple[float, float],
    min_width: float,
    lowest_height: float,
) -> float:
    """The user's value, moved just inside the bounds if it is on or beyond one."""
    low, high = bounds
    match name:
        case PeakParameter.HEIGHT:
            return max(value, lowest_height)
        case PeakParameter.FWHM:
            value = max(value, 2 * min_width)
            if np.isfinite(high):  # of an edge band
                value = min(value, high - (high - low) * _START_MARGIN)
            return value
    margin = (high - low) * _START_MARGIN
    return float(np.clip(value, low + margin, high - margin))


def _check_can_fit(x: np.ndarray, peaks: Sequence[Peak], limits: _Limits) -> None:
    if not peaks:
        raise FitError(FitErrorReason.NO_PEAKS)
    parameters = sum(len(_free(peak)) for peak in peaks)
    if not parameters:
        raise FitError(FitErrorReason.ALL_LOCKED)
    if len(x) <= parameters:
        raise FitError(FitErrorReason.TOO_FEW_POINTS, points=len(x), parameters=parameters)
    outside = []
    for number, peak in enumerate(peaks, 1):
        low, high = limits.bounds(peak, PeakParameter.CENTER)
        if PeakParameter.CENTER in _free(peak) and not low <= peak.center <= high:
            outside.append(number)
    if outside:
        raise FitError(FitErrorReason.PEAK_OUTSIDE_RANGE, peaks=", ".join(map(str, outside)))
