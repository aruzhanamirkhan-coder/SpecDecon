"""A smooth background fitted to the points the user marks as free of absorption.

Two forms, each with an optional constant c:

* the power law of scattering, y = a·λ⁻ⁿ (+ c), with λ in nm and n > 0;
* an exponential in photon energy, y = a·exp(E/E0) (+ c), with E and E0 in eV and
  E0 > 0 (docs/research/baseline-practice.md: the lab's "exponential baseline").

The points are the spectrum's own y at the x positions of the baseline's anchors. The
anchors' heights play no part. The fit is unweighted least squares on y itself.

Both forms are A·exp(k·t) (+ c): the power law with t = ln E and k = n, the
exponential with t = E and k = 1/E0. For a given k, A and c follow by linear least
squares, so only k is searched for, over all the values that the points could tell
apart: no starting values are needed, and the same points always give the same result.

The standard errors are those of least squares, s²(JᵀJ)⁻¹ with s² = RSS / (points −
parameters), carried over to a, n or E0, and c by the derivatives of one set of values
by the other.
"""

import math
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from scipy.optimize import minimize_scalar

from specdecon.core.baseline import spectrum_y_at
from specdecon.core.errors import InputError, InputErrorReason
from specdecon.core.units import EV_NM, EV_SCALE, AxisPosition

# The values of k that are tried: from so small that the curve is a straight line (or
# level) across the points, to so large that only the point at the highest energy is
# left to say anything about the rise. A minimum at either end is no result.
_STRAIGHT = 1e-4  # of k times the spread of t over the points
# k times the step in t from the highest point to the next: here that next point sees
# a thousandth of the rise.
_ONE_POINT_ONLY = math.log(1000.0)
_TRIED = 600  # values of k, evenly spaced in log k, before the best is refined
_LARGEST_LOG = 690.0  # beyond about e**±690, a number cannot be held
# A rise this small, relative to the largest y, is the rounding of the arithmetic.
_ROUNDING = 1e-9
# How closely a saved fit must agree with fitting again (relative).
_SAME_VALUE = 1e-4
_SAME_ERROR = 1e-3
_SAME_C = 1e-8  # in y: a constant, or its error, this close to another is the same
# A direction of the values that the points determine this much less than the best
# one is not determined at all: no errors can be given.
_SINGULAR = 1e-10


class BackgroundModel(StrEnum):
    POWER_LAW = "power_law"
    EXPONENTIAL = "exponential"


class BackgroundParameter(StrEnum):
    A = "a"
    N = "n"  # of the power law
    E0 = "e0"  # of the exponential, in eV
    C = "c"  # the constant, if there is one


@dataclass(frozen=True)
class BackgroundValue:
    parameter: BackgroundParameter
    value: float
    error: float | None  # one standard error; None: the points do not determine it


@dataclass(frozen=True)
class BackgroundFit:
    """One form fitted to the points."""

    model: BackgroundModel
    constant: bool  # whether c is part of it
    parameters: tuple[BackgroundValue, ...]  # a, then n or E0, then c if there is one
    point_count: int

    def value_of(self, parameter: BackgroundParameter) -> float:
        return self._find(parameter).value

    def error_of(self, parameter: BackgroundParameter) -> float | None:
        return self._find(parameter).error

    def _find(self, parameter: BackgroundParameter) -> BackgroundValue:
        return next(each for each in self.parameters if each.parameter == parameter)

    def at_energy(self, energy_ev: np.ndarray) -> np.ndarray:
        """The background at these photon energies; NaN where a form has no value."""
        a, shape = (each.value for each in self.parameters[:2])
        c = self.value_of(BackgroundParameter.C) if self.constant else 0.0
        energy = np.asarray(energy_ev, dtype=float)
        # a can be huge or tiny while a times the rest is not: add the logarithms.
        with np.errstate(all="ignore"):
            if self.model is BackgroundModel.POWER_LAW:
                rise = np.exp(math.log(a) - shape * np.log(EV_NM / energy))
            else:
                rise = np.exp(math.log(a) + energy / shape)
            return np.where(energy > 0, rise + c, np.nan)


@dataclass(frozen=True)
class BackgroundBaseline:
    """The fitted background in the place of the manual baseline.

    It is what the user chose, a form with or without c, and it follows the anchors as
    the manual baseline does: fit is the form fitted to them as they are now.
    """

    model: BackgroundModel
    constant: bool
    fit: BackgroundFit | None  # None: it cannot be fitted to the anchors there are


def fit_at_anchors(
    model: BackgroundModel,
    constant: bool,
    anchors: tuple[tuple[AxisPosition, float], ...],
    wavelength_nm: np.ndarray,
    y: np.ndarray,
) -> BackgroundFit:
    """Fit a form to the data y at the anchors' x positions; their heights play no part.

    Between two measured points y is read off the straight segment joining them, as
    where an anchor snaps. wavelength_nm is ascending. Raises as fit_points() does.
    """
    energy = np.sort([at.value_in(EV_SCALE) for at, _ in anchors])
    there = np.array([spectrum_y_at(each, wavelength_nm, y) for each in energy])
    return fit_points(BackgroundModel(model), bool(constant), energy, there)


def fitted_baseline(
    model: BackgroundModel,
    constant: bool,
    anchors: tuple[tuple[AxisPosition, float], ...],
    wavelength_nm: np.ndarray,
    y: np.ndarray,
) -> BackgroundBaseline:
    """A form as the baseline of these anchors: without a fit where there is none."""
    try:
        fit = fit_at_anchors(model, constant, anchors, wavelength_nm, y)
    except InputError:
        fit = None
    return BackgroundBaseline(BackgroundModel(model), bool(constant), fit)


def restored_baseline(saved: BackgroundBaseline, fitted: BackgroundBaseline) -> BackgroundBaseline:
    """What a project file's background is shown as: the saved numbers, exactly, if
    they are those that fitting the saved anchors and data gives (``fitted``), and
    otherwise those of that fit, so that numbers that do not belong to them (a changed
    file, or a version that calculates differently) are never shown.
    """
    if saved.fit is None or fitted.fit is None or not _agree(saved.fit, fitted.fit):
        return fitted
    return saved


def _agree(first: BackgroundFit, second: BackgroundFit) -> bool:
    def same(a: float | None, b: float | None, tolerance: float, floor: float) -> bool:
        if a is None or b is None:
            return a is b
        return math.isclose(a, b, rel_tol=tolerance, abs_tol=floor)

    # Where the minimum lies is only as sharp as the sum of squares is curved there,
    # and the libraries of two systems round differently.
    if first.point_count != second.point_count:
        return False
    for a, b in zip(first.parameters, second.parameters, strict=True):
        # Only c may be nothing; a can be tiny and must still agree.
        floor = _SAME_C if a.parameter is BackgroundParameter.C else 0.0
        if not (
            same(a.value, b.value, _SAME_VALUE, floor)
            and same(a.error, b.error, _SAME_ERROR, floor)
        ):
            return False
    return True


def parameter_names(
    model: BackgroundModel, constant: bool
) -> tuple[BackgroundParameter, ...]:
    shape = BackgroundParameter.N if model is BackgroundModel.POWER_LAW else BackgroundParameter.E0
    names = (BackgroundParameter.A, shape)
    return (*names, BackgroundParameter.C) if constant else names


def points_needed(model: BackgroundModel, constant: bool) -> int:
    """One more than there are parameters, so that the points can say how sure it is."""
    return len(parameter_names(model, constant)) + 1


def fit_points(
    model: BackgroundModel, constant: bool, energy_ev: np.ndarray, y: np.ndarray
) -> BackgroundFit:
    """Fit a form to points at distinct photon energies.

    Raises InputError when there are too few points, one has no y, or no curve of this
    form that rises towards high energy describes them.
    """
    names = parameter_names(model, constant)
    needed = points_needed(model, constant)
    if len(y) < needed:
        raise InputError(
            InputErrorReason.BACKGROUND_TOO_FEW_ANCHORS, needed=needed, found=len(y)
        )
    if not np.isfinite(y).all():
        raise InputError(InputErrorReason.BACKGROUND_NO_Y)

    # t is counted from the highest energy, so that g = exp(k*t) lies in 0..1.
    reference = float(energy_ev.max())
    if model is BackgroundModel.POWER_LAW:
        t = np.log(energy_ev / reference)
    else:
        t = energy_ev - reference
    # Numbers too large or too small for the arithmetic end up as no result or no error.
    with np.errstate(all="ignore"):
        k = _best_k(t, y, constant)
        g = np.exp(k * t)
        amplitude, c, residual = _linear_part(g, y, constant)

        # a, and the derivatives of (a, n or E0, c) by (amplitude, k, c).
        if model is BackgroundModel.POWER_LAW:
            shift = k * math.log(EV_NM / reference)  # amplitude is a * λ_ref**-n
            slope_of_shift = math.log(EV_NM / reference)
            shape, shape_by_k = k, 1.0
        else:
            shift = -k * reference  # amplitude is a * exp(E_ref / E0)
            slope_of_shift = -reference
            shape, shape_by_k = 1 / k, -1 / k**2
        log_a = math.log(amplitude) + shift
        if not abs(log_a) < _LARGEST_LOG:
            raise InputError(InputErrorReason.BACKGROUND_NOT_DETERMINED)
        a = math.exp(log_a)

        columns = [g, amplitude * t * g, np.ones_like(g)][: len(names)]
        changes = np.diag([a / amplitude, shape_by_k, 1.0])
        changes[0, 1] = a * slope_of_shift
        changes = changes[: len(names), : len(names)]
        variance = float(residual @ residual) / (len(y) - len(names))
        errors = _errors(np.column_stack(columns), changes, variance)

    values = (a, shape, c)
    return BackgroundFit(
        model,
        constant,
        tuple(
            BackgroundValue(name, float(value), error)
            for name, value, error in zip(names, values, errors)
        ),
        point_count=len(y),
    )


def _best_k(t: np.ndarray, y: np.ndarray, constant: bool) -> float:
    steps = np.sort(-t)  # steps[0] is 0, the point at the highest energy
    tried = np.geomspace(_STRAIGHT / steps[-1], _ONE_POINT_ONLY / steps[1], _TRIED)

    def squares(k: float) -> float:
        residual = _linear_part(np.exp(k * t), y, constant)[2]
        return float(residual @ residual)

    found = [squares(k) for k in tried]
    best = int(np.argmin(found))
    amplitude = _linear_part(np.exp(tried[best] * t), y, constant)[0]
    # best == 0 covers points that fall towards high energy: every k then gives a = 0.
    if best == 0 or amplitude <= _ROUNDING * float(np.abs(y).max()):
        raise InputError(InputErrorReason.BACKGROUND_NOT_RISING)
    if best == len(tried) - 1:
        raise InputError(InputErrorReason.BACKGROUND_NOT_DETERMINED)
    refined = minimize_scalar(
        squares,
        bounds=(tried[best - 1], tried[best + 1]),
        method="bounded",
        options={"xatol": tried[best] * 1e-12},
    )
    return float(refined.x)


def _linear_part(g: np.ndarray, y: np.ndarray, constant: bool) -> tuple:
    """(amplitude, c, residual) of the best y = amplitude*g (+ c), amplitude >= 0."""
    if constant:
        centred = g - g.mean()
        spread = float(centred @ centred)
        amplitude = max(float(centred @ (y - y.mean())) / spread, 0.0) if spread else 0.0
        c = float(y.mean() - amplitude * g.mean())
    else:
        amplitude, c = max(float(g @ y) / float(g @ g), 0.0), 0.0
    return amplitude, c, y - amplitude * g - c


def _errors(jacobian: np.ndarray, changes: np.ndarray, variance: float) -> list:
    """The standard errors of the values that ``changes`` turns the fitted ones into."""
    undetermined = [None] * len(changes)
    size = np.linalg.norm(jacobian, axis=0)  # the columns differ by orders of magnitude
    if not (np.isfinite(size).all() and size.all()):
        return undetermined
    _, singular, rows = np.linalg.svd(jacobian / size, full_matrices=False)
    if singular[-1] <= singular[0] * _SINGULAR:
        return undetermined
    # A square root of the covariance: squares of it cannot cancel into a negative.
    root = (changes / size) @ (rows.T / singular)
    errors = math.sqrt(variance) * np.linalg.norm(root, axis=1)
    return [float(error) if np.isfinite(error) else None for error in errors]
