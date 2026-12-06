"""GUI smoke tests for undo and redo: the menu, the shortcuts and drags of the mouse."""

import sys

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from specdecon.core import AxisUnit, PeakParameter
from specdecon.i18n import STRINGS, Language

CTRL = Qt.KeyboardModifier.ControlModifier  # Cmd on macOS
SHIFT = Qt.KeyboardModifier.ShiftModifier
HEIGHT = PeakParameter.HEIGHT


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    window.action_axis[AxisUnit.NM].trigger()  # round numbers make the checks readable
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    window.activateWindow()  # shortcuts work in the active window
    return window


@pytest.fixture
def two_anchors(opened, mouse):
    opened.action_baseline_mode.trigger()
    opened.baseline_panel.snap.click()
    mouse.click(mouse.pixel(400.0, 0.1))
    mouse.click(mouse.pixel(600.0, 0.2))
    return opened


@pytest.fixture
def two_peaks(opened, mouse):
    opened.action_peak_mode.trigger()
    mouse.double_click(mouse.pixel(450.0, 0.4))
    mouse.double_click(mouse.pixel(330.0, 0.6))
    return opened


def key(window, key, modifiers=CTRL):
    """A key press where it would arrive: at the widget with the focus."""
    QTest.keyClick(QApplication.focusWidget() or window, key, modifiers)


def type_into(field, text, finish=True):
    field.setFocus()
    field.selectAll()
    QTest.keyClicks(field, text)
    if finish:
        QTest.keyClick(field, Qt.Key.Key_Return)


def anchors(window):
    return [(anchor.x, anchor.y) for anchor in window.session.anchors()]


def menu_actions(window, title_key):
    titles = STRINGS[title_key]
    (menu,) = [a.menu() for a in window.menuBar().actions() if a.text() in titles]
    return menu.actions()


def history_texts(window):
    return window.action_undo.text(), window.action_redo.text()


def assert_screen_matches_the_session(window):
    session = window.session
    assert sorted(window.plot.anchor_positions()) == (
        sorted(anchors(window)) if window.action_baseline_mode.isChecked() else []
    )
    assert window.peak_table.peak_ids() == [peak.id for peak in session.peaks()]
    for number, peak in enumerate(session.peaks()):
        field = window.peak_table.value_field(peak.id, HEIGHT)
        assert float(field.text()) == pytest.approx(peak.height, rel=1e-4)
        np.testing.assert_array_equal(
            window.plot.peak_curve_data()[number][1], session.peak_curves().peaks[number][1]
        )
    assert len(window.plot.peak_curve_data()) == len(session.peaks())
    assert window.isWindowModified() == session.has_unsaved_changes
    assert window.action_undo.isEnabled() == (session.undo_action is not None)
    assert window.action_redo.isEnabled() == (session.redo_action is not None)


# The menu


def test_the_edit_menu_holds_undo_and_redo_disabled_while_there_is_nothing(window):
    assert menu_actions(window, "menu.edit") == [window.action_undo, window.action_redo]
    assert not window.action_undo.isEnabled() and not window.action_redo.isEnabled()


def test_the_menu_items_work_and_name_the_step_in_both_languages(two_anchors):
    window = two_anchors
    window.set_language(Language.EN)
    assert history_texts(window) == ("Undo Add anchor", "Redo")
    assert window.action_undo.isEnabled() and not window.action_redo.isEnabled()
    placed = anchors(window)

    window.action_undo.trigger()

    assert anchors(window) == placed[:1]
    assert history_texts(window) == ("Undo Add anchor", "Redo Add anchor")
    window.set_language(Language.RU)
    assert history_texts(window) == (
        "Отменить: добавление опорной точки",
        "Повторить: добавление опорной точки",
    )
    window.action_redo.trigger()
    assert anchors(window) == placed
    assert history_texts(window)[1] == "Повторить"
    assert_screen_matches_the_session(window)


def test_a_newly_opened_spectrum_has_nothing_to_undo(
    two_anchors, choose_file, perkinelmer_file, discard_changes
):
    choose_file(perkinelmer_file("Synthetic A 0.05 gl"))

    assert not two_anchors.action_undo.isEnabled()
    assert not two_anchors.action_redo.isEnabled()


def test_the_russian_menu_names_the_step_as_the_object_of_the_verb(two_peaks, monkeypatch):
    """ "Отменить: смену оси", not "…: смена оси"."""
    monkeypatch.setattr(two_peaks, "_confirm_removing_peaks", lambda: True)
    two_peaks.set_language(Language.RU)

    two_peaks.action_axis[AxisUnit.EV].trigger()

    assert two_peaks.action_undo.text() == "Отменить: смену оси"


# The shortcuts


def test_the_shortcuts_are_the_platforms_own(window):
    bindings = QKeySequence.keyBindings
    assert window.action_undo.shortcuts() == bindings(QKeySequence.StandardKey.Undo)
    assert window.action_redo.shortcuts() == bindings(QKeySequence.StandardKey.Redo)
    if sys.platform == "win32":
        redo = [shortcut.toString() for shortcut in window.action_redo.shortcuts()]
        assert {"Ctrl+Y", "Ctrl+Shift+Z"} <= set(redo)


def test_the_shortcuts_undo_and_redo(two_anchors):
    window = two_anchors
    placed = anchors(window)

    key(window, Qt.Key.Key_Z)
    assert anchors(window) == placed[:1]
    key(window, Qt.Key.Key_Z, CTRL | SHIFT)
    assert anchors(window) == placed


# A drag is one step


def test_a_drag_of_an_anchor_is_one_undo_step(two_anchors, mouse):
    window = two_anchors
    before = anchors(window)

    mouse.drag(mouse.pixel(*before[0]), mouse.pixel(480.0, 0.5))

    after = anchors(window)
    assert after != before and window.session.undo_action == "move_anchor"
    window.action_undo.trigger()
    assert anchors(window) == before
    assert window.session.undo_action == "add_anchor"  # the whole drag is gone
    window.action_redo.trigger()
    assert anchors(window) == after
    assert_screen_matches_the_session(window)


@pytest.mark.parametrize("handle, action", [(0, "move_peak"), (2, "resize_peak")])
def test_a_drag_of_a_peak_is_one_undo_step(two_peaks, mouse, handle, action):
    window = two_peaks
    peak = window.session.peaks()[0]
    window.fit()
    before, fit = window.session.peaks(), window.session.fit_result
    assert fit is not None
    peak = before[0]
    start = (peak.apex, *peak.half_maximum_points())[handle]

    mouse.drag(mouse.pixel(*start), mouse.pixel(start[0] + 40, start[1]))

    assert window.session.peaks() != before and window.session.fit_result is None
    assert window.session.undo_action == action
    window.action_undo.trigger()
    assert window.session.peaks() == before and window.session.fit_result is fit
    assert window.session.undo_action == "fit"
    assert_screen_matches_the_session(window)


def test_a_drag_of_a_range_marker_is_one_undo_step_offered_at_the_release(opened, mouse):
    window = opened
    low, high = window.session.range_bounds()
    assert not window.action_undo.isEnabled()

    mouse.drag(mouse.pixel(low), mouse.pixel(300.0))

    assert window.session.range_bounds()[0] == pytest.approx(300.0, abs=5)
    assert window.action_undo.isEnabled()  # as soon as the mouse is released
    window.action_undo.trigger()
    assert window.session.range_bounds() == (low, high) and not window.session.is_range_set
    assert window.plot.range_marker_positions() == (low, high)
    assert not window.action_undo.isEnabled() and window.action_redo.isEnabled()


def test_undo_and_redo_wait_while_the_mouse_is_dragging(two_anchors, mouse):
    window = two_anchors
    first = anchors(window)[0]
    start, end = mouse.pixel(*first), mouse.pixel(480.0, 0.5)

    mouse.press(start)
    mouse.glide(start, end)
    key(window, Qt.Key.Key_Z)
    window.action_undo.trigger()
    assert len(anchors(window)) == 2 and anchors(window)[0] != first
    mouse.move(mouse.pixel(500.0, 0.4))
    mouse.release(mouse.pixel(500.0, 0.4))

    window.action_undo.trigger()
    assert anchors(window)[0] == first  # still one step


def test_switching_the_mode_in_the_middle_of_a_drag_ends_its_step(two_anchors, mouse):
    window = two_anchors
    first = anchors(window)[0]
    start, end = mouse.pixel(*first), mouse.pixel(480.0, 0.5)
    mouse.press(start)
    mouse.glide(start, end)

    window.action_baseline_mode.trigger()  # off, with the button still down
    mouse.release(end)
    window.session.add_anchor(700.0, 0.1)

    window.session.undo()
    assert len(anchors(window)) == 2 and anchors(window)[0] != first
    window.session.undo()
    assert anchors(window)[0] == first


# Typed values and buttons


def test_a_typed_value_is_one_step_which_the_shortcut_takes_back_at_once(two_peaks):
    window = two_peaks
    peak = window.session.peaks()[0]
    field = window.peak_table.value_field(peak.id, HEIGHT)

    type_into(field, "0,9")
    assert window.session.peaks()[0].height == 0.9 and field.hasFocus()
    key(window, Qt.Key.Key_Z)  # the cursor is still in the field

    assert window.session.peaks()[0] == peak
    key(window, Qt.Key.Key_Z, CTRL | SHIFT)
    assert window.session.peaks()[0].height == 0.9
    assert_screen_matches_the_session(window)


def test_while_a_value_is_being_typed_the_shortcut_undoes_only_the_typing(two_peaks):
    window = two_peaks
    peak = window.session.peaks()[0]
    field = window.peak_table.value_field(peak.id, HEIGHT)
    shown = field.text()

    type_into(field, "0,9", finish=False)
    key(window, Qt.Key.Key_Z)

    assert field.text() != "0,9"
    assert len(window.session.peaks()) == 2 and window.session.peaks()[0] == peak
    while field.text() != shown:
        key(window, Qt.Key.Key_Z)
    assert len(window.session.peaks()) == 2


def test_undo_from_the_menu_first_takes_the_value_still_being_typed(two_peaks):
    window = two_peaks
    peaks = window.session.peaks()
    type_into(window.peak_table.value_field(peaks[0].id, HEIGHT), "0,9", finish=False)

    window.action_undo.trigger()  # a menu does not take the focus

    assert window.session.peaks() == peaks  # submitted, and that is what is undone
    window.action_redo.trigger()
    assert window.session.peaks()[0].height == 0.9


def test_a_refused_value_being_typed_stops_undo(two_peaks):
    window = two_peaks
    peaks = window.session.peaks()
    type_into(window.peak_table.value_field(peaks[0].id, HEIGHT), "-1", finish=False)

    window.action_undo.trigger()

    assert window.session.peaks() == peaks
    assert window.peak_table.error_text()


def test_a_typed_value_and_the_drag_that_follows_are_two_steps(two_peaks, mouse):
    window = two_peaks
    first, second = window.session.peaks()
    type_into(window.peak_table.value_field(first.id, HEIGHT), "0,9", finish=False)

    # A real click gives the plot the focus first, which submits the value. The test's
    # events do not move the focus by themselves.
    assert window.plot.focusPolicy() & Qt.FocusPolicy.ClickFocus
    start = mouse.pixel(*second.apex)
    window.plot.setFocus()
    mouse.drag(start, mouse.pixel(360.0, 0.5))

    window.action_undo.trigger()
    assert window.session.peaks()[1] == second and window.session.peaks()[0].height == 0.9
    window.action_undo.trigger()
    assert window.session.peaks() == [first, second]


# What is on screen follows


def test_a_deleted_row_comes_back_in_its_place_with_working_controls(opened, mouse):
    window = opened
    window.action_peak_mode.trigger()
    for x, y in ((600.0, 0.2), (450.0, 0.4), (330.0, 0.6)):
        mouse.double_click(mouse.pixel(x, y))
    ids = [peak.id for peak in window.session.peaks()]

    for position in (1, 0):  # the middle one, then the first
        window.peak_table.delete_button(ids[position]).click()
        window.action_undo.trigger()
        assert window.peak_table.peak_ids() == ids
        assert_screen_matches_the_session(window)

    fields = [window.peak_table.value_field(each, HEIGHT) for each in ids]
    QTest.qWait(50)
    tops = [field.mapTo(window.peak_table, field.rect().topLeft()).y() for field in fields]
    assert tops == sorted(tops) and len(set(tops)) == 3  # on screen in the same order
    window.peak_table.delete_button(ids[1]).click()
    assert [peak.id for peak in window.session.peaks()] == [ids[0], ids[2]]


def test_undoing_a_change_of_axis_shows_the_whole_spectrum_on_the_axis_that_was(
    two_peaks, monkeypatch
):
    window = two_peaks
    peaks, view = window.session.peaks(), window.plot.x_view_range()
    monkeypatch.setattr(window, "_confirm_removing_peaks", lambda: True)
    window.action_axis[AxisUnit.EV].trigger()
    assert window.session.peaks() == []

    window.action_undo.trigger()

    assert window.session.axis is AxisUnit.NM and window.session.peaks() == peaks
    assert window.action_axis[AxisUnit.NM].isChecked()
    assert window.plot.axis_title("bottom") != window.plot.axis_title("top")
    assert window.plot.x_view_range() == pytest.approx(view, rel=0.01)
    assert_screen_matches_the_session(window)


def test_undo_keeps_the_users_zoom(two_peaks):
    window = two_peaks
    window.action_zoom_in.trigger()
    zoomed = window.plot.x_view_range()

    window.action_undo.trigger()

    assert window.plot.x_view_range() == zoomed


def test_the_panels_follow_undo_and_redo(two_anchors):
    window = two_anchors
    window.set_language(Language.EN)
    window.subtract()
    window.range_panel.set_range(350.0, 700.0)
    assert window.plot.subtracted_data()[0].size

    window.action_undo.trigger()  # the range
    assert float(window.range_panel.range_low.text()) < 350
    window.action_undo.trigger()  # Subtract
    assert window.session.subtraction is None and not window.plot.subtracted_data()[0].size
    window.action_redo.trigger()
    assert window.plot.subtracted_data()[0].size
    assert_screen_matches_the_session(window)


def test_an_old_error_message_goes_with_undo(two_peaks):
    window = two_peaks
    peak = window.session.peaks()[0]
    type_into(window.peak_table.value_field(peak.id, HEIGHT), "-1")
    window.range_panel.set_range(500.0, 400.0)
    assert window.peak_table.error_text() and window.range_panel.error_text("range")

    window.action_undo.trigger()

    assert not window.peak_table.error_text() and not window.range_panel.error_text("range")


def test_results_and_the_unsaved_marker_follow_undo_and_redo(two_peaks, tmp_path):
    window = two_peaks
    window.session.save_project(tmp_path / "work.specdecon")
    window.refresh()
    window.show_results()
    manual = window.results_window.table_rows()

    window.fit()
    fitted = window.results_window.table_rows()
    assert fitted != manual and window.isWindowModified()

    window.action_undo.trigger()
    assert window.results_window.table_rows() == manual
    assert not window.isWindowModified() and window.residual_plot.r_squared_text() == ""
    window.action_redo.trigger()
    assert window.results_window.table_rows() == fitted
    assert window.isWindowModified() and window.residual_plot.r_squared_text()
    assert_screen_matches_the_session(window)
