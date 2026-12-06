"""The third-party notices, opened from the About dialog. The text is in English."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QDialog, QPlainTextEdit, QPushButton, QVBoxLayout

from specdecon.i18n import Translator
from specdecon.notices import third_party_notices


class NoticesDialog(QDialog):
    def __init__(self, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self._translator = translator
        self.view = QPlainTextEdit(readOnly=True)
        # The licenses are laid out for a fixed-width font.
        self.view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)  # English only
        # Selectable with the mouse and the keyboard, so that it can be copied.
        self.view.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.close_button = QPushButton()
        self.close_button.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addWidget(self.view)
        layout.addWidget(self.close_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.resize(720, 560)
        self.retranslate()

    def retranslate(self) -> None:
        self.setWindowTitle(self._translator("notices.title"))
        self.close_button.setText(self._translator("about.close"))

    def showEvent(self, event) -> None:
        # Read when first asked for: the text is long, and most starts never show it.
        if not self.view.toPlainText():
            self.view.setPlainText(third_party_notices())
        super().showEvent(event)

    def text(self) -> str:
        return self.view.toPlainText()
