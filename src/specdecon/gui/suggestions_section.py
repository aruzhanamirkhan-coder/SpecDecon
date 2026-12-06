"""The peaks panel's part about suggested peaks (core/suggestions.py).

The button, the smoothing window and the list of suggestions, each of which can be
accepted or dismissed. Which suggestions there are is the session's; the window
size in its box is only a setting of the view until it is used.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from specdecon.core import SMALLEST_WINDOW, AnalysisSession, PeakSuggestion
from specdecon.core.labels import format_place
from specdecon.core.units import BUILT_IN_SCALES, convert
from specdecon.gui.axis_text import unit_text
from specdecon.gui.fields import set_text, text_label
from specdecon.i18n import Translator

_LARGEST_WINDOW = 999  # points; more than that only for very closely spaced data


class _OddSpinBox(QSpinBox):
    """The window is an odd number of points: an even one typed becomes the next."""

    def __init__(self) -> None:
        super().__init__()
        self.setSingleStep(2)
        self.setRange(SMALLEST_WINDOW, _LARGEST_WINDOW)
        # Not while typing: "21" would pass through "2".
        self.setKeyboardTracking(False)
        self.valueChanged.connect(self._make_odd)

    def _make_odd(self, value: int) -> None:
        if value % 2 == 0:
            self.setValue(value + 1)


class SuggestionsSection(QWidget):
    changed = Signal()  # redraw: the suggestions changed, not the work
    # "Suggest peaks", another smoothing, "Accept" or "Accept all": the session
    # operation. The window answers: it first submits what is still typed.
    operation_requested = Signal(object)

    def __init__(self, session: AnalysisSession, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self._session = session
        self._translator = translator
        self._spectrum = None  # the one whose default the smoothing box started from
        # number: (text, accept, dismiss), in the order they are listed
        self._rows: dict[int, tuple[QLabel, QToolButton, QToolButton]] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.suggest = QPushButton(autoDefault=False)
        self.suggest.clicked.connect(lambda _checked=False: self._request_suggestions())
        layout.addWidget(self.suggest)
        self._smoothing_caption = QLabel(wordWrap=True)
        self.smoothing = _OddSpinBox()
        self.smoothing.valueChanged.connect(self._smoothing_changed)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.addRow(self._smoothing_caption, self.smoothing)
        layout.addLayout(form)

        self._status = text_label()
        layout.addWidget(self._status)
        self._list = QGridLayout()
        self._list.setColumnStretch(0, 1)
        layout.addLayout(self._list)
        self.accept_all = QPushButton(autoDefault=False)
        self.accept_all.clicked.connect(
            lambda _checked=False: self.operation_requested.emit(session.accept_all_suggestions)
        )
        layout.addWidget(self.accept_all)
        self._hint = QLabel(wordWrap=True)
        layout.addWidget(self._hint)

    def retranslate(self) -> None:
        tr = self._translator
        self.suggest.setText(tr("suggest.button"))
        self.suggest.setToolTip(tr("suggest.button_tip"))
        self._smoothing_caption.setText(tr("suggest.smoothing"))
        for widget in (self._smoothing_caption, self.smoothing):
            widget.setToolTip(tr("suggest.smoothing_tip"))
        self.accept_all.setText(tr("suggest.accept_all"))
        self._hint.setText(tr("suggest.hint"))
        self.refresh()

    def refresh(self) -> None:
        session = self._session
        loaded = session.spectrum is not None
        if session.spectrum is not self._spectrum:
            self._spectrum = session.spectrum
            if loaded:
                self._start_smoothing_at(session.default_suggestion_window())
        self.suggest.setEnabled(loaded)
        self.smoothing.setEnabled(loaded)
        found = session.peak_suggestions
        listed = () if found is None else found.peaks
        self._show_rows(listed)
        if found is None or listed:
            status = ""
        else:
            status = self._translator("suggest.none_left" if found.found else "suggest.nothing_found")
        set_text(self._status, status)
        self.accept_all.setVisible(bool(listed))
        self._hint.setVisible(bool(listed))

    # What is on screen, for tests.

    def row_texts(self) -> list[str]:
        return [text.text() for text, _, _ in self._rows.values()]

    def accept_button(self, number: int) -> QToolButton:
        return self._rows[number][1]

    def dismiss_button(self, number: int) -> QToolButton:
        return self._rows[number][2]

    def status_text(self) -> str:
        return self._status.text()

    # Operations

    def _request_suggestions(self) -> None:
        self.smoothing.interpretText()  # a number typed and not yet submitted
        self.operation_requested.emit(
            lambda: self._session.suggest_peaks(self.smoothing.value())
        )

    def _smoothing_changed(self, window: int) -> None:
        """Suggestions on screen follow the smoothing; otherwise nothing is looked for."""
        if window % 2 and self._session.peak_suggestions is not None:
            self._request_suggestions()

    def _start_smoothing_at(self, window: int) -> None:
        self.smoothing.blockSignals(True)
        self.smoothing.setMaximum(max(_LARGEST_WINDOW, window))
        self.smoothing.setValue(window)
        self.smoothing.blockSignals(False)

    def _accept(self, number: int) -> None:
        def accept() -> None:
            # A value submitted just now may have changed the data under it.
            if self._is_open(number):
                self._session.accept_suggestion(number)

        self.operation_requested.emit(accept)

    def _dismiss(self, number: int) -> None:
        if self._is_open(number):
            self._session.dismiss_suggestion(number)
        self.changed.emit()

    def _is_open(self, number: int) -> bool:
        found = self._session.peak_suggestions
        return found is not None and any(each.number == number for each in found.peaks)

    # Drawing

    def _show_rows(self, suggestions: tuple[PeakSuggestion, ...]) -> None:
        if list(self._rows) != [each.number for each in suggestions]:
            for widgets in self._rows.values():
                for widget in widgets:
                    self._list.removeWidget(widget)
                    widget.hide()
                    widget.deleteLater()  # one of them may be what was just clicked
            self._rows = {
                each.number: self._add_row(row, each.number)
                for row, each in enumerate(suggestions)
            }
        for each in suggestions:
            text, accept, dismiss = self._rows[each.number]
            text.setText(self._describe(each))
            accept.setToolTip(self._translator("suggest.accept_tip"))
            dismiss.setToolTip(self._translator("suggest.dismiss_tip"))
            accept.setAccessibleName(f"S{each.number}: {accept.toolTip()}")
            dismiss.setAccessibleName(f"S{each.number}: {dismiss.toolTip()}")

    def _add_row(self, row: int, number: int) -> tuple[QLabel, QToolButton, QToolButton]:
        text = QLabel(wordWrap=True)
        accept, dismiss = QToolButton(text="✓"), QToolButton(text="✕")
        accept.clicked.connect(lambda _checked=False: self._accept(number))
        dismiss.clicked.connect(lambda _checked=False: self._dismiss(number))
        for column, widget in enumerate((text, accept, dismiss)):
            self._list.addWidget(widget, row, column)
        return text, accept, dismiss

    def _describe(self, suggestion: PeakSuggestion) -> str:
        """Such as "S1: 2.94 eV (422 nm), height 0.254"."""
        tr, session = self._translator, self._session
        axis, other = session.fit_axis, session.secondary_axis
        there = float(convert(suggestion.center, session.x_scale, BUILT_IN_SCALES[other]))
        place = format_place(suggestion.center, axis.unit)
        return tr(
            "suggest.row",
            number=suggestion.number,
            place=f"{place} {unit_text(tr, axis)}",
            other=f"{format_place(there, other)} {unit_text(tr, other)}",
            height=f"{suggestion.height:.3g}",
        )
