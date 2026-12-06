"""GUI smoke tests for the baseline: the mouse on the plot and the baseline panel."""

import numpy as np
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QPushButton, QToolButton

from specdecon.core import AxisUnit, BaselineInterpolation
from specdecon.i18n import STRINGS, Language

NM_PER_CLICK = 5  # the mouse moves in whole pixels, each a few nm wide in the test window
A_PER_CLICK = 0.01
RIGHT = Qt.MouseButton.RightButton


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    window.action_axis[AxisUnit.NM].trigger()  # round numbers make the checks readable
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    return window


@pytest.fixture
def editing(opened):
    opened.action_baseline_mode.trigger()
    return opened


@pytest.fixture
def free(editing):
    """Baseline mode with snap off, so anchors go exactly where the mouse is."""
    editing.baseline_panel.snap.click()
    return editing


def anchors(window):
    return [(a.x, a.y) for a in window.session.anchors()]


def near(x, y):
    return (pytest.approx(x, abs=NM_PER_CLICK), pytest.approx(y, abs=A_PER_CLICK))


def spectrum_y(window, nm):
    return np.interp(nm, window.session.spectrum.wavelength_nm, window.session.spectrum.absorbance)


def test_a_click_in_baseline_mode_adds_an_anchor_on_the_spectrum(editing, mouse):
    mouse.click(mouse.pixel(500.0, 0.3))

    ((x, y),) = anchors(editing)
    assert x == pytest.approx(500, abs=NM_PER_CLICK)
    assert y == pytest.approx(spectrum_y(editing, x), abs=1e-3)  # snapped, not 0.3
    assert editing.plot.anchor_positions() == [(x, y)]


def test_with_snap_off_the_anchor_goes_where_the_mouse_is(free, mouse):
    mouse.click(mouse.pixel(500.0, 0.3))

    assert anchors(free) == [near(500, 0.3)]


def test_outside_baseline_mode_a_click_adds_nothing(opened, mouse):
    mouse.click(mouse.pixel(500.0, 0.3))
    mouse.click(mouse.pixel(500.0, 0.3), RIGHT)

    assert anchors(opened) == []


def test_baseline_mode_needs_a_spectrum(window):
    assert not window.action_baseline_mode.isEnabled()
    assert not window.baseline_panel.subtract.isEnabled()


def test_in_baseline_mode_a_click_on_a_range_marker_adds_an_anchor(opened, mouse):
    opened.session.set_range(300.0, 600.0)
    opened.refresh()
    opened.action_baseline_mode.trigger()

    mouse.click(mouse.pixel(300.0))
    mouse.drag(mouse.pixel(600.0), mouse.pixel(700.0))  # starts on the other marker

    assert [x for x, _ in anchors(opened)] == [pytest.approx(300, abs=NM_PER_CLICK)]
    assert opened.session.range_bounds() == (300.0, 600.0)
    assert opened.plot.range_marker_positions() == (300.0, 600.0)


def test_leaving_baseline_mode_gives_the_markers_back_to_the_mouse(editing, mouse):
    editing.action_baseline_mode.trigger()

    mouse.drag(mouse.pixel(200.0), mouse.pixel(300.0))

    assert editing.session.range_bounds()[0] == pytest.approx(300, abs=NM_PER_CLICK)
    assert anchors(editing) == []


def test_a_click_on_a_highlighted_saturated_point_also_adds_an_anchor(
    window, choose_file, perkinelmer_file, mouse
):
    window.action_axis[AxisUnit.NM].trigger()
    choose_file(perkinelmer_file("Synthetic A 0.5 gl"))
    window.session.set_saturation_threshold(9.9)
    window.refresh()
    window.action_baseline_mode.trigger()

    mouse.click(mouse.pixel(324.0, 10.0))

    assert len(anchors(window)) == 1


def test_dragging_an_anchor_moves_it_and_redraws_the_baseline_live(free, mouse):
    for x, y in ((300.0, 0.4), (500.0, 0.3), (700.0, 0.2)):
        mouse.click(mouse.pixel(x, y))
    before = free.plot.baseline_data()[1].copy()
    view = free.plot.getPlotItem().viewRange()
    start, end = mouse.pixel(500.0, 0.3), mouse.pixel(550.0, 0.6)

    mouse.press(start)
    mouse.glide(start, end)

    # Still holding the button: the anchor and the curve have already followed.
    assert anchors(free)[1] == near(550, 0.6)
    assert not np.array_equal(free.plot.baseline_data()[1], before)
    mouse.release(end)

    assert len(anchors(free)) == 3
    assert anchors(free)[1] == near(550, 0.6)
    assert free.plot.getPlotItem().viewRange() == view  # the plot did not pan or rescale


def test_an_anchor_grabbed_off_centre_does_not_jump(free, mouse):
    mouse.click(mouse.pixel(500.0, 0.3))
    ((x, y),) = anchors(free)
    grab = mouse.pixel(x, y) + QPointF(4, 3)

    mouse.drag(grab, grab + QPointF(40, 0))

    ((new_x, new_y),) = anchors(free)
    moved = mouse.pixel(new_x, new_y) - mouse.pixel(x, y)
    assert (moved.x(), moved.y()) == (pytest.approx(40, abs=1), pytest.approx(0, abs=1))


def test_an_anchor_on_top_of_a_range_marker_is_the_thing_dragged(free, mouse):
    mouse.click(mouse.pixel(200.0, 0.3))

    mouse.drag(mouse.pixel(200.0, 0.3), mouse.pixel(300.0, 0.3))

    assert anchors(free) == [near(300, 0.3)]
    assert not free.session.is_range_set


def test_an_anchor_removed_in_the_middle_of_a_drag_ends_the_drag_quietly(free, mouse, capsys):
    mouse.click(mouse.pixel(500.0, 0.3))
    ((x, y),) = anchors(free)
    view = free.plot.getPlotItem().viewRange()
    start, middle = mouse.pixel(x, y), mouse.pixel(550.0, 0.4)
    mouse.press(start)
    mouse.glide(start, middle)

    free.session.delete_anchor(free.session.anchors()[0].id)  # as another file would
    free.refresh()
    mouse.glide(middle, mouse.pixel(600.0, 0.5))
    mouse.release(mouse.pixel(600.0, 0.5))

    assert anchors(free) == []
    assert free.plot.getPlotItem().viewRange() == view
    printed = capsys.readouterr()
    assert "Error" not in printed.out + printed.err  # pyqtgraph only prints them


def test_a_drag_that_starts_away_from_anchors_pans_the_plot(free, mouse):
    mouse.click(mouse.pixel(500.0, 0.3))
    placed = anchors(free)
    left = free.plot.x_view_range()[0]

    mouse.drag(mouse.pixel(400.0, 0.5), mouse.pixel(450.0, 0.5))

    assert anchors(free) == placed
    assert free.plot.x_view_range()[0] < left


def test_a_click_on_an_anchor_adds_nothing_and_a_right_click_deletes_it(free, mouse):
    mouse.click(mouse.pixel(300.0, 0.4))
    mouse.click(mouse.pixel(600.0, 0.2))

    mouse.click(mouse.pixel(300.0, 0.4))
    assert len(anchors(free)) == 2

    mouse.click(mouse.pixel(450.0, 0.5), RIGHT)  # nothing there
    assert len(anchors(free)) == 2

    mouse.click(mouse.pixel(300.0, 0.4), RIGHT)
    assert anchors(free) == [near(600, 0.2)]


def test_subtract_shows_the_subtracted_spectrum_and_the_baseline(free, mouse):
    panel = free.baseline_panel
    mouse.click(mouse.pixel(300.0, 0.4))

    panel.subtract.click()

    assert "две" in panel.error_text()  # too few anchors yet
    assert free.plot.subtracted_data()[0].size == 0

    mouse.click(mouse.pixel(700.0, 0.2))
    assert panel.error_text() == ""
    view_x = free.plot.x_view_range()

    panel.subtract.click()

    result = free.session.subtraction
    np.testing.assert_array_equal(free.plot.subtracted_data()[1], result.subtracted)
    assert len(free.plot.baseline_data()[0]) >= 601
    assert free.plot.curve_data()[1][-1] == pytest.approx(
        free.session.spectrum.absorbance[-1]
    )  # the measured spectrum stays on screen
    assert free.plot.legend_texts() == ["Spectrum", "Baseline", "Subtracted"]
    assert free.plot.x_view_range() == view_x
    low, high = free.plot.getPlotItem().viewRange()[1]
    assert low <= result.subtracted.min() and high >= result.subtracted.max()

    mouse.drag(mouse.pixel(700.0, 0.2), mouse.pixel(700.0, 0.1))

    assert free.session.subtraction is None
    assert free.plot.subtracted_data()[0].size == 0
    assert free.plot.legend_texts() == ["Spectrum", "Baseline"]


def test_the_legend_does_not_get_in_the_way_of_anchors(free, mouse):
    mouse.click(mouse.pixel(300.0, 0.4))
    mouse.click(mouse.pixel(600.0, 0.2))
    legend = free.plot.legend_rect()
    left_half = QPointF(legend.left() + 12, legend.center().y())  # the line samples

    mouse.click(left_half)

    assert len(anchors(free)) == 3
    assert free.plot.legend_rect() == legend
    assert free.plot.baseline_data()[0].size > 0
    x_range = free.plot.x_view_range()
    mouse.drag(legend.center(), legend.center() + QPointF(60, 40))
    assert free.plot.legend_rect().topLeft() == legend.topLeft()  # panned instead
    assert free.plot.x_view_range() != x_range


def test_the_panel_chooses_interpolation_and_snap(qtbot, free, mouse):
    panel = free.baseline_panel
    assert panel.interpolation.currentText() == "Spline"
    assert [panel.interpolation.itemText(i) for i in range(3)] == ["Line", "Spline", "BSpline"]
    for x, y in ((300.0, 0.4), (500.0, 0.1), (700.0, 0.3)):
        mouse.click(mouse.pixel(x, y))
    spline = free.plot.baseline_data()[1].copy()

    qtbot.keyClick(panel.interpolation, Qt.Key.Key_Down)

    assert free.session.baseline_interpolation is BaselineInterpolation.BSPLINE
    assert not np.allclose(free.plot.baseline_data()[1], spline)
    assert not free.session.snap_to_spectrum
    panel.snap.click()
    assert free.session.snap_to_spectrum and panel.snap.isChecked()


def test_anchors_follow_the_axis_switch_and_leave_with_the_file(
    free, mouse, choose_file, perkinelmer_file, discard_changes
):
    mouse.click(mouse.pixel(300.0, 0.4))
    mouse.click(mouse.pixel(600.0, 0.2))
    in_nm = anchors(free)

    free.action_axis[AxisUnit.EV].trigger()

    shown = free.plot.anchor_positions()
    assert [x for x, _ in shown] == pytest.approx([1239.84193 / x for x, _ in reversed(in_nm)])

    choose_file(perkinelmer_file("Synthetic A 0.05 gl"))

    assert anchors(free) == []
    assert free.plot.anchor_positions() == []
    assert free.plot.baseline_data()[0].size == 0
    assert free.plot.legend_texts() == []


def test_anchors_are_only_shown_while_they_can_be_edited(free, mouse):
    mouse.click(mouse.pixel(300.0, 0.4))
    mouse.click(mouse.pixel(600.0, 0.2))

    free.action_baseline_mode.trigger()

    assert free.plot.anchor_positions() == []
    assert free.plot.baseline_data()[0].size > 0


def test_the_baseline_panel_follows_the_language_switch(free, mouse):
    panel = free.baseline_panel
    mouse.click(mouse.pixel(300.0, 0.4))
    mouse.click(mouse.pixel(600.0, 0.2))
    # The hint names places, so it is no fixed text: see test_held_baseline_gui.py.
    free.session.dismiss_baseline_hint()

    def shown():
        texts = [w.text() for w in panel.findChildren(QLabel) if w.text()]
        for kind in (QPushButton, QCheckBox, QToolButton):
            texts += [w.text() for w in panel.findChildren(kind) if w.text()]
        texts += [panel.interpolation.itemText(i) for i in range(panel.interpolation.count())]
        texts.append(free.baseline_dock.windowTitle())
        texts.append(free.action_baseline_mode.text())
        return texts

    for language, column in [(Language.RU, 0), (Language.EN, 1)]:
        free.action_language[language].trigger()
        allowed = {entry[column].replace("{count}", "2") for entry in STRINGS.values()}
        assert len(shown()) >= 12
        assert set(shown()) <= allowed
