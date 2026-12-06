"""Peaks on the fit axis: Gaussian, Lorentzian or Voigt.

Every shape is described by the same three numbers: the center, the height (the y
at the center) and the FWHM (the full width of the curve at half that height). The
numbers are in the units of the axis the peaks were placed on (eV unless the user
chose nm) and of the y they are compared with.

The Voigt profile is the true convolution of a Gaussian and a Lorentzian, not the
"pseudo-Voigt" weighted sum. It has one more number, the Lorentzian fraction

    f_L / (f_L + f_G)

where f_G and f_L are the FWHMs of the Gaussian and the Lorentzian that are
convolved. 0 is a pure Gaussian and 1 a pure Lorentzian. In the usual textbook
widths, sigma = f_G / (2 sqrt(2 ln 2)) and gamma = f_L / 2: see
voigt_sigma_gamma(). Note that f_G and f_L do not add up to the FWHM of the Voigt
itself, which is narrower than their sum.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache

import numpy as np
from scipy.optimize import brentq
from scipy.special import voigt_profile, wofz

_HALF_WIDTHS = 4 * np.log(2)  # makes the Gaussian half as high at center +- fwhm / 2
_FWHM_PER_SIGMA = 2 * np.sqrt(2 * np.log(2))  # of a Gaussian
# A Voigt whose Gaussian is narrower than this, relative to its FWHM, is a Lorentzian
# to machine precision, and the Voigt formula would divide by (nearly) zero.
_NO_GAUSSIAN = 1e-12
_CURVE_REACH = 3  # drawn this many FWHM to each side of the center...
_CURVE_SAMPLES = 121  # ...with this many samples, so that a narrow peak stays smooth


def gaussian(x, center: float, height: float, fwhm: float):
    return height * np.exp(-_HALF_WIDTHS * ((x - center) / fwhm) ** 2)


def lorentzian(x, center: float, height: float, fwhm: float):
    return height / (1 + (2 * (x - center) / fwhm) ** 2)


def voigt(x, center: float, height: float, fwhm: float, lorentzian_fraction: float):
    if voigt_without_gaussian(fwhm, lorentzian_fraction):
        return lorentzian(x, center, height, fwhm)
    sigma, gamma = voigt_sigma_gamma(fwhm, lorentzian_fraction)
    # The Voigt profile is the real part of the Faddeeva function w; dividing by its
    # value at the center makes `height` the height.
    scale = sigma * np.sqrt(2)
    return height * np.real(wofz((x - center + 1j * gamma) / scale)) / np.real(
        wofz(1j * gamma / scale)
    )


def voigt_without_gaussian(fwhm: float, lorentzian_fraction: float) -> bool:
    """True for a Voigt whose Gaussian is so narrow that it is simply a Lorentzian."""
    sigma, _ = voigt_sigma_gamma(fwhm, lorentzian_fraction)
    return sigma <= _NO_GAUSSIAN * fwhm


def voigt_sigma_gamma(fwhm: float, lorentzian_fraction: float) -> tuple[float, float]:
    """The Gaussian standard deviation and the Lorentzian half width of a Voigt."""
    # Both widths of a Voigt grow together with its FWHM, so one table-free
    # computation for f_G + f_L = 1 gives every other size.
    both = fwhm / _unit_voigt_fwhm(float(lorentzian_fraction))
    return (
        (1 - lorentzian_fraction) * both / _FWHM_PER_SIGMA,
        lorentzian_fraction * both / 2,
    )


@lru_cache(maxsize=1024)  # a fit asks for the same fraction again and again
def _unit_voigt_fwhm(lorentzian_fraction: float) -> float:
    """The FWHM of the Voigt whose component FWHMs add up to 1, solved numerically."""
    sigma = (1 - lorentzian_fraction) / _FWHM_PER_SIGMA
    gamma = lorentzian_fraction / 2
    if sigma <= _NO_GAUSSIAN:
        return 1.0
    half = voigt_profile(0.0, sigma, gamma) / 2
    # The half width lies between 0 and 0.5 (the value for either pure shape).
    return 2 * brentq(lambda x: voigt_profile(x, sigma, gamma) - half, 0.0, 1.0, xtol=1e-15)


_GAUSSIAN_AREA = float(np.sqrt(np.pi / _HALF_WIDTHS))  # of height 1 and FWHM 1
_LORENTZIAN_AREA = float(np.pi / 2)


class PeakShape(StrEnum):
    GAUSSIAN = "gaussian"
    LORENTZIAN = "lorentzian"
    VOIGT = "voigt"


class PeakParameter(StrEnum):
    """One number of a peak. The values are the names of Peak's attributes."""

    CENTER = "center"
    HEIGHT = "height"
    FWHM = "fwhm"
    LORENTZIAN_FRACTION = "lorentzian_fraction"  # Voigt only


def unit_area(shape: "PeakShape", lorentzian_fraction: float | None = None) -> float:
    """The area of a peak of height 1 and FWHM 1. Areas grow with height times FWHM."""
    if shape is PeakShape.GAUSSIAN:
        return _GAUSSIAN_AREA
    if shape is PeakShape.LORENTZIAN:
        return _LORENTZIAN_AREA
    sigma, gamma = voigt_sigma_gamma(1.0, lorentzian_fraction)
    if sigma <= _NO_GAUSSIAN:
        return _LORENTZIAN_AREA
    # voigt_profile() has area 1, so height 1 means dividing by its value at the center.
    return float(1 / voigt_profile(0.0, sigma, gamma))


PROFILES = {
    PeakShape.GAUSSIAN: gaussian,
    PeakShape.LORENTZIAN: lorentzian,
    PeakShape.VOIGT: voigt,
}

_COMMON = (PeakParameter.CENTER, PeakParameter.HEIGHT, PeakParameter.FWHM)
SHAPE_PARAMETERS = {
    PeakShape.GAUSSIAN: _COMMON,
    PeakShape.LORENTZIAN: _COMMON,
    PeakShape.VOIGT: (*_COMMON, PeakParameter.LORENTZIAN_FRACTION),
}

DEFAULT_LORENTZIAN_FRACTION = 0.5  # of a peak that has just become a Voigt


@dataclass(frozen=True)
class EdgeBand:
    """What makes a peak an edge band: its center may lie beyond the data.

    Both are photon energies in eV, whatever the fit axis (see edge_band.py).
    """

    # How far above the energy at the high-energy end of the working range the center
    # may go.
    margin_ev: float = 1.5
    max_fwhm_ev: float = 3.0  # without a limit, a band this far out can grow without end


@dataclass(frozen=True)
class Peak:
    """One peak. Immutable: the session replaces it when it changes."""

    id: int  # stays the same while the peak is changed or fitted
    center: float
    height: float
    fwhm: float
    shape: PeakShape = PeakShape.GAUSSIAN
    lorentzian_fraction: float | None = None  # a number for a Voigt, otherwise None
    locked: frozenset[PeakParameter] = frozenset()  # what Fit must not change
    edge: EdgeBand | None = None  # None: an ordinary peak

    @property
    def parameters(self) -> tuple[PeakParameter, ...]:
        """The numbers that describe a peak of this shape."""
        return SHAPE_PARAMETERS[self.shape]

    def value_of(self, parameter: PeakParameter) -> float | None:
        return getattr(self, PeakParameter(parameter).value)

    def values(self, x):
        return PROFILES[self.shape](x, *(self.value_of(name) for name in self.parameters))

    @property
    def area(self) -> float:
        """The analytic integral over the whole fit axis, from -infinity to +infinity.

        In units of y times the unit of the axis.
        """
        return self.height * self.fwhm * unit_area(self.shape, self.lorentzian_fraction)

    @property
    def apex(self) -> tuple[float, float]:
        return self.center, self.height

    def half_maximum_points(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """(x, y) where the peak is half as high: the lower x first."""
        half_width, half_height = self.fwhm / 2, self.height / 2
        return (
            (self.center - half_width, half_height),
            (self.center + half_width, half_height),
        )


@dataclass(frozen=True, eq=False)
class PeakCurves:
    """The peaks and their sum, sampled for drawing at one common set of x."""

    x: np.ndarray
    peaks: tuple[tuple[int, np.ndarray], ...]  # (peak id, y), in the order of the peaks
    total: np.ndarray


def sum_of_peaks(peaks: Sequence[Peak], x: np.ndarray) -> np.ndarray:
    return sum((peak.values(x) for peak in peaks), np.zeros(len(x)))


def sample_curves(peaks: Sequence[Peak], data_x: np.ndarray) -> PeakCurves:
    """Sample at the data's x, plus closely around each peak. x is ascending.

    The apex and the half-maximum points are always among the samples. Beyond the
    data, a curve goes only as far as the half-maximum points.
    """
    low, high = data_x.min(), data_x.max()
    samples = [data_x]
    for peak in peaks:
        (left, _), (right, _) = peak.half_maximum_points()
        around = peak.center + peak.fwhm * np.linspace(-_CURVE_REACH, _CURVE_REACH, _CURVE_SAMPLES)
        around = around[(around >= min(low, left)) & (around <= max(high, right))]
        samples += [around, [left, peak.center, right]]
    x = np.unique(np.concatenate(samples))
    each = tuple((peak.id, peak.values(x)) for peak in peaks)
    return PeakCurves(x, each, sum_of_peaks(peaks, x))
