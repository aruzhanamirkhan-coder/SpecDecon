"""Gaussian, Lorentzian and Voigt peaks, all described by center, height and FWHM."""

import numpy as np
import pytest
from scipy.special import voigt_profile

from specdecon.core import AnalysisSession, PeakShape

SIGMA_TO_FWHM = 2 * np.sqrt(2 * np.log(2))


@pytest.fixture
def session(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.01 gl"))
    return session


def full_width(profile):
    """The width at half height of a symmetric profile centred on zero, by bisection."""
    half = profile(0.0) / 2
    low, high = 0.0, 100.0
    for _ in range(200):
        middle = (low + high) / 2
        low, high = (middle, high) if profile(middle) > half else (low, middle)
    return 2 * low


def voigt_from_widths(sigma, gamma):
    """(FWHM, Lorentzian fraction) of the Voigt profile with these textbook widths.

    sigma is the Gaussian standard deviation, gamma the Lorentzian half width.
    """
    gaussian_fwhm, lorentzian_fwhm = SIGMA_TO_FWHM * sigma, 2 * gamma
    fraction = lorentzian_fwhm / (lorentzian_fwhm + gaussian_fwhm)
    return full_width(lambda x: voigt_profile(x, sigma, gamma)), fraction


def curve_of_only_peak(session, x):
    """The drawn curve at the sample x, which must be one of its samples."""
    curves = session.peak_curves()
    ((_, y),) = curves.peaks
    index = int(np.argmin(np.abs(curves.x - x)))
    assert curves.x[index] == pytest.approx(x, abs=1e-12)
    return y[index]


def test_a_new_peak_is_gaussian(session):
    session.add_peak(3.0, 0.2)

    (peak,) = session.peaks()
    assert peak.shape is PeakShape.GAUSSIAN
    assert peak.lorentzian_fraction is None


@pytest.mark.parametrize("shape", list(PeakShape))
def test_switching_shape_keeps_center_height_and_fwhm_and_the_handles_stay_on_the_curve(
    session, shape
):
    key = session.add_peak(3.0, 0.2)
    session.resize_peak(key, 3.4)

    session.set_peak_shape(key, shape)

    (peak,) = session.peaks()
    assert (peak.id, peak.shape) == (key, shape)
    assert (peak.center, peak.height, peak.fwhm) == (3.0, 0.2, pytest.approx(0.8))
    for x, y in (peak.apex, *peak.half_maximum_points()):
        assert curve_of_only_peak(session, x) == pytest.approx(y, rel=1e-9)


def test_a_lorentzian_falls_to_a_fifth_one_whole_width_from_its_center(session):
    key = session.add_peak(3.0, 0.5)
    session.resize_peak(key, 3.2)  # FWHM 0.4

    session.set_peak_shape(key, PeakShape.LORENTZIAN)

    # 1 / (1 + (2 * 0.4 / 0.4)^2) = 1/5; the Gaussian would give 1/16.
    (peak,) = session.peaks()
    assert peak.values(np.array([3.4, 2.6])) == pytest.approx([0.1, 0.1])


def test_a_new_voigt_is_half_lorentzian(session):
    key = session.add_peak(3.0, 0.2)

    session.set_peak_shape(key, PeakShape.VOIGT)

    assert session.peaks()[0].lorentzian_fraction == 0.5


def test_the_voigt_is_the_true_convolution_with_the_documented_fraction():
    from specdecon.core.peaks import voigt

    sigma, gamma = 0.12, 0.09
    fwhm, fraction = voigt_from_widths(sigma, gamma)
    x = np.linspace(1.5, 6.0, 91)
    expected = 0.7 * voigt_profile(x - 3.1, sigma, gamma) / voigt_profile(0.0, sigma, gamma)

    np.testing.assert_allclose(voigt(x, 3.1, 0.7, fwhm, fraction), expected, rtol=1e-9)


@pytest.mark.parametrize(
    ("fraction", "as_shape"), [(0.0, "gaussian"), (1.0, "lorentzian")]
)
def test_the_ends_of_the_fraction_are_the_pure_shapes(fraction, as_shape):
    from specdecon.core import peaks

    x = np.linspace(1.5, 6.0, 91)

    np.testing.assert_allclose(
        peaks.voigt(x, 3.1, 0.7, 0.4, fraction),
        getattr(peaks, as_shape)(x, 3.1, 0.7, 0.4),
        rtol=1e-9,
    )
