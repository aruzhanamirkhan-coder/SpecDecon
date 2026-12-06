"""Gaussian peaks placed by the user: their parameters, curves and the data under them."""

import numpy as np
import pytest

from specdecon.core import (
    AnalysisSession,
    AxisUnit,
    InputError,
    InputErrorReason,
    NoSpectrumError,
    SpectrumReadError,
)


@pytest.fixture
def session(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.01 gl"))
    return session


def parameters(session):
    return [(peak.center, peak.height, peak.fwhm) for peak in session.peaks()]


def at(x_values, y_values, x):
    """y at the data point or curve sample whose x is x."""
    index = int(np.argmin(np.abs(x_values - x)))
    assert x_values[index] == pytest.approx(x, abs=1e-12)
    return y_values[index]


def subtract_flat_baseline(session, level=0.05):
    session.set_snap_to_spectrum(False)
    session.add_anchor(2.0, level)
    session.add_anchor(5.0, level)
    session.subtract_baseline()


# Adding, moving, resizing, removing


def test_a_new_peak_has_its_apex_where_it_was_put(session):
    session.add_peak(3.0, 0.2)

    ((center, height, fwhm),) = parameters(session)
    assert (center, height) == (3.0, 0.2)
    # A tenth of the working range: 200-800 nm is 1.5498...6.1992 eV.
    assert fwhm == pytest.approx((6.19920965 - 1.54980241) / 10)


def test_the_starting_width_follows_the_working_range(session):
    session.set_range(2.0, 4.0)

    session.add_peak(3.0, 0.2)

    assert session.peaks()[0].fwhm == pytest.approx(0.2)


def test_peaks_are_listed_in_the_order_they_were_added_and_keep_their_ids(session):
    first = session.add_peak(5.0, 0.4)
    second = session.add_peak(3.0, 0.2)

    session.move_peak(first, 2.5, 0.1)

    assert [peak.id for peak in session.peaks()] == [first, second]
    assert first != second


def test_a_gaussian_is_half_as_high_half_a_width_from_its_center(session):
    session.add_peak(3.0, 0.2)
    (peak,) = session.peaks()

    left, right = peak.half_maximum_points()

    assert peak.apex == (3.0, 0.2)
    assert left == (pytest.approx(3.0 - peak.fwhm / 2), 0.1)
    assert right == (pytest.approx(3.0 + peak.fwhm / 2), 0.1)
    curves = session.peak_curves()
    ((key, y),) = curves.peaks
    assert key == peak.id
    for x_at, y_at in (peak.apex, left, right):
        assert at(curves.x, y, x_at) == pytest.approx(y_at, rel=1e-12)


def test_moving_a_peak_changes_center_and_height_but_not_width(session):
    key = session.add_peak(3.0, 0.2)
    width = session.peaks()[0].fwhm

    session.move_peak(key, 3.5, 0.3)

    assert parameters(session) == [(3.5, 0.3, width)]


@pytest.mark.parametrize("side_x", [3.4, 2.6])
def test_dragging_either_side_sets_the_width_about_the_unmoved_center(session, side_x):
    key = session.add_peak(3.0, 0.2)

    session.resize_peak(key, side_x)

    assert parameters(session) == [(3.0, 0.2, pytest.approx(0.8))]


def test_a_removed_peak_is_gone(session):
    first = session.add_peak(3.0, 0.2)
    second = session.add_peak(4.0, 0.3)

    session.remove_peak(first)

    assert [peak.id for peak in session.peaks()] == [second]


def test_a_peak_cannot_leave_the_data_or_become_upside_down_or_lose_its_width(session):
    key = session.add_peak(99.0, 0.2)
    assert session.peaks()[0].center == pytest.approx(1239.84193 / 200)

    session.move_peak(key, -5.0, -1.0)
    session.resize_peak(key, session.peaks()[0].center)

    ((center, height, fwhm),) = parameters(session)
    assert center == pytest.approx(1239.84193 / 800)
    assert height == 0.0
    # Not narrower than the points furthest apart in the range: 200 and 201 nm.
    assert fwhm == pytest.approx(1239.84193 / 200 - 1239.84193 / 201)


def test_a_peak_added_below_zero_starts_at_the_height_of_the_data(session):
    session.set_axis(AxisUnit.NM)

    session.add_peak(800.0, -0.5)

    # The file's line for 800 nm reads "800,000000	0,049811".
    assert session.peaks()[0].height == 0.049811


@pytest.mark.parametrize("values", [(float("nan"), 0.1), (3.0, float("inf"))])
def test_a_peak_needs_numbers(session, values):
    key = session.add_peak(3.0, 0.2)
    before = session.peaks()

    for operation in (
        lambda: session.add_peak(*values),
        lambda: session.move_peak(key, *values),
        lambda: session.resize_peak(key, float("nan")),
    ):
        with pytest.raises(InputError) as caught:
            operation()
        assert caught.value.reason is InputErrorReason.NOT_A_NUMBER

    assert session.peaks() == before


def test_peaks_need_a_spectrum():
    with pytest.raises(NoSpectrumError):
        AnalysisSession().add_peak(3.0, 0.2)


# The model and the data it is compared with


def test_without_peaks_there_is_no_model(session):
    assert session.peak_curves() is None
    assert session.model_values() is None
    assert session.residual_values() is None


def test_the_model_is_the_sum_of_the_peaks_at_every_data_point(session):
    session.set_axis(AxisUnit.NM)
    first = session.add_peak(300.0, 0.4)
    second = session.add_peak(340.0, 0.2)
    session.resize_peak(first, 320.0)  # width 40 nm
    session.resize_peak(second, 360.0)  # width 40 nm

    model = session.model_values()

    wavelength = session.spectrum.wavelength_nm
    assert model.shape == wavelength.shape
    # At 300 nm: the first apex, plus the second two widths away: 0.2 * 2**-4.
    assert at(wavelength, model, 300.0) == pytest.approx(0.4 + 0.2 / 16)
    assert at(wavelength, model, 320.0) == pytest.approx(0.2 + 0.1)
    curves = session.peak_curves()
    np.testing.assert_allclose(curves.total, sum(y for _, y in curves.peaks))


def test_the_curves_run_in_the_order_of_the_data_and_reach_a_narrow_apex(session):
    key = session.add_peak(3.0001, 0.5)
    session.resize_peak(key, 3.0021)

    curves = session.peak_curves()

    assert np.all(np.diff(curves.x) < 0)  # eV descends, as x_values() does
    assert np.isin(session.x_values(), curves.x).all()
    assert curves.total.max() == pytest.approx(0.5)


def test_the_peaks_describe_the_subtracted_data_once_there_is_a_subtraction(session):
    np.testing.assert_array_equal(session.fit_y_values(), session.y_values())

    subtract_flat_baseline(session)

    np.testing.assert_array_equal(session.fit_y_values(), session.subtraction.subtracted)
    np.testing.assert_allclose(session.fit_y_values(), session.y_values() - 0.05)


def test_the_residual_is_data_minus_sum_over_the_points_a_fit_uses(session):
    subtract_flat_baseline(session)
    session.set_range(2.0, 5.0)
    session.add_peak(3.0, 0.2)

    residual = session.residual_values()

    used = session.fit_mask()
    np.testing.assert_allclose(
        residual[used], (session.y_values() - 0.05 - session.model_values())[used]
    )
    assert np.isnan(residual[~used]).all()


# Which changes keep the peaks (the rule is in the README)


@pytest.fixture
def peaked(session):
    session.add_peak(3.0, 0.2)
    return session


def test_changing_the_fit_axis_removes_the_peaks(peaked):
    peaked.set_axis(AxisUnit.NM)

    assert peaked.peaks() == []


def test_choosing_the_axis_already_in_use_keeps_them(peaked):
    peaked.set_axis(AxisUnit.EV)

    assert len(peaked.peaks()) == 1


def test_a_new_y_formula_removes_the_peaks_and_the_same_one_does_not(peaked):
    peaked.set_y_formula("A")
    assert len(peaked.peaks()) == 1

    peaked.set_y_formula("2*A")

    assert peaked.peaks() == []


def test_another_file_removes_the_peaks_and_a_failed_open_does_not(
    peaked, perkinelmer_file, tmp_path
):
    unrelated = tmp_path / "notes.txt"
    unrelated.write_text("not a spectrum")
    with pytest.raises(SpectrumReadError):
        peaked.load(unrelated)
    assert len(peaked.peaks()) == 1

    peaked.load(perkinelmer_file("Synthetic A 0.05 gl"))

    assert peaked.peaks() == []


def test_the_users_peaks_survive_baseline_range_and_saturation_changes(peaked):
    before = peaked.peaks()

    subtract_flat_baseline(peaked)
    peaked.move_anchor(peaked.anchors()[0].id, 2.1, 0.04)
    peaked.set_range(2.0, 5.0)
    peaked.set_saturation_threshold(3.0)

    assert peaked.peaks() == before
