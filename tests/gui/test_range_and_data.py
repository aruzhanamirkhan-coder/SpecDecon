"""GUI smoke tests for the working range, saturation highlighting and the Y formula."""

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton

from specdecon.core import AxisUnit
from specdecon.i18n import STRINGS, Language

PLATEAU_NM = [219, 226, 238, 244, 255, 262, 266, 273, 324, 351, 371, 378]
PIXELS = 6  # nm: the mouse moves in whole pixels, each a few nm wide in the test window


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    window.action_axis[AxisUnit.NM].trigger()  # round numbers make the checks readable
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    return window


def type_into(qtbot, field: QLineEdit, text: str):
    """Replace a field's text as a user would, and press Enter."""
    field.setFocus()
    field.selectAll()
    qtbot.keyClick(field, Qt.Key.Key_Delete)
    qtbot.keyClicks(field, text)
    qtbot.keyClick(field, Qt.Key.Key_Return)


def fields(window):
    panel = window.range_panel
    return float(panel.range_low.text()), float(panel.range_high.text())


def test_a_new_spectrum_shows_its_full_range_untrimmed(opened):
    assert fields(opened) == (200.0, 800.0)
    assert opened.plot.range_marker_positions() == (200.0, 800.0)
    assert opened.plot.highlighted_points()[0].size == 0
    assert not opened.session.is_range_set
    assert opened.range_panel.threshold.text() == ""
    assert opened.range_panel.formula.text() == "A"


def test_without_a_spectrum_there_is_no_range_to_edit(window):
    assert window.plot.range_marker_positions() is None
    assert not window.range_panel.range_low.isEnabled()
    assert not window.range_panel.threshold.isEnabled()


def test_dragging_the_markers_sets_the_range_and_updates_the_fields(opened, mouse):
    mouse.drag(mouse.pixel(200.0), mouse.pixel(300.0))
    mouse.drag(mouse.pixel(800.0), mouse.pixel(600.0))

    low, high = opened.session.range_bounds()
    assert (low, high) == (pytest.approx(300, abs=PIXELS), pytest.approx(600, abs=PIXELS))
    assert fields(opened) == pytest.approx((low, high), abs=1e-3)
    assert opened.plot.range_marker_positions() == (low, high)


def test_a_marker_dragged_past_the_other_still_gives_a_proper_range(qtbot, opened, mouse):
    type_into(qtbot, opened.range_panel.range_high, "400")

    mouse.drag(mouse.pixel(200.0), mouse.pixel(600.0))  # the lower marker, past the upper one

    low, high = opened.session.range_bounds()
    assert (low, high) == (400.0, pytest.approx(600, abs=PIXELS))
    assert opened.plot.range_marker_positions() == (low, high)


def test_typed_bounds_move_the_markers_on_both_axes(qtbot, opened):
    type_into(qtbot, opened.range_panel.range_low, "250,5")  # a Russian decimal comma
    type_into(qtbot, opened.range_panel.range_high, "500")

    assert opened.session.range_bounds() == (250.5, 500.0)
    assert opened.plot.range_marker_positions() == (250.5, 500.0)

    opened.action_axis[AxisUnit.EV].trigger()

    expected = (1239.84193 / 500, 1239.84193 / 250.5)
    assert opened.plot.range_marker_positions() == pytest.approx(expected)
    assert fields(opened) == pytest.approx(expected, abs=1e-4)

    opened.range_panel.range_reset.click()

    assert not opened.session.is_range_set
    assert opened.plot.range_marker_positions() == pytest.approx((1.5498024125, 6.19920965))


def test_leaving_a_field_without_editing_it_does_not_round_the_range(qtbot, opened):
    opened.action_axis[AxisUnit.EV].trigger()

    opened.range_panel.range_low.setFocus()
    qtbot.keyClick(opened.range_panel.range_low, Qt.Key.Key_Return)
    opened.range_panel.range_high.setFocus()

    assert not opened.session.is_range_set


@pytest.mark.parametrize("typed", ["abc", "", "900"])
def test_a_refused_bound_shows_a_message_and_the_field_returns(qtbot, opened, typed):
    type_into(qtbot, opened.range_panel.range_low, typed)

    assert opened.range_panel.error_text("range")
    assert fields(opened) == (200.0, 800.0)
    assert not opened.session.is_range_set

    type_into(qtbot, opened.range_panel.range_low, "300")

    assert opened.range_panel.error_text("range") == ""


def test_a_threshold_highlights_the_saturated_plateau(
    qtbot, window, choose_file, perkinelmer_file
):
    window.action_axis[AxisUnit.NM].trigger()
    choose_file(perkinelmer_file("Synthetic A 0.5 gl"))
    window.plot.setXRange(250.0, 400.0, padding=0)

    type_into(qtbot, window.range_panel.threshold, "9,9")

    x, y = window.plot.highlighted_points()
    assert x.tolist() == PLATEAU_NM
    assert y.tolist() == [10.0] * 12
    assert "12" in window.range_panel.saturation_count_text()
    assert len(window.plot.curve_data()[0]) == 601  # nothing disappears
    assert window.plot.x_view_range() == (250.0, 400.0)  # the zoom stays

    type_into(qtbot, window.range_panel.threshold, "")

    assert window.session.saturation_threshold is None
    assert window.plot.highlighted_points()[0].size == 0


def test_a_formula_updates_the_plot_and_a_refused_one_shows_a_message(qtbot, opened):
    panel = opened.range_panel
    raw = opened.session.spectrum.absorbance

    type_into(qtbot, panel.formula, "100*A")

    np.testing.assert_allclose(opened.plot.curve_data()[1], 100 * raw)
    assert opened.plot.axis_title("left") == "Y = 100*A"
    low, high = opened.plot.getPlotItem().viewRange()[1]
    assert low <= 100 * raw.min() and high >= 100 * raw.max()  # rescaled to fit

    type_into(qtbot, panel.formula, "__import__('os')")

    assert "__import__" in panel.error_text("formula")
    assert panel.formula.text() == "__import__('os')"  # left there to be corrected
    assert opened.session.y_formula == "100*A"
    np.testing.assert_allclose(opened.plot.curve_data()[1], 100 * raw)

    opened.action_language[Language.EN].trigger()

    assert panel.error_text("formula").startswith("Unknown function “__import__”")

    type_into(qtbot, panel.formula, "")

    assert panel.error_text("formula") == ""
    assert panel.formula.text() == "A"
    assert opened.plot.axis_title("left") == "Absorbance (A)"


def test_the_lambda_button_types_the_letter_into_the_formula(qtbot, opened):
    panel = opened.range_panel
    panel.formula.setFocus()
    panel.formula.selectAll()
    qtbot.keyClicks(panel.formula, "A*")

    qtbot.mouseClick(panel.insert_lambda, Qt.MouseButton.LeftButton)
    qtbot.keyClick(panel.formula, Qt.Key.Key_Return)

    assert opened.session.y_formula == "A*λ"
    assert panel.error_text("formula") == ""


def test_undefined_formula_values_are_reported(qtbot, opened):
    type_into(qtbot, opened.range_panel.formula, "log(A - 0.1)")

    undefined = np.count_nonzero(opened.session.spectrum.absorbance <= 0.1)
    assert str(undefined) in opened.range_panel.formula_note_text()


def test_another_file_starts_untrimmed_and_without_old_messages(
    qtbot, opened, choose_file, perkinelmer_file, discard_changes
):
    type_into(qtbot, opened.range_panel.range_low, "300")
    type_into(qtbot, opened.range_panel.threshold, "0.5")
    type_into(qtbot, opened.range_panel.formula, "B")

    choose_file(perkinelmer_file("Synthetic A 0.05 gl"))

    assert fields(opened) == (200.0, 800.0)
    assert opened.range_panel.threshold.text() == ""
    assert opened.range_panel.formula.text() == "A"
    assert opened.range_panel.error_text("formula") == ""
    assert opened.plot.highlighted_points()[0].size == 0


def test_the_panel_follows_the_language_switch(opened):
    def shown():
        panel = opened.range_panel
        texts = [w.text() for w in panel.findChildren(QLabel, "caption")]
        letters = (panel.insert_lambda, panel.insert_x_lambda)  # "λ" in every language
        texts += [w.text() for w in panel.findChildren(QPushButton) if w not in letters]
        texts.append(panel.insert_lambda.toolTip())
        texts.append(panel.threshold.placeholderText())
        texts.append(opened.range_dock.windowTitle())
        return texts

    for language, column in [(Language.RU, 0), (Language.EN, 1)]:
        opened.action_language[language].trigger()
        unit = STRINGS["unit.nm"][column]
        allowed = {entry[column].replace("{unit}", unit) for entry in STRINGS.values()}
        assert len(shown()) >= 9
        assert set(shown()) <= allowed


def test_the_panel_opens_no_untranslated_built_in_menu(opened):
    for field in opened.range_panel.findChildren(QLineEdit):
        assert field.contextMenuPolicy() == Qt.ContextMenuPolicy.NoContextMenu


@pytest.mark.parametrize(
    ("language", "words"),
    [
        (Language.RU, ["выше порога", "10 ничего не исключает", "9.9"]),
        (Language.EN, ["above the threshold", "10 itself excludes nothing", "9.9"]),
    ],
)
def test_the_saturation_hint_says_why_the_instruments_limit_excludes_nothing(
    opened, choose_file, perkinelmer_file, language, words
):
    choose_file(perkinelmer_file("Synthetic A 0.5 gl"))  # 12 points at A = 10, none above
    opened.action_language[language].trigger()

    shown = " ".join(label.text() for label in opened.range_panel.findChildren(QLabel))

    assert [word for word in words if word not in shown] == []
    # What the hint says is what happens.
    opened.session.set_saturation_threshold(10)
    assert opened.session.saturated_mask().sum() == 0
    opened.session.set_saturation_threshold(9.9)
    assert opened.session.saturated_mask().sum() == 12


@pytest.mark.parametrize("language", [Language.RU, Language.EN])
def test_the_panel_asks_for_the_same_width_however_long_its_texts_are(opened, language):
    # Qt gives a long wrapped text a wide preferred size; with the wider fonts of Windows
    # a longer hint took 200 px from the plot.
    panel = opened.range_panel
    width = panel.sizeHint().width()
    opened.action_language[language].trigger()
    assert panel.sizeHint().width() == width

    for label in panel.findChildren(QLabel, "caption"):
        if label.wordWrap():
            label.setText(f"{label.text()} " * 6)

    assert panel.sizeHint().width() == width
