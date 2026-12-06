"""GUI smoke tests for zooming: the toolbar tools, the trackpad and wheel, and the hint."""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QNativeGestureEvent, QPointingDevice, QWheelEvent
from PySide6.QtWidgets import QApplication

from specdecon.core import AxisUnit
from specdecon.i18n import STRINGS, Language

NM = 5  # one mouse pixel is a few nm wide in the test window
A = 0.02


@pytest.fixture
def opened(window, choose_file, perkinelmer_file, mouse):
    window.action_axis[AxisUnit.NM].trigger()  # round numbers make the checks readable
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    mouse.pixel(500.0)  # waits until the layout has settled
    return window


def view(window):
    (x_low, x_high), (y_low, y_high) = window.plot.getPlotItem().viewRange()
    return x_low, x_high, y_low, y_high


def size(window):
    x_low, x_high, y_low, y_high = view(window)
    return x_high - x_low, y_high - y_low


def drag_box(mouse, first=(500.0, 0.2), second=(700.0, 0.05)):
    mouse.drag(mouse.pixel(*first), mouse.pixel(*second))


def assert_shows_box(window, first=(500.0, 0.2), second=(700.0, 0.05)):
    x_low, x_high, y_low, y_high = view(window)
    assert (x_low, x_high) == (
        pytest.approx(min(first[0], second[0]), abs=NM),
        pytest.approx(max(first[0], second[0]), abs=NM),
    )
    assert (y_low, y_high) == (
        pytest.approx(min(first[1], second[1]), abs=A),
        pytest.approx(max(first[1], second[1]), abs=A),
    )


def test_the_zoom_tools_are_on_screen_in_the_toolbar(opened):
    for action in (
        opened.action_zoom_box,
        opened.action_zoom_in,
        opened.action_zoom_out,
        opened.action_reset_view,
    ):
        # In a toolbar's row, not hidden behind its » button.
        button = opened.zoom_toolbar.widgetForAction(action)
        assert button.isVisible() and action.isEnabled()
    assert opened.action_zoom_box.isCheckable() and not opened.action_zoom_box.isChecked()


def test_zooming_needs_a_spectrum(window):
    for action in (window.action_zoom_box, window.action_zoom_in, window.action_zoom_out):
        assert not action.isEnabled()


def test_with_the_magnifier_a_dragged_box_fills_the_plot(opened, mouse):
    opened.action_zoom_box.trigger()

    drag_box(mouse)

    assert_shows_box(opened)
    assert opened.residual_plot.x_view_range() == pytest.approx(opened.plot.x_view_range())
    assert not opened.session.is_range_set


def test_the_box_may_be_dragged_in_any_direction(opened, mouse):
    opened.action_zoom_box.trigger()

    drag_box(mouse, (700.0, 0.05), (500.0, 0.2))

    assert_shows_box(opened)


def test_a_slip_of_the_hand_with_the_magnifier_does_not_zoom(opened, mouse):
    opened.action_zoom_box.trigger()
    before = view(opened)
    start = mouse.pixel(500.0, 0.3)

    mouse.drag(start, start + QPointF(60, 2))  # a box two pixels high

    assert view(opened) == before


def test_without_the_magnifier_a_drag_pans(opened, mouse):
    opened.action_zoom_box.trigger()
    opened.action_zoom_box.trigger()
    before = size(opened)
    left = view(opened)[0]

    drag_box(mouse)

    assert size(opened) == pytest.approx(before)
    assert view(opened)[0] < left  # the spectrum was pulled to the right


def test_zoom_in_and_zoom_out_buttons_work_about_the_middle(opened):
    width, height = size(opened)
    middle = sum(view(opened)[:2]) / 2

    opened.action_zoom_in.trigger()

    assert size(opened) == (pytest.approx(width / 1.5), pytest.approx(height / 1.5))
    assert sum(view(opened)[:2]) / 2 == pytest.approx(middle)

    opened.action_zoom_out.trigger()
    opened.action_zoom_out.trigger()

    assert size(opened) == (pytest.approx(width * 1.5), pytest.approx(height * 1.5))


def test_show_whole_spectrum_brings_the_view_back(opened, mouse):
    whole = view(opened)
    opened.action_zoom_box.trigger()
    drag_box(mouse)
    opened.action_zoom_in.trigger()
    assert view(opened) != pytest.approx(whole, rel=0.01)

    opened.action_reset_view.trigger()

    assert view(opened) == pytest.approx(whole, rel=0.01)


def test_zoom_survives_a_redraw(opened, mouse):
    opened.action_zoom_box.trigger()
    drag_box(mouse)
    zoomed = view(opened)

    opened.action_baseline_mode.trigger()

    assert view(opened)[:2] == pytest.approx(zoomed[:2])


# The magnifier and the editing modes


def anchors(window):
    return [(a.x, a.y) for a in window.session.anchors()]


def test_with_the_magnifier_on_baseline_editing_is_set_aside(opened, mouse):
    opened.action_baseline_mode.trigger()
    mouse.click(mouse.pixel(300.0, 0.4))
    placed = anchors(opened)
    ((x, y),) = placed
    opened.action_zoom_box.trigger()
    assert opened.action_baseline_mode.isChecked()  # still on, for afterwards

    mouse.click(mouse.pixel(600.0, 0.3))
    mouse.double_click(mouse.pixel(600.0, 0.3))
    mouse.click(mouse.pixel(x, y), Qt.MouseButton.RightButton)

    assert anchors(opened) == placed

    drag_box(mouse, (x, y), (500.0, 0.05))  # the box starts on the anchor

    assert anchors(opened) == placed
    assert view(opened)[1] == pytest.approx(500, abs=NM)
    assert opened.plot.anchor_positions() == placed  # they stay in sight

    opened.action_zoom_box.trigger()
    mouse.click(mouse.pixel(450.0, 0.07))

    assert len(anchors(opened)) == 2


def test_with_the_magnifier_on_peak_editing_is_set_aside(opened, mouse):
    opened.action_peak_mode.trigger()
    mouse.double_click(mouse.pixel(410.0, 0.2))
    peaks = opened.session.peaks()
    apex = opened.plot.peak_handle_positions()[0]
    opened.action_zoom_box.trigger()

    mouse.double_click(mouse.pixel(600.0, 0.3))
    mouse.click(mouse.pixel(*apex), Qt.MouseButton.RightButton)
    drag_box(mouse, apex, (600.0, 0.05))  # the box starts on the peak's top

    assert opened.session.peaks() == peaks
    assert view(opened)[1] == pytest.approx(600, abs=NM)

    opened.action_zoom_box.trigger()
    mouse.double_click(mouse.pixel(500.0, 0.15))

    assert len(opened.session.peaks()) == 2


def test_with_the_magnifier_on_the_range_markers_stay_put(opened, mouse):
    opened.session.set_range(300.0, 600.0)
    opened.refresh()
    opened.action_zoom_box.trigger()

    mouse.drag(mouse.pixel(300.0, 0.3), mouse.pixel(500.0, 0.1))

    assert opened.session.range_bounds() == (300.0, 600.0)
    assert view(opened)[:2] == (pytest.approx(300, abs=NM), pytest.approx(500, abs=NM))

    opened.action_zoom_box.trigger()
    mouse.drag(mouse.pixel(300.0), mouse.pixel(350.0))

    assert opened.session.range_bounds()[0] == pytest.approx(350, abs=NM)


@pytest.mark.parametrize("mode", ["action_baseline_mode", "action_peak_mode"])
def test_turning_on_an_editing_mode_puts_the_magnifier_away(opened, mode):
    opened.action_zoom_box.trigger()

    getattr(opened, mode).trigger()

    assert not opened.action_zoom_box.isChecked()


def test_with_the_magnifier_on_the_cursor_is_a_cross(opened, mouse):
    opened.action_baseline_mode.trigger()
    mouse.click(mouse.pixel(300.0, 0.4))
    ((x, y),) = anchors(opened)
    opened.action_zoom_box.trigger()

    mouse.move(mouse.pixel(x, y))

    assert opened.plot.viewport().cursor().shape() == Qt.CursorShape.CrossCursor

    opened.action_zoom_box.trigger()
    mouse.move(mouse.pixel(x, y) + QPointF(1, 0))

    assert opened.plot.viewport().cursor().shape() == Qt.CursorShape.SizeAllCursor


# The trackpad and the mouse wheel, as the hint describes them


def scroll(window, at: QPointF, clicks: int):
    """Turn the wheel, or scroll with two fingers; positive is away from the user."""
    viewport = window.plot.viewport()
    event = QWheelEvent(
        at,
        QPointF(viewport.mapToGlobal(at.toPoint())),
        QPoint(),
        QPoint(0, 120 * clicks),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(viewport, event)


def pinch(window, at: QPointF, value: float):
    """One step of a trackpad pinch; positive is fingers moving apart."""
    viewport = window.plot.viewport()
    event = QNativeGestureEvent(
        Qt.NativeGestureType.ZoomNativeGesture,
        QPointingDevice.primaryPointingDevice(),
        2,
        at,
        at,
        QPointF(viewport.mapToGlobal(at.toPoint())),
        value,
        QPointF(),
    )
    QApplication.sendEvent(viewport, event)


def test_the_wheel_or_two_finger_scroll_zooms_in_and_out(opened, mouse):
    width, height = size(opened)
    at = mouse.pixel(600.0, 0.3)

    scroll(opened, at, 2)

    assert size(opened)[0] < width and size(opened)[1] < height
    zoomed = size(opened)[0]

    scroll(opened, at, -1)

    assert size(opened)[0] > zoomed


def test_pinching_apart_zooms_in_about_the_fingers(opened, mouse):
    width, height = size(opened)
    at = mouse.pixel(600.0, 0.3)

    pinch(opened, at, 0.25)

    assert size(opened) == (pytest.approx(width / 1.25), pytest.approx(height / 1.25))
    # What was under the fingers still is.
    now = mouse.pixel(600.0, 0.3)
    assert (now.x(), now.y()) == (pytest.approx(at.x(), abs=2), pytest.approx(at.y(), abs=2))

    pinch(opened, now, -0.2)

    assert size(opened) == (pytest.approx(width), pytest.approx(height))


# The hint above the plot


@pytest.mark.parametrize(("language", "column"), [(Language.RU, 0), (Language.EN, 1)])
def test_a_hint_above_the_plot_says_how_to_zoom_and_go_back(opened, language, column):
    opened.action_language[language].trigger()
    hint = opened.zoom_hint

    assert hint.isVisible()
    assert hint.text() == STRINGS["zoom.hint"][column]
    # It names the buttons exactly as they are on screen.
    assert f"“{opened.action_zoom_box.text()}”" in hint.text().replace("«", "“").replace("»", "”")
    assert opened.action_reset_view.text() in hint.text()
    # In the row just above the plot, with all of its text showing.
    bottom = hint.mapTo(opened, QPoint(0, hint.height())).y()
    assert 0 <= opened.plot.mapTo(opened, QPoint()).y() - bottom < 20
    assert hint.height() >= hint.heightForWidth(hint.width())

    opened.action_zoom_box.trigger()

    assert hint.text() == STRINGS["zoom.hint_box_on"][column]


def test_the_zoom_buttons_follow_the_language_switch(opened):
    actions = {
        "action.zoom_box": opened.action_zoom_box,
        "action.zoom_in": opened.action_zoom_in,
        "action.zoom_out": opened.action_zoom_out,
    }
    for language, column in [(Language.RU, 0), (Language.EN, 1)]:
        opened.action_language[language].trigger()
        for key, action in actions.items():
            assert action.text() == STRINGS[key][column]
        assert opened.zoom_toolbar.windowTitle() == STRINGS["toolbar.zoom"][column]


# Subtract and the user's zoom. It fits the view to the subtracted curve only while
# the user has not zoomed.


def zoom_with_the_magnifier(window, mouse):
    window.action_zoom_box.trigger()
    drag_box(mouse)
    window.action_zoom_box.trigger()


def zoom_with_the_button(window, mouse):
    window.action_zoom_in.trigger()
    window.action_zoom_in.trigger()


def zoom_with_the_wheel(window, mouse):
    scroll(window, mouse.pixel(600.0, 0.1), 3)


def zoom_by_pinching(window, mouse):
    pinch(window, mouse.pixel(600.0, 0.1), 0.5)


def pan_by_dragging(window, mouse):
    mouse.drag(mouse.pixel(500.0, 0.3), mouse.pixel(520.0, 0.5))


def place_tail_anchors(window):
    for nm in (600.0, 800.0):
        window.session.add_anchor(nm, 0.0)
    window.refresh()


def assert_shows_all_of_the_subtracted_spectrum(window):
    low, high = view(window)[2:]
    subtracted = window.session.subtraction.subtracted
    assert low <= subtracted.min() and high >= subtracted.max()


@pytest.mark.parametrize(
    "zoom",
    [
        zoom_with_the_magnifier,
        zoom_with_the_button,
        zoom_with_the_wheel,
        zoom_by_pinching,
        pan_by_dragging,
    ],
)
def test_subtract_keeps_a_view_the_user_has_chosen(opened, mouse, zoom):
    place_tail_anchors(opened)
    zoom(opened, mouse)
    chosen = view(opened)
    opened.baseline_panel.subtract.click()

    assert opened.session.subtraction is not None
    assert view(opened) == pytest.approx(chosen)
    # And the view really did not show it all: fitting it would have changed the view.
    assert chosen[3] < opened.session.subtraction.subtracted.max()


def view_where_the_subtracted_spectrum_does_not_fit(window):
    """Narrow the view as the program might, not the user, so that Subtract has to widen it."""
    window.plot.setYRange(0.05, 0.2, padding=0)


@pytest.mark.parametrize("start_again", ["show whole spectrum", "open a file"])
def test_subtract_fits_the_view_again_once_the_users_zoom_is_gone(
    opened, mouse, choose_file, perkinelmer_file, start_again
):
    zoom_with_the_button(opened, mouse)
    if start_again == "open a file":
        choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    else:
        opened.action_reset_view.trigger()
    place_tail_anchors(opened)
    view_where_the_subtracted_spectrum_does_not_fit(opened)

    opened.baseline_panel.subtract.click()

    assert_shows_all_of_the_subtracted_spectrum(opened)


def test_a_slip_with_the_magnifier_is_not_a_zoom(opened, mouse):
    opened.action_zoom_box.trigger()
    start = mouse.pixel(500.0, 0.3)
    mouse.drag(start, start + QPointF(60, 2))
    opened.action_zoom_box.trigger()
    place_tail_anchors(opened)
    view_where_the_subtracted_spectrum_does_not_fit(opened)

    opened.baseline_panel.subtract.click()

    assert_shows_all_of_the_subtracted_spectrum(opened)
