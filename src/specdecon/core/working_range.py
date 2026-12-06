"""The working range of a spectrum: the part of it the user has chosen to analyse.

Every axis must work, and converting a bound back and forth could move it by a
rounding error and drop the point it lies on. So the range is kept as its two ends,
each on the scale the user gave it on, and the data (always derived from the raw nm
values) is compared with each end on that end's own scale.

An end that was never set is None: the data is not trimmed on that side.
"""

import math
from dataclasses import dataclass

import numpy as np

from specdecon.core.errors import InputError, InputErrorReason
from specdecon.core.units import AxisPosition, Scale

_MIN_POINTS = 2


@dataclass(frozen=True)
class WorkingRange:
    """Immutable. The default is the whole spectrum."""

    short_end: AxisPosition | None = None  # shortest wavelength = highest energy
    long_end: AxisPosition | None = None  # longest wavelength = lowest energy

    @property
    def is_set(self) -> bool:
        return self.short_end is not None or self.long_end is not None

    def mask(self, wavelength_nm: np.ndarray) -> np.ndarray:
        """True for the points inside the range, its ends included."""
        inside = np.ones(len(wavelength_nm), dtype=bool)
        # On a scale that falls with the wavelength, such as eV, the order is reversed:
        # the short-wavelength end is the upper bound.
        for end, is_short in ((self.short_end, True), (self.long_end, False)):
            if end is not None:
                values = end.scale.from_nm(wavelength_nm)
                is_lower_bound = is_short == end.scale.increasing
                inside &= values >= end.value if is_lower_bound else values <= end.value
        return inside

    def bounds(self, wavelength_nm: np.ndarray, scale: Scale) -> tuple[float, float]:
        """(low, high) on ``scale``. An end that was not set is the end of the data."""
        # wavelength_nm is ascending.
        short, long = (
            float(scale.from_nm(wavelength_nm[index])) if end is None else end.value_in(scale)
            for end, index in ((self.short_end, 0), (self.long_end, -1))
        )
        return (short, long) if scale.increasing else (long, short)

    def changed(
        self,
        wavelength_nm: np.ndarray,
        scale: Scale,
        low: float | None,
        high: float | None,
    ) -> "WorkingRange":
        """A copy with new bounds given on ``scale``; None keeps that bound exactly.

        A bound at or beyond the end of the data leaves that side untrimmed.
        Raises InputError for a range that cannot be used.
        """
        for value in (low, high):
            if value is not None and not math.isfinite(value):
                raise InputError(InputErrorReason.NOT_A_NUMBER)
        old_low, old_high = self.bounds(wavelength_nm, scale)
        if (old_low if low is None else low) >= (old_high if high is None else high):
            raise InputError(InputErrorReason.RANGE_ORDER)

        data_low, data_high = sorted(scale.from_nm(wavelength_nm[[0, -1]]).tolist())
        low_end, high_end = (
            (self.short_end, self.long_end)
            if scale.increasing
            else (self.long_end, self.short_end)
        )
        if low is not None:
            low_end = None if low <= data_low else AxisPosition(float(low), scale)
        if high is not None:
            high_end = None if high >= data_high else AxisPosition(float(high), scale)
        new = (
            WorkingRange(short_end=low_end, long_end=high_end)
            if scale.increasing
            else WorkingRange(short_end=high_end, long_end=low_end)
        )
        if np.count_nonzero(new.mask(wavelength_nm)) < _MIN_POINTS:
            raise InputError(InputErrorReason.RANGE_TOO_FEW_POINTS)
        return new
