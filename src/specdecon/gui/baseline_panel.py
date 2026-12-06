"""Side panel for the baseline: edit mode, interpolation, snap and Subtract, and the
fitted background (background_section.py).

It only shows the session's state and calls session operations. After each one it
emits a signal so that the window redraws from the session. The window also sends
the plot's anchor operations through apply(), so their errors are shown here.
"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from specdecon.core import AnalysisSession, BaselineInterpolation, InputError
from specdecon.core.labels import format_place, format_places
from specdecon.error_text import error_text
from specdecon.gui.axis_text import unit_text
from specdecon.gui.background_section import BackgroundSection
from specdecon.gui.fields import set_text, text_label
from specdecon.i18n import Translator

# The Settings switch for the hint where the baseline is held level, in all projects.
HELD_HINT_KEY = "baseline/held_hint"
_MAX_PLACES = 3  # of those where the baseline runs too high, named in the warning
_PREFERRED_WIDTH = 292


class BaselinePanel(QWidget):
    changed = Signal()  # redraw
    subtracted = Signal()  # redraw, and the subtracted curve has to be visible
    # "Subtract" was pressed. The window answers: it first submits what is still typed.
    subtract_requested = Signal()
    # The same for an operation that changes which baseline there is.
    operation_requested = Signal(object)

    def __init__(
        self,
        session: AnalysisSession,
        translator: Translator,
        edit_action: QAction,
        settings: QSettings,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._session = session
        self._translator = translator
        self._settings = settings
        self._error: InputError | None = None
        self._captions: list[tuple[QLabel | QPushButton | QCheckBox, str]] = []
        layout = QVBoxLayout(self)

        # The same action as in the toolbar, so the two buttons stay in step.
        self.edit_mode = QToolButton()
        self.edit_mode.setDefaultAction(edit_action)
        self.edit_mode.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.edit_mode)
        layout.addWidget(self._caption(QLabel(wordWrap=True), "baseline.hint"))

        self.interpolation = QComboBox()
        for kind in BaselineInterpolation:
            self.interpolation.addItem("", kind)
        self.interpolation.activated.connect(self._choose_interpolation)
        form = QFormLayout()
        form.addRow(self._caption(QLabel(), "baseline.interpolation"), self.interpolation)
        layout.addLayout(form)

        self.snap = self._caption(QCheckBox(), "baseline.snap")
        self.snap.clicked.connect(
            lambda on: self.apply(lambda: self._session.set_snap_to_spectrum(on))
        )
        layout.addWidget(self.snap)

        self._count = text_label()
        layout.addWidget(self._count)
        self.subtract = self._caption(QPushButton(autoDefault=False), "baseline.subtract")
        self.subtract.clicked.connect(lambda _checked=False: self.subtract_requested.emit())
        layout.addWidget(self.subtract)
        self._warning = text_label()  # right under the button that causes it
        self._warning.setStyleSheet("color: #8a4b00; background: #fff1d6; padding: 4px;")
        layout.addWidget(self._warning)
        self._status = text_label()
        layout.addWidget(self._status)
        self._error_label = text_label()
        self._error_label.setStyleSheet("color: #b00020;")
        layout.addWidget(self._error_label)
        # Information, not a warning: it looks calmer than the one under Subtract.
        self._held_hint = text_label()
        self._held_hint.setStyleSheet("color: #0b3d91; background: #e8f0fe; padding: 4px;")
        layout.addWidget(self._held_hint)
        self.hide_hint = self._caption(QPushButton(autoDefault=False), "baseline.held_dismiss")
        self.hide_hint.clicked.connect(
            lambda _checked=False: self.apply(self._session.dismiss_baseline_hint)
        )
        layout.addWidget(self.hide_hint)
        # Below the controls: above them it would push Subtract off a small screen.
        layout.addSpacing(8)
        layout.addWidget(self._caption(QLabel(wordWrap=True), "baseline.nm_hint"))
        layout.addSpacing(12)
        self.background = BackgroundSection(session, translator)
        self.background.view_changed.connect(self.changed)
        self.background.operation_requested.connect(self.operation_requested)
        layout.addWidget(self.background)
        layout.addStretch()

    def sizeHint(self) -> QSize:
        # As for PeaksPanel: Qt would widen the panel for its long texts, squeezing
        # the plot, and the width would change as they change.
        return QSize(_PREFERRED_WIDTH, super().sizeHint().height())

    # Operations

    def apply(self, operation: Callable[[], object]) -> bool:
        """Run a session operation, show why it was refused, and redraw."""
        succeeded = self._attempt(operation)
        self.changed.emit()
        return succeeded

    def _choose_interpolation(self, index: int) -> None:
        kind = self.interpolation.itemData(index)
        self.apply(lambda: self._session.set_baseline_interpolation(kind))

    def subtract_baseline(self) -> None:
        """Subtract, show why it was refused, and redraw."""
        succeeded = self._attempt(self._session.subtract_baseline)
        (self.subtracted if succeeded else self.changed).emit()

    def _attempt(self, operation: Callable[[], object]) -> bool:
        try:
            operation()
        except InputError as error:
            self._error = error
            return False
        self._error = None
        return True

    def clear_error(self) -> None:
        self._error = None

    # Drawing

    def reveal_warning(self, scroll: QScrollArea) -> None:
        """Scroll ``scroll``, which holds this panel, so that a warning can be read."""
        if not self._warning.text():
            return
        # The label has only just appeared. Let the pending layout work happen first: it
        # sets the panel's width, and the wrapped label's height follows from that.
        self.layout().activate()
        scroll.widget().adjustSize()
        QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        scroll.ensureWidgetVisible(self._warning, 0, 0)

    def retranslate(self) -> None:
        for widget, key in self._captions:
            widget.setText(self._translator(key))
        self.background.retranslate()
        for index in range(self.interpolation.count()):
            kind = self.interpolation.itemData(index)
            self.interpolation.setItemText(
                index, self._translator(f"baseline.interpolation.{kind}")
            )
        self.refresh()

    def refresh(self) -> None:
        tr = self._translator
        session = self._session
        loaded = session.spectrum is not None
        for widget in (self.interpolation, self.snap, self.subtract):
            widget.setEnabled(loaded)
        self.interpolation.setCurrentIndex(
            self.interpolation.findData(session.baseline_interpolation)
        )
        self.snap.setChecked(session.snap_to_spectrum)
        # A fitted background has no use for it.
        self.interpolation.setEnabled(loaded and session.background_baseline is None)
        self.background.refresh()

        count = len(session.anchors()) if loaded else 0
        set_text(self._count, tr("baseline.anchor_count", count=count) if loaded else "")
        if session.subtraction is not None:
            status = tr("baseline.done")
        elif loaded and session.baseline_values() is not None:
            status = tr("baseline.not_subtracted")
        else:
            status = ""
        set_text(self._status, status)
        set_text(self._warning, self._describe_baseline_above())
        held = self._describe_held_baseline()
        set_text(self._held_hint, held)
        self.hide_hint.setVisible(bool(held))
        set_text(self._error_label, "" if self._error is None else error_text(tr, self._error))

    def _describe_baseline_above(self) -> str:
        """The warning that the baseline does not run under the spectrum, or ""."""
        regions = [] if self._session.spectrum is None else self._session.baseline_above_regions()
        if not regions:
            return ""
        axis = self._session.fit_axis
        manual = self._session.background_baseline is None
        return self._translator(
            "baseline.above" if manual else "background.above",
            places=format_places(regions, axis.unit, most=_MAX_PLACES),
            unit=unit_text(self._translator, axis),
        )

    def _describe_held_baseline(self) -> str:
        """The hint where the baseline is held level, or "" if it is not to be shown."""
        session = self._session
        if (
            session.spectrum is None
            or session.baseline_hint_dismissed
            or not self._settings.value(HELD_HINT_KEY, True, type=bool)
        ):
            return ""
        ends = session.uncovered_baseline_ends()
        if not ends:
            return ""
        axis = session.fit_axis
        anchors = [format_place(end.anchor_x, axis.unit) for end in ends]
        bounds = [format_place(end.end_x, axis.unit) for end in ends]
        unit = unit_text(self._translator, axis)
        if len(ends) == 1:
            return self._translator(
                "baseline.held", anchor=anchors[0], end=bounds[0], unit=unit
            )
        return self._translator(
            "baseline.held_both",
            anchor_low=anchors[0],
            anchor_high=anchors[1],
            end_low=bounds[0],
            end_high=bounds[1],
            unit=unit,
        )

    # What is on screen, for tests.

    def held_hint_text(self) -> str:
        return self._held_hint.text()

    def warning_text(self) -> str:
        return self._warning.text()

    def warning_is_in_full_view(self) -> bool:
        return self._warning.visibleRegion().boundingRect().height() >= self._warning.height()

    def error_text(self) -> str:
        return self._error_label.text()

    # Construction

    def _caption(self, widget, key: str):
        self._captions.append((widget, key))
        return widget
