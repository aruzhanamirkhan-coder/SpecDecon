"""GUI smoke tests for the Help menu item of the Windows .exe that has a double-click
on SpecDecon's files open them with it. A fake registry stands in for Windows'."""

import sys

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QMessageBox

from fake_winreg import FakeRegistry
from specdecon.gui.main_window import MainWindow
from specdecon.i18n import STRINGS, Language
from specdecon.windows_association import Association

EXE = r"C:\Users\Аружан\Downloads\SpecDecon-v2-windows.exe"
COMMAND = r"Software\Classes\SpecDecon.Project\shell\open\command"


@pytest.fixture
def registry():
    return FakeRegistry(r"Software\Classes")


@pytest.fixture
def windows_program(qtbot, tmp_path):
    """The window as the .exe on Windows has it, writing into the given registry."""

    def launch(registry):
        settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
        window = MainWindow(settings=settings, file_association=Association(EXE, registry))
        qtbot.addWidget(window)
        window.show()
        return window

    return launch


@pytest.fixture
def boxes(monkeypatch):
    """The question is answered with the button of answer (a translation key)."""

    class Boxes:
        answer = None

    Boxes.questions, Boxes.warnings, Boxes.information = [], [], []

    def press(box):
        assert Boxes.answer is not None, f"unexpected question: {box.text()}"
        Boxes.questions.append((box.text(), [button.text() for button in box.buttons()]))
        next(b for b in box.buttons() if b.text() in STRINGS[Boxes.answer]).click()

    monkeypatch.setattr(QMessageBox, "exec", press)
    for kind, found in (("warning", Boxes.warnings), ("information", Boxes.information)):
        monkeypatch.setattr(
            QMessageBox, kind,
            lambda parent, title, text, *a, found=found, **k: found.append(text),
        )
    return Boxes


def offered_in_help(window):
    action = window.action_file_association
    return action in window.help_menu.actions() and action.isVisible()


@pytest.mark.skipif(getattr(sys, "frozen", False), reason="about a run from the sources")
def test_the_item_is_not_there_unless_the_program_is_the_windows_exe(window):
    assert not offered_in_help(window)


@pytest.mark.parametrize(
    "language, item, explanation",
    [
        (
            Language.RU,
            "Открывать файлы .specdecon в SpecDecon двойным щелчком…",
            "переместить",
        ),
        (Language.EN, "Open .specdecon files with SpecDecon by double-click…", "move"),
    ],
)
def test_the_dialog_explains_and_offers_to_set_up_or_remove(
    windows_program, registry, boxes, language, item, explanation
):
    window = windows_program(registry)
    window.set_language(language)
    boxes.answer = "association.cancel"
    assert offered_in_help(window)
    assert window.action_file_association.text() == item

    window.action_file_association.trigger()

    text, buttons = boxes.questions[0]
    assert EXE in text and explanation in text  # a moved .exe has to be chosen again
    column = list(Language).index(language)
    assert set(buttons) == {
        STRINGS[f"association.{name}"][column] for name in ("register", "remove", "cancel")
    }
    assert registry.contents() == FakeRegistry(r"Software\Classes").contents()
    assert boxes.information == []


def test_setting_up_and_removing_from_the_dialog(windows_program, registry, boxes):
    window = windows_program(registry)

    boxes.answer = "association.register"
    window.action_file_association.trigger()

    assert registry.contents()[COMMAND] == {"": f'"{EXE}" "%1"'}
    assert boxes.information == [STRINGS["association.registered"][0]]

    boxes.answer = "association.remove"
    window.action_file_association.trigger()

    assert COMMAND not in registry.contents()
    assert boxes.information[1] == STRINGS["association.removed"][0]
    assert boxes.warnings == []


@pytest.mark.parametrize("choice", ["association.register", "association.remove"])
def test_a_refusal_by_windows_is_told_to_the_user(windows_program, registry, boxes, choice):
    def refuse(*arguments):
        raise PermissionError(5, "Access is denied")

    window = windows_program(registry)
    Association(EXE, registry).register()
    registry.CreateKeyEx = registry.DeleteValue = refuse
    boxes.answer = choice

    window.action_file_association.trigger()

    assert len(boxes.warnings) == 1 and "Access is denied" in boxes.warnings[0]
    assert boxes.information == []
