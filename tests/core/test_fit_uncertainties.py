"""Standard errors after a fit, and warnings for values that ended at a limit."""

import numpy as np
import pytest
from lmfit.models import GaussianModel, LorentzianModel, VoigtModel

from specdecon.core import FitWarning, FitWarningReason, PeakParameter, PeakShape

ENERGY = 1239.84193 / np.arange(800.0, 199.0, -1.0)
CENTER, HEIGHT, FWHM = PeakParameter.CENTER, PeakParameter.HEIGHT, PeakParameter.FWHM
FRACTION = PeakParameter.LORENTZIAN_FRACTION
G, L, V = PeakShape.GAUSSIAN, PeakShape.LORENTZIAN, PeakShape.VOIGT
TRUTH = [(3.0, 0.6, 0.5), (5.0, 0.9, 0.8)]


def gaussians(x, peaks=TRUTH):
    return sum(h * np.exp(-4 * np.log(2) * ((x - c) / w) ** 2) for c, h, w in peaks)


def lorentzians(x, peaks=TRUTH):
    return sum(h / (1 + (2 * (x - c) / w) ** 2) for c, h, w in peaks)


def noise(seed=11, size=0.002):
    return np.random.default_rng(seed).normal(0.0, size, len(ENERGY))


def bands_with_tails(power):
    """Like TRUTH, but falling off as exp(-|x|^power) or, below 2, as 1 / (1 + |x|^power)."""
    reach = [(h, np.abs(2 * (ENERGY - c) / w)) for c, h, w in TRUTH]
    if power > 2:
        return sum(h * np.exp(-np.log(2) * u**power) for h, u in reach)
    return sum(h / (1 + u**power) for h, u in reach)


def place(session, guesses, shape=G):
    keys = []
    for center, height, width in guesses:
        key = session.add_peak(center, height)
        session.resize_peak(key, center + width / 2)
        session.set_peak_shape(key, shape)
        keys.append(key)
    return keys


ROUGH = [(2.9, 0.45, 0.7), (5.15, 0.7, 1.0)]


def lmfit_reference(session, model_type):
    """The same fit with lmfit's own model (area, sigma), started at the solution."""
    used = session.fit_mask()
    x, y = session.x_values()[used], session.fit_y_values()[used]
    parts = [model_type(prefix=f"band{i}_") for i in range(len(session.peaks()))]
    model = sum(parts[1:], parts[0])
    params = model.make_params()
    for part, found in zip(parts, session.peaks()):
        sigma = found.fwhm / {GaussianModel: 2.35482, LorentzianModel: 2.0, VoigtModel: 3.6}[
            model_type
        ]
        params[f"{part.prefix}center"].set(value=found.center)
        params[f"{part.prefix}sigma"].set(value=sigma, min=1e-4)
        params[f"{part.prefix}amplitude"].set(value=found.height * found.fwhm, min=0)
        if model_type is VoigtModel:
            params[f"{part.prefix}gamma"].set(value=sigma, min=0, vary=True, expr="")
    result = model.fit(y, params, x=x)
    assert result.errorbars
    return result.params


@pytest.mark.parametrize(("shape", "model_type"), [(G, GaussianModel), (L, LorentzianModel)])
def test_every_fitted_parameter_has_the_standard_error_lmfit_gives_it(
    synthetic, shape, model_type
):
    data = {G: gaussians, L: lorentzians}[shape](ENERGY) + noise()
    session = synthetic(data)
    keys = place(session, ROUGH, shape)

    result = session.fit()

    assert result is session.fit_result
    reference = lmfit_reference(session, model_type)
    assert set(result.standard_errors) == {(k, p) for k in keys for p in (CENTER, HEIGHT, FWHM)}
    for i, key in enumerate(keys):
        for parameter in (CENTER, HEIGHT, FWHM):
            # height and fwhm are derived in lmfit's model; it propagates their errors.
            expected = reference[f"band{i}_{parameter.value}"].stderr
            assert result.standard_errors[key, parameter] == pytest.approx(expected, rel=0.01)
    assert result.warnings == ()


def test_a_voigt_has_a_standard_error_for_its_lorentzian_fraction_too(synthetic):
    from scipy.special import voigt_profile

    data = sum(
        h * voigt_profile(ENERGY - c, s, g) / voigt_profile(0.0, s, g)
        for c, h, s, g in [(3.0, 0.6, 0.15, 0.08), (5.0, 0.9, 0.25, 0.12)]
    )
    session = synthetic(data + noise())
    keys = place(session, ROUGH, V)

    result = session.fit()

    reference = lmfit_reference(session, VoigtModel)
    for i, key in enumerate(keys):
        assert result.standard_errors[key, CENTER] == pytest.approx(
            reference[f"band{i}_center"].stderr, rel=0.02
        )
        # The truth lies within a few standard errors of the value: the size is right.
        assert 0.001 < result.standard_errors[key, FRACTION] < 0.05
    assert result.warnings == ()


def test_a_locked_parameter_has_no_standard_error(synthetic):
    session = synthetic(gaussians(ENERGY) + noise())
    first, second = place(session, ROUGH)
    session.set_peak_lock(first, CENTER, True)

    result = session.fit()

    assert (first, CENTER) not in result.standard_errors
    assert result.standard_errors[first, HEIGHT] > 0
    assert result.standard_errors[second, CENTER] > 0


# Values that ended at a limit


def warned(result):
    return {(w.peak_id, w.reason) for w in result.warnings}


def assert_others_have_errors(result, *without):
    for key, error in result.standard_errors.items():
        if key in without:
            assert error is None, key
        else:
            assert error is not None and 0 < error < 1, key


@pytest.mark.parametrize(
    ("low", "high", "which", "reason"),
    [
        (1.6, 4.9, 1, FitWarningReason.CENTER_AT_HIGH_EDGE),
        (3.1, 6.1, 0, FitWarningReason.CENTER_AT_LOW_EDGE),
    ],
)
def test_a_center_pinned_at_the_edge_of_the_range_is_reported(
    synthetic, low, high, which, reason
):
    session = synthetic(gaussians(ENERGY) + noise())
    session.set_range(low, high)
    keys = place(session, [(3.2, 0.5, 0.6), (4.8, 0.8, 0.9)])

    result = session.fit()

    pinned = keys[which]
    assert session.peaks()[which].center == pytest.approx((low, high)[which], abs=1e-3)
    assert warned(result) == {(pinned, reason)}
    assert result.warnings[0].parameter is CENTER
    # The pinned value has no meaningful error; all the others still have theirs.
    assert_others_have_errors(result, (pinned, CENTER))


@pytest.mark.parametrize("dip_at", [2.0, 4.0])
def test_a_height_that_collapsed_is_reported_and_the_other_errors_survive(synthetic, dip_at):
    data = gaussians(ENERGY) + noise() - gaussians(ENERGY, [(dip_at, 0.05, 0.3)])
    session = synthetic(data)
    first, second, empty = place(session, [*ROUGH, (dip_at, 0.1, 0.3)])

    result = session.fit()

    assert session.peaks()[2].height < 0.001
    assert (empty, FitWarningReason.HEIGHT_ZERO) in warned(result)
    assert {key for key, _ in warned(result)} == {empty}
    # With no height, the peak's center and width mean nothing either.
    assert_others_have_errors(result, (empty, CENTER), (empty, HEIGHT), (empty, FWHM))


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        # Tails even shorter than a Gaussian's, and even heavier than a Lorentzian's.
        (bands_with_tails(2.4) + noise(), FitWarningReason.FRACTION_AT_ZERO),
        (bands_with_tails(1.6) + noise(), FitWarningReason.FRACTION_AT_ONE),
    ],
    ids=["short tails", "heavy tails"],
)
def test_a_lorentzian_fraction_pinned_at_zero_or_one_is_reported(synthetic, data, reason):
    session = synthetic(data)
    keys = place(session, ROUGH, V)

    result = session.fit()

    assert warned(result) == {(key, reason) for key in keys}
    assert all(w.parameter is FRACTION for w in result.warnings)
    assert_others_have_errors(result, *((key, FRACTION) for key in keys))


def test_a_width_collapsed_onto_a_single_point_is_reported(synthetic):
    data = gaussians(ENERGY)
    data[5] += 0.5  # one wild point near 800 nm, where points are closest in eV
    session = synthetic(data)
    *_, spike = place(session, [*ROUGH, (float(ENERGY[5]), 0.4, 0.02)])

    result = session.fit()

    assert (spike, FitWarningReason.FWHM_AT_MINIMUM) in warned(result)


def test_locked_values_are_never_reported(synthetic):
    session = synthetic(gaussians(ENERGY) + noise())
    keys = place(session, [*ROUGH, (4.0, 0.1, 0.3)])
    session.set_peak_value(keys[2], HEIGHT, 0.0)
    session.set_peak_lock(keys[2], HEIGHT, True)
    session.set_peak_lock(keys[2], CENTER, True)
    session.set_peak_lock(keys[2], FWHM, True)
    session.set_peak_shape(keys[0], V)
    session.set_peak_value(keys[0], FRACTION, 0.0)
    session.set_peak_lock(keys[0], FRACTION, True)

    result = session.fit()

    assert result.warnings == ()


def test_errors_and_warnings_go_with_the_result_when_it_goes_out_of_date(synthetic):
    session = synthetic(gaussians(ENERGY) + noise())
    session.set_range(1.6, 4.9)
    place(session, ROUGH[:1] + [(4.7, 0.7, 1.0)])
    result = session.fit()
    assert result.warnings and result.standard_errors

    session.set_range(1.6, 6.0)

    assert session.fit_result is None


def test_a_warning_names_its_peak_and_parameter():
    warning = FitWarning(3, FitWarningReason.HEIGHT_ZERO)

    assert (warning.peak_id, warning.parameter) == (3, HEIGHT)
