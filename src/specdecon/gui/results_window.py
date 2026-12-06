"""The results of the peaks: a table, statistics and formulas.

They are those of the current fit, or else of the peaks as placed by hand, which have
no uncertainties; a banner above them then says so.

A window of its own, so that opening it moves nothing on the plot. It computes
nothing and keeps no results: refresh() reads session.results() and
session.formulas(), and a copy button reads the formula again when it is pressed.
Its one setting, whether edge bands count in the percentages, is a session operation;
it then emits `changed`, so that the window redraws.

The table's headers and cells are the English ones of the exports (core/labels.py);
everything around them follows the interface language.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QGridLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from specdecon.core import (
    AnalysisSession,
    Basis,
    Equation,
    EquationKind,
    FormulaFormat,
    HeldValue,
    PeakFormulas,
    Quantity,
    Results,
)
from specdecon.core.labels import (
    BASIS_MARKS,
    NO_VALUE,
    format_r_squared,
    format_reduced_chi_squared,
    format_value,
    result_headers,
    result_quantities,
    result_rows,
)
from specdecon.gui.axis_text import unit_text
from specdecon.i18n import Translator

_FIRST_QUANTITY_COLUMN = 2  # after "Peak" and "Shape"
_MANUAL_STYLE = "color: #7a4100; background: #ffe8b3; padding: 4px; font-weight: bold;"


class _FormulaRow:
    """What one equation is, the equation itself and its three copy buttons."""

    def __init__(self) -> None:
        self.title = _text_label()
        self.formula = _text_label(selectable=True)
        self.buttons = {format_: QPushButton(autoDefault=False) for format_ in FormulaFormat}

    @property
    def widgets(self) -> list[QWidget]:
        return [self.title, self.formula, *self.buttons.values()]


class ResultsWindow(QDialog):
    changed = Signal()  # redraw

    def __init__(self, session: AnalysisSession, translator: Translator, parent=None) -> None:
        super().__init__(parent)  # not modal: the user can go on working
        self._session = session
        self._translator = translator
        self._rows: list[_FormulaRow] = []

        self._message = _text_label()

        self._statistics = _text_label(selectable=True)
        self.edge_switch = QCheckBox()  # shown only while there is an edge band
        self.edge_switch.clicked.connect(self._count_edge_bands)
        self._table = QTableWidget()
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)  # English only
        self._table.verticalHeader().hide()
        self._table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self._notes = _text_label(selectable=True)
        notes_scroll = QScrollArea(widgetResizable=True)
        notes_scroll.setWidget(self._notes)
        table_page = QWidget()
        table_layout = QVBoxLayout(table_page)
        table_layout.addWidget(self._statistics)
        table_layout.addWidget(self.edge_switch)
        table_layout.addWidget(self._table, stretch=3)
        table_layout.addWidget(notes_scroll, stretch=2)

        self._formula_hint = _text_label()
        formulas = QWidget()
        self._formula_grid = QGridLayout(formulas)
        self._formula_grid.setColumnStretch(1, 1)
        self._formula_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        formula_scroll = QScrollArea(widgetResizable=True)
        formula_scroll.setWidget(formulas)
        formula_page = QWidget()
        formula_layout = QVBoxLayout(formula_page)
        formula_layout.addWidget(self._formula_hint)
        formula_layout.addWidget(formula_scroll)

        self._tabs = QTabWidget()
        self._tabs.addTab(table_page, "")
        self._tabs.addTab(formula_page, "")

        layout = QVBoxLayout(self)
        layout.addWidget(self._message)
        layout.addWidget(self._tabs)
        self.resize(1100, 600)

    # Drawing

    def retranslate(self) -> None:
        tr = self._translator
        self.edge_switch.setText(tr("results.edge_in_percent"))
        self._tabs.setTabText(0, tr("results.tab_table"))
        self._tabs.setTabText(1, tr("results.tab_formulas"))
        self.refresh()

    def refresh(self) -> None:
        results = self._session.results()
        manual = results is not None and results.manual
        self.setWindowTitle(self._translator("results.title_manual" if manual else "results.title"))
        message = self._describe_state(results)
        self._message.setText(message)
        self._message.setStyleSheet(_MANUAL_STYLE if manual else "")
        self._message.setVisible(bool(message))
        self._tabs.setVisible(results is not None)
        self.edge_switch.setVisible(results is not None and bool(results.edge_band_numbers))
        self.edge_switch.setChecked(self._session.edge_bands_in_percent)
        self._show_table(results)
        self._statistics.setText("" if results is None else self._describe_statistics(results))
        self._notes.setText("" if results is None else self._describe_marks(results))
        self._formula_hint.setText(self._describe_formulas())
        self._show_formulas(self._session.formulas())

    def _count_edge_bands(self, on: bool) -> None:
        self._session.set_edge_bands_in_percent(on)
        self.changed.emit()

    def _describe_formulas(self) -> str:
        """What is said above the formulas: on a custom axis, also what their x is."""
        tr = self._translator
        axis = self._session.fit_axis
        custom = [tr("results.x_formula", formula=axis.formula)] if axis.is_custom else []
        return "\n\n".join([*custom, tr("results.formulas_hint")])

    def _describe_state(self, results: Results | None) -> str:
        """What is said above the results. Nothing for those of a fit."""
        if results is None:
            return self._translator("results.no_peaks")
        if not results.manual:
            return ""
        out_of_date = self._session.fit_out_of_date
        return self._translator("results.manual_out_of_date" if out_of_date else "results.manual")

    def _show_table(self, results: Results | None) -> None:
        if results is None:
            self._table.setRowCount(0)
            self._table.setColumnCount(0)
            return
        headers, rows = result_headers(results), result_rows(results)
        self._table.setColumnCount(len(headers))
        self._table.setHorizontalHeaderLabels(headers)
        self._table.setRowCount(len(rows))
        for row, (texts, peak) in enumerate(zip(rows, results.peaks)):
            quantities = [None] * _FIRST_QUANTITY_COLUMN + result_quantities(results, peak)
            for column, (text, quantity) in enumerate(zip(texts, quantities)):
                item = QTableWidgetItem(text)
                if quantity is not None:
                    item.setToolTip(self._describe_basis(quantity))
                self._table.setItem(row, column, item)

    def _describe_statistics(self, results: Results) -> str:
        statistics = results.statistics
        unit = unit_text(self._translator, results.axis)
        span = NO_VALUE  # manual peaks with no point left for a fit
        if statistics.x_range is not None:
            low, high = statistics.x_range
            span = f"{format_value(low)}–{format_value(high)} {unit}"
        return self._translator(
            "results.statistics_manual" if results.manual else "results.statistics",
            r_squared=format_r_squared(statistics.r_squared),
            adjusted=format_r_squared(statistics.adjusted_r_squared),
            chi=format_reduced_chi_squared(statistics.reduced_chi_squared),
            points=statistics.point_count,
            parameters=statistics.free_parameter_count,
            range=span,
        )

    def _describe_basis(self, quantity: Quantity) -> str:
        """How this one uncertainty was obtained, naming the values that were held."""
        text = self._translator(f"results.basis.{quantity.basis.value}")
        held = self._describe_held(quantity.held)
        return f"{text} {held}" if held else text

    def _describe_held(self, held) -> str:
        return "; ".join(self._describe_held_value(value) for value in held)

    def _describe_held_value(self, held: HeldValue) -> str:
        tr = self._translator
        return tr(
            f"results.held.{held.by.value}",
            number=held.peak_number,
            name=tr(f"results.parameter.{held.parameter.value}"),
        )

    def _describe_marks(self, results: Results) -> str:
        """General notes, then what each mark in this table means."""
        quantities = [
            quantity
            for peak in results.peaks
            for quantity in result_quantities(results, peak)
            if quantity is not None
        ]
        tr = self._translator
        note = "results.note_manual" if results.manual else "results.note"
        edge_bands = results.edge_band_numbers
        left_out = bool(edge_bands) and not results.edge_bands_in_percent
        areas = "results.areas_without_edge_bands" if left_out else "results.areas_all"
        notes = [tr(note, unit=unit_text(tr, results.axis), areas=tr(areas))]
        if edge_bands:
            key = "results.edge_note_left_out" if left_out else "results.edge_note_counted"
            notes.append(tr(key, numbers=", ".join(map(str, edge_bands))))
        if results.axis.is_custom:
            notes.append(tr("results.x_formula", formula=results.axis.formula))
        for basis, mark in BASIS_MARKS.items():
            marked = [quantity for quantity in quantities if quantity.basis is basis]
            if not marked:
                continue
            text = f"{mark} {tr(f'results.basis.{basis.value}')}"
            # Every value held for any marked cell; a cell's tooltip names its own.
            held = sorted(
                {value for quantity in marked for value in quantity.held},
                key=lambda value: (value.peak_number, value.parameter),
            )
            if held and basis is not Basis.LOCKED:
                text = f"{text} {self._describe_held(held)}"
            notes.append(text)
        if any(quantity.basis is Basis.UNDEFINED for quantity in quantities):
            notes.append(f"{NO_VALUE} {tr('results.basis.undefined')}")
        return "\n\n".join(notes)

    def _show_formulas(self, formulas: PeakFormulas | None) -> None:
        equations = _all_of(formulas)
        while len(self._rows) < len(equations):
            self._add_formula_row()
        for index, row in enumerate(self._rows):
            shown = index < len(equations)
            for widget in row.widgets:
                widget.setVisible(shown)
            if shown:
                equation = equations[index]
                row.title.setText(self._title_of(equation))
                row.formula.setText(equation.render(FormulaFormat.TEXT))
                for format_, button in row.buttons.items():
                    button.setText(self._translator(f"results.copy.{format_.value}"))

    def _title_of(self, equation: Equation) -> str:
        tr = self._translator
        shape = "" if equation.shape is None else tr(f"table.shape.{equation.shape.value}")
        if equation.edge_band:
            shape = tr("results.edge_shape", shape=shape)
        key = f"results.equation.{equation.kind.value}"
        if equation.kind is EquationKind.PEAK:
            return tr(key, number=equation.peak_number, shape=shape)
        if equation.kind is EquationKind.SHAPE:
            return tr(key, shape=shape)
        return tr(key)

    def _add_formula_row(self) -> None:
        index = len(self._rows)
        row = _FormulaRow()
        row.title.setFixedWidth(220)
        self._formula_grid.addWidget(row.title, index, 0, Qt.AlignmentFlag.AlignTop)
        self._formula_grid.addWidget(row.formula, index, 1, Qt.AlignmentFlag.AlignTop)
        for column, (format_, button) in enumerate(row.buttons.items(), start=2):
            self._formula_grid.addWidget(button, index, column, Qt.AlignmentFlag.AlignTop)
            button.clicked.connect(
                lambda _checked=False, format_=format_: self._copy(index, format_)
            )
        self._rows.append(row)

    def _copy(self, index: int, format_: FormulaFormat) -> None:
        equations = _all_of(self._session.formulas())
        if index < len(equations):
            QGuiApplication.clipboard().setText(equations[index].render(format_))

    # What is on screen, for tests.

    def column_titles(self) -> list[str]:
        return [
            self._table.horizontalHeaderItem(column).text()
            for column in range(self._table.columnCount())
        ]

    def table_rows(self) -> list[list[str]]:
        return [
            [self._table.item(row, column).text() for column in range(self._table.columnCount())]
            for row in range(self._table.rowCount())
        ]

    def statistics_text(self) -> str:
        return self._statistics.text()

    def notes_text(self) -> str:
        return self._notes.text()

    def message_text(self) -> str:
        return self._message.text()

    def formula_count(self) -> int:
        return sum(not row.formula.isHidden() for row in self._rows)

    def copy_button(self, index: int, format_: FormulaFormat) -> QPushButton:
        return self._rows[index].buttons[format_]


def _all_of(formulas: PeakFormulas | None) -> list[Equation]:
    """In the order they are listed: general, each peak, the sum."""
    return [] if formulas is None else [*formulas.general, *formulas.peaks, formulas.total]


def _text_label(selectable: bool = False) -> QLabel:
    label = QLabel(wordWrap=True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    if selectable:
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label
