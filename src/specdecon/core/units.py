"""The quantities that can run along x, and the conversions between them.

Everything is defined by the wavelength in nm, which is what the data are kept in. A
*scale* is one such quantity: from_nm() gives it, to_nm() takes it back, slope() is
its derivative by the wavelength and `increasing` says whether it grows with the
wavelength. The built-in scales are here:

    nm      the wavelength itself
    eV      photon energy, E = 1239.84193 / wavelength
    cm⁻¹    wavenumber, 10⁷ / wavelength

The user's own X formula is one more scale (CustomScale in custom_axis.py). The rest
of the core works with any scale through convert() and the three methods above, and
does not need to know which one it has.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

import numpy as np

EV_NM = 1239.84193
"""h*c expressed in eV*nm."""

CM1_NM = 1e7
"""Wavenumber in cm⁻¹ times wavelength in nm."""

# A companion axis shows at most this ratio of its largest to its smallest value:
# an axis zoomed far out would otherwise get round ticks only far from the data.
_TICK_RATIO = 1000


class AxisUnit(StrEnum):
    """Which quantity runs along x. The values are written into project files."""

    EV = "eV"
    NM = "nm"
    CM1 = "cm-1"  # wavenumber, cm⁻¹
    CUSTOM = "custom"  # the user's X formula


BUILT_IN_UNITS = (AxisUnit.EV, AxisUnit.NM, AxisUnit.CM1)


@dataclass(frozen=True)
class FitAxis:
    """What the user chose for x: a built-in unit, or a formula with its labels."""

    unit: AxisUnit = AxisUnit.EV
    # Of a custom axis only; "" otherwise.
    formula: str = ""  # of λ (nm) and E (eV)
    name: str = ""  # what the user calls the quantity; "" for the default
    unit_name: str = ""  # the unit the user gives it; "" for none

    @property
    def is_custom(self) -> bool:
        return self.unit is AxisUnit.CUSTOM

    @property
    def companion(self) -> AxisUnit:
        """The built-in unit shown along the top of a plot, beside this axis."""
        return AxisUnit.EV if self.unit is AxisUnit.NM else AxisUnit.NM


class Scale(Protocol):
    """One quantity along x. All methods take a number or an array.

    Where a value has no counterpart (an energy of zero or less, say), the result is NaN.
    """

    unit: AxisUnit
    formula: str
    increasing: bool

    def from_nm(self, wavelength_nm): ...

    def to_nm(self, x): ...

    def slope(self, wavelength_nm): ...


@dataclass(frozen=True)
class BuiltInScale:
    """nm, or a quantity that is a constant divided by the wavelength."""

    unit: AxisUnit
    constant: float | None = None  # None: the wavelength itself

    formula = ""

    @property
    def increasing(self) -> bool:
        return self.constant is None

    def from_nm(self, wavelength_nm):
        """The values at these wavelengths, which must be above zero."""
        return wavelength_nm if self.constant is None else self.constant / wavelength_nm

    def to_nm(self, x):
        x = np.asarray(x, dtype=float)
        positive = np.where(x > 0, x, np.nan)  # only these are energies or wavelengths
        return positive if self.constant is None else self.constant / positive

    def slope(self, wavelength_nm):
        """d(x) / d(wavelength)."""
        wavelength = np.asarray(wavelength_nm, dtype=float)
        if self.constant is None:
            return np.ones_like(wavelength)
        return -self.constant / wavelength**2


NM_SCALE = BuiltInScale(AxisUnit.NM)
EV_SCALE = BuiltInScale(AxisUnit.EV, EV_NM)
CM1_SCALE = BuiltInScale(AxisUnit.CM1, CM1_NM)
BUILT_IN_SCALES = {scale.unit: scale for scale in (EV_SCALE, NM_SCALE, CM1_SCALE)}


def nm_to_ev(wavelength_nm):
    """Accepts a number or a NumPy array."""
    return EV_NM / wavelength_nm


def ev_to_nm(energy_ev):
    """Accepts a number or a NumPy array."""
    return EV_NM / energy_ev


def convert(x, source: Scale, target: Scale):
    """The values of one scale as values of another. Takes a number or an array."""
    if source == target:
        return x
    if _proportional(source, target):
        # eV and cm⁻¹ differ by a factor, which holds for any value: no way over nm.
        return np.asarray(x, dtype=float) * (target.constant / source.constant)
    wavelength = source.to_nm(x)
    return target.from_nm(wavelength)


def convert_with_slopes(x, source: Scale, targets) -> list[tuple]:
    """For each of the targets: (convert(x, source, target), d(target) / d(source)).

    The way over the wavelength, which on a custom axis is found numerically, is gone
    only once for all of them.
    """
    x = np.asarray(x, dtype=float)
    wavelength = source_slope = None
    found = []
    for target in targets:
        if _proportional(source, target):
            factor = target.constant / source.constant
            found.append((x * factor, np.full_like(x, factor)))
            continue
        if wavelength is None:
            wavelength = source.to_nm(x)
            source_slope = source.slope(wavelength)
        found.append((target.from_nm(wavelength), target.slope(wavelength) / source_slope))
    return found


def _proportional(first: Scale, second: Scale) -> bool:
    return all(
        isinstance(scale, BuiltInScale) and scale.constant is not None
        for scale in (first, second)
    )


@dataclass(frozen=True)
class AxisPosition:
    """A place on the x axis, kept on the scale it was given on.

    Converting there and back could move it by a rounding error, so it is only ever
    converted on the way out. A place on a custom axis carries its formula along, so
    it stays where it is when another axis is chosen.
    """

    value: float
    scale: Scale

    def value_in(self, scale: Scale) -> float:
        if scale == self.scale:
            return self.value
        return float(convert(self.value, self.scale, scale))


# The ticks of a companion axis: places on the main axis, labelled in another unit.


def companion_values(positions, scale: Scale, companion: Scale) -> list[float]:
    """What these places on an axis of one scale are on the companion's."""
    values = convert(np.asarray(positions, dtype=float), scale, companion)
    # Rounding removes the 299.99999999999994 left over from converting twice, and
    # what the numerical inverse of a custom axis leaves.
    return [round(float(value), 6) for value in values]


def companion_labels(positions, scale: Scale, companion: Scale) -> list[str]:
    """The texts of those ticks, the same on screen and in an exported figure."""
    return [
        f"{value:g}" if np.isfinite(value) else ""
        for value in companion_values(positions, scale, companion)
    ]


def companion_ticks(
    low: float, high: float, min_gap: float, scale: Scale, companion: Scale
) -> list[float]:
    """Where to put the ticks of the companion unit on an axis from low to high.

    Returns places on that axis, ascending, at which the companion's value is a round
    number. The two are not proportional in general, so round values of one are
    unevenly spaced along the other: they are chosen from coarse to fine, keeping
    each one only if it is at least min_gap from those already chosen.
    """
    if not (high > low and min_gap > 0):
        return []
    span = _companion_span(low, high, scale, companion)
    if span is None:
        return []
    first, last = span

    chosen: list[float] = []
    for step in _round_steps(last - first):
        indices = np.arange(int(np.ceil(first / step)), int(np.floor(last / step)) + 1)
        values = indices[indices != 0] * step
        positions = np.atleast_1d(convert(values, companion, scale))
        for position in positions.tolist():
            if low <= position <= high and all(
                abs(position - other) >= min_gap for other in chosen
            ):
                chosen.append(position)
    return sorted(chosen)


def _companion_span(low: float, high: float, scale: Scale, companion: Scale):
    """(lowest, highest) companion value on the part of the axis that has any."""
    # Looked for across the view: not all of it need have a wavelength.
    positions = np.linspace(low, high, 1001)
    values = np.atleast_1d(convert(positions, scale, companion))
    values = values[np.isfinite(values) & (values > 0)]
    if not values.size:
        return None
    first, last = float(values.min()), float(values.max())
    # Where the view reaches towards zero on a reciprocal axis, the other has no end.
    last = min(last, first * _TICK_RATIO)
    return (first, last) if last > first else None


def _round_steps(span: float):
    """Round tick steps from coarse to fine: for a span of 600, from 500 down to 10."""
    exponent = int(np.floor(np.log10(span)))
    for power in (exponent, exponent - 1):
        for factor in (5, 2, 1):
            yield factor * 10.0**power
