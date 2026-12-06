"""The collapsible step-by-step guide panel.

It only shows session.guide and calls its operations. After each one it emits a
signal so that the window redraws from the session. What a step says and when it
is done are not decided here: see core/guide.py.
"""

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from specdecon.core import AnalysisSession, GuideStep
from specdecon.i18n import Translator

_COLLAPSED_KEY = "guide/collapsed"
_ROW_STYLE = "padding: 1px 4px;"
_CURRENT_STYLE = _ROW_STYLE + "background: #1f5fbf; color: white; font-weight: bold;"
_COMING_SOON_STYLE = _ROW_STYLE + "color: gray;"


class StepPanel(QWidget):
    changed = Signal()  # redraw

    def __init__(
        self,
        session: AnalysisSession,
        translator: Translator,
        settings: QSettings,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._session = session
        self._translator = translator
        self._settings = settings
        # As low as its content, so the panels next to it get the rest of the height.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)

        self.toggle = QToolButton()
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setAutoRaise(True)
        self.toggle.clicked.connect(lambda: self._set_expanded(not self.is_expanded()))
        layout.addWidget(self.toggle)

        self._body = QWidget()
        body = QVBoxLayout(self._body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(1)
        self._rows: dict[GuideStep, QLabel] = {step: QLabel() for step in GuideStep}
        for row in self._rows.values():
            body.addWidget(row)

        self._instruction = QLabel(wordWrap=True)
        self._instruction.setTextFormat(Qt.TextFormat.PlainText)
        self._instruction.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        body.addSpacing(6)
        body.addWidget(self._instruction)

        buttons = QHBoxLayout()
        self.back = QPushButton(autoDefault=False)
        self.next = QPushButton(autoDefault=False)
        for button, operation in (
            (self.back, session.guide.back),
            (self.next, session.guide.next),
        ):
            button.clicked.connect(lambda _checked=False, op=operation: self._navigate(op))
            buttons.addWidget(button)
        body.addSpacing(4)
        body.addLayout(buttons)
        layout.addWidget(self._body)

        self._set_expanded(not settings.value(_COLLAPSED_KEY, False, type=bool), save=False)

    # Operations

    def _navigate(self, operation) -> None:
        operation()
        self.changed.emit()

    def is_expanded(self) -> bool:
        # isHidden, not isVisible: true also before the window is on screen.
        return not self._body.isHidden()

    def _set_expanded(self, expanded: bool, save: bool = True) -> None:
        self._body.setVisible(expanded)
        self.toggle.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
        )
        if save:
            self._settings.setValue(_COLLAPSED_KEY, not expanded)
            self.retranslate()

    # Drawing

    def retranslate(self) -> None:
        tr = self._translator
        self.toggle.setText(tr("guide.collapse" if self.is_expanded() else "guide.expand"))
        self.back.setText(tr("guide.back"))
        self.next.setText(tr("guide.next"))
        self.refresh()

    def refresh(self) -> None:
        tr = self._translator
        guide = self._session.guide
        current = guide.step
        for number, (step, row) in enumerate(self._rows.items(), start=1):
            # The last step has no "Next" to show that it is done, so it gets a tick.
            name = tr(f"guide.step.{step.value}")
            if step is GuideStep.EXPORT and guide.is_done(step):
                name = tr("guide.step_done", step=name)
            row.setText(f"{number}. {name}")
            available = guide.is_available(step)
            row.setProperty("current", step is current)
            if step is current:
                row.setStyleSheet(_CURRENT_STYLE)
            else:
                row.setStyleSheet(_ROW_STYLE if available else _COMING_SOON_STYLE)
            row.setToolTip("" if available else tr("guide.coming_soon"))
        key = (
            f"guide.instruction.{current.value}"
            if guide.is_available(current)
            else "guide.coming_soon"
        )
        self._instruction.setText(tr(key))
        self.back.setEnabled(guide.can_go_back)
        self.next.setEnabled(guide.can_go_next)

    # What is on screen, for tests.

    def step_texts(self) -> list[str]:
        return [row.text() for row in self._rows.values()]

    def highlighted_steps(self) -> list[GuideStep]:
        return [step for step, row in self._rows.items() if row.property("current")]

    def instruction_text(self) -> str:
        return self._instruction.text()
