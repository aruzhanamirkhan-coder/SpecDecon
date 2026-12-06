"""Peak suggestions from the smoothed second derivative of the data being fitted."""

import numpy as np
import pytest

from specdecon.core import (
    EV_NM,
    Action,
    AnalysisSession,
    AxisUnit,
    BaselineInterpolation,
    InputError,
    InputErrorReason,
    NoSpectrumError,
    PeakParameter,
    PeakShape,
)

WAVELENGTH = np.arange(800.0, 199.0, -1.0)  # that of the `synthetic` fixture
ENERGY = EV_NM / WAVELENGTH
# (center in eV, height, FWHM in eV). The second one is only a shoulder of the first.
BANDS = ((2.80, 0.30, 0.50), (3.25, 0.10, 0.40), (4.30, 0.25, 0.40), (4.90, 0.18, 0.50))
NOISE = 2e-4  # in A; the made-up spectra scatter by 0.5e-4 to 5e-4 where A is below 1
# How close a suggestion comes to a true center of these bands. Where bands overlap,
# the second derivative's minimum is not exactly at the center.
TOLERANCE_EV = 0.07


def sum_of_bands(x, bands=BANDS):
    return sum(h * np.exp(-4 * np.log(2) * ((x - c) / w) ** 2) for c, h, w in bands)


def noisy(clean, seed=0):
    return clean + np.random.default_rng(seed).normal(0.0, NOISE, len(clean))


def centres(suggestions):
    return sorted(suggestion.center for suggestion in suggestions.peaks)


def test_the_shoulder_of_the_synthetic_spectrum_is_not_a_maximum():
    energy = np.linspace(3.0, 3.5, 501)

    assert np.all(np.diff(sum_of_bands(energy)) < 0)  # only falling past 3.25 eV


@pytest.mark.parametrize("seed", range(10))
def test_finds_the_true_centres_of_overlapping_bands_with_noise(synthetic, seed):
    session = synthetic(noisy(sum_of_bands(ENERGY), seed))

    found = centres(session.suggest_peaks())

    assert found == pytest.approx([center for center, _, _ in BANDS], abs=TOLERANCE_EV)


@pytest.mark.parametrize("seed", range(20))
def test_noise_on_a_sloping_line_gives_no_suggestions(synthetic, seed):
    session = synthetic(noisy(0.05 + 0.04 * ENERGY, seed))

    assert session.suggest_peaks().peaks == ()


@pytest.mark.parametrize("seed", range(20))
def test_noise_with_nothing_far_above_it_gives_no_suggestions(synthetic, seed):
    # With no band to compare with, only the noise threshold can tell.
    session = synthetic(noisy(np.full(len(WAVELENGTH), 10 * NOISE), seed))

    assert session.suggest_peaks().peaks == ()


def test_a_spectrum_of_zeros_gives_no_suggestions(synthetic):
    session = synthetic(np.zeros(len(WAVELENGTH)))

    assert session.suggest_peaks().peaks == ()


# The made-up spectra of tests/fixtures: bands at 402, 338, 272 and 241 nm, as carbon
# dots absorb. At 0.2 and 0.5 g/L the instrument saturates, which is another matter.


def spectrum_session(perkinelmer_file, name, subtracted):
    session = AnalysisSession()
    session.load(perkinelmer_file(name))
    if subtracted:  # anchors as one would place them: none under the bands, line between them
        session.set_baseline_interpolation(BaselineInterpolation.LINE)
        for wavelength in (800, 670, 568, 542, 302, 212, 206, 203, 200):
            session.add_anchor(EV_NM / wavelength, 0.0)  # snaps onto the spectrum
        session.subtract_baseline()
    return session


@pytest.mark.parametrize("subtracted", [False, True])
@pytest.mark.parametrize(
    "name",
    [
        "Synthetic A 0.01 gl",
        "Synthetic A 0.02 gl",
        "Synthetic A 0.05 gl",
        "Synthetic A 0.1 gl",
        "Synthetic B 0.05 gl",
    ],
)
def test_made_up_spectra_give_a_few_suggestions_at_the_default_smoothing(
    perkinelmer_file, name, subtracted
):
    session = spectrum_session(perkinelmer_file, name, subtracted)

    found = session.suggest_peaks()

    assert found.window == 15
    assert 3 <= len(found.peaks) <= 5  # not dozens of noise and instrument ripples
    wavelengths = sorted(EV_NM / peak.center for peak in found.peaks)
    for band in (272, 338, 402):  # the three that every one of these spectra shows
        assert min(abs(wavelength - band) for wavelength in wavelengths) <= 8


@pytest.mark.parametrize("window", [11, 13, 17, 21])
def test_nearby_windows_find_the_same_bands_in_a_spectrum(perkinelmer_file, window):
    session = spectrum_session(perkinelmer_file, "Synthetic A 0.02 gl", subtracted=True)
    at_default = sorted(EV_NM / peak.center for peak in session.suggest_peaks().peaks)

    found = sorted(EV_NM / peak.center for peak in session.suggest_peaks(window).peaks)

    assert found == pytest.approx(at_default, abs=3)  # nm


@pytest.mark.parametrize("axis", [AxisUnit.NM, AxisUnit.CM1])
def test_suggestions_are_made_on_whichever_axis_is_the_fit_axis(perkinelmer_file, axis):
    session = spectrum_session(perkinelmer_file, "Synthetic A 0.05 gl", subtracted=True)
    session.set_axis(axis)

    found = session.suggest_peaks()

    to_nm = (lambda x: x) if axis is AxisUnit.NM else (lambda x: 1e7 / x)
    wavelengths = [to_nm(peak.center) for peak in found.peaks]
    assert 3 <= len(wavelengths) <= 5
    for band in (272, 338, 402):
        assert min(abs(wavelength - band) for wavelength in wavelengths) <= 15


# The smoothing


@pytest.mark.parametrize(("step_nm", "window"), [(1.0, 15), (0.5, 31), (2.0, 7), (10.0, 5)])
def test_the_default_window_follows_the_point_spacing(tmp_path, step_nm, window):
    wavelength = np.arange(200.0, 800.0 + step_nm / 2, step_nm)
    path = tmp_path / "spectrum.txt"
    path.write_text("".join(f"{x}\t0.5\n" for x in wavelength), encoding="ascii")
    session = AnalysisSession()
    session.load(path)

    assert session.default_suggestion_window() == window
    assert session.suggest_peaks().window == window


def test_a_larger_window_gives_fewer_suggestions(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))

    counts = [len(session.suggest_peaks(window).peaks) for window in (15, 41, 101)]

    assert counts[0] == 4
    assert counts == sorted(counts, reverse=True)
    assert counts[-1] < counts[0]


@pytest.mark.parametrize("window", [3, 4, 14, 0, -15])
def test_a_window_that_cannot_be_used_is_refused(synthetic, window):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    before = session.suggest_peaks()

    with pytest.raises(InputError) as refused:
        session.suggest_peaks(window)

    assert refused.value.reason is InputErrorReason.SUGGESTION_WINDOW_NOT_ALLOWED
    assert session.peak_suggestions == before


def test_a_window_wider_than_the_data_gives_no_suggestions(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))

    assert session.suggest_peaks(603).peaks == ()


def test_there_is_nothing_to_suggest_without_a_spectrum():
    with pytest.raises(NoSpectrumError):
        AnalysisSession().suggest_peaks()


# Which data are looked at


def test_only_the_working_range_is_looked_at_and_centres_stay_inside_it(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    session.set_range(2.2, 4.6)  # the band at 4.9 eV is outside

    found = centres(session.suggest_peaks())

    assert found == pytest.approx([2.80, 3.25, 4.30], abs=TOLERANCE_EV)
    assert all(2.2 < centre < 4.6 for centre in found)


def test_a_band_rising_beyond_the_data_is_not_suggested(synthetic):
    # The flank of a strong band at 6.8 eV: the data end at 6.2 eV. Whether to describe it
    # with an edge band is the user's choice.
    session = synthetic(noisy(sum_of_bands(ENERGY, (*BANDS, (6.8, 1.0, 1.2)))))

    suggestions = session.suggest_peaks()

    x = session.x_values()
    assert all(x.min() < peak.center < x.max() for peak in suggestions.peaks)
    assert centres(suggestions) == pytest.approx([2.80, 3.25, 4.30, 4.90], abs=0.1)


def test_saturated_points_are_not_looked_at(synthetic):
    clean = sum_of_bands(ENERGY)
    flattened = np.where(np.abs(ENERGY - 4.30) < 0.15, 10.0, noisy(clean))
    session = synthetic(flattened)
    session.set_saturation_threshold(3.0)

    found = centres(session.suggest_peaks())

    assert found == pytest.approx([2.80, 3.25, 4.90], abs=TOLERANCE_EV)


def test_the_subtracted_spectrum_is_looked_at_once_there_is_one(synthetic):
    # A step of 0.1 A under everything, taken away by the baseline: the heights are
    # those of the bands alone.
    session = synthetic(noisy(0.1 + sum_of_bands(ENERGY)))
    for energy in (1.6, 2.0):
        session.add_anchor(energy, 0.0)
    session.subtract_baseline()

    heights = [peak.height for peak in sorted(session.suggest_peaks().peaks, key=lambda p: p.center)]

    expected = sum_of_bands(np.array(centres(session.peak_suggestions)))
    assert heights == pytest.approx(expected, abs=0.01)


# Nothing is added without being asked


def test_suggesting_changes_nothing_of_the_work(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    saved = session.project_data()

    session.suggest_peaks()

    assert session.peaks() == []
    assert session.undo_action is None
    assert not session.has_unsaved_changes
    assert session.project_data() == saved


def test_accepting_adds_a_peak_at_the_centre_with_the_data_height_there(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    suggestion = max(session.suggest_peaks().peaks, key=lambda p: p.center)

    key = session.accept_suggestion(suggestion.number)

    (peak,) = session.peaks()
    assert peak.id == key
    assert peak.center == suggestion.center
    data_there = session.fit_y_values()[session.x_values() == suggestion.center]
    assert peak.height == suggestion.height == data_there[0]
    assert peak.shape is PeakShape.GAUSSIAN
    assert peak.edge is None


def test_an_accepted_peak_gets_the_width_every_new_peak_gets(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    suggestion = session.suggest_peaks().peaks[0]
    by_hand = session.add_peak(3.0, 0.1)
    width = session.peaks()[0].fwhm
    session.remove_peak(by_hand)

    session.accept_suggestion(suggestion.number)

    assert session.peaks()[0].fwhm == width


def test_in_a_narrow_range_an_accepted_peak_is_not_narrower_than_allowed(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY, ((5.80, 0.5, 0.12),))))
    session.set_range(5.68, 5.92)  # a tenth of it is less than the spacing of the points
    (suggestion,) = session.suggest_peaks(5).peaks

    session.accept_suggestion(suggestion.number)

    inside = session.x_values()[session.range_mask()]
    low, high = session.range_bounds()
    widest_spacing = np.abs(np.diff(inside)).max()
    assert (high - low) / 10 < widest_spacing
    assert session.peaks()[0].fwhm == widest_spacing


def test_an_accepted_suggestion_leaves_the_list_and_the_others_stay(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    first, second, *others = session.suggest_peaks().peaks

    session.accept_suggestion(second.number)

    assert session.peak_suggestions.peaks == (first, *others)


def test_each_accepted_suggestion_is_one_undo_step_and_can_be_redone(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    first, second, *_ = session.suggest_peaks().peaks
    session.accept_suggestion(first.number)
    after_first = session.peaks()
    session.accept_suggestion(second.number)
    after_second = session.peaks()

    assert session.undo_action is Action.ACCEPT_SUGGESTION
    session.undo()
    assert session.peaks() == after_first
    session.undo()
    assert session.peaks() == []
    assert session.undo_action is None
    session.redo()
    session.redo()
    assert session.peaks() == after_second


def test_accept_all_adds_every_open_suggestion_each_as_its_own_undo_step(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    dismissed, *open_ones = session.suggest_peaks().peaks
    session.dismiss_suggestion(dismissed.number)

    keys = session.accept_all_suggestions()

    assert [peak.id for peak in session.peaks()] == keys
    assert [peak.center for peak in session.peaks()] == [each.center for each in open_ones]
    assert session.peak_suggestions.peaks == ()
    for left in reversed(range(len(open_ones))):
        session.undo()
        assert len(session.peaks()) == left
    assert session.undo_action is None


def test_dismissing_drops_a_suggestion_and_is_no_change_to_the_work(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    first, *others = session.suggest_peaks().peaks

    session.dismiss_suggestion(first.number)

    assert session.peak_suggestions.peaks == tuple(others)
    assert session.peaks() == []
    assert session.undo_action is None
    assert not session.has_unsaved_changes


def test_a_suggestion_that_is_gone_cannot_be_accepted_or_dismissed(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    first = session.suggest_peaks().peaks[0]
    session.accept_suggestion(first.number)

    with pytest.raises(KeyError):
        session.accept_suggestion(first.number)
    with pytest.raises(KeyError):
        session.dismiss_suggestion(first.number)
    assert len(session.peaks()) == 1


def test_suggestions_are_numbered_from_left_to_right_and_keep_their_numbers(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    found = session.suggest_peaks()
    assert [peak.number for peak in found.peaks] == [1, 2, 3, 4]
    assert [peak.center for peak in found.peaks] == centres(found)

    session.dismiss_suggestion(2)

    left = session.peak_suggestions
    assert [peak.number for peak in left.peaks] == [1, 3, 4]
    assert left.found == 4


def test_suggesting_again_brings_dismissed_ones_back(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    before = session.suggest_peaks()
    session.dismiss_suggestion(1)

    assert session.suggest_peaks() == before


def test_suggestions_survive_changes_of_the_peaks_alone(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    suggestions = session.suggest_peaks()

    session.add_peak(2.8, 0.3)
    session.fit()

    assert session.peak_suggestions == suggestions


@pytest.mark.parametrize(
    "change",
    [
        lambda session: session.set_range(2.0, 5.5),
        lambda session: session.set_axis(AxisUnit.NM),
        lambda session: session.set_y_formula("2*A"),
        lambda session: session.set_saturation_threshold(0.2),
        lambda session: session.subtract_baseline(),
    ],
    ids=["range", "axis", "y formula", "saturation", "subtract"],
)
def test_suggestions_go_when_the_data_they_came_from_change(synthetic, change):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    for energy in (1.6, 2.0):
        session.add_anchor(energy, 0.05)
    first = session.suggest_peaks().peaks[0]

    change(session)

    assert session.peak_suggestions is None
    assert session.accept_all_suggestions() == []
    with pytest.raises(KeyError):
        session.accept_suggestion(first.number)


def test_suggestions_are_not_kept_by_a_project_but_accepted_peaks_are(synthetic, tmp_path):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    session.accept_suggestion(session.suggest_peaks().peaks[0].number)
    path = tmp_path / "work.specdecon"
    session.save_project(path)
    accepted = session.peaks()

    session.open_project(path)

    assert session.peaks() == accepted
    assert session.peak_suggestions is None


def test_loading_a_spectrum_drops_the_suggestions_of_the_last_one(synthetic, tmp_path):
    session = synthetic(noisy(sum_of_bands(ENERGY)), name="spectrum")
    session.suggest_peaks()

    session.load(tmp_path / "spectrum")  # even the very same data

    assert session.peak_suggestions is None


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("formula", ["E*1e-90", "E*1e90"])
def test_the_units_of_a_custom_axis_do_not_matter(perkinelmer_file, formula):
    session = spectrum_session(perkinelmer_file, "Synthetic A 0.05 gl", subtracted=True)
    on_ev = [EV_NM / peak.center for peak in session.suggest_peaks().peaks]
    session.set_custom_axis(formula)

    found = session.suggest_peaks()

    wavelengths = [float(session.x_scale.to_nm(peak.center)) for peak in found.peaks]
    assert wavelengths == pytest.approx(on_ev)


def test_a_place_that_already_has_a_peak_is_not_suggested(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    everywhere = centres(session.suggest_peaks())
    session.add_peak(4.30, 0.25)  # on the third band, as wide as any new peak

    again = centres(session.suggest_peaks())

    assert len(again) == len(everywhere) - 1
    assert all(abs(centre - 4.30) > TOLERANCE_EV for centre in again)


def test_accept_all_skips_suggestions_a_peak_added_since_already_covers(synthetic):
    session = synthetic(noisy(sum_of_bands(ENERGY)))
    suggestions = session.suggest_peaks().peaks
    covered = min(suggestions, key=lambda each: abs(each.center - 4.30))
    session.add_peak(covered.center, covered.height)

    session.accept_all_suggestions()

    assert len(session.peaks()) == len(suggestions)  # the one added by hand, and the rest
    assert sum(abs(peak.center - covered.center) < TOLERANCE_EV for peak in session.peaks()) == 1
