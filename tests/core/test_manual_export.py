"""Excel and PNG export of peaks that were not fitted, checked by reading the files back."""

import math

import numpy as np
import openpyxl
import pytest
from matplotlib.text import Text
from PIL import Image

from specdecon.core import (
    AnalysisSession,
    ExportError,
    ExportErrorReason,
    PeakParameter,
    PeakShape,
)
from specdecon.core.figure_export import build_figure
from specdecon.core.labels import (
    format_r_squared,
    format_reduced_chi_squared,
    result_headers,
    result_rows,
)

SPECTRUM = "Synthetic A 0.1 gl"
MANUAL = "Manual peaks — not fitted, no uncertainties"


@pytest.fixture
def manual(perkinelmer_file):
    """A made-up spectrum, baseline subtracted, three peaks (one a Voigt), never fitted."""
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_range(1.9, 5.6)
    for nm in (800.0, 600.0):
        session.add_anchor(1239.84193 / nm, 0.0)
    session.subtract_baseline()
    keys = [session.add_peak(*apex) for apex in ((3.0, 1.2), (3.75, 0.8), (5.0, 2.4))]
    session.set_peak_shape(keys[1], PeakShape.VOIGT)
    session.set_peak_lock(keys[0], PeakParameter.FWHM, True)
    return session


@pytest.fixture
def workbook_of(tmp_path):
    def export(session):
        path = tmp_path / "results.xlsx"
        session.export_excel(path)
        return openpyxl.load_workbook(path)

    return export


def table(sheet):
    """{header: [cells below it]} of the table that starts in the sheet's first cell."""
    rows = []
    for row in sheet.iter_rows():
        if all(cell.value is None for cell in row):
            break
        rows.append(row)
    width = next((i for i, c in enumerate(rows[0]) if c.value is None), len(rows[0]))
    return {rows[0][i].value: [row[i] for row in rows[1:]] for i in range(width)}


def texts(sheet):
    return [str(v) for row in sheet.iter_rows(values_only=True) for v in row if v is not None]


def named_rows(sheet):
    return {row[0]: row[1] for row in sheet.iter_rows(values_only=True) if row[0] is not None}


def as_shown(cell):
    """The text Excel displays for a number cell: its value in its number format."""
    mantissa, scientific, _ = cell.number_format.partition("E+")
    decimals = len(mantissa.partition(".")[2])
    return f"{cell.value:.{decimals}{'e' if scientific else 'f'}}"


def test_every_sheet_of_a_manual_workbook_says_that_nothing_was_fitted(manual, workbook_of):
    workbook = workbook_of(manual)

    assert workbook.sheetnames == [
        "Data", "Chart", "Figure", "Peaks", "Fit statistics", "Formulas", "Info"
    ]
    for sheet in workbook:
        # They have no cells: the chart's title and the figure's title say it.
        if sheet.title not in ("Chart", "Figure"):
            assert any(text.startswith(MANUAL) for text in texts(sheet)), sheet.title
    main = min(workbook["Chart"]._charts, key=lambda chart: chart.anchor._from.row)
    assert [run.t for run in main.title.tx.rich.paragraphs[0].r] == [MANUAL]
    assert named_rows(workbook["Info"])["Status"] == MANUAL


def test_the_peak_table_has_empty_error_columns_with_a_mark_that_says_why(manual, workbook_of):
    columns = table(workbook_of(manual)["Peaks"])

    errors = [name for name in columns if name.endswith(" std. error")]
    assert errors
    for name in errors:
        assert [cell.value for cell in columns[name]] == [None] * 3, name
    # § beside every number; nothing beside the Lorentzian fraction of a non-Voigt.
    assert [cell.value for cell in columns["Center (eV) mark"]] == ["§"] * 3
    assert [cell.value for cell in columns["Area (%) mark"]] == ["§"] * 3
    assert [cell.value for cell in columns["Lorentzian fraction mark"]] == [None, "§", None]


def test_the_mark_is_explained_and_no_fit_mark_is(manual, workbook_of):
    notes = texts(workbook_of(manual)["Peaks"])

    assert any(note.startswith("§ ") and "not fitted" in note for note in notes)
    assert not any(mark in note for note in notes for mark in "†‡")


def test_the_manual_workbook_shows_the_numbers_of_the_results_window(manual, workbook_of):
    workbook = workbook_of(manual)

    columns = table(workbook["Peaks"])
    results = manual.results()
    headers, rows = result_headers(results), result_rows(results)
    for row, shown in enumerate(rows):
        for header, text in zip(headers[2:], shown[2:]):
            if text == "":
                assert columns[header][row].value is None
                continue
            cell = columns[header][row]
            assert f"{as_shown(cell)} {columns[f'{header} mark'][row].value}" == text, header


def test_the_statistics_are_labelled_as_those_of_the_manual_peaks(manual, workbook_of):
    sheet = workbook_of(manual)["Fit statistics"]

    cells = {row[0].value: row[1] for row in sheet.iter_rows()}
    statistics = manual.results().statistics
    expected = {
        "R² (manual peaks)": (statistics.r_squared, format_r_squared),
        "Adjusted R² (manual peaks)": (statistics.adjusted_r_squared, format_r_squared),
        "Reduced χ² (unweighted, manual peaks)": (
            statistics.reduced_chi_squared,
            format_reduced_chi_squared,
        ),
    }
    for name, (value, rounded) in expected.items():
        assert cells[name].value == pytest.approx(value, rel=1e-12), name
        assert float(as_shown(cells[name])) == float(rounded(value)), name
    assert cells["Points compared"].value == statistics.point_count
    assert cells["Unlocked parameters (none fitted)"].value == 9  # 3 + 4 + 3, one locked
    assert "Fitted parameters" not in cells and "Points used" not in cells


def test_the_data_sheet_holds_the_manual_curves_and_does_not_call_them_fitted(
    manual, workbook_of
):
    columns = table(workbook_of(manual)["Data"])

    assert "Used in fit" not in columns
    assert [cell.value for cell in columns["Used for statistics"]] == manual.fit_mask().tolist()
    total = [cell.value for cell in columns["Sum"]]
    np.testing.assert_allclose(total, manual.model_values())


def test_the_formulas_in_a_manual_workbook_are_those_of_the_current_peaks(manual, workbook_of):
    columns = table(workbook_of(manual)["Formulas"])

    formulas = manual.formulas()
    equations = [*formulas.general, *formulas.peaks, formulas.total]
    assert [cell.value for cell in columns["Plain text"]] == [e.text for e in equations]


def test_after_an_edit_the_workbook_is_manual_and_after_fit_it_is_not(manual, workbook_of):
    manual.fit()
    fitted = workbook_of(manual)
    assert not any(MANUAL in text or "§" in text for sheet in fitted for text in texts(sheet))
    assert "Status" not in named_rows(fitted["Info"])
    assert "Used in fit" in table(fitted["Data"])

    first = manual.peaks()[0].id
    manual.set_peak_value(first, PeakParameter.CENTER, 3.25)

    edited = workbook_of(manual)
    columns = table(edited["Peaks"])
    assert named_rows(edited["Info"])["Status"] == MANUAL
    assert columns["Center (eV)"][0].value == 3.25
    assert {cell.value for cell in columns["Height std. error"]} == {None}

    manual.fit()

    again = workbook_of(manual)
    assert "Status" not in named_rows(again["Info"])
    assert all(cell.value > 0 for cell in table(again["Peaks"])["Height std. error"])


# The figure


def figure_texts(figure):
    figure.canvas.draw()
    return [t.get_text() for t in figure.findobj(Text) if t.get_text() and t.get_visible()]


def test_the_manual_figure_says_so_and_labels_r_squared(manual, tmp_path):
    path = tmp_path / "figure.png"

    manual.export_png(path)

    r_squared = format_r_squared(manual.results().statistics.r_squared)
    with Image.open(path) as image:
        assert min(image.info["dpi"]) >= 300
        assert image.info["Description"] == f"{MANUAL}. R² (manual peaks) = {r_squared}"
        assert image.info["Software"] == "SpecDecon"
    shown = figure_texts(build_figure(manual))
    assert MANUAL in shown
    assert f"R² (manual peaks) = {r_squared}" in shown
    assert f"R² = {r_squared}" not in shown


def test_the_manual_figure_draws_the_current_peaks(manual):
    figure = build_figure(manual)

    lines = {line.get_label(): line for line in figure.axes[0].get_lines()}
    x, y = lines["Sum"].get_data()
    np.testing.assert_allclose(y, sum(peak.values(x) for peak in manual.peaks()))
    residual = figure.axes[1].get_lines()[-1].get_ydata()
    np.testing.assert_allclose(residual, manual.residual_values())


def test_a_fitted_figure_says_nothing_about_manual_peaks(manual, tmp_path):
    manual.fit()
    path = tmp_path / "figure.png"

    manual.export_png(path)

    with Image.open(path) as image:
        assert "Description" not in image.info
    assert not any("anual" in text for text in figure_texts(build_figure(manual)))


def test_after_an_edit_the_figure_is_manual_and_after_fit_it_is_not(manual, tmp_path):
    def description():
        path = tmp_path / "figure.png"
        manual.export_png(path)
        with Image.open(path) as image:
            return image.info.get("Description")

    manual.fit()
    assert description() is None

    manual.set_peak_value(manual.peaks()[0].id, PeakParameter.CENTER, 3.25)

    r_squared = format_r_squared(manual.results().statistics.r_squared)
    assert description() == f"{MANUAL}. R² (manual peaks) = {r_squared}"

    manual.fit()

    assert description() is None


@pytest.mark.parametrize("name", ["r.png", "r.xlsx"])
def test_manual_peaks_can_be_exported_with_no_point_left_for_statistics(
    manual, tmp_path, name
):
    manual.set_saturation_threshold(-100.0)
    export = manual.export_png if name.endswith("png") else manual.export_excel

    export(tmp_path / name)

    assert (tmp_path / name).stat().st_size > 0
    assert math.isnan(manual.results().statistics.r_squared)


@pytest.mark.parametrize("export", [AnalysisSession.export_excel, AnalysisSession.export_png])
def test_without_peaks_nothing_is_exported(perkinelmer_file, tmp_path, export):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    path = tmp_path / "results"

    with pytest.raises(ExportError) as refused:
        export(session, path)

    assert refused.value.reason is ExportErrorReason.NO_PEAKS
    assert not path.exists()
