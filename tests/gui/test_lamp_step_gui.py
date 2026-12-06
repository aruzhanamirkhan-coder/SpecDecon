"""GUI smoke tests for the lamp-change step: the note, its buttons and the header info."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from specdecon.core import AnalysisSession
from specdecon.i18n import STRINGS, Language

STEPPED = "Synthetic A 0.02 gl"
NO_STEP = "Synthetic A 0.1 gl"
SATURATED = "Synthetic A 0.5 gl"


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    def open_spectrum(name):
        window.set_language(Language.EN)
        choose_file(perkinelmer_file(name))
        return window.range_panel

    return open_spectrum


def click(qtbot, button):
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)


def test_a_step_is_reported_with_a_button_and_nothing_is_corrected(window, opened):
    panel = opened(STEPPED)

    assert panel.lamp_text() == "Step of +0.0036 A at 326 nm"
    assert panel.lamp_correct.isVisibleTo(panel)
    assert not panel.lamp_remove.isVisibleTo(panel)
    assert window.session.lamp_correction is None
    assert not window.info_panel.is_row_shown("lamp_correction")


def test_correct_and_remove_change_what_is_shown(qtbot, window, opened):
    panel = opened(STEPPED)
    measured = window.session.y_values()

    click(qtbot, panel.lamp_correct)

    assert window.session.lamp_correction is not None
    assert panel.lamp_text() == "Lamp-step correction: +0.0036 A at 326 nm and below"
    assert not panel.lamp_correct.isVisibleTo(panel)
    assert window.info_panel.is_row_shown("lamp_correction")
    assert window.info_panel.value_text("lamp_correction") == "+0.0036 A at 326 nm and below"
    assert window.action_undo.text() == "Undo Correct lamp-change step"
    assert window.isWindowModified()
    # The curve on the plot is the corrected one.
    assert window.plot.curve_data()[1].tolist() == window.session.y_values().tolist()

    window.set_language(Language.RU)
    assert panel.lamp_text() == (
        "Исправлена ступенька смены лампы: +0.0036 A на 326 нм и ниже"
    )
    assert panel.lamp_remove.text() == "Убрать исправление"
    window.set_language(Language.EN)

    click(qtbot, panel.lamp_remove)

    assert window.session.lamp_correction is None
    assert window.session.y_values().tobytes() == measured.tobytes()
    assert panel.lamp_correct.isVisibleTo(panel)
    assert not window.info_panel.is_row_shown("lamp_correction")


def test_without_a_step_nothing_is_shown(window, opened):
    panel = opened(NO_STEP)

    assert panel.lamp_text() == ""
    assert not panel.lamp_correct.isVisibleTo(panel)
    assert not panel.lamp_remove.isVisibleTo(panel)


def test_a_step_that_cannot_be_measured_is_said_to_be_so(window, opened):
    panel = opened(SATURATED)

    assert panel.lamp_text() == (
        "The step at 326 nm cannot be measured: the data there are saturated."
    )
    assert not panel.lamp_correct.isVisibleTo(panel)

    window.set_language(Language.RU)

    assert panel.lamp_text() == (
        "Ступеньку на 326 нм не измерить: данные там насыщены."
    )


@pytest.fixture
def apply_dialog(monkeypatch):
    """Answers the Apply template question with "Baseline and peaks", the checkbox set as
    ticked[0] says; records the other messages."""

    class Dialog:
        ticked = True
        offered = []  # (the checkbox's text or None, whether it came ticked)
        information = []

    Dialog.offered, Dialog.information = [], []

    def press(box):
        check = box.checkBox()
        Dialog.offered.append(None if check is None else (check.text(), check.isChecked()))
        if check is not None:
            check.setChecked(Dialog.ticked)
        accept = STRINGS["template.baseline_and_peaks"]
        next(button for button in box.buttons() if button.text() in accept).click()

    monkeypatch.setattr(QMessageBox, "exec", press)
    monkeypatch.setattr(
        QMessageBox, "information",
        lambda parent, title, text, *a, **k: Dialog.information.append(text),
    )
    return Dialog


def corrected_template(perkinelmer_file, path):
    session = AnalysisSession()
    session.load(perkinelmer_file(STEPPED))
    session.correct_lamp_step()
    for energy in (2.4, 3.2, 4.4):
        session.add_anchor(energy, 0.0)
    session.add_peak(4.3, 0.1)
    session.save_template(path)
    return path


@pytest.mark.parametrize("ticked", [True, False])
def test_applying_a_template_that_corrects_offers_to_leave_it_out(
    tmp_path, window, opened, perkinelmer_file, apply_dialog, ticked
):
    opened("Synthetic A 0.05 gl")
    apply_dialog.ticked = ticked

    window.apply_template(corrected_template(perkinelmer_file, tmp_path / "t"))

    assert apply_dialog.offered == [
        ("Correct the lamp-change step, where it is clear", True)
    ]
    assert (window.session.lamp_correction is not None) == ticked
    assert apply_dialog.information == []


def test_applying_it_where_no_step_is_clear_says_so(
    tmp_path, window, opened, perkinelmer_file, apply_dialog
):
    opened(NO_STEP)

    window.apply_template(corrected_template(perkinelmer_file, tmp_path / "t"))

    assert window.session.lamp_correction is None
    assert apply_dialog.information == [
        "The template corrects the lamp-change step, but on this spectrum nothing was "
        "corrected: no step there stands out from the noise."
    ]


def test_a_value_still_being_typed_is_submitted_before_correcting(qtbot, window, opened):
    """On macOS a button takes no focus by itself, and the redraw would drop the typing."""
    panel = opened(STEPPED)
    for button in (panel.lamp_correct, panel.lamp_remove):
        assert button.focusPolicy() & Qt.FocusPolicy.ClickFocus == Qt.FocusPolicy.ClickFocus
    panel.threshold.setFocus()
    qtbot.keyClicks(panel.threshold, "5")

    click(qtbot, panel.lamp_correct)

    assert window.session.saturation_threshold == 5.0
    assert window.session.lamp_correction is not None
