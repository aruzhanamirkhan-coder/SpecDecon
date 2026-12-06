"""Where the baseline is held level because the anchors stop short of the fit range."""

import json
from pathlib import Path

import pytest

from specdecon.core import (
    Action,
    AnalysisSession,
    AxisUnit,
    NoSpectrumError,
    ProjectError,
    ProjectErrorReason,
    read_template,
)

SPECTRUM = "Synthetic A 0.02 gl"  # 200 to 800 nm, a point every nm
PROJECTS = Path(__file__).parents[1] / "fixtures" / "projects"


@pytest.fixture
def session(perkinelmer_file):
    def open_on(axis):
        session = AnalysisSession()
        session.set_axis(axis)
        session.load(perkinelmer_file(SPECTRUM))
        return session

    return open_on


def anchors_at(session, *xs):
    for x in xs:
        session.add_anchor(float(x), 0.0)


def ends(session):
    return [(end.anchor_x, end.end_x) for end in session.uncovered_baseline_ends()]


def test_anchors_only_at_long_wavelengths_leave_the_short_end_uncovered(session):
    session = session(AxisUnit.NM)

    anchors_at(session, 540, 650, 800)

    assert ends(session) == [(540.0, 200.0)]


def test_anchors_at_both_ends_leave_nothing_uncovered(session):
    session = session(AxisUnit.NM)

    anchors_at(session, 200, 540, 800)

    assert ends(session) == []


def test_on_the_energy_axis_the_short_wavelength_end_is_the_upper_one(session):
    session = session(AxisUnit.EV)

    anchors_at(session, 1.55, 1.85, 2.29)

    ((anchor, end),) = ends(session)
    assert anchor == 2.29
    assert end == pytest.approx(6.19920965)  # 200 nm


def test_both_ends_can_be_uncovered_and_come_in_ascending_x(session):
    session = session(AxisUnit.EV)

    anchors_at(session, 3.0, 2.0)

    assert [anchor for anchor, _ in ends(session)] == [2.0, 3.0]
    assert ends(session)[0][1] == pytest.approx(1.5498024125)  # 800 nm


@pytest.mark.parametrize(
    ("nearest", "found"),
    # The range is 600 nm wide, so 3 % of it is 18 nm.
    [(217, []), (219, [(219.0, 200.0)])],
)
def test_an_anchor_within_3_percent_of_the_range_reaches_the_end(session, nearest, found):
    session = session(AxisUnit.NM)

    anchors_at(session, nearest, 800)

    assert ends(session) == found


def test_the_tolerance_is_taken_on_the_fit_axis(session):
    session = session(AxisUnit.EV)

    # 218 nm is 5.687 eV, 0.51 eV short of 6.199: on eV the range is 4.65 eV wide.
    anchors_at(session, 1.55, 1239.84193 / 218)

    assert len(ends(session)) == 1


def test_the_ends_are_those_of_the_working_range(session):
    session = session(AxisUnit.NM)
    anchors_at(session, 260, 540)

    session.set_range(250, 600)  # 350 nm wide: 10.5 nm reaches

    assert ends(session) == [(540.0, 600.0)]

    session.set_range(215, 545)

    assert ends(session) == [(260.0, 215.0)]

    session.set_range(255, 545)  # narrowed to where the anchors are

    assert ends(session) == []


def test_a_range_wholly_beyond_the_anchors_has_one_uncovered_end(session):
    session = session(AxisUnit.NM)
    anchors_at(session, 540, 800)

    session.set_range(200, 400)

    assert ends(session) == [(540.0, 200.0)]


def test_a_narrowed_range_on_the_energy_axis_is_respected(session):
    session = session(AxisUnit.EV)
    anchors_at(session, 1.55, 4.0)

    session.set_range(1.55, 4.05)

    assert ends(session) == []


def test_on_the_wavenumber_and_a_custom_axis(session):
    session = session(AxisUnit.CM1)
    anchors_at(session, 12500, 18500)

    assert ends(session) == [(18500.0, 50000.0)]

    session.set_custom_axis("1/λ")  # the anchors stay where they are in the spectrum

    ((anchor, end),) = ends(session)
    assert anchor == pytest.approx(0.00185)
    assert end == pytest.approx(1 / 200)


@pytest.mark.parametrize("xs", [(), (540,)])
def test_without_a_baseline_nothing_is_held(session, xs):
    session = session(AxisUnit.NM)

    anchors_at(session, *xs)

    assert ends(session) == []


def test_without_a_spectrum_nothing_is_held():
    assert AnalysisSession().uncovered_baseline_ends() == []


def test_reporting_it_blocks_nothing(session):
    session = session(AxisUnit.EV)
    anchors_at(session, 1.55, 2.29)

    session.subtract_baseline()
    session.add_peak(3.0, 0.1)
    session.fit()

    assert session.fit_result is not None
    assert len(ends(session)) == 1


# The parts of the baseline as it is drawn: the joined part, and what is held.


def test_the_held_part_is_given_apart_from_the_rest_of_the_curve(session):
    session = session(AxisUnit.NM)
    anchors_at(session, 540.5, 650, 800)

    drawing = session.baseline_drawing()

    (held_x, held_y), = drawing.held
    assert (held_x.min(), held_x.max()) == (200.0, 540.5)
    assert set(held_y) == {session.anchors()[0].y}  # level
    joined_x, _ = drawing.joined
    assert (joined_x.min(), joined_x.max()) == (540.5, 800.0)  # they meet at the anchor


def test_two_held_parts_and_neighbouring_anchors_between_two_points(session):
    session = session(AxisUnit.EV)
    anchors_at(session, 3.0, 3.00001)

    drawing = session.baseline_drawing()

    (low_x, _), (high_x, _) = sorted(drawing.held, key=lambda part: part[0].min())
    assert low_x.max() == 3.0 and high_x.min() == 3.00001
    assert sorted(drawing.joined[0]) == [3.0, 3.00001]
    # In the order of x_values(), as every curve: descending on eV.
    assert list(low_x) == sorted(low_x, reverse=True)


def test_with_both_ends_covered_the_whole_curve_is_joined(session):
    session = session(AxisUnit.NM)
    anchors_at(session, 210, 800)  # level from 210 to 200, which is close enough

    drawing = session.baseline_drawing()

    assert drawing.held == ()
    x, y = session.baseline_curve()
    assert list(drawing.joined[0]) == list(x) and list(drawing.joined[1]) == list(y)


def test_without_a_baseline_there_is_nothing_to_draw(session):
    session = session(AxisUnit.NM)
    anchors_at(session, 540)

    assert session.baseline_drawing() is None


# "Don't show again for this project". The dashes and the query are not affected.


def test_dismissing_the_hint_is_one_undo_step(session):
    session = session(AxisUnit.NM)
    anchors_at(session, 540, 800)
    assert not session.baseline_hint_dismissed

    session.dismiss_baseline_hint()

    assert session.baseline_hint_dismissed
    assert session.undo_action is Action.DISMISS_BASELINE_HINT
    assert ends(session) == [(540.0, 200.0)]  # what the app does has not changed

    session.undo()

    assert not session.baseline_hint_dismissed
    assert len(session.anchors()) == 2  # only the dismissal was taken back
    assert session.redo_action is Action.DISMISS_BASELINE_HINT

    session.redo()
    session.dismiss_baseline_hint()  # again: no second step
    session.undo()

    assert not session.baseline_hint_dismissed


def test_the_dismissal_is_saved_in_the_project(session, tmp_path):
    work = session(AxisUnit.NM)
    anchors_at(work, 540, 800)
    path = tmp_path / "work.specdecon"
    work.save_project(path)

    work.dismiss_baseline_hint()

    assert work.has_unsaved_changes
    work.save_project(path)
    fresh = AnalysisSession()
    fresh.open_project(path)
    assert fresh.baseline_hint_dismissed and not fresh.has_unsaved_changes


def test_only_a_project_with_the_hint_dismissed_says_so_in_its_file(session):
    """So other projects are written as before. The format stays what it was: an earlier
    SpecDecon, which has no hint, reads the rest of the file rightly."""
    work = session(AxisUnit.NM)
    assert b"baseline_hint_dismissed" not in work.project_data()

    work.dismiss_baseline_hint()

    document = json.loads(work.project_data())
    assert document["baseline_hint_dismissed"] is True
    assert document["version"] == 1


@pytest.mark.parametrize("version", [1, 2, 3])
def test_a_project_saved_before_the_hint_has_not_dismissed_it(version):
    session = AnalysisSession()

    session.open_project(PROJECTS / f"version-{version}.specdecon")

    assert not session.baseline_hint_dismissed


def test_a_damaged_dismissal_entry_is_refused(session, tmp_path):
    document = json.loads(session(AxisUnit.NM).project_data())
    document["baseline_hint_dismissed"] = "yes"
    path = tmp_path / "damaged.specdecon"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ProjectError) as caught:
        AnalysisSession().open_project(path)

    assert caught.value.reason is ProjectErrorReason.DAMAGED


def test_another_spectrum_is_another_project(session, perkinelmer_file):
    work = session(AxisUnit.NM)
    work.dismiss_baseline_hint()

    work.load(perkinelmer_file(SPECTRUM))

    assert not work.baseline_hint_dismissed


def test_the_dismissal_stays_through_changes_of_the_analysis(session, tmp_path):
    work = session(AxisUnit.NM)
    anchors_at(work, 540, 800)
    work.add_peak(350.0, 0.3)
    work.save_template(tmp_path / "own.specdecon-template")
    work.dismiss_baseline_hint()

    work.set_y_formula("2*A")  # removes the anchors
    work.apply_template(read_template(tmp_path / "own.specdecon-template"))

    assert work.baseline_hint_dismissed


def test_there_is_nothing_to_dismiss_without_a_spectrum():
    with pytest.raises(NoSpectrumError):
        AnalysisSession().dismiss_baseline_hint()
