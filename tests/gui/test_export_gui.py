"""GUI smoke tests for exporting: the two actions, their dialogs and guide step 8."""

from pathlib import Path

import openpyxl
import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from specdecon.core import GuideStep
from specdecon.i18n import STRINGS, Language

SPECTRUM = "Synthetic A 0.1 gl"


@pytest.fixture
def loaded(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file(SPECTRUM))
    return window


@pytest.fixture
def fitted(loaded):
    session = loaded.session
    session.set_range(2.5, 4.2)
    session.add_peak(3.0, 1.2)
    loaded.refresh()
    loaded.action_fit.trigger()
    assert session.fit_result is not None
    return loaded


@pytest.fixture
def saved_to(monkeypatch):
    """Answer the save dialog: saved_to(path, ...). Returns what each dialog was offered."""
    offered = []

    def answer(*paths):
        answers = iter(paths)

        def dialog(parent, title, default, filter_, *args, **kwargs):
            offered.append((title, default, filter_))
            return str(next(answers, "")), filter_

        monkeypatch.setattr(QFileDialog, "getSaveFileName", dialog)
        return offered

    return answer


@pytest.fixture
def messages_shown(monkeypatch):
    shown = []
    monkeypatch.setattr(
        QMessageBox, "information", lambda parent, title, text, *a, **k: shown.append((title, text))
    )
    return shown


def test_exporting_is_offered_once_there_is_a_peak(loaded):
    actions = (loaded.action_export_excel, loaded.action_export_png)
    assert not any(action.isEnabled() for action in actions)
    assert all(action in loaded.file_menu.actions() for action in actions)
    assert [button.defaultAction() for button in loaded.peaks_panel.export_buttons] == list(actions)

    loaded.session.add_peak(3.0, 1.2)
    loaded.refresh()

    assert all(action.isEnabled() for action in actions)


@pytest.mark.parametrize(
    "action, suffix, signature",
    [("action_export_excel", ".xlsx", b"PK"), ("action_export_png", ".png", b"\x89PNG")],
)
def test_an_export_saves_the_chosen_file_and_says_so(
    fitted, saved_to, messages_shown, tmp_path, action, suffix, signature
):
    target = tmp_path / f"my results{suffix}"
    offered = saved_to(target)

    getattr(fitted, action).trigger()

    assert target.read_bytes().startswith(signature)
    ((title, text),) = messages_shown
    assert str(target) in text
    # The offered name is the spectrum's, dots and all.
    assert Path(offered[0][1]).name == f"{SPECTRUM}{suffix}"
    assert f"*{suffix}" in offered[0][2]


def test_the_next_export_starts_in_the_folder_of_the_last(
    fitted, saved_to, messages_shown, tmp_path, perkinelmer_file
):
    offered = saved_to(tmp_path / "a.xlsx", tmp_path / "a.png")

    fitted.action_export_excel.trigger()
    fitted.action_export_png.trigger()

    # At first, beside the spectrum.
    assert Path(offered[0][1]).parent == perkinelmer_file(SPECTRUM).parent
    assert Path(offered[1][1]).parent == tmp_path


def test_a_missing_file_ending_is_added(fitted, saved_to, messages_shown, tmp_path):
    saved_to(tmp_path / "CD 0.1 gl")

    fitted.action_export_excel.trigger()

    assert openpyxl.load_workbook(tmp_path / "CD 0.1 gl.xlsx").sheetnames[0] == "Data"


def test_adding_the_ending_never_overwrites_a_file_unasked(
    fitted, saved_to, messages_shown, tmp_path
):
    earlier = tmp_path / "results.png"
    earlier.write_bytes(b"an earlier figure")
    offered = saved_to(tmp_path / "results")  # then the second dialog is cancelled

    fitted.action_export_png.trigger()

    # Asked again with the full name, so that the dialog can ask about replacing.
    assert Path(offered[1][1]) == earlier
    assert earlier.read_bytes() == b"an earlier figure"
    assert messages_shown == []


def test_a_cancelled_dialog_exports_nothing(fitted, saved_to, messages_shown, warnings_shown):
    saved_to()

    fitted.action_export_excel.trigger()

    assert messages_shown == [] and warnings_shown == []
    assert not fitted.session.is_exported


def test_a_file_that_cannot_be_saved_is_reported_in_the_interface_language(
    fitted, saved_to, messages_shown, warnings_shown, tmp_path
):
    saved_to(tmp_path / "no such folder" / "a.xlsx")

    fitted.action_export_excel.trigger()

    ((title, text),) = warnings_shown
    assert title == STRINGS["error.export.title"][0]
    assert "Excel" in text
    assert messages_shown == []


def test_a_value_still_being_typed_counts_before_exporting(
    fitted, saved_to, messages_shown, tmp_path
):
    saved_to(tmp_path / "a.xlsx")
    first = fitted.session.peaks()[0]
    field = fitted.peak_table.value_field(first.id, "height")
    field.setFocus()
    field.selectAll()
    QTest.keyClicks(field, "0,5")  # not submitted yet

    fitted.action_export_excel.trigger()

    # Typing retired the fit, so the file shows the typed peak, as a manual one.
    assert fitted.session.peaks()[0].height == 0.5
    sheet = openpyxl.load_workbook(tmp_path / "a.xlsx")["Peaks"]
    first_row = {name.value: cell.value for name, cell in zip(sheet[1], sheet[2])}
    height = ("Height", "Height std. error", "Height mark")
    assert [first_row[name] for name in height] == [0.5, None, "§"]
    ((_, text),) = messages_shown
    assert text == STRINGS["export.done_body_manual"][0].format(path=tmp_path / "a.xlsx")


@pytest.mark.parametrize("language, column", [(Language.RU, 0), (Language.EN, 1)])
def test_guide_step_8_says_what_to_press_and_is_ticked_once_exported(
    fitted, saved_to, messages_shown, tmp_path, language, column
):
    fitted.set_language(language)
    panel = fitted.step_panel
    panel.next.click()
    assert panel.highlighted_steps() == [GuideStep.EXPORT]
    instruction = STRINGS["guide.instruction.export"][column]
    assert panel.instruction_text() == instruction
    # The buttons are quoted as they are named on screen.
    for action in (fitted.action_export_excel, fitted.action_export_png):
        assert action.text() == STRINGS[f"action.export_{_kind(fitted, action)}"][column]
        assert action.text() in instruction
    assert not panel.step_texts()[-1].endswith("✓")

    saved_to(tmp_path / "a.png")
    fitted.action_export_png.trigger()

    assert panel.highlighted_steps() == [GuideStep.EXPORT]
    assert panel.step_texts()[-1] == f"8. {STRINGS['guide.step.export'][column]} ✓"


def _kind(window, action):
    return "excel" if action is window.action_export_excel else "png"
