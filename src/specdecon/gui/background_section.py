"""The baseline panel's part about a fitted background (core/background.py).

It offers a form to look at, dashed beside the manual baseline, and to use as the
baseline. Which form is being looked at, and whether, is only a matter of the view:
the session is asked to fit it each time. Whether a background *is* the baseline is
the session's.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from specdecon.core import AnalysisSession, BackgroundFit, BackgroundModel, InputError
from specdecon.core.labels import format_background_error, format_value
from specdecon.error_text import error_text
from specdecon.gui.fields import set_text, text_label
from specdecon.i18n import Translator


class BackgroundSection(QWidget):
    view_changed = Signal()  # redraw: what is looked at changed, not the work
    # "Use as baseline" or "Back to manual" was pressed: the session operation. The
    # window answers: it first submits what is still typed, as for Subtract.
    operation_requested = Signal(object)

    def __init__(self, session: AnalysisSession, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self._session = session
        self._translator = translator
        self._captions: list[tuple[QWidget, str]] = []
        self._spectrum = None  # the one the comparison is about
        self._used_choice = None  # the session's background, as the controls last saw it
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        title = self._caption(QLabel(wordWrap=True), "background.title")
        title.setStyleSheet("font-weight: bold;")
        layout.addWidget(title)
        # While a background is the baseline: what it is, and the way back.
        self._status = text_label()
        layout.addWidget(self._status)
        self.back = self._caption(QPushButton(autoDefault=False), "background.manual")
        self.back.clicked.connect(
            lambda _checked=False: self.operation_requested.emit(session.use_manual_baseline)
        )
        layout.addWidget(self.back)

        self.model = QComboBox()
        for model in BackgroundModel:
            self.model.addItem("", model)
        self.model.activated.connect(lambda _index: self.view_changed.emit())
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)  # long names
        form.addRow(self._caption(QLabel(), "background.model"), self.model)
        layout.addLayout(form)
        self.constant = self._caption(QCheckBox(), "background.constant")
        self.constant.clicked.connect(lambda _checked: self.view_changed.emit())
        layout.addWidget(self.constant)
        self.show_button = self._caption(
            QPushButton(autoDefault=False, checkable=True), "background.show"
        )
        self.show_button.clicked.connect(lambda _checked: self.view_changed.emit())
        layout.addWidget(self.show_button)
        self._preview = text_label()
        layout.addWidget(self._preview)
        self.use = self._caption(QPushButton(autoDefault=False), "background.use")

        self.use.clicked.connect(lambda _checked=False: self._request_use())
        layout.addWidget(self.use)
        layout.addWidget(self._caption(QLabel(wordWrap=True), "background.hint"))
        self._edge_note = self._caption(QLabel(wordWrap=True), "background.edge_note")
        layout.addWidget(self._edge_note)

    def _request_use(self) -> None:
        model, constant = self._choice()

        def use() -> None:
            self._session.use_background(model, constant)
            self.show_button.setChecked(False)  # it is the baseline now

        self.operation_requested.emit(use)

    def preview(self) -> BackgroundFit | None:
        """The background to draw beside the baseline, or None."""
        fit, _ = self._compared()
        return fit

    def retranslate(self) -> None:
        for widget, key in self._captions:
            widget.setText(self._translator(key))
        for index in range(self.model.count()):
            model = self.model.itemData(index)
            self.model.setItemText(index, self._translator(f"background.model.{model}"))
        self.refresh()

    def refresh(self) -> None:
        session = self._session
        loaded = session.spectrum is not None
        used = session.background_baseline
        choice = None if used is None else (used.model, used.constant)
        if choice != self._used_choice:  # another one is in use: the controls say so
            self._used_choice = choice
            if choice is not None and not self.show_button.isChecked():
                self.model.setCurrentIndex(self.model.findData(used.model))
                self.constant.setChecked(used.constant)

        fit, refused = self._compared()
        if refused is not None:
            preview = error_text(self._translator, refused)
        elif fit is not None:
            preview = self._describe("background.preview", fit)
        else:
            preview = ""
        set_text(self._preview, preview)
        self._preview.setStyleSheet("color: #b00020;" if refused is not None else "")
        for widget in (self.model, self.constant, self.show_button):
            widget.setEnabled(loaded)
        self.use.setEnabled(fit is not None)
        self.back.setVisible(used is not None)
        set_text(self._status, self._describe_used())

    # What is on screen, for tests.

    def preview_text(self) -> str:
        return self._preview.text()

    def status_text(self) -> str:
        return self._status.text()

    def edge_note_text(self) -> str:
        return self._edge_note.text()

    def _choice(self) -> tuple[BackgroundModel, bool]:
        return BackgroundModel(self.model.currentData()), self.constant.isChecked()

    def _compared(self) -> tuple[BackgroundFit | None, InputError | None]:
        """The background being looked at, or why there is none to show."""
        if self._session.spectrum is not self._spectrum:  # a comparison is about one
            self._spectrum = self._session.spectrum
            self.show_button.setChecked(False)
        if self._spectrum is None or not self.show_button.isChecked():
            return None, None
        try:
            return self._session.fit_background(*self._choice()), None
        except InputError as error:
            return None, error

    def _describe_used(self) -> str:
        used = self._session.background_baseline
        if used is None:
            return ""
        if used.fit is not None:
            return self._describe("background.in_use", used.fit)
        try:
            self._session.fit_background(used.model, used.constant)
        except InputError as error:
            why = error_text(self._translator, error)
            return f"{self._translator('background.cannot')}\n{why}"
        return self._translator("background.cannot")

    def _describe(self, heading: str, fit: BackgroundFit) -> str:
        """The heading, the formula, each value with its error, and the points."""
        tr = self._translator
        formula = tr(f"background.formula.{fit.model}", c=" + c" if fit.constant else "")
        lines = [tr(heading), formula]
        for each in fit.parameters:
            error = "—" if each.error is None else format_background_error(each.error)
            name = tr(f"background.name.{each.parameter}")
            lines.append(f"{name} = {format_value(each.value)} ± {error}")
        lines.append(tr("background.points", count=fit.point_count))
        return "\n".join(lines)

    def _caption(self, widget, key: str):
        self._captions.append((widget, key))
        return widget
