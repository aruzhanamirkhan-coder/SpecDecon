"""The Excel workbook of one analysed spectrum.

It is built from the session's public state each time and keeps nothing. For peaks that
were not fitted, every sheet says so (labels.MANUAL_LABEL). Numbers are
numbers in their cells, at full precision, so that they can be calculated with; where
the Results window rounds one, the cell's number format rounds it the same way on
screen (the rules are in labels.py). All texts are English (see labels.py), whatever the interface language.
"""

import io
from datetime import datetime
from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from specdecon import CITE_URL, __version__
from specdecon.core import labels
from specdecon.core.background import BackgroundBaseline
from specdecon.core.excel_chart import PlottedColumns, add_chart_sheet
from specdecon.core.figure_export import save_figure
from specdecon.core.formula import DEFAULT_FORMULA
from specdecon.core.results import Quantity, Results
from specdecon.core.units import BUILT_IN_SCALES, BUILT_IN_UNITS, AxisUnit, convert

if TYPE_CHECKING:
    from specdecon.core.session import AnalysisSession

_BOLD = Font(bold=True)
WARNING_FONT = Font(bold=True, color="9C5700")  # of the label of manual peaks
_DATA_WIDTH = 18
_TABLE_WIDTH = 15
_NAME_WIDTH = 30
_VALUE_WIDTH = 34
_FIGURE_WIDTH_PIXELS = 1100  # as shown in the sheet
_FORMULA_WIDTH = 70
_DEFAULT_WIDTH = 9  # of a column whose width is not set
_LINE_HEIGHT = 15
_DATE_FORMAT = "yyyy-mm-dd hh:mm"
# The built-in units as columns: the wavelength, as measured, comes first.
_WAVELENGTH_FIRST = (AxisUnit.NM, *(unit for unit in BUILT_IN_UNITS if unit is not AxisUnit.NM))
_ANCHOR_UNITS = (AxisUnit.EV, AxisUnit.NM, AxisUnit.CM1)


def build_workbook(session: "AnalysisSession") -> Workbook:
    """The session must have peaks."""
    workbook = Workbook()
    # openpyxl would name itself as the file's creator. No person is named.
    workbook.properties.creator = labels.PROGRAM_NAME
    results = session.results()
    plotted = _data_sheet(workbook.active, session, results.manual)
    chart_sheet = workbook.create_sheet(labels.CHART_SHEET)
    add_chart_sheet(chart_sheet, workbook.active, session, plotted, results.manual)
    _figure_sheet(workbook.create_sheet(labels.FIGURE_SHEET), session)
    _peaks_sheet(workbook.create_sheet(labels.PEAKS_SHEET), results)
    _statistics_sheet(workbook.create_sheet(labels.STATISTICS_SHEET), results)
    _formulas_sheet(workbook.create_sheet(labels.FORMULAS_SHEET), session, results.manual)
    _info_sheet(workbook.create_sheet(labels.INFO_SHEET), session, results.manual)
    return workbook


def _figure_sheet(sheet: Worksheet, session: "AnalysisSession") -> None:
    """The PNG figure as a picture: the editable chart cannot fill the area under a peak."""
    picture = io.BytesIO()
    try:
        save_figure(session, picture)
    except (OverflowError, ValueError):
        sheet["A1"] = labels.FIGURE_NOT_DRAWN
        return
    image = Image(picture)
    # Shown at a size that fits a screen; the file keeps every pixel of the PNG.
    scale = _FIGURE_WIDTH_PIXELS / image.width
    image.width, image.height = _FIGURE_WIDTH_PIXELS, round(image.height * scale)
    sheet.add_image(image, "A1")


def _data_sheet(sheet: Worksheet, session: "AnalysisSession", manual: bool) -> PlottedColumns:
    """Returns where the columns that the charts plot are."""
    sheet.title = labels.DATA_SHEET
    spectrum, x, y = session.spectrum, session.x_values(), session.y_values()
    wavelength = spectrum.wavelength_nm
    nothing = np.full(len(x), np.nan)
    subtraction = session.subtraction
    # (title, values) in order. A list: a title the user chose may repeat another.
    columns = [
        (labels.X_AXIS_LABELS[unit], BUILT_IN_SCALES[unit].from_nm(wavelength))
        for unit in _WAVELENGTH_FIRST
    ]
    if session.fit_axis.is_custom:
        columns.append((labels.axis_label(session.fit_axis), x))
        x_column = len(columns)  # columns are numbered from 1
    else:
        x_column = 1 + _WAVELENGTH_FIRST.index(session.fit_axis.unit)
    columns.append((labels.ABSORBANCE_LABEL, spectrum.absorbance))
    if session.lamp_correction is not None:
        columns.append((labels.CORRECTED_ABSORBANCE_LABEL, session.absorbance_values()))
    if session.y_formula != DEFAULT_FORMULA:
        columns.append((labels.y_axis_label(session.y_formula), y))
    y_column = len(columns)
    baseline = nothing if subtraction is None else subtraction.baseline
    subtracted = nothing if subtraction is None else subtraction.subtracted
    columns.append((labels.BASELINE_LABEL, baseline))
    columns.append((labels.SUBTRACTED_LABEL, subtracted))
    # What the peaks describe, as fit_y_values() does.
    described_column = y_column if subtraction is None else len(columns)
    first_peak_column = len(columns) + 1
    for number, peak in enumerate(session.peaks(), start=1):
        columns.append((labels.peak_label(number, peak.edge is not None), peak.values(x)))
    peak_columns = range(first_peak_column, len(columns) + 1)
    columns.append((labels.SUM_LABEL, session.model_values()))
    sum_column = len(columns)
    columns.append((labels.RESIDUAL_LABEL, session.residual_values()))
    plotted = PlottedColumns(
        x_column, described_column, tuple(peak_columns), sum_column, residual=len(columns)
    )
    used = labels.USED_FOR_STATISTICS_LABEL if manual else labels.USED_IN_FIT_LABEL
    columns.append((used, session.fit_mask()))

    put_header(sheet, [title for title, _ in columns])
    for row, values in enumerate(zip(*(column.tolist() for _, column in columns)), start=2):
        for column, value in enumerate(values, start=1):
            put_cell(sheet, row, column, value)
    set_widths(sheet, [_DATA_WIDTH] * len(columns))
    if manual:
        # Beside the table, after an empty column: in view when the workbook opens.
        put_cell(sheet, 1, len(columns) + 2, labels.MANUAL_LABEL).font = WARNING_FONT
    return plotted


def _peaks_sheet(sheet: Worksheet, results: Results) -> None:
    """The Results window's columns, each quantity as value, error and mark."""
    names = labels.result_headers(results)
    quantity_names = names[2:]  # after "Peak" and "Shape"
    titles = names[:2]
    for name in quantity_names:
        titles += [name, labels.ERROR_COLUMN.format(header=name)]
        titles.append(labels.MARK_COLUMN.format(header=name))
    put_header(sheet, titles)
    for row, peak in enumerate(results.peaks, start=2):
        put_cell(sheet, row, 1, peak.number)
        put_cell(sheet, row, 2, labels.shape_label(peak.shape, peak.edge_band))
        for index, quantity in enumerate(labels.result_quantities(results, peak)):
            if quantity is not None:  # None: the column does not apply to this shape
                put_quantity(sheet, row, 3 + 3 * index, quantity)
    shape_width = 22 if results.edge_band_numbers else 12
    set_widths(sheet, [6, shape_width, *[_TABLE_WIDTH, _TABLE_WIDTH, 7] * len(quantity_names)])
    put_notes(sheet, labels.result_notes(results), columns=8, manual=results.manual)


def put_quantity(sheet: Worksheet, row: int, column: int, quantity: Quantity) -> None:
    numbers = (quantity.value, quantity.error)
    formats = labels.quantity_number_formats(quantity)
    for offset, (number, number_format) in enumerate(zip(numbers, formats)):
        if number is not None:
            put_cell(sheet, row, column + offset, float(number)).number_format = number_format
    put_cell(sheet, row, column + 2, labels.quantity_mark(quantity))


def _statistics_sheet(sheet: Worksheet, results: Results) -> None:
    statistics = results.statistics
    unit = labels.axis_symbol(results.axis)
    r_squared = [statistics.r_squared, statistics.adjusted_r_squared]
    low, high = statistics.x_range or (np.nan, np.nan)  # NaN leaves the cells empty
    names = (
        labels.MANUAL_R_SQUARED_NAME,
        labels.MANUAL_ADJUSTED_R_SQUARED_NAME,
        labels.MANUAL_REDUCED_CHI_SQUARED_NAME,
        labels.MANUAL_POINT_COUNT_NAME,
        labels.MANUAL_PARAMETER_COUNT_NAME,
        labels.MANUAL_LOWEST_X_NAME,
        labels.MANUAL_HIGHEST_X_NAME,
    ) if results.manual else (
        labels.R_SQUARED_NAME,
        labels.ADJUSTED_R_SQUARED_NAME,
        labels.REDUCED_CHI_SQUARED_NAME,
        labels.POINT_COUNT_NAME,
        labels.PARAMETER_COUNT_NAME,
        labels.LOWEST_X_NAME,
        labels.HIGHEST_X_NAME,
    )
    rows = [
        # name, value, unit, the text whose rounding the cell shows
        (names[0], r_squared[0], None, labels.format_r_squared(r_squared[0])),
        (names[1], r_squared[1], None, labels.format_r_squared(r_squared[1])),
        (names[2], statistics.reduced_chi_squared, "y²",
         labels.format_reduced_chi_squared(statistics.reduced_chi_squared)),
        (names[3], statistics.point_count, None, None),
        (names[4], statistics.free_parameter_count, None, None),
        (names[5], low, unit, labels.format_value(low)),
        (names[6], high, unit, labels.format_value(high)),
        (labels.total_area_name(results), results.total_area, f"y·{unit}",
         labels.format_value(results.total_area)),
    ]
    put_header(sheet, labels.STATISTIC_HEADERS)
    for row, (name, value, value_unit, shown) in enumerate(rows, start=2):
        put_cell(sheet, row, 1, name)
        cell = put_cell(sheet, row, 2, value if isinstance(value, int) else float(value))
        if shown is not None:
            cell.number_format = labels.number_format_like(shown)
        put_cell(sheet, row, 3, value_unit)
    set_widths(sheet, [_NAME_WIDTH, _TABLE_WIDTH, _TABLE_WIDTH])
    notes = labels.MANUAL_STATISTICS_NOTES if results.manual else labels.STATISTICS_NOTES
    put_notes(sheet, notes, columns=5, manual=results.manual)


def _formulas_sheet(sheet: Worksheet, session: "AnalysisSession", manual: bool) -> None:
    formulas = session.formulas()
    put_header(sheet, labels.FORMULA_HEADERS)
    equations = [*formulas.general, *formulas.peaks, formulas.total]
    for row, equation in enumerate(equations, start=2):
        texts = [labels.equation_title(equation), equation.text, equation.latex]
        texts.append(equation.unicodemath)
        for column, text in enumerate(texts, start=1):
            cell = put_cell(sheet, row, column, text)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    set_widths(sheet, [_NAME_WIDTH, *[_FORMULA_WIDTH] * 3])
    put_notes(sheet, [*labels.FORMULA_NOTES, *_axis_notes(session)], columns=2, manual=manual)


def _axis_notes(session: "AnalysisSession") -> list[str]:
    """What x is, where the fit axis is the user's own: the formula that was used."""
    axis = session.fit_axis
    if not axis.is_custom:
        return []
    definition = labels.CUSTOM_AXIS_DEFINITION.format(formula=axis.formula)
    return [labels.FIT_AXIS_NOTE.format(definition=definition)]


def _info_sheet(sheet: Worksheet, session: "AnalysisSession", manual: bool) -> None:
    """Where the numbers come from. The file's "analyst" is left out: no person is named."""
    metadata = session.spectrum.metadata
    unit = labels.axis_symbol(session.fit_axis)
    low, high = session.range_bounds()
    threshold = session.saturation_threshold
    subtracted = session.subtraction is not None
    saturated = int(np.count_nonzero(session.saturated_mask() & session.range_mask()))
    rows = [
        (labels.PROGRAM_INFO, f"{labels.PROGRAM_NAME} {__version__}"),
        (labels.CITE_INFO, CITE_URL),
        # The name only: the folders of a full path often hold the user's name.
        (labels.SOURCE_FILE_INFO, metadata.file_name),
        (labels.SAMPLE_INFO, metadata.sample_name),
        (labels.MEASURED_INFO, metadata.measured_at),
        (labels.INSTRUMENT_INFO, metadata.instrument),
        (labels.INSTRUMENT_SOFTWARE_INFO, metadata.software),
        (labels.FIT_AXIS_INFO, labels.axis_label(session.fit_axis)),
        *_x_formula_rows(session),
        *_lamp_correction_rows(session),
        (labels.RANGE_LOW_INFO, low, unit),
        (labels.RANGE_HIGH_INFO, high, unit),
        (labels.SATURATION_INFO, labels.NOT_SET if threshold is None else threshold),
        (labels.SATURATED_COUNT_INFO, saturated),
        (labels.Y_FORMULA_INFO, session.y_formula),
        (labels.SUBTRACTED_INFO, labels.YES if subtracted else labels.NO),
    ]
    if manual:
        rows.insert(0, (labels.STATUS_INFO, labels.MANUAL_LABEL))
    rows += _edge_band_rows(session)
    # A background that is the baseline, if it is what was subtracted.
    background = session.background_baseline if subtracted else None
    if background is not None:
        rows += _background_rows(background)
    elif subtracted:
        rows.append((labels.INTERPOLATION_INFO, session.baseline_interpolation.value))
        # The setting as it is now; switching it does not move anchors already placed.
        rows.append((labels.SNAP_INFO, labels.YES if session.snap_to_spectrum else labels.NO))
    put_header(sheet, labels.INFO_HEADERS)
    for row, entries in enumerate(rows, start=2):
        for column, value in enumerate(entries, start=1):
            if isinstance(value, _Rounded):
                cell = put_cell(sheet, row, column, float(value.value))
                cell.number_format = labels.number_format_like(value.shown)
            else:
                cell = put_cell(sheet, row, column, value)
            if isinstance(value, datetime):
                cell.number_format = _DATE_FORMAT
            if isinstance(value, str) and value == CITE_URL:
                cell.hyperlink = CITE_URL
                cell.style = "Hyperlink"
            cell.alignment = Alignment(horizontal="left", vertical="top")
    if manual:
        status = sheet.cell(2, 2)
        status.font = WARNING_FONT
        status.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.row_dimensions[2].height = 2 * _LINE_HEIGHT
    # Anchors that were not subtracted did not shape any of the numbers.
    if subtracted:
        _anchor_table(sheet, session, first_row=len(rows) + 3)
    # The anchor table, if there is one, reaches further right than the settings.
    set_widths(sheet, [_NAME_WIDTH, _VALUE_WIDTH, *[_TABLE_WIDTH] * 4])
    notes = labels.INFO_NOTES if background is None else labels.BACKGROUND_NOTES
    put_notes(sheet, [*notes, *_axis_notes(session)], columns=4)


class _Rounded(NamedTuple):
    """A number in a cell, shown rounded as the text is."""

    value: float
    shown: str


def _background_rows(background: BackgroundBaseline) -> list[tuple]:
    fit = background.fit  # there is one: it was subtracted
    rows = [
        (labels.BASELINE_KIND_INFO, labels.background_formula(fit.model, fit.constant)),
        (labels.BACKGROUND_POINTS_INFO, labels.BACKGROUND_POINTS.format(count=fit.point_count)),
    ]
    for each in fit.parameters:
        name = labels.BACKGROUND_PARAMETER_NAMES[each.parameter]
        unit = labels.background_unit(fit.model, each.parameter)
        value = _Rounded(each.value, labels.format_value(each.value))
        error = (
            labels.NOT_DETERMINED
            if each.error is None
            else _Rounded(each.error, labels.format_background_error(each.error))
        )
        rows.append((labels.BACKGROUND_PARAMETER_INFO.format(name=name), value, unit))
        rows.append((labels.BACKGROUND_ERROR_INFO.format(name=name), error, unit))
    return rows


def _lamp_correction_rows(session: "AnalysisSession") -> list[tuple]:
    correction = session.lamp_correction
    if correction is None:
        return []
    wavelength = labels.format_setting(session.spectrum.metadata.lamp_change_nm)
    place = labels.LAMP_CORRECTION_PLACE.format(wavelength=wavelength)
    return [(labels.LAMP_CORRECTION_INFO, correction, place)]


def _edge_band_rows(session: "AnalysisSession") -> list[tuple]:
    rows = [
        (
            labels.EDGE_BAND_INFO.format(number=number),
            labels.EDGE_BAND_SETTINGS.format(
                margin=labels.format_setting(peak.edge.margin_ev),
                width=labels.format_setting(peak.edge.max_fwhm_ev),
            ),
        )
        for number, peak in enumerate(session.peaks(), start=1)
        if peak.edge is not None
    ]
    if rows:
        counted = session.edge_bands_in_percent
        choice = labels.EDGE_BANDS_COUNTED if counted else labels.EDGE_BANDS_LEFT_OUT
        rows.append((labels.EDGE_BANDS_IN_PERCENT_INFO, choice))
    return rows


def _x_formula_rows(session: "AnalysisSession") -> list[tuple]:
    axis = session.fit_axis
    return [(labels.X_FORMULA_INFO, f"x = {axis.formula}")] if axis.is_custom else []


def _anchor_table(sheet: Worksheet, session: "AnalysisSession", first_row: int) -> None:
    """The points that made the baseline: the anchors, or for a background the places
    on the spectrum it was fitted to.
    """
    custom = session.fit_axis.is_custom
    background = session.background_baseline is not None
    titles = [
        labels.BACKGROUND_POINT_HEADER if background else labels.ANCHOR_HEADER,
        *(labels.X_AXIS_LABELS[unit] for unit in _ANCHOR_UNITS),
        *([labels.axis_label(session.fit_axis)] if custom else []),
        labels.BACKGROUND_POINT_Y_HEADER if background else "y",
    ]
    for column, title in enumerate(titles, start=1):
        cell = put_cell(sheet, first_row, column, title)
        cell.font = _BOLD
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    places = []
    for anchor in session.background_points() if background else session.anchors():
        in_units = (
            float(convert(anchor.x, session.x_scale, BUILT_IN_SCALES[unit]))
            for unit in _ANCHOR_UNITS
        )
        places.append((*in_units, *([anchor.x] if custom else []), anchor.y))
    for number, place in enumerate(sorted(places), start=1):
        for column, value in enumerate((number, *place), start=1):
            put_cell(sheet, first_row + number, column, value)


def put_notes(sheet: Worksheet, notes: list[str], columns: int, manual: bool = False) -> None:
    """Below everything on the sheet, after an empty row; each wrapped over merged cells.

    manual: the label of manual peaks comes first, where the table ends.
    """
    if manual:
        notes = [labels.MANUAL_LABEL, *notes]
    first = sheet.max_row + 2
    width = sum(
        sheet.column_dimensions[letter].width
        if letter in sheet.column_dimensions
        else _DEFAULT_WIDTH
        for letter in map(get_column_letter, range(1, columns + 1))
    )
    for row, note in enumerate(notes, start=first):
        cell = put_cell(sheet, row, 1, note)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if note == labels.MANUAL_LABEL:
            cell.font = WARNING_FONT
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
        # Excel does not fit a row's height to merged cells by itself.
        sheet.row_dimensions[row].height = _LINE_HEIGHT * (1 + int(len(note) // width))


def put_header(sheet: Worksheet, titles: list[str]) -> None:
    for column, title in enumerate(titles, start=1):
        cell = put_cell(sheet, 1, column, title)
        cell.font = _BOLD
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    sheet.freeze_panes = "A2"


def put_cell(sheet: Worksheet, row: int, column: int, value: object) -> Cell:
    """Write one value. None and NaN leave the cell empty."""
    if isinstance(value, float) and not np.isfinite(value):
        value = None
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell = sheet.cell(row, column, value)
    if isinstance(value, str):
        # Text stays text: openpyxl would take a leading "=" (a sample name from a
        # file's header, say) for a formula, and Excel would run it.
        cell.data_type = "s"
    return cell


def set_widths(sheet: Worksheet, widths: list[float]) -> None:
    for column, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
