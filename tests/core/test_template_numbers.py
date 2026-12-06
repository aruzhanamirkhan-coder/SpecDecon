"""Which template peak each peak of a session is.

The batch summary puts a peak in a column by this number, so it must survive hand
corrections: a peak's place in the list moves when one before it is deleted.
"""

import pytest

from specdecon.core import AnalysisSession, read_template

SPECTRUM = "Synthetic A 0.05 gl"
SOURCE = "Synthetic A 0.02 gl"
CENTERS = (3.03, 3.72, 4.52, 5.22)


@pytest.fixture
def template(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SOURCE))
    for center in CENTERS:
        session.add_peak(center, 0.2)
    path = tmp_path / "four.specdecon-template"
    session.save_template(path)
    return read_template(path)


@pytest.fixture
def applied(template, perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.apply_template(template)
    return session


def numbers_by_center(session):
    numbers = session.template_peak_numbers()
    return {peak.center: numbers.get(peak.id) for peak in session.peaks()}


def test_peaks_placed_by_hand_have_no_template_number(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.add_peak(3.0, 0.2)

    assert session.template_peak_numbers() == {}


def test_applied_peaks_are_numbered_as_in_the_template(applied):
    assert numbers_by_center(applied) == {3.03: 1, 3.72: 2, 4.52: 3, 5.22: 4}


def test_deleting_a_peak_leaves_the_others_their_numbers(applied):
    applied.remove_peak(applied.peaks()[1].id)

    assert numbers_by_center(applied) == {3.03: 1, 4.52: 3, 5.22: 4}


def test_a_peak_added_by_hand_never_takes_a_template_number(applied, tmp_path):
    applied.remove_peak(applied.peaks()[-1].id)  # the one with the highest id
    path = tmp_path / "work.specdecon"
    applied.save_project(path)
    reopened = AnalysisSession()
    reopened.open_project(path)

    reopened.add_peak(5.0, 0.2)

    assert numbers_by_center(reopened) == {3.03: 1, 3.72: 2, 4.52: 3, 5.0: None}


def test_the_numbers_come_back_with_the_project_and_with_undo(applied, tmp_path):
    applied.remove_peak(applied.peaks()[0].id)
    path = tmp_path / "work.specdecon"
    applied.save_project(path)
    reopened = AnalysisSession()

    reopened.open_project(path)

    assert numbers_by_center(reopened) == {3.72: 2, 4.52: 3, 5.22: 4}
    applied.undo()  # the deletion
    applied.undo()  # the template
    assert applied.template_peak_numbers() == {}
    applied.redo()
    assert numbers_by_center(applied) == {3.03: 1, 3.72: 2, 4.52: 3, 5.22: 4}


def test_removing_all_peaks_with_the_axis_forgets_the_numbers(applied):
    applied.set_axis("nm")
    applied.add_peak(400.0, 0.2)

    assert applied.template_peak_numbers() == {}


def test_applying_the_template_again_after_hand_changes_numbers_the_new_peaks(
    applied, template
):
    applied.remove_peak(applied.peaks()[1].id)

    applied.apply_template(template, keep_baseline=True)

    assert numbers_by_center(applied) == {3.03: 1, 3.72: 2, 4.52: 3, 5.22: 4}


def test_a_template_that_equals_the_remaining_peaks_numbers_them_anew(
    applied, tmp_path
):
    applied.remove_peak(applied.peaks()[1].id)  # numbers 1, 3, 4 remain
    path = tmp_path / "three.specdecon-template"
    applied.save_template(path)  # a template of three peaks, numbered 1, 2, 3

    applied.apply_template(read_template(path))

    assert numbers_by_center(applied) == {3.03: 1, 4.52: 2, 5.22: 3}
    assert applied.template_peak_count == 3


def test_the_count_includes_removed_template_peaks(applied):
    for peak in applied.peaks():
        applied.remove_peak(peak.id)

    assert applied.template_peak_count == 4
    assert applied.template_peak_numbers() == {}
