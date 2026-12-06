"""The line beside the zoom buttons that says how to zoom and how to go back."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSizePolicy


class ZoomHint(QLabel):
    """Takes the width that is left, and exactly the height its text then needs.

    Left to itself, a wrapping label in a toolbar asks for more lines than it uses,
    and every line is taken from the plot below.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent, wordWrap=True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setContentsMargins(6, 0, 6, 0)  # the text keeps the system's colour
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(300)

    def setText(self, text: str) -> None:
        super().setText(text)
        self._fit_height()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_height()

    def _fit_height(self) -> None:
        self.setFixedHeight(self.heightForWidth(max(self.width(), self.minimumWidth())))
