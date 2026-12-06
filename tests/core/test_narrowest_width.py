"""The narrowest a peak can be: the widest point spacing inside the working range.

On the energy axis a PerkinElmer file (a point every nm) has points about 16 times
further apart at 6.2 eV than at 1.55 eV, so the closest spacing of the whole spectrum
would let a peak collapse onto a single point further to the UV without a warning.
"""

import numpy as np
import pytest

from specdecon.core import (
    AnalysisSession,
    AxisUnit,
    FitWarningReason,
    InputError,
    InputErrorReason,
    PeakParameter,
    PeakShape,
)

FWHM = PeakParameter.FWHM
EV_NM = 1239.84193
ENERGY = EV_NM / np.arange(800.0, 199.0, -1.0)
# Inside 2.2-5 eV the points are furthest apart at the top: between 248 and 249 nm.
WIDEST_2_2_TO_5 = EV_NM / 248 - EV_NM / 249  # 0.020078 eV
WIDEST_OF_ALL = EV_NM / 200 - EV_NM / 201  # 0.030842 eV


def local_spacing(session, center):
    """The distance between the two data points on either side of center."""
    x = np.sort(session.x_values())
    above = int(np.clip(np.searchsorted(x, center), 1, len(x) - 1))
    return x[above] - x[above - 1]


def assert_no_peak_is_too_narrow_unwarned(session):
    warned = {
        w.peak_id for w in session.fit_result.warnings
        if w.reason is FitWarningReason.FWHM_AT_MINIMUM
    }
    for peak in session.peaks():
        assert peak.fwhm >= local_spacing(session, peak.center) or peak.id in warned, peak


def analysed_saturated_spectrum(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.5 gl"))
    session.set_saturation_threshold(9.9)
    session.set_range(2.2, 5.0)
    session.set_y_formula("A*E")
    for x in (2.25, 4.95):
        session.add_anchor(x, 0)
    session.subtract_baseline()
    keys = [session.add_peak(center, 0) for center in (2.7, 3.05, 3.95)]
    session.set_peak_shape(keys[2], PeakShape.VOIGT)
    session.set_peak_lock(keys[0], PeakParameter.CENTER, True)
    return session


def test_no_fitted_peak_is_narrower_than_the_points_around_it_without_a_warning(
    perkinelmer_file,
):
    # The case that found the bug: a Voigt ended far narrower than the points around it.
    session = analysed_saturated_spectrum(perkinelmer_file)

    session.fit()

    assert_no_peak_is_too_narrow_unwarned(session)


def test_a_peak_that_collapses_onto_one_uv_point_ends_at_the_limit_and_says_so(synthetic):
    wide = 0.6 * np.exp(-4 * np.log(2) * ((ENERGY - 3.0) / 0.5) ** 2)
    spike_at = len(ENERGY) - 40  # 239 nm, 5.19 eV: points 0.022 eV apart
    wide[spike_at] += 0.5
    session = synthetic(wide)
    session.add_peak(3.0, 0.6)
    spike = session.add_peak(float(ENERGY[spike_at]), 0.4)
    session.resize_peak(spike, float(ENERGY[spike_at]) + 0.03)

    session.fit()

    assert session.peaks()[1].fwhm == pytest.approx(WIDEST_OF_ALL, rel=0.01)
    assert (spike, FitWarningReason.FWHM_AT_MINIMUM) in {
        (w.peak_id, w.reason) for w in session.fit_result.warnings
    }
    assert_no_peak_is_too_narrow_unwarned(session)


@pytest.mark.parametrize(
    ("bounds", "narrowest"),
    [((None, None), WIDEST_OF_ALL), ((2.2, 5.0), WIDEST_2_2_TO_5)],
    ids=["whole spectrum", "2.2-5 eV"],
)
def test_typing_and_dragging_stop_at_the_widest_spacing_in_the_working_range(
    synthetic, bounds, narrowest
):
    session = synthetic(np.ones_like(ENERGY))
    session.set_range(*bounds)
    key = session.add_peak(3.0, 0.5)

    with pytest.raises(InputError) as caught:
        session.set_peak_value(key, FWHM, 0.99 * narrowest)
    session.resize_peak(key, 3.0)  # a side handle dragged onto the center

    assert caught.value.reason is InputErrorReason.FWHM_TOO_SMALL
    assert float(caught.value.details["low"]) == pytest.approx(narrowest, rel=1e-5)
    assert session.peaks()[0].fwhm == pytest.approx(narrowest, rel=1e-9)


def test_on_the_wavelength_axis_the_narrowest_width_is_the_step_of_the_file(synthetic):
    session = synthetic(np.ones_like(ENERGY), axis=AxisUnit.NM)
    key = session.add_peak(450.0, 0.5)

    session.resize_peak(key, 450.0)

    assert session.peaks()[0].fwhm == pytest.approx(1.0)
