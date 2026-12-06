"""GUI smoke tests for the batch: its dialog, and building a summary from projects."""

import openpyxl
import pytest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from specdecon.core import AnalysisSession, PeakParameter
from specdecon.i18n import STRINGS, Language

NAMES = ["Synthetic A 0.01 gl", "Synthetic A 0.02 gl", "Synthetic A 0.05 gl"]
EN = 1


@pytest.fixture
def boxes(monkeypatch):
    """Every message box: a question is answered with the button of answer (a
    translation key), the others are only recorded. An unexpected question fails."""

    class Boxes:
        questions = []  # (text, the default button's text)
        warnings = []
        information = []
        answer = None

    Boxes.questions, Boxes.warnings, Boxes.information = [], [], []

    def press(box):
        assert Boxes.answer is not None, f"unexpected question: {box.text()}"
        Boxes.questions.append((box.text(), box.defaultButton().text()))
        next(b for b in box.buttons() if b.text() in STRINGS[Boxes.answer]).click()

    monkeypatch.setattr(QMessageBox, "exec", press)
    for kind, found in (("warning", Boxes.warnings), ("information", Boxes.information)):
        monkeypatch.setattr(
            QMessageBox, kind,
            lambda parent, title, text, *a, found=found, **k: found.append((title, text)),
        )
    return Boxes


@pytest.fixture
def template(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(NAMES[1]))
    session.set_range(2.3, 5.4)
    for energy in (2.35, 5.3):
        session.add_anchor(energy, 0.0)
    session.subtract_baseline()
    for center in (3.03, 3.72, 4.52, 5.22):
        session.add_peak(center, 0.0)
    path = tmp_path / "four.specdecon-template"
    session.save_template(path)
    return path


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "results"
    path.mkdir()
    return path


@pytest.fixture
def dialog(window, monkeypatch, template, folder, perkinelmer_file, boxes):
    """The batch dialog, filled in the way a user does it."""
    window.set_language(Language.EN)
    window.action_batch.trigger()
    dialog = window.batch_dialog
    assert dialog.isVisible() and not dialog.run_button.isEnabled()
    files = [str(perkinelmer_file(name)) for name in reversed(NAMES)]
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(template), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **k: (files, ""))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(folder))
    for button in (dialog.template_button, dialog.add_button, dialog.folder_button):
        button.click()
    assert dialog.run_button.isEnabled() and not dialog.cancel_button.isEnabled()
    return dialog


def finish(qtbot, dialog):
    qtbot.waitUntil(lambda: not dialog.running, timeout=30000)


def test_a_batch_saves_projects_and_summary_and_leaves_the_windows_work_alone(
    qtbot, window, dialog, folder, choose_file, perkinelmer_file
):
    choose_file(perkinelmer_file("Synthetic A 0.1 gl"))
    window.session.add_peak(3.0, 0.2)
    before = window.session.project_data()

    dialog.run_button.click()
    assert dialog.running and dialog.cancel_button.isEnabled()
    assert not dialog.run_button.isEnabled() and not dialog.add_button.isEnabled()
    finish(qtbot, dialog)

    assert [row[0] for row in dialog.table_rows()] == NAMES  # sorted by name
    assert [row[1] for row in dialog.table_rows()] == ["fitted"] * 3
    assert sorted(path.name for path in folder.iterdir()) == sorted(
        [f"{name}.specdecon" for name in NAMES] + ["summary.xlsx"]
    )
    assert str(folder / "summary.xlsx") in dialog.message_text()
    assert window.session.project_data() == before


def test_a_result_opens_in_the_main_window(qtbot, window, dialog, folder, discard_changes):
    dialog.run_button.click()
    finish(qtbot, dialog)
    assert not dialog.open_button.isEnabled()

    dialog.table.selectRow(2)
    dialog.open_button.click()

    assert window.session.project_path == folder / f"{NAMES[2]}.specdecon"
    assert window.session.fit_result is not None


def test_cancel_stops_after_the_current_file_and_keeps_what_was_done(qtbot, dialog, folder):
    # Pressed as the first file's result appears, before the second one starts.
    dialog.table.model().rowsInserted.connect(lambda *_: dialog.cancel_button.click())

    dialog.run_button.click()
    finish(qtbot, dialog)
    qtbot.wait(100)  # nothing more is on its way

    assert [row[0] for row in dialog.table_rows()] == NAMES[:1]
    assert sorted(path.name for path in folder.iterdir()) == sorted(
        [f"{NAMES[0]}.specdecon", "summary.xlsx"]
    )
    assert "Processed: 1 of 3" in dialog.message_text()
    assert dialog.run_button.isEnabled() and not dialog.cancel_button.isEnabled()


def test_closing_the_dialog_stops_the_batch(qtbot, dialog, folder):
    dialog.table.model().rowsInserted.connect(lambda *_: dialog.close())

    dialog.run_button.click()
    finish(qtbot, dialog)
    qtbot.wait(100)

    assert len(list(folder.glob("*.specdecon"))) == 1


@pytest.mark.parametrize(
    "answer", ["batch.replace_all", "batch.skip_existing", "batch.existing_cancel"]
)
def test_existing_files_are_asked_about_once(qtbot, dialog, folder, boxes, answer):
    old = folder / f"{NAMES[0]}.specdecon"
    old.write_bytes(b"old")
    boxes.answer = answer

    dialog.run_button.click()
    finish(qtbot, dialog)

    ((text, default),) = boxes.questions
    assert old.name in text and default == "Cancel"
    if answer == "batch.existing_cancel":
        assert list(folder.iterdir()) == [old] and old.read_bytes() == b"old"
        assert not dialog.table_rows()
    elif answer == "batch.replace_all":
        assert old.read_bytes() != b"old"
        assert [row[1] for row in dialog.table_rows()] == ["fitted"] * 3
    else:
        assert old.read_bytes() == b"old"
        assert dialog.table_rows()[0][1].startswith("failed:")  # it is no project


def test_a_file_that_is_no_template_is_refused(window, dialog, tmp_path, boxes):
    bad = tmp_path / "bad.specdecon-template"
    bad.write_text("{}", encoding="utf-8")
    chosen = dialog.template_field.text()

    dialog.set_template(bad)

    assert "bad.specdecon-template" in boxes.warnings[0][1]
    assert dialog.template_field.text() == chosen


def test_the_dialog_follows_the_language(qtbot, window, dialog):
    dialog.run_button.click()
    finish(qtbot, dialog)

    window.set_language(Language.RU)

    assert dialog.windowTitle() == STRINGS["batch.title"][0]
    assert dialog.run_button.text() == STRINGS["batch.run"][0]
    assert [row[1] for row in dialog.table_rows()] == [STRINGS["batch.status.fitted"][0]] * 3
    assert window.action_build_summary.text() == STRINGS["action.build_summary"][0]


# File → Build summary from projects…


@pytest.fixture
def projects(window, folder, perkinelmer_file, monkeypatch, boxes):
    window.set_language(Language.EN)
    for name in NAMES[:2]:
        session = AnalysisSession()
        session.load(perkinelmer_file(name))
        session.add_peak(3.0, 0.2)
        session.save_project(folder / f"{name}.specdecon")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(folder))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda _p, _t, offered, _f: (offered, ""))
    return folder


def heights(path):
    sheet = openpyxl.load_workbook(path)["Summary"]
    column = [cell.value for cell in sheet[1]].index("Peak 1 Height") + 1
    return [sheet.cell(row, column).value for row in (2, 3)]


def test_the_summary_is_built_from_the_projects_of_a_folder(window, projects, boxes):
    window.action_build_summary.trigger()

    assert heights(projects / "summary.xlsx") == [0.2, 0.2]
    assert str(projects / "summary.xlsx") in boxes.information[0][1]


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("summary.unsaved_save", [0.5, 0.2]),
        ("summary.unsaved_as_saved", [0.2, 0.2]),
        ("summary.unsaved_cancel", None),
    ],
)
def test_unsaved_corrections_of_an_open_project_are_asked_about(
    window, projects, boxes, answer, expected
):
    window.open_project(str(projects / f"{NAMES[0]}.specdecon"))
    peak = window.session.peaks()[0]
    window.session.set_peak_value(peak.id, PeakParameter.HEIGHT, 0.5)
    boxes.answer = answer

    window.action_build_summary.trigger()

    assert len(boxes.questions) == 1
    if expected is None:
        assert not (projects / "summary.xlsx").exists()
    else:
        assert heights(projects / "summary.xlsx") == expected


def test_a_folder_without_projects_is_said_to_have_none(window, tmp_path, boxes, monkeypatch):
    window.set_language(Language.EN)
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(empty))

    window.action_build_summary.trigger()

    assert boxes.warnings == [
        (STRINGS["error.summary.title"][EN], STRINGS["error.export.no_projects"][EN])
    ]
