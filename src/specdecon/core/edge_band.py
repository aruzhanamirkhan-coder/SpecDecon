"""Where an edge band may be, on whichever axis is the fit axis.

An edge band is a peak whose center may lie beyond the high-energy
(short-wavelength) end of the working range: the flank of a strong band further out,
such as the deep-UV absorption of carbon (docs/research/baseline-practice.md). Its
two settings (peaks.EdgeBand) are photon energies in eV, so they mean the same on
every axis. Here they become numbers on the fit axis:

* the margin: the center may go as far as the x at (energy of that end + margin);
* the largest FWHM: the width on the fit axis of a band that wide in eV, centred at
  that end. On eV and cm⁻¹, which are proportional to the energy, that is exactly
  the same limit everywhere. On nm or a custom axis it is not, so it is fixed at the
  end of the range: one number, which stays put while a fit moves the peak. Where
  such a band would reach zero energy, an axis like nm gives it no limit.
"""

import math
from dataclasses import dataclass

from specdecon.core.custom_axis import CustomScale
from specdecon.core.peaks import EdgeBand
from specdecon.core.units import EV_NM, EV_SCALE, Scale, convert


@dataclass(frozen=True)
class EdgeLimits:
    """An edge band's limits on the fit axis."""

    center: tuple[float, float]  # (low, high): where Fit keeps a free center
    margin_end: float  # the one of those two that the margin sets
    max_fwhm: float  # math.inf: no limit

    @property
    def margin_is_low(self) -> bool:
        """Whether going beyond the data means going to lower x."""
        return self.margin_end == self.center[0]


def edge_limits(edge: EdgeBand, bounds: tuple[float, float], scale: Scale) -> EdgeLimits:
    """bounds: (low, high) of the working range on the fit axis."""
    # Where x grows with the wavelength, the high-energy end is the lower x.
    high_energy_end, low_energy_end = bounds if scale.increasing else bounds[::-1]
    margin_end = beyond_end(edge.margin_ev, high_energy_end, scale)
    return EdgeLimits(
        center=tuple(sorted((margin_end, low_energy_end))),
        margin_end=margin_end,
        max_fwhm=width_on_axis(edge.max_fwhm_ev, high_energy_end, scale),
    )


def beyond_end(margin_ev: float, end_x: float, scale: Scale) -> float:
    """The x that lies margin_ev above the photon energy at end_x.

    On a custom axis, no further than its formula keeps running the same way.
    """
    return _x_at(_energy_at(end_x, scale) + margin_ev, scale)


def width_on_axis(width_ev: float, end_x: float, scale: Scale) -> float:
    """The width on the fit axis of a band width_ev wide in energy, centred at end_x."""
    energy = _energy_at(end_x, scale)
    low, high = (_x_at(energy + side * width_ev / 2, scale) for side in (-1, 1))
    width = abs(high - low)
    return width if math.isfinite(width) else math.inf


def _energy_at(x: float, scale: Scale) -> float:
    return float(convert(x, scale, EV_SCALE))


def _x_at(energy: float, scale: Scale) -> float:
    """NaN where the energy has no counterpart, as for a wavelength at zero energy."""
    if isinstance(scale, CustomScale):
        shortest, longest = scale.reach_nm
        wavelength = EV_NM / energy if energy > 0 else longest
        return float(scale.from_nm(min(max(wavelength, shortest), longest)))
    return float(convert(energy, EV_SCALE, scale))
