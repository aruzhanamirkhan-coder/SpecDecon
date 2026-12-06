"""The step-by-step guide: which step the session is at, and when Next is allowed."""

import pytest

from specdecon.core import (
    AnalysisSession,
    AxisUnit,
    ExportError,
    FitError,
    GuideStep,
    SpectrumReadError,
)
from specdecon.i18n import STRINGS


@pytest.fixture
def session():
    return AnalysisSession()


@pytest.fixture
def spectrum_file(perkinelmer_file):
    return perkinelmer_file("Synthetic A 0.01 gl")


def test_the_guide_has_the_eight_steps_of_a_deconvolution_in_order():
    assert [step.value for step in GuideStep] == [
        "open",
        "range",
        "baseline",
        "subtract",
        "add_peaks",
        "fit",
        "check",
        "export",
    ]


def test_without_a_spectrum_the_guide_is_at_opening_one(session):
    assert session.guide.step is GuideStep.OPEN


def test_loading_a_spectrum_moves_the_guide_to_range_and_units(session, spectrum_file):
    assert session.guide.step is GuideStep.OPEN

    session.load(spectrum_file)

    assert session.guide.step is GuideStep.RANGE


@pytest.fixture
def loaded(session, spectrum_file):
    session.load(spectrum_file)
    return session


def test_the_first_anchor_moves_the_guide_to_the_baseline_step(loaded):
    loaded.add_anchor(2.0, 0.0)

    assert loaded.guide.step is GuideStep.BASELINE


def test_more_anchors_keep_the_guide_on_the_baseline_until_next_or_subtract(loaded):
    # Two anchors are enough to subtract, but the user may still be placing more.
    for energy in (2.0, 3.0, 4.0):
        loaded.add_anchor(energy, 0.0)

        assert loaded.guide.step is GuideStep.BASELINE


def test_subtracting_moves_the_guide_to_adding_peaks(loaded):
    loaded.add_anchor(2.0, 0.0)
    loaded.add_anchor(4.0, 0.0)

    loaded.subtract_baseline()

    assert loaded.guide.step is GuideStep.ADD_PEAKS


def test_settings_that_change_no_work_do_not_move_the_guide(loaded):
    loaded.set_axis(AxisUnit.NM)
    loaded.set_range(300.0, 600.0)
    loaded.set_saturation_threshold(3.0)

    assert loaded.guide.step is GuideStep.RANGE


def test_next_waits_until_a_spectrum_is_open(session, spectrum_file):
    assert not session.guide.can_go_next

    session.guide.next()  # refused: nothing happens

    assert session.guide.step is GuideStep.OPEN
    session.load(spectrum_file)
    session.guide.back()
    assert session.guide.can_go_next


def test_next_and_back_move_one_step(loaded):
    loaded.guide.next()
    assert loaded.guide.step is GuideStep.BASELINE

    loaded.guide.back()
    loaded.guide.back()

    assert loaded.guide.step is GuideStep.OPEN


def test_there_is_nothing_before_the_first_step(session):
    assert not session.guide.can_go_back

    session.guide.back()

    assert session.guide.step is GuideStep.OPEN


def test_the_baseline_step_is_done_with_two_anchors(loaded):
    loaded.guide.next()
    assert not loaded.guide.can_go_next

    loaded.add_anchor(2.0, 0.0)
    assert not loaded.guide.can_go_next

    loaded.add_anchor(4.0, 0.0)
    assert loaded.guide.can_go_next
    loaded.guide.next()
    assert loaded.guide.step is GuideStep.SUBTRACT


def test_the_subtract_step_is_done_once_subtracted(loaded):
    loaded.add_anchor(2.0, 0.0)
    loaded.add_anchor(4.0, 0.0)
    loaded.guide.next()
    assert loaded.guide.step is GuideStep.SUBTRACT
    assert not loaded.guide.can_go_next

    loaded.subtract_baseline()
    loaded.guide.back()

    assert loaded.guide.step is GuideStep.SUBTRACT
    assert loaded.guide.can_go_next


def test_every_step_is_available(session):
    assert all(session.guide.is_available(step) for step in GuideStep)


def subtract(session):
    session.set_snap_to_spectrum(False)
    session.add_anchor(2.0, 0.0)
    session.add_anchor(4.0, 0.0)
    session.subtract_baseline()


@pytest.fixture
def subtracted(loaded):
    subtract(loaded)
    return loaded


def test_adding_peaks_keeps_the_guide_there_until_next_or_fit(subtracted):
    assert not subtracted.guide.can_go_next  # no peak yet

    for energy in (3.0, 3.7):
        subtracted.add_peak(energy, 0.15)

        assert subtracted.guide.step is GuideStep.ADD_PEAKS
        assert subtracted.guide.can_go_next


def test_the_fit_step_is_done_only_by_a_fit_but_does_not_have_to_be(subtracted):
    subtracted.add_peak(3.0, 0.15)
    subtracted.guide.next()

    assert subtracted.guide.step is GuideStep.FIT
    assert not subtracted.guide.is_done(GuideStep.FIT)
    assert subtracted.guide.can_go_next  # manual peaks can be checked and exported


def test_a_fit_moves_the_guide_to_checking_it_and_export_comes_next(subtracted):
    subtracted.add_peak(3.0, 0.15)

    subtracted.fit()

    assert subtracted.guide.step is GuideStep.CHECK
    subtracted.guide.next()
    assert subtracted.guide.step is GuideStep.EXPORT
    assert not subtracted.guide.can_go_next


def test_a_failed_fit_leaves_the_guide_where_it_was(subtracted):
    subtracted.add_peak(3.0, 0.15)
    subtracted.guide.next()

    with pytest.raises(FitError):
        subtracted.fit(max_evaluations=1)

    assert subtracted.guide.step is GuideStep.FIT
    assert not subtracted.guide.is_done(GuideStep.FIT)


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.move_peak(s.peaks()[0].id, 3.1, 0.1),
        lambda s: s.set_range(2.0, 5.0),
    ],
)
def test_an_outdated_fit_sends_the_guide_back_to_fit(subtracted, change):
    subtracted.add_peak(3.0, 0.15)
    subtracted.fit()
    assert subtracted.guide.step is GuideStep.CHECK

    change(subtracted)

    assert subtracted.guide.step is GuideStep.FIT


def test_after_the_baseline_is_edited_the_guide_leads_through_subtract_to_fit(subtracted):
    subtracted.add_peak(3.0, 0.15)
    subtracted.fit()
    assert subtracted.guide.step is GuideStep.CHECK

    subtracted.move_anchor(subtracted.anchors()[0].id, 2.2, 0.01)
    assert subtracted.guide.step is GuideStep.BASELINE

    subtracted.subtract_baseline()
    assert subtracted.guide.step is GuideStep.FIT


def test_removing_every_peak_returns_to_adding_them(subtracted):
    subtracted.add_peak(3.0, 0.15)
    subtracted.fit()
    assert subtracted.guide.step is GuideStep.CHECK

    subtracted.remove_peak(subtracted.peaks()[0].id)

    assert subtracted.guide.step is GuideStep.ADD_PEAKS


def test_the_guide_follows_peaks_fitted_without_a_baseline(loaded):
    loaded.add_peak(3.0, 0.15)
    assert loaded.guide.step is GuideStep.ADD_PEAKS

    loaded.fit()
    assert loaded.guide.step is GuideStep.CHECK

    loaded.move_peak(loaded.peaks()[0].id, 3.1, 0.1)
    assert loaded.guide.step is GuideStep.FIT


def test_steps_with_nothing_to_wait_for_can_be_browsed(subtracted):
    subtracted.add_peak(3.0, 0.15)
    subtracted.fit()
    for _ in range(4):
        subtracted.guide.back()
    assert subtracted.guide.step is GuideStep.BASELINE

    visited = [subtracted.guide.step]
    while subtracted.guide.can_go_next:
        subtracted.guide.next()
        visited.append(subtracted.guide.step)

    assert visited == list(GuideStep)[2:]


def test_a_step_chosen_with_next_stays_while_the_work_has_not_moved_on(loaded):
    loaded.guide.next()
    assert loaded.guide.step is GuideStep.BASELINE

    loaded.set_range(2.0, 4.0)

    assert loaded.guide.step is GuideStep.BASELINE


def test_changing_an_anchor_after_subtracting_returns_to_the_baseline(loaded):
    first = loaded.add_anchor(2.0, 0.0)
    loaded.add_anchor(4.0, 0.0)
    loaded.subtract_baseline()
    assert loaded.guide.step is GuideStep.ADD_PEAKS

    loaded.move_anchor(first, 2.5, 0.0)

    assert loaded.guide.step is GuideStep.BASELINE


def test_removing_the_last_anchor_does_not_pull_the_user_off_the_baseline_step(loaded):
    anchor = loaded.add_anchor(2.0, 0.0)
    assert loaded.guide.step is GuideStep.BASELINE

    loaded.delete_anchor(anchor)

    assert loaded.guide.step is GuideStep.BASELINE
    assert not loaded.guide.can_go_next


def test_another_file_starts_the_guide_again_wherever_the_user_was(
    loaded, perkinelmer_file
):
    loaded.guide.next()  # looking ahead, with no work done yet
    assert loaded.guide.step is GuideStep.BASELINE

    loaded.load(perkinelmer_file("Synthetic A 0.05 gl"))

    assert loaded.guide.step is GuideStep.RANGE


def test_a_file_that_cannot_be_opened_leaves_the_guide_where_it_was(loaded, tmp_path):
    loaded.guide.next()
    unrelated = tmp_path / "notes.txt"
    unrelated.write_text("not a spectrum")

    with pytest.raises(SpectrumReadError):
        loaded.load(unrelated)

    assert loaded.guide.step is GuideStep.BASELINE


def test_every_step_has_a_name_and_each_available_one_an_instruction(session):
    for step in GuideStep:
        assert f"guide.step.{step.value}" in STRINGS
        assert (f"guide.instruction.{step.value}" in STRINGS) == session.guide.is_available(step)


# Export, the last step


@pytest.fixture
def checked(subtracted):
    subtracted.add_peak(3.0, 0.15)
    subtracted.fit()
    return subtracted


@pytest.mark.parametrize(
    "export, name",
    [(AnalysisSession.export_excel, "r.xlsx"), (AnalysisSession.export_png, "r.png")],
    ids=["excel", "png"],
)
def test_an_export_moves_the_guide_to_the_last_step_and_completes_it(
    checked, tmp_path, export, name
):
    assert checked.guide.step is GuideStep.CHECK
    assert not checked.guide.is_done(GuideStep.EXPORT)

    export(checked, tmp_path / name)

    assert checked.guide.step is GuideStep.EXPORT
    assert checked.guide.is_done(GuideStep.EXPORT)


def test_a_failed_export_completes_nothing(checked, tmp_path):
    with pytest.raises(ExportError):
        checked.export_excel(tmp_path / "no such folder" / "r.xlsx")

    assert checked.guide.step is GuideStep.CHECK
    assert not checked.guide.is_done(GuideStep.EXPORT)


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.move_peak(s.peaks()[0].id, 3.1, 0.1),
        lambda s: s.set_range(low=1.7),  # a few points fewer
    ],
)
def test_after_a_change_the_export_is_no_longer_done_even_once_fitted_again(
    checked, tmp_path, change
):
    checked.export_excel(tmp_path / "r.xlsx")

    change(checked)
    assert not checked.guide.is_done(GuideStep.EXPORT)
    assert checked.guide.step is GuideStep.FIT

    checked.fit()
    assert not checked.guide.is_done(GuideStep.EXPORT)  # the file shows the old fit
    assert checked.guide.step is GuideStep.CHECK


def test_another_file_has_not_been_exported(checked, tmp_path, perkinelmer_file):
    checked.export_excel(tmp_path / "r.xlsx")

    checked.load(perkinelmer_file("Synthetic A 0.05 gl"))

    assert not checked.guide.is_done(GuideStep.EXPORT)
    assert checked.guide.step is GuideStep.RANGE


def test_a_step_without_anything_to_wait_for_counts_as_done_only_if_it_says_so(checked):
    assert checked.guide.is_done(GuideStep.FIT)
    assert not checked.guide.is_done(GuideStep.CHECK)  # looking has no done condition


# Without Fit: the manual path through steps 7 and 8


def test_with_peaks_next_leads_past_fit_to_check_and_export(subtracted):
    subtracted.add_peak(3.0, 0.15)

    visited = []
    while subtracted.guide.can_go_next:
        subtracted.guide.next()
        visited.append(subtracted.guide.step)

    assert visited == [GuideStep.FIT, GuideStep.CHECK, GuideStep.EXPORT]
    assert not subtracted.guide.is_done(GuideStep.FIT)  # passed by, not done


def test_without_a_baseline_the_manual_path_is_open_too(loaded):
    loaded.add_peak(3.0, 0.15)
    for _ in range(8):
        loaded.guide.next()

    assert loaded.guide.step is GuideStep.EXPORT


def test_an_unsubtracted_baseline_still_comes_before_the_manual_path(loaded):
    loaded.add_peak(3.0, 0.15)
    loaded.add_anchor(2.0, 0.0)
    loaded.add_anchor(4.0, 0.0)

    for _ in range(8):
        loaded.guide.next()

    assert loaded.guide.step is GuideStep.SUBTRACT


@pytest.mark.parametrize(
    "export, name",
    [(AnalysisSession.export_excel, "r.xlsx"), (AnalysisSession.export_png, "r.png")],
    ids=["excel", "png"],
)
def test_exporting_manual_peaks_completes_the_last_step(subtracted, tmp_path, export, name):
    subtracted.add_peak(3.0, 0.15)

    export(subtracted, tmp_path / name)

    assert subtracted.guide.step is GuideStep.EXPORT
    assert subtracted.guide.is_done(GuideStep.EXPORT)


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.move_peak(s.peaks()[0].id, 3.1, 0.1),
        lambda s: s.set_range(low=1.7),
        lambda s: s.set_saturation_threshold(0.1),
        lambda s: s.fit(),
    ],
    ids=["peak", "range", "threshold", "fit"],
)
def test_after_a_change_the_manual_export_is_no_longer_done(subtracted, tmp_path, change):
    subtracted.add_peak(3.0, 0.15)
    subtracted.export_excel(tmp_path / "r.xlsx")
    assert subtracted.guide.is_done(GuideStep.EXPORT)

    change(subtracted)

    assert not subtracted.guide.is_done(GuideStep.EXPORT)


def test_editing_a_peak_after_a_manual_export_keeps_the_user_on_the_export_step(
    subtracted, tmp_path
):
    subtracted.add_peak(3.0, 0.15)
    subtracted.export_excel(tmp_path / "r.xlsx")
    assert subtracted.guide.step is GuideStep.EXPORT

    subtracted.move_peak(subtracted.peaks()[0].id, 3.1, 0.1)

    assert subtracted.guide.step is GuideStep.EXPORT
    assert not subtracted.guide.is_done(GuideStep.EXPORT)


def test_an_outdated_fit_still_sends_the_guide_to_fit_but_can_be_passed(checked, tmp_path):
    checked.move_peak(checked.peaks()[0].id, 3.1, 0.1)
    assert checked.guide.step is GuideStep.FIT

    checked.guide.next()
    checked.guide.next()
    assert checked.guide.step is GuideStep.EXPORT

    checked.export_png(tmp_path / "r.png")  # the current peaks, as manual ones
    assert checked.guide.step is GuideStep.EXPORT
    assert checked.guide.is_done(GuideStep.EXPORT)
