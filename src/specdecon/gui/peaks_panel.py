"""Side panel for the peaks: edit mode, suggestions, the Fit button, the fit's state
and warnings.

It only shows the session's state. Its edit, Fit, Results and export buttons are the
window's actions, which the toolbar shows too, so the two places stay in step. The
part about suggested peaks is a widget of its own (suggestions_section.py).
"""

from PySide6.QtCore import QSize
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QSizePolicy, QToolButton, QVBoxLayout, QWidget

from specdecon.core import AnalysisSession
from specdecon.core.labels import format_r_squared
from specdecon.gui.fields import set_text, text_label
from specdecon.gui.suggestions_section import SuggestionsSection
from specdecon.i18n import Translator

_PREFERRED_WIDTH = 260


class PeaksPanel(QWidget):
    def __init__(
        self,
        session: AnalysisSession,
        translator: Translator,
        edit_action: QAction,
        fit_action: QAction,
        results_action: QAction,
        export_actions: tuple[QAction, ...],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._session = session
        self._translator = translator
        layout = QVBoxLayout(self)
        layout.addWidget(self._button(edit_action))
        self._count = text_label()
        layout.addWidget(self._count)
        self._data = text_label()
        layout.addWidget(self._data)
        # Before Fit: placing peaks comes first.
        self.suggestions = SuggestionsSection(session, translator)
        layout.addWidget(self.suggestions)
        self.fit = self._button(fit_action)
        layout.addWidget(self.fit)
        self._status = text_label()
        layout.addWidget(self._status)
        self.results = self._button(results_action)
        layout.addWidget(self.results)
        self._warnings = text_label()
        self._warnings.setStyleSheet("color: #7a4100; background: #ffe8b3; padding: 4px;")
        layout.addWidget(self._warnings)
        # Below the warnings: on a small screen it is those that must not need scrolling.
        self.export_buttons = [self._button(action) for action in export_actions]
        for button in self.export_buttons:
            layout.addWidget(button)
        # Last: the hint is the least urgent.
        self._hint = text_label()
        layout.addWidget(self._hint)
        layout.addStretch()

    def sizeHint(self) -> QSize:
        # Qt would ask for room to fit the long texts on few lines, squeezing the plot,
        # and the width would change as they change, moving the plot under the mouse.
        return QSize(_PREFERRED_WIDTH, super().sizeHint().height())

    # Drawing

    def retranslate(self) -> None:
        self._hint.setText(self._translator("peaks.hint"))
        self.suggestions.retranslate()
        self.refresh()

    def refresh(self) -> None:
        tr = self._translator
        session = self._session
        loaded = session.spectrum is not None
        self.suggestions.refresh()
        count = len(session.peaks())
        set_text(self._count, tr("peaks.count", count=count) if loaded else "")
        data = "peaks.data_subtracted" if session.subtraction else "peaks.data_not_subtracted"
        set_text(self._data, tr(data) if loaded else "")

        result = session.fit_result
        if result is not None:
            status = tr(
                "peaks.fitted",
                r_squared=format_r_squared(result.r_squared),
                points=result.point_count,
            )
        elif session.fit_not_restored:
            status = tr("peaks.fit_not_restored")
        elif session.fit_out_of_date:
            status = tr("peaks.out_of_date")
        elif count:
            status = tr("peaks.not_fitted")
        else:
            status = ""
        set_text(self._status, status)
        set_text(self._warnings, self._describe_warnings())

    def _describe_warnings(self) -> str:
        """One paragraph for each value of the last fit that ended at a limit."""
        result = self._session.fit_result
        if result is None or not result.warnings:
            return ""
        tr = self._translator
        numbers = {peak.id: number for number, peak in enumerate(self._session.peaks(), 1)}
        lines = [
            tr(
                "peaks.warning_line",
                text=tr(f"warning.fit.{warning.reason.value}", number=numbers[warning.peak_id]),
            )
            for warning in result.warnings
        ]
        return "\n\n".join([*lines, tr("warning.fit.errors_note")])

    # What is on screen, for tests.

    def status_text(self) -> str:
        return self._status.text()

    def warnings_text(self) -> str:
        return self._warnings.text()

    def data_text(self) -> str:
        return self._data.text()

    # Construction

    @staticmethod
    def _button(action: QAction) -> QToolButton:
        button = QToolButton()
        button.setDefaultAction(action)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        return button
