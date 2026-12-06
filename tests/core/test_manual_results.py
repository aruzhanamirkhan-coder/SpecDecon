"""Results of peaks placed by hand, without a fit (or after they were edited since one)."""

import math

import numpy as np
import pytest

from specdecon.core import AnalysisSession, AxisUnit, Basis, PeakParameter, PeakShape

SPECTRUM = "Synthetic A 0.1 gl"
HC = 1239.84193  # eV·nm
# The area of a peak of height 1 and FWHM 1, from the textbook integrals.
GAUSSIAN_AREA = math.sqrt(math.pi / (4 * math.log(2)))
LORENTZIAN_AREA = math.pi / 2


@pytest.fixture
def manual(perkinelmer_file):
    """A made-up spectrum with a Gaussian and a Lorentzian typed in, never fitted."""
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_range(2.0, 5.0)
    typed = [(PeakShape.GAUSSIAN, 3.0, 1.2, 0.5), (PeakShape.LORENTZIAN, 4.0, 0.8, 0.4)]
    for shape, center, height, width in typed:
        key = session.add_peak(center, height)
        session.set_peak_shape(key, shape)
        for parameter, value in (("center", center), ("height", height), ("fwhm", width)):
            session.set_peak_value(key, PeakParameter(parameter), value)
    return session


def by_hand(x):
    """The sum of the two peaks of `manual`, written out from the textbook shapes."""
    gaussian = 1.2 * np.exp(-4 * math.log(2) * (x - 3.0) ** 2 / 0.5**2)
    lorentzian = 0.8 / (1 + 4 * (x - 4.0) ** 2 / 0.4**2)
    return gaussian + lorentzian


def quantities(peak):
    found = [peak.center_ev, peak.center_nm, peak.height, peak.fwhm_ev, peak.fwhm_nm]
    return [*found, peak.area, peak.area_percent]


def test_there_are_no_results_or_formulas_without_peaks(perkinelmer_file):
    session = AnalysisSession()
    assert session.results() is None and session.formulas() is None
    session.load(perkinelmer_file(SPECTRUM))
    assert session.results() is None and session.formulas() is None

    key = session.add_peak(3.0, 1.2)
    assert session.results() is not None and session.formulas() is not None

    session.remove_peak(key)
    assert session.results() is None and session.formulas() is None


def test_peaks_placed_by_hand_have_results_marked_as_manual(manual):
    results = manual.results()

    assert results.manual
    assert manual.fit_results() is None
    first, second = results.peaks
    assert (first.number, first.shape) == (1, PeakShape.GAUSSIAN)
    assert (second.number, second.shape) == (2, PeakShape.LORENTZIAN)
    assert first.center_ev.value == 3.0
    assert first.center_nm.value == pytest.approx(HC / 3.0)
    assert first.height.value == 1.2
    assert first.fwhm_ev.value == 0.5
    assert first.fwhm_nm.value == pytest.approx(HC / 2.75 - HC / 3.25)
    areas = [1.2 * 0.5 * GAUSSIAN_AREA, 0.8 * 0.4 * LORENTZIAN_AREA]
    assert [peak.area.value for peak in results.peaks] == pytest.approx(areas)
    assert results.total_area == pytest.approx(sum(areas))
    assert [peak.area_percent.value for peak in results.peaks] == pytest.approx(
        [100 * area / sum(areas) for area in areas]
    )


def test_manual_peaks_have_no_uncertainties_and_each_number_says_why(manual):
    manual.set_peak_lock(manual.peaks()[0].id, PeakParameter.FWHM, True)  # only about Fit

    for peak in manual.results().peaks:
        for quantity in quantities(peak):
            assert (quantity.error, quantity.basis, quantity.held) == (None, Basis.MANUAL, ())


def test_the_statistics_compare_the_manual_peaks_with_the_points_a_fit_would_use(manual):
    used = manual.fit_mask()
    x, y = manual.x_values()[used], manual.y_values()[used]
    rss = np.sum((y - by_hand(x)) ** 2)
    tss = np.sum((y - y.mean()) ** 2)
    n, p = len(y), 6  # two peaks with a center, a height and a width each

    statistics = manual.results().statistics

    assert statistics.r_squared == pytest.approx(1 - rss / tss)
    assert statistics.adjusted_r_squared == pytest.approx(1 - (rss / (n - p)) / (tss / (n - 1)))
    assert statistics.reduced_chi_squared == pytest.approx(rss / (n - p))
    assert (statistics.point_count, statistics.free_parameter_count) == (n, p)
    assert statistics.x_range == (x.min(), x.max())
    assert x.min() >= 2.0 and x.max() <= 5.0


def test_the_statistics_follow_the_range_the_threshold_and_the_baseline(manual):
    def r_squared_by_hand():
        used = manual.fit_mask()
        x, y = manual.x_values()[used], manual.fit_y_values()[used]
        return 1 - np.sum((y - by_hand(x)) ** 2) / np.sum((y - y.mean()) ** 2), len(y)

    seen = {manual.results().statistics.r_squared}
    for change in (
        lambda: manual.set_range(2.5, 4.5),
        lambda: manual.set_saturation_threshold(1.1),
        lambda: [manual.add_anchor(nm_energy, 0.0) for nm_energy in (HC / 800, HC / 600)],
        lambda: manual.subtract_baseline(),
    ):
        change()
        r_squared, count = r_squared_by_hand()
        statistics = manual.results().statistics
        assert statistics.r_squared == pytest.approx(r_squared)
        assert statistics.point_count == count
        seen.add(statistics.r_squared)
    assert len(seen) == 4  # the anchors alone change nothing until Subtract


def test_a_locked_value_does_not_count_as_a_parameter(manual):
    first = manual.peaks()[0].id
    manual.set_peak_lock(first, PeakParameter.CENTER, True)

    assert manual.results().statistics.free_parameter_count == 5


def test_the_same_peaks_have_the_same_numbers_fitted_or_manual(manual):
    manual.fit()
    fitted = manual.results()
    assert not fitted.manual and fitted == manual.fit_results()
    assert fitted.peaks[0].center_ev.error > 0

    # Typing the same range again changes nothing; a bound moved and moved back
    # retires the fit but leaves the same peaks and the same points.
    manual.set_range(2.0, 4.9)
    manual.set_range(2.0, 5.0)

    again = manual.results()
    assert again.manual and manual.fit_result is None
    assert again.statistics.r_squared == pytest.approx(fitted.statistics.r_squared)
    assert again.statistics.adjusted_r_squared == pytest.approx(
        fitted.statistics.adjusted_r_squared
    )
    assert again.statistics.reduced_chi_squared == pytest.approx(
        fitted.statistics.reduced_chi_squared
    )
    for before, after in zip(fitted.peaks, again.peaks):
        assert [q.value for q in quantities(after)] == [q.value for q in quantities(before)]


def test_editing_a_fitted_peak_gives_manual_results_of_the_current_peaks(manual):
    manual.fit()
    first = manual.peaks()[0].id
    manual.set_peak_value(first, PeakParameter.CENTER, 3.25)

    results = manual.results()

    assert manual.fit_out_of_date
    assert results.manual and manual.fit_results() is None
    assert results.peaks[0].center_ev.value == 3.25  # never the stale fit's
    assert results.peaks[0].center_ev.error is None
    assert "3.25" in manual.formulas().peaks[0].text

    manual.fit()

    refitted = manual.results()
    assert not refitted.manual
    assert all(peak.height.basis is Basis.FIT for peak in refitted.peaks)
    assert all(peak.height.error > 0 for peak in refitted.peaks)


def test_the_manual_formulas_are_those_of_the_current_peaks(manual):
    formulas = manual.formulas()

    assert [e.shape for e in formulas.peaks] == [PeakShape.GAUSSIAN, PeakShape.LORENTZIAN]
    assert "1.2" in formulas.peaks[0].text and "0.8" in formulas.peaks[1].text


def test_manual_results_in_nm_convert_to_ev(perkinelmer_file):
    session = AnalysisSession()
    session.set_axis(AxisUnit.NM)
    session.load(perkinelmer_file(SPECTRUM))
    key = session.add_peak(400.0, 1.0)
    session.set_peak_value(key, PeakParameter.FWHM, 80.0)

    results = session.results()

    (peak,) = results.peaks
    assert results.unit is AxisUnit.NM
    assert (peak.center_nm.value, peak.fwhm_nm.value) == (400.0, 80.0)
    assert peak.center_ev.value == pytest.approx(HC / 400)
    assert peak.fwhm_ev.value == pytest.approx(HC / 360 - HC / 440)
    assert peak.area.value == pytest.approx(80.0 * GAUSSIAN_AREA)
    # A single peak is the whole area, by definition.
    assert (peak.area_percent.value, peak.area_percent.basis) == (100.0, Basis.EXACT)


def test_statistics_without_enough_points_have_no_value(manual):
    manual.set_saturation_threshold(-100.0)  # no point is left for a fit

    results = manual.results()

    statistics = results.statistics
    assert statistics.point_count == 0 and statistics.x_range is None
    assert math.isnan(statistics.r_squared)
    assert math.isnan(statistics.adjusted_r_squared)
    assert math.isnan(statistics.reduced_chi_squared)
    assert results.peaks[0].center_ev.value == 3.0


def test_fewer_points_than_parameters_leave_r_squared_only(manual):
    x = np.sort(manual.x_values())
    first = int(np.searchsorted(x, 3.0))
    manual.set_range(x[first], x[first + 3])  # four points, six parameters

    statistics = manual.results().statistics

    assert statistics.point_count == 4
    assert math.isfinite(statistics.r_squared)
    assert math.isnan(statistics.adjusted_r_squared)
    assert math.isnan(statistics.reduced_chi_squared)


def test_a_height_too_large_to_calculate_with_does_not_crash_the_results(manual):
    manual.set_peak_value(manual.peaks()[0].id, PeakParameter.HEIGHT, 1.7e308)
    manual.set_peak_value(manual.peaks()[0].id, PeakParameter.FWHM, 3.0)

    results = manual.results()

    assert results.peaks[0].area.basis is Basis.UNDEFINED
    assert {peak.area_percent.basis for peak in results.peaks} == {Basis.UNDEFINED}
