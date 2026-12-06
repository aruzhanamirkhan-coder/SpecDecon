"""The editable Excel chart of an exported workbook, checked by reading the file back.

openpyxl lists the charts it read from a sheet only in the sheet's ``_charts``.
"""

import math
import zipfile
from xml.etree import ElementTree

import numpy as np
import openpyxl
import pytest
from openpyxl.chart import ScatterChart
from openpyxl.utils.cell import range_boundaries

from specdecon.core import AnalysisSession, AxisUnit

SPECTRUM = "Synthetic A 0.1 gl"  # 800 to 200 nm in steps of 1 nm
EV_NM = 1239.84193
MANUAL = "Manual peaks — not fitted, no uncertainties"
CHART_XML = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"


def analysed(path, axis, subtracted, fitted):
    """A made-up spectrum with two peaks on a trimmed range."""
    session = AnalysisSession()
    session.load(path)
    session.set_axis(axis)
    if axis is AxisUnit.EV:
        session.set_range(1.9, 5.6)
        apexes = ((3.6, 1.0), (5.0, 2.0))
    else:
        session.set_range(250.0, 600.0)
        apexes = ((340.0, 1.0), (270.0, 1.5))
    if subtracted:
        for nm in (800.0, 600.0):
            x = EV_NM / nm if axis is AxisUnit.EV else nm
            session.add_anchor(x, 0.0)
        session.subtract_baseline()
    for apex in apexes:
        session.add_peak(*apex)
    if fitted:
        session.fit()
    return session


# The rows of the Data sheet that lie in the ranges above. The file's wavelengths are
# whole nanometres and ascend from 200 nm in row 2, so the row of λ is λ − 198.
# 1.9 to 5.6 eV is 221.4 to 652.5 nm: 222 to 652 nm.
ROWS = {AxisUnit.EV: (24, 454), AxisUnit.NM: (52, 402)}
X_HEADERS = {AxisUnit.EV: "Energy (eV)", AxisUnit.NM: "Wavelength (nm)"}


@pytest.fixture
def export(tmp_path):
    """Export a session's workbook and read the file back."""

    def run(session):
        path = tmp_path / "results.xlsx"
        session.export_excel(path)
        return openpyxl.load_workbook(path)

    return run


def charts(workbook):
    """(the main chart, the residual chart), the upper one first."""
    return sorted(workbook["Chart"]._charts, key=lambda chart: chart.anchor._from.row)


def column_of(workbook, reference):
    """(the header of the Data column a reference points into, its first and last row)."""
    sheet, _, cells = reference.rpartition("!")
    assert sheet == "'Data'"
    first_column, first_row, last_column, last_row = range_boundaries(cells)
    assert first_column == last_column
    return workbook["Data"].cell(1, first_column).value, first_row, last_row


def name_of(workbook, series):
    """The legend's name of a series: it must be the header cell of its own column."""
    header, first, last = column_of(workbook, series.tx.strRef.f)
    assert (first, last) == (1, 1)
    assert header == column_of(workbook, series.yVal.numRef.f)[0]
    return header


@pytest.mark.parametrize("fitted", [True, False], ids=["fitted", "manual"])
@pytest.mark.parametrize("subtracted", [True, False], ids=["subtracted", "raw"])
@pytest.mark.parametrize("axis", [AxisUnit.EV, AxisUnit.NM], ids=["eV", "nm"])
def test_the_charts_plot_the_working_rows_of_the_data_sheet(
    perkinelmer_file, export, axis, subtracted, fitted
):
    workbook = export(analysed(perkinelmer_file(SPECTRUM), axis, subtracted, fitted))

    assert workbook.sheetnames[:4] == ["Data", "Chart", "Figure", "Peaks"]
    main, residual = charts(workbook)
    assert isinstance(main, ScatterChart) and isinstance(residual, ScatterChart)
    data = "Subtracted" if subtracted else "Absorbance (A)"
    assert [name_of(workbook, series) for series in main.series] == [
        data, "Peak 1", "Peak 2", "Sum",
    ]
    assert [name_of(workbook, series) for series in residual.series] == ["Residual"]
    rows = ROWS[axis]
    for series in [*main.series, *residual.series]:
        assert column_of(workbook, series.xVal.numRef.f) == (X_HEADERS[axis], *rows)
        assert column_of(workbook, series.yVal.numRef.f)[1:] == rows


def text_of(title):
    """A title's lines as one text; None for no title."""
    if title is None:
        return None
    lines = ["".join(run.t for run in paragraph.r) for paragraph in title.tx.rich.paragraphs]
    return "\n".join(lines)


def test_the_charts_of_manual_peaks_say_that_nothing_was_fitted(perkinelmer_file, export):
    session = analysed(perkinelmer_file(SPECTRUM), AxisUnit.EV, subtracted=True, fitted=False)

    main, residual = charts(export(session))

    assert text_of(main.title) == MANUAL
    assert text_of(residual.title) is None


def test_after_a_fit_the_charts_have_no_title_not_even_one_made_by_excel(
    perkinelmer_file, export, tmp_path
):
    session = analysed(perkinelmer_file(SPECTRUM), AxisUnit.EV, subtracted=True, fitted=True)

    assert [text_of(chart.title) for chart in charts(export(session))] == [None, None]
    # Unless the file says that there is none, Excel titles a chart of one series by itself.
    # openpyxl drops this when it reads a file, so the XML itself is read.
    with zipfile.ZipFile(tmp_path / "results.xlsx") as archive:
        names = [name for name in archive.namelist() if name.startswith("xl/charts/chart")]
        assert len(names) == 2
        for name in names:
            chart = ElementTree.fromstring(archive.read(name)).find(f"{CHART_XML}chart")
            assert chart.find(f"{CHART_XML}autoTitleDeleted").get("val") == "1", name


def axes(workbook):
    return [axis for chart in charts(workbook) for axis in (chart.x_axis, chart.y_axis)]


@pytest.mark.parametrize(
    "axis, bounds", [(AxisUnit.EV, (1.9, 5.6)), (AxisUnit.NM, (250.0, 600.0))], ids=["eV", "nm"]
)
def test_the_axes_are_shown_titled_and_end_at_the_working_range(
    perkinelmer_file, export, axis, bounds
):
    workbook = export(analysed(perkinelmer_file(SPECTRUM), axis, subtracted=True, fitted=True))

    main, residual = charts(workbook)
    # Recent versions of Excel hide an axis unless the file says that it is not deleted.
    assert [each.delete for each in axes(workbook)] == [False] * 4
    for chart in (main, residual):
        assert (chart.x_axis.scaling.min, chart.x_axis.scaling.max) == bounds
        assert text_of(chart.x_axis.title) == X_HEADERS[axis]
        # At the bottom, also where the x axis itself is at y = 0 inside the plot.
        assert chart.x_axis.tickLblPos == "low"
        assert chart.y_axis.tickLblPos == "low"
    assert text_of(main.y_axis.title) == "Absorbance (A)"
    assert text_of(residual.y_axis.title) == "Residual"


@pytest.mark.parametrize(
    "axis, number_format", [(AxisUnit.EV, "0.00"), (AxisUnit.NM, "0"), (AxisUnit.CM1, "0")]
)
def test_the_ticks_of_an_untrimmed_axis_are_not_labelled_with_long_numbers(
    perkinelmer_file, export, axis, number_format
):
    """The ends of the data in eV are 1.5498024… and 6.1992096…, and ticks count from the
    lower one.
    """
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_axis(axis)
    session.add_peak(float(session.x_values()[300]), 1.0)

    main, residual = charts(export(session))

    for chart in (main, residual):
        assert chart.x_axis.number_format.formatCode == number_format
        assert not chart.x_axis.number_format.sourceLinked


def test_the_y_axis_starts_at_zero_when_nothing_is_negative(perkinelmer_file, export):
    session = analysed(perkinelmer_file(SPECTRUM), AxisUnit.EV, subtracted=False, fitted=True)

    main, residual = charts(export(session))

    assert main.y_axis.scaling.min == 0.0
    assert main.y_axis.scaling.max is None  # Excel's own: it follows edited data
    assert (residual.y_axis.scaling.min, residual.y_axis.scaling.max) == (None, None)


def test_below_zero_the_y_axis_starts_at_a_round_number_under_the_data(synthetic, export):
    wavelength = np.arange(800.0, 199.0, -1.0)
    session = synthetic(2.0 * np.exp(-(((wavelength - 400.0) / 40.0) ** 2)) - 0.07)
    session.add_peak(3.1, 1.9)

    main, _ = charts(export(session))

    # From -0.07 to about 2.1 with room above: ticks every 0.2. Excel counts them from
    # the minimum, so that has to be one of the round numbers.
    assert main.y_axis.scaling.min == pytest.approx(-0.2)
    assert main.y_axis.majorUnit == pytest.approx(0.2)
    assert main.y_axis.scaling.max is None


def test_saturated_points_far_above_do_not_flatten_the_chart(perkinelmer_file, export):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.5 gl"))  # reaches A = 10
    session.set_saturation_threshold(4.0)
    session.add_peak(3.6, 2.0)
    highest_used = session.fit_y_values()[session.fit_mask()].max()
    assert session.fit_y_values().max() == 10.0

    main, _ = charts(export(session))

    # Over the points a fit uses, with room above, as in the PNG; the rest is cut off.
    assert highest_used < main.y_axis.scaling.max < 6.0
    steps = main.y_axis.scaling.max / main.y_axis.majorUnit
    assert steps == pytest.approx(round(steps))


def test_a_height_too_large_to_scale_an_axis_leaves_no_invalid_limit(perkinelmer_file, export):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    for x in (3.0, 3.1):
        session.add_peak(x, 1.7e308)

    main, _ = charts(export(session))

    limits = (main.y_axis.scaling.min, main.y_axis.scaling.max, main.y_axis.majorUnit)
    assert all(limit is None or math.isfinite(limit) for limit in limits)


def test_on_a_custom_axis_with_a_y_formula_the_charts_use_their_columns(
    perkinelmer_file, export
):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_y_formula("A*2")
    session.set_custom_axis("1000/λ", "Inverse\x01 wavelength", "µm⁻¹")
    session.set_range(2.0, 4.0)  # 250 to 500 nm: rows 52 to 302
    session.add_peak(3.0, 2.0)

    workbook = export(session)

    main, residual = charts(workbook)
    header = workbook["Data"].cell(1, 4).value  # the column of x on the custom axis
    assert [name_of(workbook, series) for series in main.series] == ["Y = A*2", "Peak 1", "Sum"]
    for series in [*main.series, *residual.series]:
        assert column_of(workbook, series.xVal.numRef.f) == (header, 52, 302)
        assert column_of(workbook, series.yVal.numRef.f)[1:] == (52, 302)
    assert text_of(main.y_axis.title) == "Y = A*2"
    # As under the PNG, with what the formula is. A character that XML cannot hold is
    # left out, as it is from the cells.
    for chart in (main, residual):
        assert text_of(chart.x_axis.title) == (
            "Inverse wavelength (µm⁻¹)\nx = 1000/λ  (λ in nm, E in eV)"
        )
        assert (chart.x_axis.scaling.min, chart.x_axis.scaling.max) == (2.0, 4.0)


def line_of(series):
    """("none", None) for no line, otherwise (dash style, color)."""
    line = series.graphicalProperties.line
    if line.noFill:
        return "none", None
    return line.prstDash, line.solidFill.srgbClr


def test_the_data_are_small_markers_and_the_rest_straight_lines_with_a_dashed_sum(
    perkinelmer_file, export
):
    session = analysed(perkinelmer_file(SPECTRUM), AxisUnit.EV, subtracted=True, fitted=True)

    main, residual = charts(export(session))

    for chart in (main, residual):
        assert chart.scatterStyle == "lineMarker"
        assert not chart.varyColors
        assert [series.smooth for series in chart.series] == [False] * len(chart.series)
    data, first, second, total = main.series
    assert (data.marker.symbol, line_of(data)[0]) == ("circle", "none")
    assert data.marker.size <= 4
    # openpyxl reads the symbol "none" back as None.
    for series in (first, second, total, *residual.series):
        assert series.marker is not None and series.marker.symbol is None
    # The PNG's colors.
    assert line_of(first) == ("solid", "257DE0")
    assert line_of(second) == ("solid", "F47230")
    assert line_of(total) == ("dash", "000000")
    assert line_of(residual.series[0]) == ("solid", "000000")


def test_more_peaks_than_colors_repeat_them_with_another_line_style(perkinelmer_file, export):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    for number in range(9):
        session.add_peak(2.0 + 0.4 * number, 0.5)

    main, _ = charts(export(session))

    peaks = main.series[1:-1]
    assert len({line_of(series) for series in peaks}) == 9
    assert line_of(peaks[0]) == ("solid", "257DE0")
    assert line_of(peaks[8]) == ("sysDash", "257DE0")


def test_the_residual_chart_is_under_the_main_one_and_half_as_high(perkinelmer_file, export):
    session = analysed(perkinelmer_file(SPECTRUM), AxisUnit.EV, subtracted=True, fitted=True)

    main, residual = charts(export(session))

    centimetre = 360_000  # EMU, the unit of a drawing in a workbook
    sizes = [(chart.anchor.ext.cx, chart.anchor.ext.cy) for chart in (main, residual)]
    assert sizes == [(24 * centimetre, 12 * centimetre), (24 * centimetre, 6 * centimetre)]
    # Rows are 15 points high: the lower chart starts below the upper one's end.
    row = 15 * 12_700
    assert residual.anchor._from.row * row > main.anchor._from.row * row + main.anchor.ext.cy
    # Both legends and axes leave the plots the same width: the legend is above.
    assert (main.legend.position, bool(main.legend.overlay)) == ("t", False)
    assert residual.legend is None
