"""The text fields and labels the panels share, and the reading of typed numbers."""

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QLabel, QLineEdit

from specdecon.core import InputError, InputErrorReason


class _Field(QLineEdit):
    """Leaves Undo and Redo to the window while nothing is being typed.

    Qt's own field claims these keys whenever it has the focus. After a value is
    submitted the cursor stays in it, and Ctrl+Z would then do nothing at all.
    """

    def event(self, event) -> bool:
        if (
            event.type() == QEvent.Type.ShortcutOverride
            and not self.isModified()  # else it takes back the typing
            and (
                event.matches(QKeySequence.StandardKey.Undo)
                or event.matches(QKeySequence.StandardKey.Redo)
            )
        ):
            event.ignore()
            return True
        return super().event(event)


def text_field() -> QLineEdit:
    field = _Field()
    field.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)  # English only
    return field


def text_label(name: str = "") -> QLabel:
    """A wrapped label for a message, which set_text() hides while there is none."""
    label = QLabel(objectName=name, wordWrap=True)
    # Messages quote what the user typed and what files say; never read them as rich text.
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def set_text(label: QLabel, text: str) -> None:
    label.setText(text)
    label.setVisible(bool(text))


def on_edit(field: QLineEdit, handler: Callable[[], object]) -> None:
    """Call handler when the user finishes changing the field (Enter or leaving it)."""
    field.editingFinished.connect(lambda: submit_if_edited(field, handler))


def submit_if_edited(field: QLineEdit, handler: Callable[[], object]) -> None:
    # Only what the user changed is submitted: the field shows a rounded value,
    # and sending that back would change the number behind it.
    if field.isModified():
        field.setModified(False)
        handler()


def show_text(field: QLineEdit, text: str) -> None:
    if field.text() != text:
        field.setText(text)  # also marks the field as not modified
    field.setModified(False)


def parse_number(text: str) -> float:
    """What the user typed, with a decimal point or a decimal comma."""
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        raise InputError(InputErrorReason.NOT_A_NUMBER) from None
