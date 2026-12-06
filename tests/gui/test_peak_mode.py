"""GUI smoke tests for peaks: the mouse on the plot, the Fit button and what it shows."""

import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QLabel, QMessageBox

from specdecon.core import AxisUnit
from specdecon.i18n import STRINGS, Language

NM_PER_CLICK = 5  # the mouse moves in whole pixels, each a few nm wide in the test window
A_PER_CLICK = 0.015
LEFT, RIGHT = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    window.action_axis[AxisUnit.NM].trigger()  # round numbers make the checks readable
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    return window


@pytest.fixture
def editing(opened):
    opened.action_peak_mode.trigger()
    return opened


@pytest.fixture
def one_peak(editing, mouse):
    mouse.double_click(mouse.pixel(450.0, 0.4))
    return editing


def peaks(window):
    return [(p.center, p.height, p.fwhm) for p in window.session.peaks()]


def only_peak(window):
    (peak,) = window.session.peaks()
    return peak


def handle_pixels(mouse, peak):
    """Where the apex, the left and the right handle are on screen."""
    return [mouse.pixel(*point) for point in (peak.apex, *peak.half_maximum_points())]


def drawn(window):
    """What the plot and the residual panel show of the peaks right now."""
    return (
        [y.copy() for _, y in window.plot.peak_curve_data()],
        window.plot.sum_data()[1].copy(),
        window.residual_plot.curve_data()[1].copy(),
    )


def assert_drawing_matches_the_session(window):
    curves = window.session.peak_curves()
    assert len(window.plot.peak_curve_data()) == len(curves.peaks)
    for (x, y), (_, expected) in zip(window.plot.peak_curve_data(), curves.peaks):
        np.testing.assert_array_equal(x, curves.x)
        np.testing.assert_array_equal(y, expected)
    np.testing.assert_array_equal(window.plot.sum_data()[1], curves.total)
    np.testing.assert_array_equal(
        window.residual_plot.curve_data()[1], window.session.residual_values()
    )


def plot_geometry(window):
    return window.plot.getPlotItem().viewRange(), window.plot.size()


def test_peak_mode_and_fit_need_a_spectrum(window):
    assert not window.action_peak_mode.isEnabled()
    assert not window.action_fit.isEnabled()
    assert not window.residual_plot.isVisible()


# Adding


def test_a_double_click_in_peak_mode_adds_a_gaussian_with_its_apex_there(editing, mouse):
    assert editing.residual_plot.isVisible()  # already there, so adding moves nothing
    geometry = plot_geometry(editing)

    mouse.double_click(mouse.pixel(450.0, 0.4))

    peak = only_peak(editing)
    assert peak.center == pytest.approx(450, abs=NM_PER_CLICK)
    assert peak.height == pytest.approx(0.4, abs=A_PER_CLICK)
    assert peak.fwhm == pytest.approx(60)
    assert editing.plot.peak_handle_positions() == [
        peak.apex,
        *peak.half_maximum_points(),
    ]
    assert_drawing_matches_the_session(editing)
    assert editing.plot.legend_texts() == ["Spectrum", "Peak 1", "Sum"]
    assert editing.session.anchors() == []
    assert not editing.session.is_range_set
    assert plot_geometry(editing) == geometry
    assert editing.action_fit.isEnabled()


def test_a_real_double_click_through_qt_adds_exactly_one_peak(editing, mouse):
    at = mouse.pixel(450.0, 0.4).toPoint()
    in_window: QPoint = editing.plot.viewport().mapTo(editing, at)
    handle = editing.windowHandle()

    for _ in range(2):  # two quick clicks: Qt itself recognises the double-click
        QTest.mousePress(handle, LEFT, Qt.KeyboardModifier.NoModifier, in_window, 20)
        QTest.mouseRelease(handle, LEFT, Qt.KeyboardModifier.NoModifier, in_window, 20)

    assert only_peak(editing).center == pytest.approx(450, abs=NM_PER_CLICK)


def test_single_clicks_and_right_double_clicks_add_nothing(editing, mouse):
    mouse.click(mouse.pixel(450.0, 0.4))
    mouse.click(mouse.pixel(550.0, 0.3), RIGHT)
    mouse.double_click(mouse.pixel(600.0, 0.3), RIGHT)

    assert peaks(editing) == []


def test_outside_peak_mode_a_double_click_adds_no_peak(opened, mouse):
    mouse.double_click(mouse.pixel(450.0, 0.4))

    assert peaks(opened) == []


def test_in_baseline_mode_a_double_click_adds_one_anchor_and_no_peak(opened, mouse):
    opened.action_baseline_mode.trigger()

    mouse.double_click(mouse.pixel(450.0, 0.4))

    assert peaks(opened) == []
    assert len(opened.session.anchors()) == 1


def test_only_one_editing_mode_is_on_at_a_time(opened, mouse):
    baseline, peak = opened.action_baseline_mode, opened.action_peak_mode
    baseline.trigger()
    mouse.click(mouse.pixel(300.0))

    peak.trigger()

    assert peak.isChecked() and not baseline.isChecked()
    assert opened.plot.anchor_positions() == []
    mouse.double_click(mouse.pixel(600.0, 0.3))
    assert len(peaks(opened)) == 1
    assert len(opened.session.anchors()) == 1

    baseline.trigger()

    assert baseline.isChecked() and not peak.isChecked()
    assert opened.plot.peak_handle_positions() == []
    assert len(opened.plot.anchor_positions()) == 1
    assert len(opened.plot.peak_curve_data()) == 1  # the peak itself stays on screen
    mouse.click(mouse.pixel(700.0))
    assert len(opened.session.anchors()) == 2 and len(peaks(opened)) == 1

    baseline.trigger()  # and both can be off

    assert not baseline.isChecked() and not peak.isChecked()


def test_in_peak_mode_the_range_markers_stay_put(opened, mouse):
    opened.session.set_range(300.0, 600.0)
    opened.refresh()
    opened.action_peak_mode.trigger()

    mouse.double_click(mouse.pixel(300.0, 0.4))  # on one marker
    mouse.drag(mouse.pixel(600.0), mouse.pixel(700.0))  # starting on the other

    assert [c for c, _, _ in peaks(opened)] == [pytest.approx(300, abs=NM_PER_CLICK)]
    assert opened.session.range_bounds() == (300.0, 600.0)
    assert opened.plot.range_marker_positions() == (300.0, 600.0)
    assert opened.session.anchors() == []


def test_leaving_peak_mode_gives_the_markers_back_to_the_mouse(editing, mouse):
    editing.action_peak_mode.trigger()

    mouse.drag(mouse.pixel(200.0), mouse.pixel(300.0))

    assert editing.session.range_bounds()[0] == pytest.approx(300, abs=NM_PER_CLICK)
    assert not editing.residual_plot.isVisible()  # no peaks, so nothing to show


def test_a_double_click_on_a_handle_adds_no_second_peak(one_peak, mouse):
    for at in handle_pixels(mouse, only_peak(one_peak)):
        mouse.double_click(at)

    assert len(peaks(one_peak)) == 1


# Dragging


def test_dragging_the_apex_moves_center_and_height_and_redraws_live(one_peak, mouse):
    before = only_peak(one_peak)
    picture, geometry = drawn(one_peak), plot_geometry(one_peak)
    start, end = mouse.pixel(*before.apex), mouse.pixel(520.0, 0.6)

    mouse.press(start)
    mouse.glide(start, end)

    # Still holding the button: the peak, the sum and the residual have followed.
    held = only_peak(one_peak)
    assert held.center == pytest.approx(520, abs=NM_PER_CLICK)
    assert held.height == pytest.approx(0.6, abs=A_PER_CLICK)
    assert held.fwhm == before.fwhm
    (curve_before,), sum_before, residual_before = picture
    (curve_now,), sum_now, residual_now = drawn(one_peak)
    for old, new in ((curve_before, curve_now), (sum_before, sum_now)):
        assert not np.array_equal(old, new)
    assert not np.array_equal(residual_before, residual_now)
    assert_drawing_matches_the_session(one_peak)
    mouse.release(end)

    assert only_peak(one_peak) == held
    assert plot_geometry(one_peak) == geometry  # the plot did not pan, zoom or resize


@pytest.mark.parametrize("side", [1, 2], ids=["lower x", "higher x"])
def test_dragging_a_side_handle_changes_only_the_width_and_redraws_live(one_peak, mouse, side):
    before = only_peak(one_peak)
    picture, geometry = drawn(one_peak), plot_geometry(one_peak)
    target = 380.0 if side == 1 else 520.0  # 70 nm from the center: width 140 nm
    start = handle_pixels(mouse, before)[side]
    end = QPointF(mouse.pixel(target, 0.5).x(), start.y() - 40)  # the height is ignored

    mouse.press(start)
    mouse.glide(start, end)

    held = only_peak(one_peak)
    assert (held.center, held.height) == (before.center, before.height)
    assert held.fwhm == pytest.approx(2 * abs(target - before.center), abs=2 * NM_PER_CLICK)
    assert not np.array_equal(picture[1], drawn(one_peak)[1])
    assert_drawing_matches_the_session(one_peak)
    mouse.release(end)

    assert only_peak(one_peak) == held
    assert plot_geometry(one_peak) == geometry


def test_a_handle_grabbed_off_centre_does_not_jump(one_peak, mouse):
    for index in (0, 2):  # the apex, then a side
        before = only_peak(one_peak)
        handle = handle_pixels(mouse, before)[index]
        grab = handle + QPointF(4, 3)

        mouse.drag(grab, grab + QPointF(30, 0))

        moved = handle_pixels(mouse, only_peak(one_peak))[index] - handle
        assert moved.x() == pytest.approx(30, abs=1)
        if index == 0:
            assert moved.y() == pytest.approx(0, abs=1)


def test_the_apex_can_be_dragged_over_a_range_marker_without_moving_it(one_peak, mouse):
    mouse.drag(mouse.pixel(*only_peak(one_peak).apex), mouse.pixel(200.0, 0.4))
    mouse.drag(mouse.pixel(*only_peak(one_peak).apex), mouse.pixel(300.0, 0.4))

    assert only_peak(one_peak).center == pytest.approx(300, abs=NM_PER_CLICK)
    assert not one_peak.session.is_range_set


def test_a_drag_that_starts_away_from_the_handles_pans_the_plot(one_peak, mouse):
    before = peaks(one_peak)
    left = one_peak.plot.x_view_range()[0]

    mouse.drag(mouse.pixel(650.0, 0.5), mouse.pixel(700.0, 0.5))

    assert peaks(one_peak) == before
    assert one_peak.plot.x_view_range()[0] < left
    assert one_peak.residual_plot.x_view_range() == pytest.approx(one_peak.plot.x_view_range())


def test_the_cursor_shows_what_a_drag_would_do(one_peak, mouse):
    apex, _, right = handle_pixels(mouse, only_peak(one_peak))
    viewport = one_peak.plot.viewport()

    mouse.move(apex)
    assert viewport.cursor().shape() == Qt.CursorShape.SizeAllCursor
    mouse.move(right)
    assert viewport.cursor().shape() == Qt.CursorShape.SizeHorCursor
    mouse.move(mouse.pixel(700.0, 0.5))
    assert viewport.cursor().shape() == Qt.CursorShape.ArrowCursor


def test_a_right_click_on_a_handle_deletes_that_peak(one_peak, mouse):
    mouse.double_click(mouse.pixel(650.0, 0.15))

    mouse.click(mouse.pixel(550.0, 0.5), RIGHT)  # nothing there
    assert len(peaks(one_peak)) == 2

    mouse.click(mouse.pixel(*one_peak.session.peaks()[0].apex), RIGHT)

    assert [c for c, _, _ in peaks(one_peak)] == [pytest.approx(650, abs=NM_PER_CLICK)]
    assert len(one_peak.plot.peak_curve_data()) == 1
    assert one_peak.plot.legend_texts() == ["Spectrum", "Peak 1", "Sum"]


# Fit


@pytest.fixture
def ready_to_fit(window, choose_file, perkinelmer_file, mouse):
    """A made-up spectrum in eV, baseline subtracted, three peaks placed by double-click."""
    choose_file(perkinelmer_file("Synthetic A 0.1 gl"))
    for nm in (800.0, 600.0):
        window.session.add_anchor(1239.84193 / nm, 0.0)
    window.session.set_range(1.9, 5.6)
    window.baseline_panel.subtract.click()
    window.action_peak_mode.trigger()
    for energy, height in ((3.0, 1.2), (3.75, 0.8), (5.0, 2.4)):
        mouse.double_click(mouse.pixel(energy, height))
    assert len(window.session.peaks()) == 3
    return window


def test_fit_refines_the_peaks_and_shows_r_squared_and_the_residual(ready_to_fit):
    window = ready_to_fit
    placed = peaks(window)
    assert window.residual_plot.r_squared_text() == ""

    window.action_fit.trigger()

    result = window.session.fit_result
    assert result.r_squared > 0.96  # three peaks for the four bands of the made-up spectrum
    assert peaks(window) != placed
    assert_drawing_matches_the_session(window)
    assert window.residual_plot.isVisible()
    assert window.residual_plot.r_squared_text() == f"R² = {result.r_squared:.5f}"
    assert f"R² = {result.r_squared:.5f}" in window.peaks_panel.status_text()
    assert str(result.point_count) in window.peaks_panel.status_text()
    assert window.peaks_panel.isVisible()  # brought to the front
    assert window.step_panel.highlighted_steps()[0].value == "check"


def test_after_a_fit_a_drag_removes_the_old_r_squared_and_says_so(ready_to_fit, mouse):
    window = ready_to_fit
    window.action_fit.trigger()
    apex = window.session.peaks()[0].apex

    mouse.drag(mouse.pixel(*apex), mouse.pixel(apex[0] + 0.2, apex[1]))

    assert window.session.fit_result is None
    assert window.residual_plot.r_squared_text() == ""
    assert window.peaks_panel.status_text() == STRINGS["peaks.out_of_date"][0]


def test_editing_the_baseline_after_a_fit_takes_r_squared_away(ready_to_fit):
    window = ready_to_fit
    window.action_fit.trigger()

    window.baseline_panel.apply(
        lambda: window.session.delete_anchor(window.session.anchors()[0].id)
    )

    assert window.residual_plot.r_squared_text() == ""
    assert window.peaks_panel.status_text() == STRINGS["peaks.out_of_date"][0]
    assert window.peaks_panel.data_text() == STRINGS["peaks.data_not_subtracted"][0]
    assert_drawing_matches_the_session(window)


def test_the_result_stays_on_screen_after_leaving_peak_mode(ready_to_fit):
    window = ready_to_fit
    window.action_fit.trigger()

    window.action_peak_mode.trigger()

    assert window.residual_plot.isVisible()
    assert window.residual_plot.r_squared_text().startswith("R² = ")
    assert len(window.plot.peak_curve_data()) == 3


def test_a_failing_fit_shows_a_message_and_leaves_the_peaks(
    ready_to_fit, warnings_shown
):
    window = ready_to_fit
    window.session.set_range(1.9, 3.2)  # two peaks are now centred outside
    window.refresh()
    placed = window.session.peaks()

    window.action_fit.trigger()

    ((title, text),) = warnings_shown
    assert title == "Подгонка не удалась"
    assert "2, 3" in text and "остались" in text
    assert window.session.peaks() == placed
    assert window.session.fit_result is None
    assert window.residual_plot.r_squared_text() == ""
    assert_drawing_matches_the_session(window)


# Changing the fit axis


@pytest.fixture
def dialog(monkeypatch):
    """Answer the next question boxes by pressing the button with this text."""
    asked = []

    def answer(button_text):
        def press(box):
            asked.append(box.text())
            next(b for b in box.buttons() if b.text() == button_text).click()

        monkeypatch.setattr(QMessageBox, "exec", press)

    answer.asked = asked
    return answer


def test_changing_the_axis_with_peaks_asks_first_and_cancel_keeps_everything(one_peak, dialog):
    before = peaks(one_peak)
    dialog(STRINGS["peaks.axis_cancel"][0])

    one_peak.action_axis[AxisUnit.EV].trigger()

    assert dialog.asked == [STRINGS["peaks.axis_question"][0]]
    assert one_peak.session.axis is AxisUnit.NM
    assert one_peak.action_axis[AxisUnit.NM].isChecked()
    assert peaks(one_peak) == before
    assert len(one_peak.plot.peak_curve_data()) == 1


def test_changing_the_axis_with_peaks_removes_them_once_confirmed(one_peak, dialog):
    dialog(STRINGS["peaks.axis_confirm"][0])

    one_peak.action_axis[AxisUnit.EV].trigger()

    assert one_peak.session.axis is AxisUnit.EV
    assert one_peak.action_axis[AxisUnit.EV].isChecked()
    assert peaks(one_peak) == []
    assert one_peak.plot.peak_curve_data() == []
    assert one_peak.plot.sum_data()[0].size == 0
    assert one_peak.residual_plot.curve_data()[0].size == 0
    assert one_peak.plot.legend_texts() == []


def test_without_peaks_the_axis_changes_without_a_question(editing, dialog):
    dialog("no such button")  # would fail if asked

    editing.action_axis[AxisUnit.EV].trigger()

    assert editing.session.axis is AxisUnit.EV
    assert dialog.asked == []


def test_another_file_takes_the_peaks_off_the_screen(
    one_peak, choose_file, perkinelmer_file, discard_changes
):
    choose_file(perkinelmer_file("Synthetic A 0.05 gl"))

    assert one_peak.plot.peak_curve_data() == []
    assert one_peak.plot.peak_handle_positions() == []
    assert one_peak.residual_plot.curve_data()[0].size == 0


def test_the_peaks_panel_follows_the_language_switch(ready_to_fit):
    window = ready_to_fit
    window.action_fit.trigger()
    result = window.session.fit_result
    values = {
        "{count}": "3",
        "{points}": str(result.point_count),
        "{r_squared}": f"{result.r_squared:.5f}",
    }

    for language, column in [(Language.RU, 0), (Language.EN, 1)]:
        window.action_language[language].trigger()
        shown = [w.text() for w in window.peaks_panel.findChildren(QLabel) if w.text()]
        shown += [w.text() for w in window.peaks_panel.findChildren(QAbstractButton) if w.text()]
        shown += [window.peaks_dock.windowTitle(), window.action_fit.text()]
        allowed = set()
        for entry in STRINGS.values():
            text = entry[column]
            for placeholder, value in values.items():
                text = text.replace(placeholder, value)
            # A button made of a menu action drops the "…" that ends its name.
            allowed |= {text, text.removesuffix("…")}
        assert len(shown) >= 7
        assert set(shown) <= allowed
        assert window.residual_plot.axis_title("left") == "Residual"
