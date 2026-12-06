"""The charts of an exported workbook: Excel's own, so that they can be restyled there.

Their series are references to cells of the Data sheet, over the rows of the working
range, so a change to those cells shows in the charts.
"""

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.chart.axis import NumericAxis
from openpyxl.chart.data_source import StrRef
from openpyxl.chart.marker import Marker
from openpyxl.chart.series import SeriesLabel
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.xml.functions import Element

from specdecon.core import labels
from specdecon.core.figure_export import DATA_COLOR, SUM_COLOR, main_y_limits, peak_style

if TYPE_CHECKING:
    from specdecon.core.session import AnalysisSession

# Excel counts the ticks of an axis from its lower end. Where that end is set here, it
# and the distance between ticks are round numbers: one of these times a power of ten,
# the first that gives at most _MOST_TICKS of them.
_ROUND_STEPS = (1.0, 2.0, 2.5, 5.0, 10.0)
_MOST_TICKS = 15
# Decimals of the x tick labels: enough for this many digits of the width of the range.
_TICK_DIGITS = 3
_MOST_TICK_DECIMALS = 6  # a narrower range keeps Excel's own labels

_WIDTH_CM = 24
_MAIN_HEIGHT_CM = 12
_RESIDUAL_HEIGHT_CM = 6
_MAIN_CELL, _RESIDUAL_CELL = "B2", "B27"  # the lower one starts under the upper one
_EMU_PER_POINT = 12_700  # the unit of a line's width
_PEAK_WIDTH_PT = 1.25
_SUM_WIDTH_PT = 1.5
_RESIDUAL_WIDTH_PT = 0.75
_MARKER_SIZE = 3  # points; Excel's smallest is 2
# Excel's names for the PNG's line styles. Its "dash" is the sum's.
_DASHES = {"-": "solid", "--": "sysDash", ":": "sysDot", "-.": "dashDot"}


@dataclass(frozen=True)
class PlottedColumns:
    """Where on the Data sheet the charts' series are: columns counted from 1."""

    x: int  # x on the fit axis
    data: int  # what the peaks describe
    peaks: tuple[int, ...]
    total: int  # the sum of the peaks
    residual: int


def add_chart_sheet(
    sheet: Worksheet,
    data: Worksheet,
    session: "AnalysisSession",
    plotted: PlottedColumns,
    manual: bool,
) -> None:
    """Fill sheet with the chart of the peaks and, under it, that of the residual."""
    # The working range is one block of rows: the wavelengths are in order.
    inside = np.flatnonzero(session.range_mask())
    rows = (int(inside[0]) + 2, int(inside[-1]) + 2)  # under the header row

    def series(column: int) -> Series:
        first, last = rows
        made = Series(
            Reference(data, min_col=column, min_row=first, max_row=last),
            Reference(data, min_col=plotted.x, min_row=first, max_row=last),
        )
        header = Reference(data, min_col=column, min_row=1)
        made.tx = SeriesLabel(strRef=StrRef(str(header)))  # the legend follows the cell
        return made

    main = _chart(_MAIN_HEIGHT_CM)
    residual = _chart(_RESIDUAL_HEIGHT_CM)
    if manual:
        main.title = labels.MANUAL_LABEL
        main.title.overlay = False  # above the plot, not over it
    else:
        _declare_no_title(main)
    _declare_no_title(residual)
    data_points = series(plotted.data)
    _draw_markers(data_points, DATA_COLOR)
    main.series.append(data_points)
    for number, column in enumerate(plotted.peaks, start=1):
        peak = series(column)
        color, style = peak_style(number)
        _draw_line(peak, color, _PEAK_WIDTH_PT, _DASHES[style])
        main.series.append(peak)
    total = series(plotted.total)
    _draw_line(total, SUM_COLOR, _SUM_WIDTH_PT, "dash")
    main.series.append(total)
    difference = series(plotted.residual)
    _draw_line(difference, SUM_COLOR, _RESIDUAL_WIDTH_PT)
    residual.series.append(difference)
    # Above the plot, so that both plots are as wide as each other.
    main.legend.position = "t"
    main.legend.overlay = False
    residual.legend = None  # its axis says what the one series is

    low, high = session.range_bounds()
    axis = session.fit_axis
    x_title = labels.axis_label(axis)
    # Under the PNG a custom axis also says what its formula is.
    if axis.is_custom:
        x_title += "\n" + labels.FIGURE_X_FORMULA_LABEL.format(formula=axis.formula)
    for chart, y_title in (
        (main, labels.y_axis_label(session.y_formula)),
        (residual, labels.RESIDUAL_LABEL),
    ):
        _set_up_axis(chart.x_axis, x_title, "b")
        _set_up_axis(chart.y_axis, y_title, "l")
        _set_x_limits(chart, low, high)
    _set_y_limits(main, session)
    sheet.add_chart(main, _MAIN_CELL)
    sheet.add_chart(residual, _RESIDUAL_CELL)


def _chart(height_cm: float) -> ScatterChart:
    chart = ScatterChart()
    chart.scatterStyle = "lineMarker"
    chart.varyColors = False  # or Excel colors each point of a single series
    chart.roundedCorners = False
    chart.width, chart.height = _WIDTH_CM, height_cm
    return chart


def _draw_line(series: Series, color: str, width_pt: float, dash: str = "solid") -> None:
    line = series.spPr.line
    line.solidFill = _excel_color(color)
    line.width = round(width_pt * _EMU_PER_POINT)
    line.prstDash = dash
    series.marker.symbol = "none"
    series.smooth = False  # straight from point to point: no values of Excel's own


def _draw_markers(series: Series, color: str) -> None:
    series.spPr.line.noFill = True
    fill = GraphicalProperties(solidFill=_excel_color(color))
    fill.line = LineProperties(noFill=True)
    series.marker = Marker(symbol="circle", size=_MARKER_SIZE, spPr=fill)
    series.smooth = False


def _excel_color(color: str) -> str:
    """The color Matplotlib calls "#257de0" is "257DE0" to Excel."""
    return color.removeprefix("#").upper()


def _set_up_axis(axis: NumericAxis, title: str, side: str) -> None:
    axis.delete = False  # recent versions of Excel hide an axis without this
    axis.axPos = side
    axis.title = ILLEGAL_CHARACTERS_RE.sub("", title)
    axis.title.overlay = False
    axis.majorGridlines = None  # as in the PNG
    axis.majorTickMark = "in"
    # The numbers stay at the edge of the plot when the other axis crosses inside it,
    # as the x axis does at y = 0 where there are values below zero.
    axis.tickLblPos = "low"


def _set_x_limits(chart: ScatterChart, low: float, high: float) -> None:
    chart.x_axis.scaling.min, chart.x_axis.scaling.max = low, high
    # The ticks count from the working range's lower end, which can be 1.5498024…
    decimals = max(0, _TICK_DIGITS - 1 - math.floor(math.log10(high - low)))
    if decimals <= _MOST_TICK_DECIMALS:
        chart.x_axis.number_format = f"{0:.{decimals}f}"


def _set_y_limits(chart: ScatterChart, session: "AnalysisSession") -> None:
    """The PNG's limits. The upper one is set only where something would be far above it
    (saturated points); otherwise Excel's own follows the data when it is edited.
    """
    bottom, top = main_y_limits(session)
    if not math.isfinite(top - bottom) or top <= bottom:
        return  # numbers near the largest float: Excel's own limits
    step = _round_step(top - bottom)
    cut_off = bool(np.any(session.fit_y_values()[session.range_mask()] > top))
    chart.y_axis.scaling.min = math.floor(bottom / step) * step
    if cut_off:
        chart.y_axis.scaling.max = math.ceil(top / step) * step
    if cut_off or bottom < 0:
        chart.y_axis.majorUnit = step


def _round_step(span: float) -> float:
    smallest = span / _MOST_TICKS
    power = 10.0 ** math.floor(math.log10(smallest))
    return next(step * power for step in _ROUND_STEPS if step * power >= smallest)


def _declare_no_title(chart: ScatterChart) -> None:
    """State in the file that the chart has no title.

    openpyxl leaves this out, and Excel would then title a chart of one series by
    itself. It has no setting for it, and a subclass of an openpyxl chart is not
    written correctly, so the XML is completed as this chart is written.
    """
    write = chart._write

    def completed():
        tree = write()
        # The first element of a chart without a title.
        tree.find("chart").insert(0, Element("autoTitleDeleted", val="1"))
        return tree

    chart._write = completed
