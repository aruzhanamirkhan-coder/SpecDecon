"""The user's own X formula as a scale: x as a function of λ (nm) and E (eV).

A formula can be the fit axis only if it gives a finite value at every point of the
spectrum and runs strictly one way over it. Then every x has exactly one wavelength,
which to_nm() finds numerically (by bisection), and so the values in eV, nm and cm⁻¹
can be reported.

The formula is checked at the measured points and at many places between each two, so
that a pole or a turn there is found too. Beyond the ends of the data it can be
inverted as far as it goes on running the same way: a wide peak near an end has a
half-maximum point out there. Further out (past a turning point, or where the formula
has no value) a value has no wavelength, and results say so.
"""

from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

from specdecon.core.errors import FormulaError, FormulaErrorReason
from specdecon.core.formula import Formula
from specdecon.core.units import BUILT_IN_SCALES, EV_NM, AxisUnit, FitAxis, Scale

X_VARIABLES = ("E", "λ")
"""Photon energy in eV, wavelength in nm."""

MAX_LABEL_LENGTH = 40
"""Of the name, and of the unit, of a custom axis: they go into column headers."""


def tidy_label(label: str) -> str:
    """A name or unit on one line, without spare spaces."""
    return " ".join(label.split())

_CHECKS_PER_STEP = 16  # places looked at between two neighbouring points, plus one
# How far beyond the data the formula is followed: to this many times shorter and
# longer wavelengths, in this many steps of equal ratio.
_REACH = 1000.0
_REACH_STEPS = 3000
# At most this many halvings of a step of the table: more than it takes to get down to
# neighbouring floating-point numbers, where it stops.
_MAX_BISECTIONS = 60
# For the numerical derivative, relative to the wavelength.
_SLOPE_STEP = 1e-6


def parse_x_formula(text: str) -> Formula:
    """Check how the formula is written. Raises FormulaError."""
    return Formula(text, X_VARIABLES)


@dataclass(frozen=True)
class CustomScale:
    """x = formula(E, λ), on a spectrum it can be inverted on. Make one with custom_scale().

    Two are the same scale if they have the same formula: a spectrum has one of each.
    """

    formula: str
    increasing: bool = field(compare=False)  # whether x grows with the wavelength
    _parsed: Formula = field(compare=False, repr=False)
    # The stretch of wavelengths on which the formula can be inverted: ascending
    # places on it, and x at each of them.
    _table_nm: np.ndarray = field(compare=False, repr=False)
    _table_x: np.ndarray = field(compare=False, repr=False)

    unit = AxisUnit.CUSTOM

    @property
    def reach_nm(self) -> tuple[float, float]:
        """(shortest, longest) wavelength as far as the formula can be inverted."""
        return float(self._table_nm[0]), float(self._table_nm[-1])

    def from_nm(self, wavelength_nm):
        """NaN where the formula has no value."""
        wavelength = np.asarray(wavelength_nm, dtype=float)
        x = _evaluate(self._parsed, np.atleast_1d(wavelength))
        return x.reshape(wavelength.shape)[()]

    def to_nm(self, x):
        """The wavelength at which the formula gives x, or NaN if there is none."""
        x = np.asarray(x, dtype=float)
        target = np.atleast_1d(x).astype(float)
        sign = 1.0 if self.increasing else -1.0
        keys = sign * self._table_x  # ascending
        wanted = sign * target
        # Room for the last bit, where the formula was worked out in another order.
        slack = 8 * np.spacing(max(abs(keys[0]), abs(keys[-1])))
        with np.errstate(invalid="ignore"):
            inside = (wanted >= keys[0] - slack) & (wanted <= keys[-1] + slack)
        wanted = np.clip(np.where(inside, wanted, keys[0]), keys[0], keys[-1])

        above = np.clip(np.searchsorted(keys, wanted, side="right"), 1, len(keys) - 1)
        low, high = self._table_nm[above - 1], self._table_nm[above]
        for _ in range(_MAX_BISECTIONS):
            middle = (low + high) / 2
            if ((middle == low) | (middle == high)).all():
                break
            short_of_it = sign * _evaluate(self._parsed, middle) < wanted
            low = np.where(short_of_it, middle, low)
            high = np.where(short_of_it, high, middle)
        low_miss, high_miss = (
            np.abs(sign * _evaluate(self._parsed, end) - wanted) for end in (low, high)
        )
        found = np.where(low_miss <= high_miss, low, high)
        return np.where(inside, found, np.nan).reshape(x.shape)[()]

    def slope(self, wavelength_nm):
        """d(x) / d(wavelength), numerically."""
        wavelength = np.asarray(wavelength_nm, dtype=float)
        step = np.abs(wavelength) * _SLOPE_STEP
        above, below = wavelength + step, wavelength - step
        return (self.from_nm(above) - self.from_nm(below)) / (above - below)


def _evaluate(formula: Formula, wavelength_nm: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        energy = EV_NM / wavelength_nm
    return formula.evaluate(energy, wavelength_nm)


def custom_scale(text: str, wavelength_nm: np.ndarray) -> CustomScale:
    """The scale of a formula on a spectrum with these (ascending) wavelengths.

    Raises FormulaError if the formula is not allowed, or if on this spectrum it is
    not finite everywhere and strictly increasing or strictly decreasing.
    """
    wavelength = np.asarray(wavelength_nm, dtype=float)
    # Working it out takes a moment, and the session asks again at every redraw.
    return _custom_scale(parse_x_formula(text).text, wavelength.tobytes())


@lru_cache(maxsize=8)
def _custom_scale(text: str, wavelength_bytes: bytes) -> CustomScale:
    parsed = parse_x_formula(text)
    wavelength = np.frombuffer(wavelength_bytes, dtype=float)
    steps = len(wavelength) - 1
    places = np.linspace(0, steps, steps * _CHECKS_PER_STEP + 1)
    dense = np.interp(places, np.arange(len(wavelength)), wavelength)
    x = _evaluate(parsed, dense)
    if not np.isfinite(x).all():
        raise FormulaError(FormulaErrorReason.X_NOT_FINITE)
    direction = np.sign(x[-1] - x[0]) if len(x) > 1 else 0.0
    if direction == 0 or not (np.diff(x) * direction > 0).all():
        raise FormulaError(FormulaErrorReason.X_NOT_MONOTONIC)

    ratios = _REACH ** (np.arange(1, _REACH_STEPS + 1) / _REACH_STEPS)
    shorter, shorter_x = _followed(parsed, dense[0] / ratios, x[0], -direction)
    longer, longer_x = _followed(parsed, dense[-1] * ratios, x[-1], direction)
    table_nm = np.concatenate([shorter[::-1], dense, longer])
    table_x = np.concatenate([shorter_x[::-1], x, longer_x])
    for array in (table_nm, table_x):
        array.flags.writeable = False
    return CustomScale(text, bool(direction > 0), parsed, table_nm, table_x)


def _followed(formula: Formula, wavelength: np.ndarray, start: float, direction: float):
    """The places, going away from the data, up to the first where x stops being finite
    or stops moving in this direction; and x there.
    """
    x = _evaluate(formula, wavelength)
    with np.errstate(invalid="ignore"):
        onwards = np.isfinite(x) & (np.diff(x, prepend=start) * direction > 0)
    count = len(x) if onwards.all() else int(np.argmin(onwards))
    return wavelength[:count], x[:count]


def scale_of(axis: FitAxis, wavelength_nm: np.ndarray) -> Scale:
    """The scale of an axis on a spectrum. Raises FormulaError as custom_scale() does."""
    if axis.is_custom:
        return custom_scale(axis.formula, wavelength_nm)
    return BUILT_IN_SCALES[axis.unit]
