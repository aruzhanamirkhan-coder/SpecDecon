"""Energy (eV) is the primary axis; wavelength (nm) is the alternative."""

import numpy as np
import pytest

from specdecon.core import AnalysisSession, AxisUnit, NoSpectrumError, ev_to_nm, nm_to_ev
from specdecon.core.units import EV_SCALE, NM_SCALE, companion_labels, companion_values, convert


@pytest.fixture
def session(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.01 gl"))
    return session


@pytest.mark.parametrize(
    ("wavelength_nm", "energy_ev"),
    [(1239.84193, 1.0), (200.0, 6.19920965), (400.0, 3.099604825), (800.0, 1.5498024125)],
)
def test_conversion_uses_e_equals_1239_84193_over_wavelength(wavelength_nm, energy_ev):
    assert nm_to_ev(wavelength_nm) == pytest.approx(energy_ev, rel=1e-15)
    assert ev_to_nm(energy_ev) == pytest.approx(wavelength_nm, rel=1e-15)


def test_conversion_round_trips_to_the_last_bit_of_double_precision():
    wavelength = np.linspace(190.0, 1100.0, 100_001)

    # A bit-exact round trip is impossible with two floating-point divisions, but over
    # this range the result is never further than one unit in the last place.
    np.testing.assert_array_max_ulp(ev_to_nm(nm_to_ev(wavelength)), wavelength, maxulp=1)
    energy = nm_to_ev(wavelength)
    np.testing.assert_array_max_ulp(nm_to_ev(ev_to_nm(energy)), energy, maxulp=1)


def test_the_default_axis_is_energy(session):
    assert session.axis is AxisUnit.EV
    assert session.secondary_axis is AxisUnit.NM
    np.testing.assert_array_equal(session.x_values(), 1239.84193 / session.spectrum.wavelength_nm)


def test_switching_to_nm_swaps_the_secondary_axis(session):
    session.set_axis(AxisUnit.NM)

    assert session.axis is AxisUnit.NM
    assert session.secondary_axis is AxisUnit.EV
    np.testing.assert_array_equal(session.x_values(), session.spectrum.wavelength_nm)


def test_switching_axes_repeatedly_returns_exactly_the_same_values(session):
    energy_before = session.x_values().copy()

    for _ in range(10):
        session.set_axis(AxisUnit.NM)
        nm = session.x_values()
        session.set_axis(AxisUnit.EV)

    # Bit-for-bit: the axis is always derived from the raw nm data, so nothing drifts.
    np.testing.assert_array_equal(nm, np.arange(200.0, 801.0))
    np.testing.assert_array_equal(session.x_values(), energy_before)


def test_y_values_stay_paired_with_x_values_on_both_axes(session):
    for unit, x_at_800_nm in [(AxisUnit.EV, 1239.84193 / 800.0), (AxisUnit.NM, 800.0)]:
        session.set_axis(unit)
        assert session.y_values()[session.x_values() == x_at_800_nm] == [0.049811]


def test_the_chosen_axis_survives_opening_another_file(session, perkinelmer_file):
    session.set_axis(AxisUnit.NM)

    session.load(perkinelmer_file("Synthetic A 0.05 gl"))

    assert session.axis is AxisUnit.NM


def test_data_cannot_be_requested_before_a_spectrum_is_open():
    with pytest.raises(NoSpectrumError):
        AnalysisSession().x_values()
    with pytest.raises(NoSpectrumError):
        AnalysisSession().y_values()


# The ticks of the other unit, as drawn on screen and in the exported figure


def test_a_tick_of_the_other_unit_says_what_its_place_is_in_that_unit():
    # 300 nm and 2.5 eV, as places on the axis of the other unit. Converting there and
    # back leaves 299.99999999999994, which must not show.
    positions = [1239.84193 / 300, 1239.84193 / 2.5]

    assert companion_values(positions[:1], EV_SCALE, NM_SCALE) == [300.0]
    assert companion_values(positions[1:], NM_SCALE, EV_SCALE) == [2.5]
    assert companion_labels(positions[:1], EV_SCALE, NM_SCALE) == ["300"]
    assert companion_labels(positions[1:], NM_SCALE, EV_SCALE) == ["2.5"]


def test_converting_takes_arrays_and_has_no_value_at_zero():
    # An axis can be zoomed past zero, where there is no wavelength or energy.
    np.testing.assert_array_equal(
        convert(np.array([1.0, 1239.84193, 0.0, -2.0]), EV_SCALE, NM_SCALE),
        [1239.84193, 1.0, np.nan, np.nan],
    )
    assert companion_labels([0.0], EV_SCALE, NM_SCALE) == [""]
