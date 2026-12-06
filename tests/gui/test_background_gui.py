"""GUI smoke tests: the fitted background to compare with, and as the baseline."""

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from specdecon.core import Action, AxisUnit, BackgroundModel, BackgroundParameter
from specdecon.i18n import Language

# nm, on Synthetic A 0.02 gl: places a user might mark, short of 200 nm.
ANCHORS = (206.0, 212.0, 302.0, 540.0, 650.0, 800.0)


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    window.action_axis[AxisUnit.NM].trigger()
    window.action_language[Language.EN].trigger()
    choose_file(perkinelmer_file("Synthetic A 0.02 gl"))
    return window


def add_anchors(window, *wavelengths):
    for nm in wavelengths:
        window._add_anchor(float(nm), 0.0)  # what a click on the plot does


def section(window):
    return window.baseline_panel.background


def choose_model(window, model):
    box = section(window).model
    index = box.findData(model)
    box.setCurrentIndex(index)
    box.activated.emit(index)  # as a choice with the mouse does


def preview_shown(window):
    return window.plot.background_preview_data()[0].size > 0


def test_the_button_shows_the_background_dashed_beside_the_manual_baseline(opened):
    add_anchors(opened, *ANCHORS)
    manual = opened.plot.baseline_data()
    plot_width = opened.plot.plot_width()
    part = section(opened)
    assert not preview_shown(opened) and not part.use.isEnabled()
    assert not part.back.isVisibleTo(part)

    part.show_button.click()

    x, y = opened.plot.background_preview_data()
    fit = opened.session.fit_background(BackgroundModel.POWER_LAW)
    np.testing.assert_array_equal(
        np.sort(y), np.sort(opened.session.background_curve(fit)[1])
    )
    assert (x.min(), x.max()) == (200.0, 800.0)
    assert opened.plot.background_preview_style() == Qt.PenStyle.DashLine
    assert "Background fit" in opened.plot.legend_texts()
    text = part.preview_text()
    n = fit.value_of(BackgroundParameter.N)
    assert "a·λ" in text and f"n = {n:.5g} ± " in text and "6 points" in text
    assert "standard error" in text
    assert "edge band" in part.edge_note_text()
    # Only a look: the baseline is still the manual one, and there is nothing to undo.
    for before, now in zip(manual, opened.plot.baseline_data()):
        np.testing.assert_array_equal(before, now)
    assert opened.session.background_baseline is None
    assert opened.session.undo_action is Action.ADD_ANCHOR
    assert opened.plot.plot_width() == plot_width  # the panel did not widen

    part.constant.click()
    choose_model(opened, BackgroundModel.EXPONENTIAL)

    assert "E₀" in part.preview_text() and "c = " in part.preview_text()

    part.show_button.click()

    assert not preview_shown(opened) and part.preview_text() == ""
    assert "Background fit" not in opened.plot.legend_texts()


def test_too_few_anchors_are_explained_in_both_languages(opened):
    add_anchors(opened, 540, 800)
    part = section(opened)

    part.show_button.click()

    assert not preview_shown(opened) and not part.use.isEnabled()
    assert "at least 3 anchors, and there are 2" in part.preview_text()

    opened.action_language[Language.RU].trigger()

    assert "не меньше 3 опорных точек, а сейчас их 2" in part.preview_text()
    assert part.show_button.text() == "Фон рассеяния"
    assert part.use.text() == "Сделать базовой линией"

    add_anchors(opened, 212)

    assert preview_shown(opened) and part.use.isEnabled()


def test_use_as_baseline_replaces_the_manual_one_until_undone(opened):
    add_anchors(opened, 302, 420, 540, 800)  # far from 200 nm: held level towards it
    panel, part = opened.baseline_panel, section(opened)
    panel.subtract.click()
    plot_width = opened.plot.plot_width()
    assert panel.held_hint_text() and opened.plot.held_baseline_data()[0].size
    part.show_button.click()

    part.use.click()

    assert opened.session.background_baseline.model is BackgroundModel.POWER_LAW
    assert opened.session.subtraction is None
    assert not preview_shown(opened) and not part.show_button.isChecked()
    # Defined over the whole range: nothing is dashed or said to be held level.
    assert opened.plot.held_baseline_data()[0].size == 0
    assert panel.held_hint_text() == "" and not panel.hide_hint.isVisibleTo(panel)
    assert opened.plot.solid_baseline_span() == (200.0, 800.0)
    assert "The baseline is this background" in part.status_text()
    assert "n = " in part.status_text()
    assert part.back.isVisibleTo(part)
    assert not panel.interpolation.isEnabled()

    panel.subtract.click()

    assert opened.session.subtraction is not None
    assert opened.plot.subtracted_data()[0].size
    assert opened.plot.plot_width() == plot_width

    opened.action_language[Language.RU].trigger()
    assert "Базовая линия сейчас — этот фон" in part.status_text()
    assert opened.plot.plot_width() == plot_width
    opened.action_language[Language.EN].trigger()

    opened.undo()
    opened.undo()

    assert opened.session.background_baseline is None
    assert panel.interpolation.isEnabled() and part.status_text() == ""
    assert panel.held_hint_text() and opened.plot.held_baseline_data()[0].size


def test_back_to_the_manual_baseline_and_a_background_that_cannot_be_fitted(opened):
    add_anchors(opened, 212, 302, 800)
    part = section(opened)
    part.show_button.click()
    part.use.click()

    opened._delete_anchor(opened.session.anchors()[0].id)

    assert opened.session.background_baseline.fit is None
    assert "cannot be fitted" in part.status_text()
    assert "at least 3 anchors" in part.status_text()
    assert opened.plot.baseline_data()[0].size == 0

    part.back.click()

    assert opened.session.background_baseline is None
    assert opened.session.undo_action is Action.USE_MANUAL_BASELINE
    assert opened.plot.baseline_data()[0].size and not part.back.isVisibleTo(part)


def test_the_warning_under_subtract_speaks_of_the_background(opened):
    # A power law through these runs above the spectrum between them.
    add_anchors(opened, 205, 235, 420, 800)
    part = section(opened)
    part.show_button.click()
    part.use.click()

    opened.baseline_panel.subtract.click()

    assert opened.session.baseline_above_regions()
    assert "The background runs above the spectrum" in opened.baseline_panel.warning_text()


def test_another_spectrum_puts_the_comparison_away(
    opened, choose_file, perkinelmer_file, discard_changes
):
    add_anchors(opened, *ANCHORS)
    section(opened).show_button.click()

    choose_file(perkinelmer_file("Synthetic A 0.05 gl"))

    assert not section(opened).show_button.isChecked() and not preview_shown(opened)
    assert section(opened).preview_text() == ""


def test_an_opened_project_shows_the_background_it_uses(opened, tmp_path, discard_changes):
    add_anchors(opened, *ANCHORS)
    opened.session.use_background(BackgroundModel.EXPONENTIAL, constant=True)
    path = tmp_path / "work.specdecon"
    opened.session.save_project(path)
    opened.session.use_manual_baseline()
    opened.refresh()
    choose_model(opened, BackgroundModel.POWER_LAW)

    opened.session.open_project(path)
    opened.refresh()

    part = section(opened)
    assert part.model.currentData() == BackgroundModel.EXPONENTIAL
    assert part.constant.isChecked()
    assert "E₀" in part.status_text()
    # Another one can be looked at beside the one in use.
    choose_model(opened, BackgroundModel.POWER_LAW)
    part.constant.click()
    part.show_button.click()
    assert part.model.currentData() == BackgroundModel.POWER_LAW
    assert preview_shown(opened) and "a·λ" in part.preview_text()


def test_a_value_typed_without_enter_counts_before_the_baseline_changes(opened):
    """As for Subtract: else the redraw would throw the typed value away."""
    add_anchors(opened, *ANCHORS)
    part = section(opened)
    part.show_button.click()
    threshold = opened.range_panel.threshold
    threshold.selectAll()
    QTest.keyClicks(threshold, "3.5")

    part.use.click()

    assert opened.session.saturation_threshold == 3.5
    assert opened.session.background_baseline is not None

    threshold.selectAll()
    QTest.keyClicks(threshold, "abc")  # refused: nothing else happens
    part.back.click()

    assert opened.session.background_baseline is not None
