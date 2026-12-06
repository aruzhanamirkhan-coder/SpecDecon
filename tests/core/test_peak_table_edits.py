"""What the peak table does: typed values, locks, and their effect on Fit."""

import numpy as np
import pytest

from specdecon.core import (
    AnalysisSession,
    FitError,
    FitErrorReason,
    InputError,
    InputErrorReason,
    PeakParameter,
    PeakShape,
)

ENERGY = 1239.84193 / np.arange(800.0, 199.0, -1.0)
CENTER, HEIGHT, FWHM = PeakParameter.CENTER, PeakParameter.HEIGHT, PeakParameter.FWHM
FRACTION = PeakParameter.LORENTZIAN_FRACTION
# (center, height, FWHM) of two Gaussians
TRUTH = [(3.0, 0.6, 0.5), (5.0, 0.9, 0.8)]


def bands(x, peaks=TRUTH):
    return sum(h * np.exp(-4 * np.log(2) * ((x - c) / w) ** 2) for c, h, w in peaks)


def noise(seed=7):
    return np.random.default_rng(seed).normal(0.0, 0.002, len(ENERGY))


@pytest.fixture
def session(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.01 gl"))
    return session


@pytest.fixture
def two_peaks(synthetic):
    session = synthetic(bands(ENERGY) + noise())
    for center, height, width in [(2.9, 0.45, 0.7), (5.15, 0.7, 1.0)]:
        key = session.add_peak(center, height)
        session.resize_peak(key, center + width / 2)
    return session


def ids(session):
    return [peak.id for peak in session.peaks()]


# Typed values


@pytest.mark.parametrize(
    ("parameter", "value"), [(CENTER, 3.25), (HEIGHT, 0.125), (FWHM, 0.75), (FRACTION, 0.2)]
)
def test_a_typed_value_is_taken_exactly_and_changes_nothing_else(session, parameter, value):
    key = session.add_peak(3.0, 0.2)
    session.set_peak_shape(key, PeakShape.VOIGT)
    before = {name: session.peaks()[0].value_of(name) for name in PeakParameter}

    session.set_peak_value(key, parameter, value)

    after = {name: session.peaks()[0].value_of(name) for name in PeakParameter}
    assert after == {**before, parameter: value}
    drawn = session.peak_curves()
    np.testing.assert_allclose(drawn.total, session.peaks()[0].values(drawn.x))


def test_the_ends_of_the_data_can_be_typed_as_the_table_rounds_them(session):
    key = session.add_peak(3.0, 0.2)

    session.set_peak_value(key, CENTER, 6.19921)  # the data end at 6.19920965 eV
    assert session.peaks()[0].center == pytest.approx(1239.84193 / 200, rel=1e-12)

    session.set_peak_value(key, CENTER, 1.5498)  # ... and start at 1.5498024125
    assert session.peaks()[0].center == pytest.approx(1239.84193 / 800, rel=1e-12)


@pytest.mark.parametrize(
    ("parameter", "value", "reason"),
    [
        (CENTER, 7.0, InputErrorReason.CENTER_OUTSIDE_DATA),
        (CENTER, 1.0, InputErrorReason.CENTER_OUTSIDE_DATA),
        (HEIGHT, -0.1, InputErrorReason.HEIGHT_NEGATIVE),
        (FWHM, 0.0, InputErrorReason.FWHM_TOO_SMALL),
        (FWHM, -1.0, InputErrorReason.FWHM_TOO_SMALL),
        (FRACTION, 1.01, InputErrorReason.FRACTION_OUT_OF_BOUNDS),
        (FRACTION, -0.01, InputErrorReason.FRACTION_OUT_OF_BOUNDS),
        (HEIGHT, float("nan"), InputErrorReason.NOT_A_NUMBER),
        (CENTER, float("inf"), InputErrorReason.NOT_A_NUMBER),
    ],
)
def test_an_impossible_typed_value_is_refused_not_adjusted(session, parameter, value, reason):
    key = session.add_peak(3.0, 0.2)
    session.set_peak_shape(key, PeakShape.VOIGT)
    before = session.peaks()

    with pytest.raises(InputError) as caught:
        session.set_peak_value(key, parameter, value)

    assert caught.value.reason is reason
    assert session.peaks() == before


def test_a_refused_value_says_what_the_limits_are(session):
    key = session.add_peak(3.0, 0.2)

    with pytest.raises(InputError) as caught:
        session.set_peak_value(key, CENTER, 7.0)

    assert caught.value.details == {"low": "1.5498", "high": "6.19921"}


def test_only_a_voigt_has_a_lorentzian_fraction(session):
    key = session.add_peak(3.0, 0.2)

    with pytest.raises(ValueError):
        session.set_peak_value(key, FRACTION, 0.5)
    with pytest.raises(ValueError):
        session.set_peak_lock(key, FRACTION, True)


# Locks


@pytest.mark.parametrize("parameter", [CENTER, HEIGHT, FWHM])
def test_fit_does_not_change_a_locked_parameter(two_peaks, parameter):
    first, second = ids(two_peaks)
    two_peaks.set_peak_lock(first, parameter, True)
    held = two_peaks.peaks()[0].value_of(parameter)
    free_before = two_peaks.peaks()[1]

    two_peaks.fit()

    fitted, other = two_peaks.peaks()
    assert fitted.value_of(parameter) == held  # exactly, not approximately
    assert fitted.locked == {parameter}
    for name in (CENTER, HEIGHT, FWHM):
        if name is not parameter:
            assert fitted.value_of(name) != free_before.value_of(name)
    assert other.center == pytest.approx(5.0, abs=0.01)


def test_a_center_fixed_at_a_known_energy_stays_while_the_rest_is_fitted(two_peaks):
    first, _ = ids(two_peaks)
    two_peaks.set_peak_value(first, CENTER, 3.0)
    two_peaks.set_peak_lock(first, CENTER, True)

    two_peaks.fit()

    fitted = two_peaks.peaks()[0]
    assert fitted.center == 3.0
    assert fitted.height == pytest.approx(0.6, rel=0.01)
    assert fitted.fwhm == pytest.approx(0.5, rel=0.01)


@pytest.mark.parametrize("fraction", [0.0, 0.3, 1.0])
def test_fit_does_not_change_a_locked_lorentzian_fraction(two_peaks, fraction):
    first, _ = ids(two_peaks)
    two_peaks.set_peak_shape(first, PeakShape.VOIGT)
    two_peaks.set_peak_value(first, FRACTION, fraction)
    two_peaks.set_peak_lock(first, FRACTION, True)

    two_peaks.fit()

    assert two_peaks.peaks()[0].lorentzian_fraction == fraction


def test_a_whole_locked_peak_is_untouched_and_a_locked_height_of_zero_stays(two_peaks):
    first, second = ids(two_peaks)
    two_peaks.set_peak_value(second, HEIGHT, 0.0)
    for parameter in (CENTER, HEIGHT, FWHM):
        two_peaks.set_peak_lock(second, parameter, True)
    locked = two_peaks.peaks()[1]
    two_peaks.set_range(1.6, 4.0)

    two_peaks.fit()  # the locked center lies outside the range: Fit leaves it there

    assert two_peaks.peaks()[1] == locked


def test_an_unlocked_parameter_is_fitted_again(two_peaks):
    first, _ = ids(two_peaks)
    two_peaks.set_peak_lock(first, HEIGHT, True)
    two_peaks.set_peak_lock(first, HEIGHT, False)

    two_peaks.fit()

    assert two_peaks.peaks()[0].height == pytest.approx(0.6, rel=0.01)


def test_with_everything_locked_there_is_nothing_to_fit(two_peaks):
    for peak in two_peaks.peaks():
        for parameter in peak.parameters:
            two_peaks.set_peak_lock(peak.id, parameter, True)
    before = two_peaks.peaks()

    with pytest.raises(FitError) as caught:
        two_peaks.fit()

    assert caught.value.reason is FitErrorReason.ALL_LOCKED
    assert two_peaks.peaks() == before


def test_only_free_parameters_count_against_the_number_of_points(two_peaks):
    energies = np.sort(ENERGY[ENERGY > 2.9])
    two_peaks.set_range(float(energies[0]), float(energies[4]))  # five points
    first, second = ids(two_peaks)
    for key in (first, second):
        two_peaks.set_peak_value(key, CENTER, float(energies[2]))
    two_peaks.set_peak_lock(first, CENTER, True)

    with pytest.raises(FitError) as caught:
        two_peaks.fit()

    assert caught.value.reason is FitErrorReason.TOO_FEW_POINTS
    assert caught.value.details == {"points": 5, "parameters": 5}


def test_locks_do_not_stop_the_user_moving_or_typing(session):
    key = session.add_peak(3.0, 0.2)
    session.set_peak_lock(key, CENTER, True)

    session.move_peak(key, 3.5, 0.3)
    session.set_peak_value(key, CENTER, 3.6)

    assert session.peaks()[0].center == 3.6
    assert session.peaks()[0].locked == {CENTER}


def test_leaving_the_voigt_shape_drops_its_fraction_and_that_lock_only(session):
    key = session.add_peak(3.0, 0.2)
    session.set_peak_shape(key, PeakShape.VOIGT)
    session.set_peak_lock(key, CENTER, True)
    session.set_peak_lock(key, FRACTION, True)

    session.set_peak_shape(key, PeakShape.LORENTZIAN)

    (peak,) = session.peaks()
    assert peak.lorentzian_fraction is None
    assert peak.locked == {CENTER}


# A fit result never outlives what it describes


@pytest.fixture
def fitted(two_peaks):
    two_peaks.set_peak_shape(ids(two_peaks)[0], PeakShape.VOIGT)
    two_peaks.set_peak_lock(ids(two_peaks)[1], HEIGHT, True)
    two_peaks.fit()
    return two_peaks


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.set_peak_shape(ids(s)[1], PeakShape.LORENTZIAN),
        lambda s: s.set_peak_value(ids(s)[1], CENTER, 5.2),
        lambda s: s.set_peak_value(ids(s)[0], FRACTION, 0.9),
        lambda s: s.set_peak_lock(ids(s)[0], CENTER, True),
        lambda s: s.set_peak_lock(ids(s)[1], HEIGHT, False),
        lambda s: s.remove_peak(ids(s)[0]),
    ],
    ids=["shape", "typed center", "typed fraction", "lock", "unlock", "delete"],
)
def test_a_new_shape_value_or_lock_puts_the_fit_out_of_date(fitted, change):
    change(fitted)

    assert fitted.fit_result is None
    assert fitted.fit_out_of_date


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.set_peak_shape(ids(s)[0], PeakShape.VOIGT),
        lambda s: s.set_peak_value(ids(s)[1], CENTER, s.peaks()[1].center),
        lambda s: s.set_peak_value(ids(s)[0], FRACTION, s.peaks()[0].lorentzian_fraction),
        lambda s: s.set_peak_lock(ids(s)[1], HEIGHT, True),
        lambda s: s.set_peak_lock(ids(s)[0], CENTER, False),
    ],
    ids=["same shape", "same center", "same fraction", "locked again", "unlocked again"],
)
def test_choosing_what_is_already_so_keeps_the_fit(fitted, change):
    result = fitted.fit_result

    change(fitted)

    assert fitted.fit_result is result
    assert not fitted.fit_out_of_date
