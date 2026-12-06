"""Saturation: points above the user's threshold are marked and kept out of the fit."""

import numpy as np
import pytest

from specdecon.core import AnalysisSession, AxisUnit, InputError, InputErrorReason, NoSpectrumError
from specdecon.core.units import BUILT_IN_UNITS

# The 12 wavelengths whose lines in "Synthetic A 0.5 gl" read exactly 10,000000.
PLATEAU_NM = [219, 226, 238, 244, 255, 262, 266, 273, 324, 351, 371, 378]


@pytest.fixture
def session(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.5 gl"))
    return session


def marked_nm(session):
    return session.spectrum.wavelength_nm[session.saturated_mask()].tolist()


def test_nothing_is_excluded_until_the_user_sets_a_threshold(session):
    assert session.saturation_threshold is None
    assert not session.saturated_mask().any()
    assert session.fit_mask().all()


@pytest.mark.parametrize("unit", BUILT_IN_UNITS)
def test_the_plateau_at_a_10_is_marked_and_excluded(session, unit):
    session.set_axis(unit)

    session.set_saturation_threshold(9.9)

    assert session.saturation_threshold == 9.9
    assert marked_nm(session) == PLATEAU_NM
    assert session.spectrum.wavelength_nm[~session.fit_mask()].tolist() == PLATEAU_NM


def test_marking_points_changes_and_removes_nothing(session):
    raw = session.spectrum.absorbance.copy()

    session.set_saturation_threshold(9.9)

    np.testing.assert_array_equal(session.spectrum.absorbance, raw)
    np.testing.assert_array_equal(session.y_values(), raw)
    assert len(session.x_values()) == 601
    assert (session.spectrum.absorbance == 10.0).sum() == 12
    assert not session.is_range_set


def test_only_points_above_the_threshold_are_marked(session):
    # The file's highest value is exactly 10, so nothing is above 10.
    session.set_saturation_threshold(10.0)
    assert not session.saturated_mask().any()

    # 190 lines of the file have a value above 4.
    session.set_saturation_threshold(4.0)
    assert session.saturated_mask().sum() == 190


def test_the_threshold_can_be_removed(session):
    session.set_saturation_threshold(9.9)

    session.set_saturation_threshold(None)

    assert session.saturation_threshold is None
    assert session.fit_mask().all()


def test_a_fit_may_use_only_points_both_in_range_and_not_saturated(session):
    session.set_axis(AxisUnit.NM)
    session.set_range(low=250.0, high=360.0)

    session.set_saturation_threshold(9.9)

    excluded_inside = {255, 262, 266, 273, 324, 351}
    usable = session.spectrum.wavelength_nm[session.fit_mask()].tolist()
    assert usable == [float(nm) for nm in range(250, 361) if nm not in excluded_inside]
    # Saturation is a property of the measurement: outside the range it stays marked.
    assert marked_nm(session) == PLATEAU_NM


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_a_threshold_must_be_a_number(session, value):
    session.set_saturation_threshold(9.9)

    with pytest.raises(InputError) as caught:
        session.set_saturation_threshold(value)

    assert caught.value.reason is InputErrorReason.NOT_A_NUMBER
    assert session.saturation_threshold == 9.9


def test_opening_another_file_removes_the_threshold(session, perkinelmer_file):
    session.set_saturation_threshold(9.9)

    session.load(perkinelmer_file("Synthetic A 0.1 gl"))

    assert session.saturation_threshold is None


def test_a_threshold_needs_a_spectrum():
    with pytest.raises(NoSpectrumError):
        AnalysisSession().set_saturation_threshold(9.9)
    with pytest.raises(NoSpectrumError):
        AnalysisSession().saturated_mask()
