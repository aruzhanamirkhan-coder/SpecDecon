"""The table of peaks under the plot: shapes, typed values, locks and standard errors.

One row per peak, in the order of session.peaks(). The tick box beside a value locks
it for Fit. The last column makes a peak an edge band, and then holds its two limits.
It takes width from the others, so it is shown only while the box above the table asks
for it, or a peak is an edge band. Under each value a note says what the last fit knows about it: its
standard error, that it was locked, or why it cannot be trusted. Below that, a center
and a FWHM, which are typed on the fit axis, are shown in one other unit; the cell's
tooltip gives them in every built-in unit the axis is not in. The table only shows the
session's state and calls session operations; after each one it emits a signal so that
the window redraws from the session.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from specdecon.core import (
    BUILT_IN_UNITS,
    AnalysisSession,
    AxisUnit,
    EdgeBand,
    InputError,
    Peak,
    PeakParameter,
    PeakResult,
    PeakShape,
)
from specdecon.core.labels import (
    format_error,
    format_peak_value,
    format_setting,
    quantity_texts,
)
from specdecon.error_text import error_text
from specdecon.gui.axis_text import unit_text
from specdecon.gui.fields import (
    on_edit,
    parse_number,
    set_text,
    show_text,
    submit_if_edited,
    text_field,
    text_label,
)
from specdecon.gui.peak_layer import peak_color
from specdecon.i18n import Translator

_PARAMETERS = tuple(PeakParameter)
_SHAPE_COLUMN = 0  # the shape, with the delete button under it
_FIRST_VALUE_COLUMN = 1
_EDGE_COLUMN = _FIRST_VALUE_COLUMN + len(_PARAMETERS)  # the last one
# An edge band's settings: the attribute of EdgeBand, its caption and its tooltip.
_EDGE_SETTINGS = (
    ("margin_ev", "table.edge_margin", "table.edge_margin_hint"),
    ("max_fwhm_ev", "table.edge_max_fwhm", "table.edge_max_fwhm_hint"),
)
_COLUMN_KEYS = {  # translation keys of the headings; {unit} is the axis unit
    _SHAPE_COLUMN: "table.shape",
    **{
        _FIRST_VALUE_COLUMN + index: f"table.{parameter.value}"
        for index, parameter in enumerate(_PARAMETERS)
    },
    _EDGE_COLUMN: "table.edge_band",
}
_PEAKS_SHOWN = 4  # without scrolling, at the preferred height
_MINIMUM_HEIGHT = 120
_SHAPE_WIDTH = 108
_NARROWEST_VALUE_WIDTH = 108  # below this the table scrolls sideways
# While the edge column is shown, the values may get narrower: with it too, the table
# must not scroll sideways in a window 1280 wide.
_NARROWEST_WITH_EDGE_COLUMN = 96
_EDGE_WIDTH = 122
_NOTE_STYLE = "color: #555555;"
_OTHER_UNITS_STYLE = "color: #555555; font-size: 11px;"
_SPACING = 2  # between the caption, the table and the error
# The parameters that are also shown in the other units: where a result keeps them.
_IN_OTHER_UNITS = {
    PeakParameter.CENTER: PeakResult.center_in,
    PeakParameter.FWHM: PeakResult.fwhm_in,
}
_WARNING_STYLE = "color: #7a4100; background: #ffe8b3; font-weight: bold;"


def _unit_under_values(axis: AxisUnit) -> AxisUnit:
    """The one other unit written under a center or a FWHM; the tooltip has them all."""
    return AxisUnit.EV if axis in (AxisUnit.NM, AxisUnit.CM1) else AxisUnit.NM


class _ShapeBox(QComboBox):
    def wheelEvent(self, event) -> None:  # scrolling the table must not change shapes
        event.ignore()


class _ValueCell(QWidget):
    """One parameter: its value, its lock, it in other units and the note about the
    last fit.
    """

    def __init__(self) -> None:
        super().__init__()
        self.field = text_field()
        self.field.setMinimumWidth(62)
        self.lock = QCheckBox()
        # A click must take the focus (not so by default on macOS): that submits a value
        # still being typed, before the click changes anything.
        self.lock.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.others = QLabel(objectName="other_units")
        self.others.setTextFormat(Qt.TextFormat.PlainText)
        self.others.setStyleSheet(_OTHER_UNITS_STYLE)
        self.others.hide()
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        top = QHBoxLayout()
        top.addWidget(self.field)
        top.addWidget(self.lock)
        # Tight: with its three lines a cell must be no taller than the first column.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 1, 3, 1)
        layout.setSpacing(0)
        layout.addLayout(top)
        # The note is about the typed value, so it stands right under it.
        layout.addWidget(self.note)
        layout.addWidget(self.others)
        layout.addStretch()  # lines up the cells with and without a converted value


class _EdgeCell(QWidget):
    """The tick box that makes a peak an edge band, and under it, while it is one, a
    field for each of its settings.
    """

    def __init__(self) -> None:
        super().__init__()
        self.check = QCheckBox()
        self.check.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # as a lock's box
        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 1, 3, 1)
        layout.setSpacing(0)
        layout.addWidget(self.check)
        self.settings = QWidget()
        grid = QGridLayout(self.settings)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(3)
        grid.setVerticalSpacing(1)
        self.captions: dict[str, QLabel] = {}
        self.fields: dict[str, QLineEdit] = {}
        for row, (name, _, _) in enumerate(_EDGE_SETTINGS):
            caption = QLabel()
            caption.setStyleSheet(_OTHER_UNITS_STYLE)
            field = text_field()
            field.setFixedWidth(40)
            grid.addWidget(caption, row, 0)
            grid.addWidget(field, row, 1)
            self.captions[name], self.fields[name] = caption, field
        self.settings.hide()
        layout.addWidget(self.settings)
        layout.addStretch()


def _first_column() -> tuple[QWidget, _ShapeBox, QPushButton]:
    """The shape with the delete button under it."""
    shape = _ShapeBox()
    for each in PeakShape:
        shape.addItem("", each)
    shape.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    delete = QPushButton(autoDefault=False)
    delete.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    column = QWidget()
    stack = QVBoxLayout(column)
    stack.setContentsMargins(3, 2, 3, 2)
    stack.setSpacing(1)
    stack.addWidget(shape)
    stack.addWidget(delete)
    return column, shape, delete


@dataclass(frozen=True)
class _Row:
    first: QWidget  # the shape and the delete button
    shape: QComboBox
    cells: dict[PeakParameter, _ValueCell]
    edge: _EdgeCell
    delete: QPushButton


class PeakTable(QWidget):
    changed = Signal()  # redraw

    def __init__(self, session: AnalysisSession, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self._session = session
        self._translator = translator
        self._error: InputError | None = None
        self._rows: dict[int, _Row] = {}  # peak id: its widgets, in table order

        self._caption = QLabel(wordWrap=True)
        self.edge_toggle = QCheckBox()  # shows the edge column
        self.edge_toggle.clicked.connect(
            lambda _on: self._show_edge_column(self._session.peaks())
        )
        top = QHBoxLayout()
        top.addWidget(self._caption, stretch=1)
        top.addWidget(self.edge_toggle, alignment=Qt.AlignmentFlag.AlignTop)

        self._table = QTableWidget(0, _EDGE_COLUMN + 1)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setMinimumSectionSize(_NARROWEST_VALUE_WIDTH)
        header.setSectionResizeMode(_SHAPE_COLUMN, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(_SHAPE_COLUMN, _SHAPE_WIDTH)
        header.setSectionResizeMode(_EDGE_COLUMN, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(_EDGE_COLUMN, _EDGE_WIDTH)
        self._table.setColumnHidden(_EDGE_COLUMN, True)
        self._table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        # pyqtgraph's menus are off for the same reason: Qt's own would be in English.
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        self._error_label = text_label()
        self._error_label.setStyleSheet("color: #b00020;")
        self._error_label.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(_SPACING)
        layout.addLayout(top)
        layout.addWidget(self._table)
        layout.addWidget(self._error_label)
        self.setMinimumHeight(_MINIMUM_HEIGHT)

        column = _first_column()[0]
        # A value with both lines under it (after a fit) may need a pixel more than
        # the first column in some styles (Windows).
        full = _ValueCell()
        full.note.setText("± 0")
        full.others.setText("0")
        full.others.show()
        self._usual_row_height = max(column.sizeHint().height(), full.sizeHint().height())
        column.deleteLater()
        full.deleteLater()

    def sizeHint(self) -> QSize:
        # The same whatever the rows: a table that grew would move the plot above it.
        # Measured where the window is laid out: in some styles (Windows) the caption
        # wraps, or a row is a pixel taller than the cells alone ask for.
        line = self._caption.fontMetrics().height()
        width = self._caption.width()
        # Before the layout, a label is a few pixels wide and would wrap at every word.
        caption = self._caption.heightForWidth(width) if width >= 300 else line
        caption = max(line, min(caption, 3 * line))
        row = max([self._usual_row_height, *self.row_heights()])
        height = (
            max(caption, self.edge_toggle.sizeHint().height())
            + _SPACING
            + self._table.horizontalHeader().sizeHint().height()
            + _PEAKS_SHOWN * row
            + 2 * self._table.frameWidth()
        )
        return QSize(super().sizeHint().width(), height)

    # Operations

    def commit_edits(self) -> bool:
        """Submit a value still being typed. False if it was refused.

        Needed before an action that does not take the focus, such as a toolbar button.
        """
        self._error = None
        for key, row in list(self._rows.items()):
            for parameter, cell in row.cells.items():
                submit_if_edited(cell.field, lambda: self._enter(key, parameter, cell.field))
            for name, field in row.edge.fields.items():
                submit_if_edited(field, lambda: self._enter_edge(key, name, field))
        return self._error is None

    def apply(self, operation: Callable[[], object]) -> None:
        """Run a session operation on the peaks, keep why it was refused, and redraw.

        The window sends the plot's peak operations through here too, so that their
        errors are shown under the table.
        """
        try:
            operation()
        except InputError as error:
            self._error = error
        else:
            self._error = None
        self.changed.emit()

    def clear_error(self) -> None:
        self._error = None

    def clear_rows(self) -> None:
        """Forget the rows, as the peaks are not those they were made for.

        A row is kept by its peak's id, and an opened project's ids are its own.
        """
        self._rows.clear()
        self._table.setRowCount(0)

    def _enter(self, peak_id: int, parameter: PeakParameter, field: QLineEdit) -> None:
        text = field.text()
        self.apply(
            lambda: self._session.set_peak_value(peak_id, parameter, parse_number(text))
        )

    def _enter_edge(self, peak_id: int, name: str, field: QLineEdit) -> None:
        text = field.text()

        def change() -> None:
            edge = next(peak.edge for peak in self._session.peaks() if peak.id == peak_id)
            if edge is not None:
                edge = replace(edge, **{name: parse_number(text)})
                self._session.set_edge_band(peak_id, edge)

        self.apply(change)

    # Drawing

    def retranslate(self) -> None:
        self._caption.setText(self._translator("table.caption"))
        self.edge_toggle.setText(self._translator("table.edge_toggle"))
        self.edge_toggle.setToolTip(self._translator("table.edge_hint"))
        for row in self._rows.values():
            self._retranslate_row(row)
        self.refresh()

    def refresh(self) -> None:
        peaks = self._session.peaks()
        self._match_rows(peaks)
        self._set_titles()
        self._show_edge_column(peaks)
        result = self._session.fit_result
        warnings = {} if result is None else {(w.peak_id, w.parameter): w for w in result.warnings}
        results = self._session.results()
        converted = () if results is None else results.peaks
        for number, (peak, in_units) in enumerate(zip(peaks, converted, strict=True), start=1):
            row = self._rows[peak.id]
            row.shape.setCurrentIndex(row.shape.findData(peak.shape))
            self._refresh_edge(row.edge, peak)
            for parameter, cell in row.cells.items():
                self._refresh_cell(cell, peak, parameter)
                self._refresh_others(cell, parameter, in_units)
                self._refresh_note(cell, number, peak, parameter, result, warnings)
            self._table.verticalHeaderItem(number - 1).setText(str(number))
            self._fit_row_height(number - 1, row)
        message = "" if self._error is None else error_text(self._translator, self._error)
        set_text(self._error_label, message)

    def _match_rows(self, peaks: list[Peak]) -> None:
        """One row per peak, in the session's order. A peak keeps its widgets, so a
        click on one is not lost.
        """
        present = {peak.id for peak in peaks}
        for index, key in reversed(list(enumerate(self._rows))):
            if key not in present:
                del self._rows[key]
                self._table.removeRow(index)
        # The rows left are in the peaks' order. A new peak comes last; one that undo
        # brings back goes where it was.
        for index, peak in enumerate(peaks):
            if peak.id not in self._rows:
                self._add_row(index, peak.id)
        self._rows = {peak.id: self._rows[peak.id] for peak in peaks}

    def _add_row(self, index: int, peak_id: int) -> None:
        self._table.insertRow(index)
        swatch = QPixmap(12, 12)
        swatch.fill(QColor(peak_color(peak_id)))
        self._table.setVerticalHeaderItem(index, QTableWidgetItem(QIcon(swatch), ""))

        first, shape, delete = _first_column()
        shape.activated.connect(
            lambda chosen: self.apply(
                lambda: self._session.set_peak_shape(peak_id, shape.itemData(chosen))
            )
        )

        cells = {}
        for offset, parameter in enumerate(_PARAMETERS):
            cell = _ValueCell()
            on_edit(
                cell.field,
                lambda parameter=parameter, field=cell.field: self._enter(
                    peak_id, parameter, field
                ),
            )
            cell.lock.clicked.connect(
                lambda on, parameter=parameter: self.apply(
                    lambda: self._session.set_peak_lock(peak_id, parameter, on)
                )
            )
            self._table.setCellWidget(index, _FIRST_VALUE_COLUMN + offset, cell)
            cells[parameter] = cell

        edge = _EdgeCell()
        edge.check.clicked.connect(
            lambda on: self.apply(
                lambda: self._session.set_edge_band(peak_id, EdgeBand() if on else None)
            )
        )
        for name, field in edge.fields.items():
            on_edit(
                field,
                lambda name=name, field=field: self._enter_edge(peak_id, name, field),
            )
        self._table.setCellWidget(index, _EDGE_COLUMN, edge)

        delete.clicked.connect(
            lambda _checked=False: self.apply(lambda: self._session.remove_peak(peak_id))
        )
        self._table.setCellWidget(index, _SHAPE_COLUMN, first)
        row = _Row(first, shape, cells, edge, delete)
        self._rows[peak_id] = row
        self._retranslate_row(row)

    def _fit_row_height(self, index: int, row: _Row) -> None:
        """As tall as its tallest cell: the lines in other units depend on the axis,
        and an edge band's settings take room.
        """
        cells = (*row.cells.values(), row.edge)
        for cell in cells:
            cell.layout().activate()  # a label may only just have changed
        height = max(widget.sizeHint().height() for widget in (row.first, *cells))
        if self._table.rowHeight(index) != height:
            self._table.setRowHeight(index, height)

    def _retranslate_row(self, row: _Row) -> None:
        tr = self._translator
        for index in range(row.shape.count()):
            row.shape.setItemText(index, tr(f"table.shape.{row.shape.itemData(index)}"))
        for cell in row.cells.values():
            cell.lock.setToolTip(tr("table.lock_hint"))
        row.delete.setText(tr("table.delete"))
        row.edge.check.setText(tr("table.edge_check"))
        row.edge.check.setToolTip(tr("table.edge_hint"))
        for name, caption, hint in _EDGE_SETTINGS:
            row.edge.captions[name].setText(tr(caption))
            row.edge.fields[name].setToolTip(tr(hint))
            row.edge.captions[name].setToolTip(tr(hint))

    def _set_titles(self) -> None:
        tr = self._translator
        unit = unit_text(tr, self._session.fit_axis)
        titles = [""] * self._table.columnCount()
        for column, key in _COLUMN_KEYS.items():
            titles[column] = tr(key, unit=unit)
        self._table.setHorizontalHeaderLabels(titles)

    def _refresh_cell(self, cell: _ValueCell, peak: Peak, parameter: PeakParameter) -> None:
        applies = parameter in peak.parameters
        cell.field.setEnabled(applies)
        cell.lock.setVisible(applies)
        cell.lock.setChecked(parameter in peak.locked)
        value = format_peak_value(parameter, peak.value_of(parameter)) if applies else ""
        show_text(cell.field, value)

    def _show_edge_column(self, peaks: list[Peak]) -> None:
        """While there is an edge band, the column stays: the box cannot hide it."""
        in_use = any(peak.edge is not None for peak in peaks)
        if in_use:
            self.edge_toggle.setChecked(True)
        self.edge_toggle.setEnabled(not in_use)
        shown = self.edge_toggle.isChecked()
        header = self._table.horizontalHeader()
        narrowest = _NARROWEST_WITH_EDGE_COLUMN if shown else _NARROWEST_VALUE_WIDTH
        if header.minimumSectionSize() != narrowest:
            header.setMinimumSectionSize(narrowest)
        self._table.setColumnHidden(_EDGE_COLUMN, not shown)

    def edge_column_shown(self) -> bool:
        return not self._table.isColumnHidden(_EDGE_COLUMN)

    def _refresh_edge(self, cell: _EdgeCell, peak: Peak) -> None:
        cell.check.setChecked(peak.edge is not None)
        # setHidden, not setVisible: before the window is shown, nothing is visible.
        cell.settings.setHidden(peak.edge is None)
        for name, field in cell.fields.items():
            text = "" if peak.edge is None else format_setting(getattr(peak.edge, name))
            show_text(field, text)

    def _refresh_others(
        self, cell: _ValueCell, parameter: PeakParameter, result: PeakResult
    ) -> None:
        """The center or FWHM in one other unit under the value, and in each built-in
        unit that is not the fit axis's in the tooltip, rounded as in the Results window.
        """
        value_in = _IN_OTHER_UNITS.get(parameter)
        if value_in is None:
            return
        tr = self._translator
        axis = self._session.axis
        texts = {
            unit: f"{quantity_texts(value_in(result, unit))[0]} {unit_text(tr, unit)}"
            for unit in BUILT_IN_UNITS
            if unit is not axis
        }
        cell.others.setText(texts[_unit_under_values(axis)])
        cell.others.show()
        # Shown over the whole cell: Qt asks the cell where a child has no tooltip.
        cell.setToolTip("\n".join([tr("table.other_units_hint"), *texts.values()]))

    def _refresh_note(self, cell, number, peak, parameter, result, warnings) -> None:
        tr = self._translator
        text, hint, style = "", "", _NOTE_STYLE
        if result is not None and parameter in peak.parameters:
            if (peak.id, parameter) in warnings:
                reason = warnings[peak.id, parameter].reason.value
                text = tr(f"table.warning.{reason}")
                hint = tr(f"warning.fit.{reason}", number=number)
                style = _WARNING_STYLE
            elif parameter in peak.locked:
                text = tr("table.note_locked")
            elif (error := result.standard_errors.get((peak.id, parameter))) is not None:
                text = tr("table.note_error", error=format_error(error))
                hint = tr("table.error_hint")
            else:
                text = tr("table.note_no_error")
                hint = tr("table.no_error_hint")
        cell.note.setText(text)
        cell.note.setToolTip(hint)
        cell.note.setStyleSheet(style)

    # What is on screen, for tests.

    def peak_ids(self) -> list[int]:
        return list(self._rows)

    def column_titles(self) -> list[str]:
        return [
            item.text() if (item := self._table.horizontalHeaderItem(column)) else ""
            for column in range(self._table.columnCount())
        ]

    def edge_box(self, peak_id: int) -> QCheckBox:
        return self._rows[peak_id].edge.check

    def edge_margin_field(self, peak_id: int) -> QLineEdit:
        return self._rows[peak_id].edge.fields["margin_ev"]

    def edge_width_field(self, peak_id: int) -> QLineEdit:
        return self._rows[peak_id].edge.fields["max_fwhm_ev"]

    def shape_box(self, peak_id: int) -> QComboBox:
        return self._rows[peak_id].shape

    def value_field(self, peak_id: int, parameter: PeakParameter) -> QLineEdit:
        return self._rows[peak_id].cells[parameter].field

    def lock_box(self, peak_id: int, parameter: PeakParameter) -> QCheckBox:
        return self._rows[peak_id].cells[parameter].lock

    def other_units_text(self, peak_id: int, parameter: PeakParameter) -> str:
        return self._rows[peak_id].cells[parameter].others.text()

    def other_units_hint(self, peak_id: int, parameter: PeakParameter) -> str:
        return self._rows[peak_id].cells[parameter].toolTip()

    def row_heights(self) -> list[int]:
        return [self._table.rowHeight(row) for row in range(self._table.rowCount())]

    def fully_visible_rows(self) -> int:
        """How many rows, from the first, can be seen whole without scrolling."""
        bottom = self._table.viewport().height()
        return sum(
            self._table.rowViewportPosition(row) + height <= bottom
            for row, height in enumerate(self.row_heights())
        )

    def note_text(self, peak_id: int, parameter: PeakParameter) -> str:
        return self._rows[peak_id].cells[parameter].note.text()

    def delete_button(self, peak_id: int) -> QPushButton:
        return self._rows[peak_id].delete

    def error_text(self) -> str:
        return self._error_label.text()
