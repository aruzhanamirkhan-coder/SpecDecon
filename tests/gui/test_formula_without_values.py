"""A Y formula that is kept for another file may have no value anywhere on it."""

import pytest

from specdecon.i18n import STRINGS, Language

# These open one spectrum after another, giving up unsaved work on the way.
pytestmark = pytest.mark.usefixtures("discard_changes")

FORMULA = "log(A-1)"  # defined where A > 1: in parts of the 0.5 g/L spectrum only


@pytest.fixture
def without_values(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file("Synthetic A 0.5 gl"))
    field = window.range_panel.formula
    field.selectAll()
    field.insert(FORMULA)
    field.editingFinished.emit()
    assert window.session.y_formula == FORMULA
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))  # A stays below 1
    return window


@pytest.mark.parametrize(("language", "column"), [(Language.RU, 0), (Language.EN, 1)])
def test_the_range_panel_warns_that_the_kept_formula_has_no_values(
    without_values, language, column
):
    without_values.action_language[language].trigger()

    shown = without_values.range_panel.error_text("formula")

    assert shown == STRINGS["settings.formula_no_values"][column]
    assert without_values.range_panel.formula.text() == FORMULA


def test_the_warning_goes_once_the_formula_has_values_again(
    without_values, choose_file, perkinelmer_file
):
    choose_file(perkinelmer_file("Synthetic A 0.5 gl"))

    assert without_values.range_panel.error_text("formula") == ""


@pytest.mark.parametrize("height", [-0.5, 0.5], ids=["below zero", "above zero"])
def test_a_double_click_in_peak_mode_then_explains_instead_of_crashing(
    without_values, mouse, qtbot, height
):
    without_values.action_peak_mode.trigger()
    without_values.plot.setYRange(-1.0, 1.0)

    with qtbot.captureExceptions() as raised:
        mouse.double_click(mouse.pixel(3.0, height))

    assert not raised
    assert without_values.session.peaks() == []
    assert without_values.peak_table.error_text() == STRINGS["error.input.no_y_values"][0]


def test_the_other_modes_and_actions_cope_with_no_values_too(without_values, mouse, qtbot):
    with qtbot.captureExceptions() as raised:
        without_values.action_baseline_mode.trigger()
        without_values.plot.setYRange(-1.0, 1.0)
        mouse.double_click(mouse.pixel(2.0, 0.5))
        without_values.session.set_snap_to_spectrum(False)
        for energy in (2.0, 5.0):
            mouse.click(mouse.pixel(energy, 0.5))
        without_values.baseline_panel.subtract.click()
        without_values.action_peak_mode.trigger()
        without_values.action_reset_view.trigger()

    assert not raised
    assert without_values.session.subtraction is not None
