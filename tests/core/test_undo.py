"""Undo and redo of the work, through the analysis session."""

import dataclasses
import inspect
from pathlib import Path

import numpy as np
import openpyxl
import pytest

from specdecon.core import (
    Action,
    AnalysisSession,
    AxisUnit,
    BackgroundModel,
    BaselineInterpolation,
    EdgeBand,
    FitError,
    FormulaError,
    GuideStep,
    FitAxis,
    InputError,
    Peak,
    PeakParameter,
    PeakShape,
    Place,
    ProjectError,
    SpectrumReadError,
    Template,
)
from specdecon.core.formula import Formula
from test_project_file import STALE, edited, everything_visible, fitted_01, prepared

SPECTRUM = "Synthetic A 0.1 gl"
UNDO_LIMIT = 200  # "a sensible history limit (e.g. 200 steps)"


def loaded(perkinelmer_file, name=SPECTRUM):
    session = AnalysisSession()
    session.load(perkinelmer_file(name))
    return session


def state(session):
    """The work as the project file would hold it, and all the session shows of it."""
    return (
        session.project_data(),
        everything_visible(session),
        [anchor.id for anchor in session.anchors()],  # the file does not number them
        session.fit_not_restored,
    )


def first_peak(session):
    return session.peaks()[0].id


def first_anchor(session):
    return session.anchors()[0].id


def nothing(session):
    pass


def without_peaks_and_suggested(session):
    # A place that already has a peak is not suggested: clear them first.
    for peak in session.peaks():
        session.remove_peak(peak.id)
    session.suggest_peaks()


def with_a_step(session):
    """The same work done again on a spectrum whose lamp-change step is clear."""
    folder = Path(__file__).parents[1] / "fixtures" / "perkinelmer"
    anchors = [anchor.x for anchor in session.anchors()]
    session.load(folder / "Synthetic A 0.02 gl")
    for energy in anchors:
        session.add_anchor(energy, 0.0)
    session.subtract_baseline()
    session.add_peak(2.9, 0.1)
    session.add_peak(3.6, 0.2)
    session.fit()


def corrected_and_fitted(session):
    with_a_step(session)
    session.correct_lamp_step()
    session.fit()


def with_a_background(session):
    """The fitted work with a fitted background as its baseline, subtracted."""
    session.add_anchor(2.45, 0.0)
    session.use_background(BackgroundModel.EXPONENTIAL)
    session.subtract_baseline()


# Away from the fitted work in every part a template has.
TEMPLATE = Template(
    axis=FitAxis(AxisUnit.CM1),
    y_formula="2*A",
    short_end=None,
    long_end=Place(2.4, AxisUnit.EV),
    saturation_threshold=3.0,
    interpolation=BaselineInterpolation.LINE,
    snap_to_spectrum=False,
    anchor_energies_ev=(2.5, 3.0, 3.9),
    peaks=(Peak(1, 23000.0, 0.5, 3000.0),),
)

# For every action: (what to do first, the one step). Each starts from a fitted work.
CHANGES = {
    Action.ADD_ANCHOR: (nothing, lambda s: s.add_anchor(3.3, 0.0)),
    Action.MOVE_ANCHOR: (nothing, lambda s: s.move_anchor(first_anchor(s), 2.35, 0.1)),
    Action.DELETE_ANCHOR: (nothing, lambda s: s.delete_anchor(first_anchor(s))),
    Action.DISMISS_BASELINE_HINT: (nothing, lambda s: s.dismiss_baseline_hint()),
    Action.INTERPOLATION: (
        nothing, lambda s: s.set_baseline_interpolation(BaselineInterpolation.LINE)
    ),
    Action.SNAP: (nothing, lambda s: s.set_snap_to_spectrum(False)),
    Action.SUBTRACT: (
        lambda s: s.move_anchor(first_anchor(s), 2.35, 0.1),
        lambda s: s.subtract_baseline(),
    ),
    Action.RANGE: (nothing, lambda s: s.set_range(high=3.9)),
    Action.RESET_RANGE: (nothing, lambda s: s.reset_range()),
    Action.SATURATION: (nothing, lambda s: s.set_saturation_threshold(1.0)),
    Action.AXIS: (nothing, lambda s: s.set_axis(AxisUnit.CM1)),
    Action.CUSTOM_AXIS: (nothing, lambda s: s.set_custom_axis("1/λ", "1/λ", "nm⁻¹")),
    Action.Y_FORMULA: (nothing, lambda s: s.set_y_formula("2*A")),
    Action.ADD_PEAK: (nothing, lambda s: s.add_peak(3.2, 0.1)),
    Action.ACCEPT_SUGGESTION: (
        without_peaks_and_suggested,
        lambda s: s.accept_suggestion(s.peak_suggestions.peaks[0].number),
    ),
    Action.MOVE_PEAK: (nothing, lambda s: s.move_peak(first_peak(s), 2.9, 0.5)),
    Action.RESIZE_PEAK: (nothing, lambda s: s.resize_peak(first_peak(s), 3.2)),
    Action.PEAK_SHAPE: (nothing, lambda s: s.set_peak_shape(first_peak(s), PeakShape.VOIGT)),
    Action.PEAK_VALUE: (
        nothing, lambda s: s.set_peak_value(first_peak(s), PeakParameter.HEIGHT, 0.5)
    ),
    Action.PEAK_LOCK: (
        nothing, lambda s: s.set_peak_lock(first_peak(s), PeakParameter.CENTER, True)
    ),
    Action.DELETE_PEAK: (nothing, lambda s: s.remove_peak(first_peak(s))),
    Action.FIT: (lambda s: s.move_peak(first_peak(s), 2.9, 0.5), lambda s: s.fit()),
    Action.APPLY_TEMPLATE: (nothing, lambda s: s.apply_template(TEMPLATE)),
    Action.EDGE_BAND: (nothing, lambda s: s.set_edge_band(first_peak(s), EdgeBand())),
    Action.EDGE_BANDS_IN_PERCENT: (nothing, lambda s: s.set_edge_bands_in_percent(True)),
    # The fitted work has two anchors; a background needs a third.
    Action.USE_BACKGROUND: (
        lambda s: s.add_anchor(2.45, 0.0),
        lambda s: s.use_background(BackgroundModel.EXPONENTIAL),
    ),
    Action.USE_MANUAL_BASELINE: (with_a_background, lambda s: s.use_manual_baseline()),
    # The step of the fitted spectrum is within its noise, so these two open one with a
    # step and give it a fit of its own.
    Action.CORRECT_LAMP_STEP: (with_a_step, lambda s: s.correct_lamp_step()),
    Action.REMOVE_LAMP_CORRECTION: (
        corrected_and_fitted, lambda s: s.remove_lamp_correction()
    ),
}


def test_every_action_is_tested_here():
    assert CHANGES.keys() == set(Action)


@pytest.mark.parametrize("action", list(Action))
def test_every_action_can_be_undone_and_redone(perkinelmer_file, action):
    first, change = CHANGES[action]
    session = fitted_01(perkinelmer_file)
    first(session)
    before = state(session)
    results_before = session.results()

    change(session)

    after = state(session)
    results_after = session.results()
    assert after != before
    assert session.undo_action == action

    session.undo()

    assert state(session) == before
    assert session.results() == results_before
    assert session.redo_action == action

    session.redo()

    assert state(session) == after
    assert session.results() == results_after
    assert session.undo_action == action and session.redo_action is None


@pytest.mark.parametrize("name", ["first anchor", "free anchor", "all the settings"])
def test_a_whole_session_can_be_walked_back_and_forth(perkinelmer_file, name):
    """Many steps in a row, from a spectrum just opened: each state comes back."""
    session = loaded(perkinelmer_file)
    states = [state(session)]
    steps = [
        lambda s: s.set_range(2.3, 4.9),
        lambda s: s.set_saturation_threshold(3.5),
        lambda s: s.set_baseline_interpolation(BaselineInterpolation.BSPLINE),
        lambda s: s.add_anchor(2.3, 0.0),
        lambda s: s.add_anchor(4.9, 0.0),
        lambda s: s.set_snap_to_spectrum(False),
        lambda s: s.add_anchor(4.35, 0.1234567890123),
        lambda s: s.subtract_baseline(),
        lambda s: s.add_peak(2.9, 0.7),
        lambda s: s.add_peak(3.6, 0.7),
        lambda s: s.fit(),
        lambda s: s.set_peak_shape(first_peak(s), PeakShape.LORENTZIAN),
        lambda s: s.fit(),
        lambda s: s.remove_peak(first_peak(s)),
        lambda s: s.set_y_formula("2*A"),
        lambda s: s.set_axis(AxisUnit.NM),
    ]
    for step in steps:
        step(session)
        states.append(state(session))

    for expected in reversed(states[:-1]):
        session.undo()
        assert state(session) == expected
    assert session.undo_action is None

    for expected in states[1:]:
        session.redo()
        assert state(session) == expected
    assert session.redo_action is None


def test_a_new_action_after_undo_clears_what_could_be_redone(perkinelmer_file):
    session = loaded(perkinelmer_file)
    session.add_anchor(2.5, 0.0)
    session.add_anchor(3.5, 0.0)
    session.undo()

    session.add_peak(3.0, 1.0)

    assert session.redo_action is None
    session.redo()  # nothing to do, and no error
    assert len(session.anchors()) == 1 and len(session.peaks()) == 1
    assert session.undo_action == Action.ADD_PEAK


def test_without_a_history_undo_and_redo_do_nothing(perkinelmer_file):
    empty = AnalysisSession()
    empty.undo()
    empty.redo()
    assert empty.spectrum is None

    session = loaded(perkinelmer_file)
    before = state(session)
    session.undo()
    session.redo()
    assert state(session) == before


NOTHING_CHANGES = {
    "the same axis": lambda s: s.set_axis(AxisUnit.EV),
    "the same formula": lambda s: s.set_y_formula("A"),
    "the same range": lambda s: s.set_range(),
    "the same threshold": lambda s: s.set_saturation_threshold(None),
    "the same interpolation": lambda s: s.set_baseline_interpolation(
        s.baseline_interpolation
    ),
    "the same snap": lambda s: s.set_snap_to_spectrum(s.snap_to_spectrum),
    "an anchor put where it is": lambda s: s.move_anchor(
        first_anchor(s), s.anchors()[0].x, s.anchors()[0].y
    ),
    "the same subtraction": lambda s: s.subtract_baseline(),
    "a peak put where it is": lambda s: s.move_peak(
        first_peak(s), s.peaks()[0].center, s.peaks()[0].height
    ),
    "the same shape": lambda s: s.set_peak_shape(first_peak(s), s.peaks()[0].shape),
    "the same value": lambda s: s.set_peak_value(
        first_peak(s), PeakParameter.FWHM, s.peaks()[0].fwhm
    ),
    "a lock that is off, off": lambda s: s.set_peak_lock(
        first_peak(s), PeakParameter.CENTER, False
    ),
}


@pytest.mark.parametrize("change", NOTHING_CHANGES.values(), ids=NOTHING_CHANGES.keys())
def test_what_changes_nothing_is_no_step_and_keeps_redo(perkinelmer_file, change):
    session = fitted_01(perkinelmer_file)
    session.add_peak(3.2, 0.1)
    session.undo()
    undoable, redoable = session.undo_action, session.redo_action

    change(session)

    assert (session.undo_action, session.redo_action) == (undoable, redoable)


REFUSED = {
    "range": (InputError, lambda s: s.set_range(3.0, 2.0)),
    "formula": (FormulaError, lambda s: s.set_y_formula("import os")),
    "anchor": (InputError, lambda s: s.add_anchor(s.anchors()[0].x, 0.0)),
    "value": (InputError, lambda s: s.set_peak_value(first_peak(s), PeakParameter.HEIGHT, -1)),
    "fit": (FitError, lambda s: s.fit(max_evaluations=1)),
}


@pytest.mark.parametrize("error, change", REFUSED.values(), ids=REFUSED.keys())
def test_a_refused_operation_is_no_step_and_keeps_redo(perkinelmer_file, error, change):
    session = fitted_01(perkinelmer_file)
    session.move_peak(first_peak(session), 2.9, 0.5)
    session.add_peak(3.2, 0.1)
    session.undo()
    before = state(session)

    with pytest.raises(error):
        change(session)

    assert state(session) == before
    assert (session.undo_action, session.redo_action) == (Action.MOVE_PEAK, Action.ADD_PEAK)


def test_the_history_keeps_the_last_200_steps(perkinelmer_file):
    session = loaded(perkinelmer_file)
    key = session.add_peak(3.0, 1.0)
    for number in range(1, UNDO_LIMIT + 6):
        session.set_peak_value(key, PeakParameter.HEIGHT, float(number))

    undone = 0
    while session.undo_action is not None:
        session.undo()
        undone += 1

    assert undone == UNDO_LIMIT
    assert session.peaks()[0].height == 5.0  # the first five and the new peak are kept


# Interactions: a drag of the mouse is one step


def test_a_drag_of_an_anchor_is_one_step(perkinelmer_file):
    session = fitted_01(perkinelmer_file)
    anchor = first_anchor(session)
    before = state(session)
    earlier = session.undo_action

    session.begin_interaction()
    for energy in (2.31, 2.33, 2.36, 2.4):
        session.move_anchor(anchor, energy, 0.0)
    session.end_interaction()
    after = state(session)

    assert session.undo_action == Action.MOVE_ANCHOR
    session.undo()
    assert state(session) == before and session.undo_action == earlier
    session.redo()
    assert state(session) == after


@pytest.mark.parametrize(
    "action, drag",
    [
        (Action.MOVE_PEAK, lambda s, key, x: s.move_peak(key, x, 0.5)),
        (Action.RESIZE_PEAK, lambda s, key, x: s.resize_peak(key, x)),
        (Action.RANGE, lambda s, key, x: s.set_range(high=x + 1)),
    ],
)
def test_a_drag_after_a_fit_is_one_step_that_brings_the_fit_back(
    perkinelmer_file, action, drag
):
    session = fitted_01(perkinelmer_file)
    before, fit = state(session), session.fit_result

    session.begin_interaction()
    for x in (2.9, 2.95, 3.0):
        drag(session, first_peak(session), x)
    session.end_interaction()

    assert session.fit_result is None
    session.undo()
    assert state(session) == before
    assert session.fit_result is fit


def test_a_drag_that_changes_nothing_is_no_step_and_keeps_redo(perkinelmer_file):
    session = fitted_01(perkinelmer_file)
    session.add_peak(3.2, 0.1)
    session.undo()
    peak = session.peaks()[0]

    session.begin_interaction()
    session.move_peak(peak.id, peak.center, peak.height)
    session.end_interaction()
    session.begin_interaction()  # a press that is not followed by anything
    session.end_interaction()

    assert session.redo_action == Action.ADD_PEAK


def test_a_drag_may_pass_through_places_that_are_refused(perkinelmer_file):
    session = loaded(perkinelmer_file)
    first = session.add_anchor(2.5, 0.0)
    session.add_anchor(3.0, 0.0)
    before = state(session)

    session.begin_interaction()
    session.move_anchor(first, 2.8, 0.0)
    with pytest.raises(InputError):
        session.move_anchor(first, 3.0, 0.0)  # on top of the other one
    session.move_anchor(first, 3.2, 0.0)
    session.end_interaction()
    session.undo()

    assert state(session) == before


def test_beginning_again_or_undoing_ends_an_interaction(perkinelmer_file):
    session = loaded(perkinelmer_file)
    key = session.add_anchor(2.5, 0.0)
    session.begin_interaction()
    session.move_anchor(key, 2.6, 0.0)
    session.begin_interaction()  # the release of the first never came
    session.move_anchor(key, 2.7, 0.0)

    session.undo()  # in the middle of the second one: that is what is taken back
    assert session.anchors()[0].x == 2.6
    session.undo()
    assert session.anchors()[0].x == 2.5

    session.end_interaction()  # late, and harmless
    session.add_anchor(3.5, 0.0)
    session.add_anchor(3.9, 0.0)
    session.undo()
    assert len(session.anchors()) == 2  # not one step with the one before


# Fit


def two_peaks(perkinelmer_file):
    """A subtracted baseline and two peaks placed by hand."""
    session = loaded(perkinelmer_file)
    session.set_range(2.3, 4.0)
    for energy in (2.3, 4.0):
        session.add_anchor(energy, 0.0)
    session.subtract_baseline()
    session.add_peak(2.8, 0.3)
    session.add_peak(3.6, 1.0)
    return session


def test_undoing_the_first_fit_returns_to_the_peaks_that_were_never_fitted(perkinelmer_file):
    session = two_peaks(perkinelmer_file)
    placed, manual = session.peaks(), session.results()
    assert manual.manual and not session.fit_out_of_date
    fit = session.fit()
    fitted, results = session.peaks(), session.results()

    session.undo()

    assert session.peaks() == placed and session.results() == manual
    assert session.fit_result is None and not session.fit_out_of_date

    session.redo()

    assert session.peaks() == fitted and session.results() == results
    assert session.fit_result is fit  # the very result: Fit is not run again


def test_undoing_a_later_fit_returns_to_the_earlier_one_out_of_date_or_not(perkinelmer_file):
    session = two_peaks(perkinelmer_file)
    first = session.fit()
    first_results, first_formulas = session.results(), session.formulas()
    session.set_peak_shape(first_peak(session), PeakShape.LORENTZIAN)
    stale = state(session)
    second = session.fit()
    second_results = session.results()

    session.undo()  # the second fit

    assert state(session) == stale
    assert session.fit_result is None and session.fit_out_of_date and session.results().manual

    session.undo()  # the change of shape

    assert session.fit_result is first and not session.fit_out_of_date
    assert session.results() == first_results and session.formulas() == first_formulas

    session.redo()
    session.redo()

    assert session.fit_result is second and session.results() == second_results


def test_the_subtraction_that_comes_back_is_the_one_there_was(perkinelmer_file):
    """Nothing is computed again, and no snapshot holds its own copy of the data."""
    session = two_peaks(perkinelmer_file)
    subtraction, spectrum = session.subtraction, session.spectrum
    session.add_anchor(3.1, 0.0)  # discards it

    session.undo()

    assert session.subtraction is subtraction
    assert session.spectrum is spectrum


def test_a_restored_fit_still_goes_out_of_date_with_a_change_of_the_data(perkinelmer_file):
    session = fitted_01(perkinelmer_file)
    session.add_peak(3.2, 0.1)
    session.undo()

    session.set_saturation_threshold(10.0)  # excludes nothing
    assert session.fit_result is not None
    session.set_saturation_threshold(1.0)

    assert session.fit_result is None and session.fit_out_of_date


def test_undo_after_fit_on_a_project_without_its_fit_says_so_again(tmp_path, perkinelmer_file):
    path = tmp_path / "work.specdecon"
    fitted_01(perkinelmer_file).save_project(path)
    session = AnalysisSession()
    session.open_project(edited(path, STALE["R² was edited"]))
    before = state(session)

    session.fit()
    session.undo()

    assert state(session) == before
    assert session.fit_not_restored and not session.has_unsaved_changes


# Opening something else


def test_a_spectrum_or_project_opened_starts_a_new_history(tmp_path, perkinelmer_file):
    saved = tmp_path / "work.specdecon"
    prepared(perkinelmer_file).save_project(saved)
    session = loaded(perkinelmer_file)
    session.add_peak(3.0, 1.0)
    session.add_peak(3.5, 1.0)
    session.undo()

    session.load(perkinelmer_file(SPECTRUM))
    assert session.undo_action is None and session.redo_action is None

    session.add_peak(3.0, 1.0)
    session.open_project(saved)

    assert session.undo_action is None and session.redo_action is None
    session.add_peak(3.3, 0.2)
    session.undo()
    assert not session.has_unsaved_changes


@pytest.mark.parametrize("name", ["other.csv", "other.xlsx"])
def test_a_text_or_excel_spectrum_opened_starts_a_new_history(tmp_path, perkinelmer_file, name):
    other = tmp_path / name
    rows = [[300 + number, number / 100] for number in range(20)]
    if name.endswith(".csv"):
        other.write_text("".join(f"{x},{y}\n" for x, y in rows), encoding="ascii")
    else:
        book = openpyxl.Workbook()
        for row in rows:
            book.active.append(row)
        book.save(other)
    session = loaded(perkinelmer_file)
    session.add_peak(3.0, 1.0)

    session.load(other)

    assert session.undo_action is None and session.redo_action is None
    assert not session.has_unsaved_changes


def test_a_file_that_cannot_be_opened_leaves_the_history(tmp_path, perkinelmer_file):
    broken = tmp_path / "broken"
    broken.write_text("nothing of the kind")
    session = loaded(perkinelmer_file)
    session.add_peak(3.0, 1.0)

    with pytest.raises(SpectrumReadError):
        session.load(broken)
    with pytest.raises(ProjectError):
        session.open_project(broken)

    assert session.undo_action == Action.ADD_PEAK


def test_settings_chosen_before_a_spectrum_is_open_are_no_steps(perkinelmer_file):
    session = AnalysisSession()
    session.set_axis(AxisUnit.NM)
    session.set_y_formula("2*A")
    session.set_snap_to_spectrum(False)
    session.begin_interaction()
    session.end_interaction()

    session.load(perkinelmer_file(SPECTRUM))

    assert session.undo_action is None


# The unsaved-changes marker, export and the step guide follow


def test_undoing_back_to_the_saved_state_leaves_nothing_to_save(tmp_path, perkinelmer_file):
    path = tmp_path / "work.specdecon"
    session = fitted_01(perkinelmer_file)
    session.save_project(path)
    session.move_anchor(first_anchor(session), 2.35, 0.0)
    session.remove_peak(first_peak(session))

    session.undo()
    assert session.has_unsaved_changes
    session.undo()
    assert not session.has_unsaved_changes
    session.undo()  # further back than the saved state
    assert session.has_unsaved_changes
    session.redo()
    assert not session.has_unsaved_changes
    session.redo()
    assert session.has_unsaved_changes


def test_after_saving_undo_makes_the_work_unsaved_again(tmp_path, perkinelmer_file):
    session = loaded(perkinelmer_file)
    session.add_peak(3.0, 1.0)
    session.save_project(tmp_path / "work.specdecon")

    session.undo()  # saving is no step, and keeps the history

    assert session.has_unsaved_changes and session.peaks() == []


def workbook_cells(session, path):
    """Every cell of the exported workbook."""
    session.export_excel(path)
    book = openpyxl.load_workbook(path)
    return {sheet.title: [[cell.value for cell in row] for row in sheet] for sheet in book}


@pytest.mark.parametrize("start", ["fitted", "out of date", "never fitted"])
def test_an_export_after_undo_and_redo_holds_the_numbers_of_that_state(
    tmp_path, perkinelmer_file, start
):
    session = two_peaks(perkinelmer_file)
    if start != "never fitted":
        session.fit()
    if start == "out of date":
        session.move_peak(first_peak(session), 2.9, 0.5)
    before = workbook_cells(session, tmp_path / "before.xlsx")
    if start == "fitted":
        session.set_peak_shape(first_peak(session), PeakShape.LORENTZIAN)
    else:
        session.fit()
    after = workbook_cells(session, tmp_path / "after.xlsx")
    assert after != before

    session.undo()
    assert workbook_cells(session, tmp_path / "undone.xlsx") == before
    session.redo()
    assert workbook_cells(session, tmp_path / "redone.xlsx") == after


@pytest.mark.parametrize("fitted", [True, False], ids=["a fit", "manual peaks"])
def test_is_exported_follows_undo_and_redo(tmp_path, perkinelmer_file, fitted):
    session = two_peaks(perkinelmer_file)
    if fitted:
        session.fit()
    session.export_excel(tmp_path / "peaks.xlsx")

    session.move_peak(first_peak(session), 2.9, 0.5)
    assert not session.is_exported
    session.undo()
    assert session.is_exported
    session.redo()
    assert not session.is_exported

    session.export_excel(tmp_path / "peaks.xlsx")
    session.undo()
    assert not session.is_exported
    session.redo()
    assert session.is_exported


def test_an_export_of_manual_peaks_does_not_stand_for_a_fit_redone(tmp_path, perkinelmer_file):
    session = two_peaks(perkinelmer_file)
    session.export_excel(tmp_path / "manual.xlsx")
    session.fit()
    assert not session.is_exported

    session.undo()
    assert session.is_exported
    session.redo()
    assert not session.is_exported


def test_the_guide_follows_the_undone_work(tmp_path, perkinelmer_file):
    session = loaded(perkinelmer_file)
    guide = session.guide
    assert guide.step is GuideStep.RANGE
    session.add_anchor(2.3, 0.0)
    session.add_anchor(4.0, 0.0)
    guide.next()
    assert guide.step is GuideStep.SUBTRACT
    session.subtract_baseline()
    assert guide.step is GuideStep.ADD_PEAKS
    session.add_peak(2.8, 0.3)
    session.add_peak(3.6, 1.0)
    guide.next()
    session.fit()
    assert guide.step is GuideStep.CHECK
    session.export_excel(tmp_path / "peaks.xlsx")
    assert guide.step is GuideStep.EXPORT and guide.is_done(GuideStep.EXPORT)

    session.move_peak(first_peak(session), 2.9, 0.5)
    assert guide.step is GuideStep.FIT and not guide.is_done(GuideStep.EXPORT)
    session.undo()
    assert guide.step is GuideStep.EXPORT and guide.is_done(GuideStep.EXPORT)
    session.redo()
    assert guide.step is GuideStep.FIT and not guide.is_done(GuideStep.FIT)

    for _ in range(4):  # the move, the fit and both peaks
        session.undo()
    assert guide.step is GuideStep.ADD_PEAKS and not guide.is_done(GuideStep.ADD_PEAKS)
    session.undo()  # Subtract: as when a moved anchor discards it, the guide goes back
    assert guide.step is GuideStep.BASELINE and not guide.is_done(GuideStep.SUBTRACT)
    session.redo()
    assert guide.step is GuideStep.ADD_PEAKS and guide.is_done(GuideStep.SUBTRACT)
    session.undo()
    session.undo()
    session.undo()  # both anchors
    assert not guide.is_done(GuideStep.BASELINE)
    assert guide.step in (GuideStep.RANGE, GuideStep.BASELINE)


# Guards for what is added later: see "Undo" in the README


# Public methods that are not one undo step each, and why not.
NOT_STEPS = {
    # Give up the work or only write it somewhere.
    "load", "open_project", "save_project", "save_template", "export_excel", "export_png",
    # The history itself.
    "undo", "redo", "begin_interaction", "end_interaction",
    # Only read.
    "x_values", "y_values", "range_bounds", "range_mask", "saturated_mask",
    "undefined_mask", "fit_mask", "anchors", "baseline_at", "baseline_values",
    "baseline_curve", "baseline_drawing", "uncovered_baseline_ends",
    "baseline_above_regions", "peaks", "fit_y_values", "peak_curves",
    "model_values", "residual_values", "results", "fit_results", "formulas", "project_data",
    "check_custom_axis", "template_peak_numbers", "lamp_step", "absorbance_values",
    "fit_background", "background_curve", "background_points",
    # Suggestions are no part of the work.
    "default_suggestion_window", "suggest_peaks", "dismiss_suggestion",
    "clear_peak_suggestions",
    # Each peak it adds is a step of its own: see accept_suggestion().
    "accept_all_suggestions",
}


def test_every_public_method_is_an_undo_step_or_listed_as_none():
    """A new operation that changes the work needs @_undo_step. One that does not goes
    into NOT_STEPS."""
    methods = {
        name: member
        for name, member in inspect.getmembers(AnalysisSession, inspect.isfunction)
        if not name.startswith("_")
    }
    steps = {name for name, method in methods.items() if hasattr(method, "undo_step")}

    assert methods.keys() - steps == NOT_STEPS
    assert {methods[name].undo_step for name in steps} == set(Action)


def test_no_property_can_be_assigned_to():
    """An assignment would be a change of the work that the check above cannot see."""
    properties = inspect.getmembers(AnalysisSession, lambda each: isinstance(each, property))

    assert [name for name, each in properties if each.fset or each.fdel] == []


# What the session holds besides the work: undo leaves it alone.
NOT_WORK = {
    "_history", "_guide", "_anchor_ids", "_peak_ids",  # ids are never used again
    "_exported", "_project_path", "_saved_state",  # what is in files
    "_dropped_x_formula",  # what load() had to do; no step leaves it behind
    "_suggestions", "_suggested_from",  # proposals, not saved
}


def exact(value):
    """A value in a form that compares bit for bit, whatever it is."""
    if isinstance(value, np.ndarray):
        return value.dtype.str, value.tobytes()
    if isinstance(value, dict):
        return tuple((key, exact(each)) for key, each in value.items())
    if isinstance(value, (tuple, list)):
        return tuple(exact(each) for each in value)
    if isinstance(value, Formula):
        return value.text
    if dataclasses.is_dataclass(value) and type(value).__eq__ is object.__eq__:
        return tuple(exact(getattr(value, field.name)) for field in dataclasses.fields(value))
    return value


def attributes(session):
    return {name: exact(value) for name, value in vars(session).items() if name not in NOT_WORK}


@pytest.mark.parametrize("action", list(Action))
def test_undo_and_redo_leave_no_state_of_the_session_behind(perkinelmer_file, action):
    """Fails for state that is new in the session, belongs to the work, and does not
    get to Project, _as_project() and _put_work(); state that does not belong to the
    work goes into NOT_WORK."""
    first, change = CHANGES[action]
    session = fitted_01(perkinelmer_file)
    first(session)
    before = attributes(session)
    change(session)
    after = attributes(session)

    session.undo()
    assert attributes(session) == before
    session.redo()
    assert attributes(session) == after
