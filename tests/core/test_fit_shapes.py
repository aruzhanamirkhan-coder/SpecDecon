"""Fit with Lorentzian and Voigt peaks, on data made independently of the program."""

import numpy as np
import pytest
from lmfit.models import GaussianModel, LorentzianModel, VoigtModel
from scipy.special import voigt_profile

from specdecon.core import AnalysisSession, AxisUnit, BaselineInterpolation, PeakShape

ENERGY = 1239.84193 / np.arange(800.0, 199.0, -1.0)
NOISE = 0.002
G, L, V = PeakShape.GAUSSIAN, PeakShape.LORENTZIAN, PeakShape.VOIGT

# (center, height, FWHM) of Lorentzians
LORENTZIANS = [(3.0, 0.60, 0.40), (3.7, 0.35, 0.35), (5.1, 0.90, 0.70)]
# (center, height, sigma, gamma) of Voigts, in the textbook widths
VOIGTS = [(3.0, 0.60, 0.15, 0.08), (3.9, 0.35, 0.08, 0.12), (5.1, 0.90, 0.30, 0.10)]


def lorentzians(x):
    return sum(h * (w / 2) ** 2 / ((x - c) ** 2 + (w / 2) ** 2) for c, h, w in LORENTZIANS)


def voigts(x):
    return sum(
        h * voigt_profile(x - c, s, g) / voigt_profile(0.0, s, g) for c, h, s, g in VOIGTS
    )


def expected_voigt(center, height, sigma, gamma):
    """(center, height, FWHM, fraction): the width read off a very fine sampling."""
    x = np.linspace(0.0, 3.0, 300_001)
    y = voigt_profile(x, sigma, gamma)
    fwhm = 2 * np.interp(y[0] / 2, y[::-1], x[::-1])
    gaussian_fwhm = 2 * np.sqrt(2 * np.log(2)) * sigma
    return center, height, fwhm, 2 * gamma / (2 * gamma + gaussian_fwhm)


def noise(seed=20261130):
    return np.random.default_rng(seed).normal(0.0, NOISE, len(ENERGY))


def place(session, guesses, shapes):
    """Put peaks as a user would, then choose each one's shape."""
    for (center, height, width), shape in zip(guesses, shapes, strict=True):
        key = session.add_peak(center, height)
        session.resize_peak(key, center + width / 2)
        session.set_peak_shape(key, shape)


ROUGH = [(2.9, 0.45, 0.6), (3.8, 0.25, 0.3), (4.9, 0.6, 1.1)]


def test_fit_recovers_known_lorentzians(synthetic):
    session = synthetic(lorentzians(ENERGY) + noise())
    place(session, ROUGH, [L, L, L])

    result = session.fit()

    for peak, (center, height, fwhm) in zip(session.peaks(), LORENTZIANS, strict=True):
        assert peak.shape is L
        assert peak.center == pytest.approx(center, abs=0.005)
        assert peak.height == pytest.approx(height, rel=0.015)
        assert peak.fwhm == pytest.approx(fwhm, rel=0.02)
    assert np.nanstd(session.residual_values()) == pytest.approx(NOISE, rel=0.1)
    assert result.r_squared > 0.999


def test_fit_recovers_known_voigts_including_their_lorentzian_fraction(synthetic):
    session = synthetic(voigts(ENERGY) + noise())
    place(session, ROUGH, [V, V, V])

    session.fit()

    for peak, truth in zip(session.peaks(), VOIGTS, strict=True):
        center, height, fwhm, fraction = expected_voigt(*truth)
        assert peak.center == pytest.approx(center, abs=0.005)
        assert peak.height == pytest.approx(height, rel=0.02)
        assert peak.fwhm == pytest.approx(fwhm, rel=0.02)
        assert peak.lorentzian_fraction == pytest.approx(fraction, abs=0.05)
    assert np.nanstd(session.residual_values()) == pytest.approx(NOISE, rel=0.1)


def test_each_peak_is_fitted_with_its_own_shape(synthetic):
    truths = [(3.0, 0.6, 0.4), (4.0, 0.4, 0.5), (5.2, 0.8, 0.7)]

    def mixed(x):
        (c1, h1, w1), (c2, h2, w2), (c3, h3, w3) = truths
        return (
            h1 * np.exp(-4 * np.log(2) * ((x - c1) / w1) ** 2)
            + h2 / (1 + (2 * (x - c2) / w2) ** 2)
            + h3 * np.exp(-4 * np.log(2) * ((x - c3) / w3) ** 2)
        )

    session = synthetic(mixed(ENERGY) + noise())
    place(session, [(2.9, 0.5, 0.6), (4.1, 0.3, 0.3), (5.0, 0.6, 1.0)], [G, L, G])

    session.fit()

    for peak, (center, height, fwhm) in zip(session.peaks(), truths, strict=True):
        assert (peak.center, peak.height, peak.fwhm) == (
            pytest.approx(center, abs=0.005),
            pytest.approx(height, rel=0.015),
            pytest.approx(fwhm, rel=0.02),
        )


@pytest.mark.parametrize(
    ("shape", "model_type"), [(G, GaussianModel), (L, LorentzianModel), (V, VoigtModel)]
)
def test_on_a_spectrum_each_shape_matches_lmfits_own_model(
    perkinelmer_file, shape, model_type
):
    """lmfit's models are written in area and sigma, so the parameters differ, not the curve."""
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.1 gl"))
    session.set_axis(AxisUnit.NM)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    session.add_anchor(800.0, 0.0)
    session.add_anchor(600.0, 0.0)
    session.subtract_baseline()
    session.set_axis(AxisUnit.EV)
    session.set_range(1.9, 5.6)
    starts = [(3.0, 1.0, 0.6), (3.7, 0.7, 0.5), (5.1, 2.4, 1.4)]
    place(session, starts, [shape] * 3)
    session.fit()
    used = session.fit_mask()
    x, y = session.x_values()[used], session.fit_y_values()[used]

    parts = [model_type(prefix=f"band{i}_") for i in range(3)]
    model = parts[0] + parts[1] + parts[2]
    params = model.make_params()
    for part, found in zip(parts, session.peaks()):
        # Started near the program's solution: this checks that it is lmfit's optimum too.
        sigma = found.fwhm / 2.5
        params[f"{part.prefix}center"].set(value=found.center + 0.02, min=1.9, max=5.6)
        params[f"{part.prefix}sigma"].set(value=sigma, min=1e-4)
        params[f"{part.prefix}amplitude"].set(value=found.height * found.fwhm, min=0)
        if model_type is VoigtModel:
            params[f"{part.prefix}gamma"].set(value=sigma / 20, min=0, vary=True, expr="")
    other = model.fit(y, params, x=x)
    assert other.success

    np.testing.assert_allclose(session.model_values()[used], other.best_fit, atol=2e-3)
    for i, found in enumerate(session.peaks()):
        assert found.center == pytest.approx(other.params[f"band{i}_center"].value, abs=3e-3)
    assert np.sum((y - session.model_values()[used]) ** 2) == pytest.approx(
        np.sum((y - other.best_fit) ** 2), rel=1e-3
    )
