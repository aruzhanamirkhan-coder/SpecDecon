"""The working range: chosen by the user, never preset, and never a change to the data."""

import numpy as np
import pytest

from specdecon.core import AnalysisSession, AxisUnit, InputError, InputErrorReason, NoSpectrumError
from specdecon.core.units import BUILT_IN_UNITS


@pytest.fixture
def session(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.01 gl"))
    return session


def wavelengths_in_range(session):
    return session.spectrum.wavelength_nm[session.range_mask()].tolist()


def whole_nm(first, last):
    """The file has one point per nm."""
    return [float(nm) for nm in range(first, last + 1)]


def test_a_freshly_opened_spectrum_is_not_trimmed(session):
    assert not session.is_range_set
    assert session.range_mask().all()
    assert session.fit_mask().sum() == 601
    assert len(session.x_values()) == len(session.y_values()) == 601
    # 1239.84193 / 800 and 1239.84193 / 200
    assert session.range_bounds() == pytest.approx((1.5498024125, 6.19920965))

    session.set_axis(AxisUnit.NM)

    assert session.range_bounds() == (200.0, 800.0)


def test_bounds_typed_in_nm_include_the_points_on_the_bounds(session):
    session.set_axis(AxisUnit.NM)

    session.set_range(low=250.0, high=500.0)

    assert session.is_range_set
    assert session.range_bounds() == (250.0, 500.0)
    assert wavelengths_in_range(session) == whole_nm(250, 500)


def test_bounds_typed_in_ev_select_the_matching_wavelengths(session):
    session.set_range(low=2.0, high=4.0)

    assert session.range_bounds() == (2.0, 4.0)
    # 2 eV is 619.92 nm and 4 eV is 309.96 nm.
    assert wavelengths_in_range(session) == whole_nm(310, 619)


def test_the_range_is_trimmed_only_in_the_selection_not_in_the_data(session):
    raw = session.spectrum.absorbance.copy()

    session.set_range(low=2.0, high=4.0)

    assert len(session.x_values()) == len(session.y_values()) == 601
    np.testing.assert_array_equal(session.spectrum.absorbance, raw)


def test_switching_axes_shows_the_same_range_in_the_other_unit(session):
    session.set_range(low=2.0, high=4.0)

    session.set_axis(AxisUnit.NM)

    # The lower energy is the longer wavelength, so the bounds change places.
    assert session.range_bounds() == pytest.approx((309.9604825, 619.920965))
    assert wavelengths_in_range(session) == whole_nm(310, 619)


def test_switching_axes_repeatedly_does_not_move_the_range(session):
    session.set_range(low=2.0, high=4.0)

    for _ in range(20):
        session.set_axis(AxisUnit.NM)
        session.set_axis(AxisUnit.EV)

    assert session.range_bounds() == (2.0, 4.0)


@pytest.mark.parametrize("first_nm", [201, 229, 333, 400, 477])
def test_a_bound_lying_exactly_on_a_point_keeps_it_on_both_axes(session, first_nm):
    session.set_axis(AxisUnit.NM)
    session.set_range(low=float(first_nm), high=700.0)

    session.set_axis(AxisUnit.EV)
    assert wavelengths_in_range(session) == whole_nm(first_nm, 700)

    # Editing the other bound in the other unit must not disturb this one.
    session.set_range(low=2.0)
    assert wavelengths_in_range(session) == whole_nm(first_nm, 619)


@pytest.mark.parametrize("unit", BUILT_IN_UNITS)
def test_one_bound_can_be_changed_while_the_other_stays_exactly(session, unit):
    session.set_axis(unit)
    low, high = {
        AxisUnit.EV: (2.0, 4.0), AxisUnit.NM: (300.0, 500.0), AxisUnit.CM1: (20000.0, 33000.0)
    }[unit]
    session.set_range(low=low, high=high)

    session.set_range(high=high - 0.5)

    assert session.range_bounds() == (low, high - 0.5)


def test_a_bound_set_on_one_side_only_leaves_the_other_side_untrimmed(session):
    session.set_axis(AxisUnit.NM)

    session.set_range(low=300.0)

    assert wavelengths_in_range(session) == whole_nm(300, 800)


@pytest.mark.parametrize("unit", BUILT_IN_UNITS)
def test_bounds_beyond_the_data_stop_at_its_ends(session, unit):
    session.set_axis(unit)
    full = session.range_bounds()

    session.set_range(low=0.0, high=100_000.0)

    assert not session.is_range_set
    assert session.range_bounds() == full
    assert session.range_mask().all()


def test_the_full_data_can_be_taken_back(session):
    session.set_range(low=2.0, high=4.0)

    session.reset_range()

    assert not session.is_range_set
    assert session.range_mask().all()


@pytest.mark.parametrize(
    ("bounds", "reason"),
    [
        ({"low": 4.0, "high": 2.0}, InputErrorReason.RANGE_ORDER),
        ({"low": 3.0, "high": 3.0}, InputErrorReason.RANGE_ORDER),
        ({"low": 5.0}, InputErrorReason.RANGE_ORDER),
        ({"low": 100.0, "high": 200.0}, InputErrorReason.RANGE_TOO_FEW_POINTS),
        ({"low": float("nan")}, InputErrorReason.NOT_A_NUMBER),
        ({"high": float("inf")}, InputErrorReason.NOT_A_NUMBER),
    ],
)
def test_an_impossible_range_is_refused_and_the_old_one_kept(session, bounds, reason):
    session.set_range(low=2.0, high=4.0)

    with pytest.raises(InputError) as caught:
        session.set_range(**bounds)

    assert caught.value.reason is reason
    assert session.range_bounds() == (2.0, 4.0)


def test_a_range_without_two_data_points_is_refused(session):
    session.set_axis(AxisUnit.NM)

    with pytest.raises(InputError) as caught:
        session.set_range(low=300.2, high=301.8)

    assert caught.value.reason is InputErrorReason.RANGE_TOO_FEW_POINTS
    assert not session.is_range_set


def test_opening_another_file_starts_untrimmed_again(session, perkinelmer_file):
    session.set_range(low=2.0, high=4.0)

    session.load(perkinelmer_file("Synthetic A 0.05 gl"))

    assert not session.is_range_set
    assert session.range_mask().all()


def test_a_failed_load_keeps_the_range(session, tmp_path):
    session.set_range(low=2.0, high=4.0)
    unrelated = tmp_path / "notes.txt"
    unrelated.write_text("not a spectrum")

    with pytest.raises(Exception):
        session.load(unrelated)

    assert session.range_bounds() == (2.0, 4.0)


@pytest.mark.parametrize("operation", ["range_bounds", "range_mask", "fit_mask"])
def test_a_range_needs_a_spectrum(operation):
    with pytest.raises(NoSpectrumError):
        getattr(AnalysisSession(), operation)()


def test_a_range_cannot_be_set_before_a_spectrum_is_open():
    with pytest.raises(NoSpectrumError):
        AnalysisSession().set_range(low=2.0, high=4.0)
