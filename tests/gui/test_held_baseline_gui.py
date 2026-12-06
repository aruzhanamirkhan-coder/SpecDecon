"""GUI smoke test: the dashed part of the baseline, and the hint that explains it."""

import numpy as np
import pytest
from PySide6.QtCore import Qt

from specdecon.core import Action, AxisUnit
from specdecon.i18n import Language


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    window.action_axis[AxisUnit.NM].trigger()
    window.action_language[Language.EN].trigger()
    choose_file(perkinelmer_file("Synthetic A 0.02 gl"))
    return window


def add_anchors(window, *wavelengths):
    for nm in wavelengths:
        window._add_anchor(float(nm), 0.0)  # what a click on the plot does


def held_span(window):
    x, _ = window.plot.held_baseline_data()
    x = x[np.isfinite(x)]
    return None if not x.size else (x.min(), x.max())


def test_the_dashes_and_the_hint_follow_the_anchors(opened):
    panel = opened.baseline_panel
    plot_width = opened.plot.plot_width()

    add_anchors(opened, 540, 800)

    assert held_span(opened) == (200.0, 540.0)
    assert opened.plot.held_baseline_style() == Qt.PenStyle.DashLine
    assert opened.plot.solid_baseline_span() == (540.0, 800.0)  # no line under the dashes
    assert opened.plot.baseline_data()[0].min() == 200.0  # the whole baseline is drawn
    hint = panel.held_hint_text()
    assert "last anchor (540 nm)" in hint and "near 200 nm" in hint
    assert "narrow the working range" in hint and "edge band" in hint
    assert panel.hide_hint.isVisibleTo(panel)
    assert opened.plot.plot_width() == plot_width  # the panel did not widen
    assert panel.subtract.isEnabled()
    panel.subtract.click()
    assert opened.session.subtraction is not None

    add_anchors(opened, 205)

    assert held_span(opened) is None
    assert opened.plot.solid_baseline_span() == (200.0, 800.0)
    assert panel.held_hint_text() == ""
    assert not panel.hide_hint.isVisibleTo(panel)

    opened.undo()

    assert held_span(opened) == (200.0, 540.0)
    assert "200 nm" in panel.held_hint_text()

    opened.action_language[Language.RU].trigger()

    assert "540 нм" in panel.held_hint_text() and "200 нм" in panel.held_hint_text()
    assert "фон" in panel.held_hint_text()
    assert opened.plot.plot_width() == plot_width

    opened.action_axis[AxisUnit.EV].trigger()

    assert "2.30 эВ" in panel.held_hint_text() and "6.20 эВ" in panel.held_hint_text()


def test_the_hint_names_both_ends_when_neither_is_reached(opened):
    add_anchors(opened, 300, 540)

    hint = opened.baseline_panel.held_hint_text()

    assert "(300 and 540 nm)" in hint and "near 200 or 800 nm" in hint


def test_dont_show_again_is_saved_in_the_project_and_is_one_undo_step(opened, tmp_path):
    panel = opened.baseline_panel
    add_anchors(opened, 540, 800)
    path = tmp_path / "work.specdecon"
    opened.session.save_project(path)
    opened.refresh()

    panel.hide_hint.click()

    assert panel.held_hint_text() == "" and not panel.hide_hint.isVisibleTo(panel)
    assert held_span(opened) == (200.0, 540.0)  # the dashes stay
    assert opened.isWindowModified()
    assert opened.session.undo_action is Action.DISMISS_BASELINE_HINT
    assert "Hide hint" in opened.action_undo.text()

    opened.save_project()
    opened.undo()

    assert "540 nm" in panel.held_hint_text()

    opened.redo()
    opened.open_project(str(path))

    assert panel.held_hint_text() == ""


def test_the_settings_switch_hides_the_hint_everywhere(opened, open_window, perkinelmer_file):
    add_anchors(opened, 540, 800)
    assert opened.action_held_hint.isChecked()  # on until switched off
    assert opened.action_held_hint in opened.settings_menu.actions()

    opened.action_held_hint.trigger()

    assert opened.baseline_panel.held_hint_text() == ""
    assert held_span(opened) == (200.0, 540.0)
    assert not opened.session.baseline_hint_dismissed  # not a matter of this project

    # Another window, as after a restart, and another spectrum.
    later = open_window()
    later.action_axis[AxisUnit.NM].trigger()
    later.session.load(perkinelmer_file("Synthetic A 0.05 gl"))
    later.show_loaded_spectrum()
    add_anchors(later, 540, 800)

    assert held_span(later) == (200.0, 540.0)
    assert not later.action_held_hint.isChecked()
    assert later.baseline_panel.held_hint_text() == ""

    later.action_held_hint.trigger()

    assert later.baseline_panel.held_hint_text() != ""
