"""The Excel workbook of one analysed spectrum, checked by reading the file back."""

import math
from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

from specdecon import CITE_URL, __version__

from specdecon.core import (
    AnalysisSession,
    AxisUnit,
    ExportError,
    ExportErrorReason,
    NoSpectrumError,
    PeakParameter,
    PeakShape,
)
from specdecon.core.labels import (
    format_reduced_chi_squared,
    format_value,
    result_headers,
    result_rows,
)

SPECTRUM = "Synthetic A 0.1 gl"
SHEETS = ["Data", "Chart", "Figure", "Peaks", "Fit statistics", "Formulas", "Info"]


@pytest.fixture
def fitted(perkinelmer_file):
    """A spectrum in eV, baseline subtracted, two Gaussians and a Voigt fitted."""
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_range(1.9, 5.6)
    for nm in (800.0, 600.0):
        session.add_anchor(1239.84193 / nm, 0.0)
    session.subtract_baseline()
    keys = [session.add_peak(*apex) for apex in ((3.0, 1.2), (3.75, 0.8), (5.0, 2.4))]
    session.set_peak_shape(keys[1], PeakShape.VOIGT)
    session.fit()
    return session


@pytest.fixture
def export(tmp_path):
    """Export a session's workbook and read the file back."""

    def run(session):
        path = tmp_path / "results.xlsx"
        session.export_excel(path)
        return openpyxl.load_workbook(path)

    return run


def table(sheet):
    """{header: [cells below it]} of the table that starts in the sheet's first row."""
    rows = []
    for row in sheet.iter_rows():
        if all(cell.value is None for cell in row):
            break  # notes come after an empty row
        rows.append(row)
    return {head.value: [row[i] for row in rows[1:]] for i, head in enumerate(rows[0])}


def values(columns, header):
    return [cell.value for cell in columns[header]]


def numbers(array):
    """What the cells should hold: no value where there is none."""
    return [None if math.isnan(v) else v for v in array.tolist()]


def same_cells(cells, expected):
    """Equal to full precision, and empty in the same places."""
    return len(cells) == len(expected) and all(
        cell is None if value is None else cell == pytest.approx(value, rel=1e-12, abs=1e-15)
        for cell, value in zip(cells, expected)
    )


def test_the_workbook_has_the_seven_sheets(fitted, export):
    assert export(fitted).sheetnames == SHEETS


def test_the_data_sheet_has_every_column_for_every_point(fitted, export):
    columns = table(export(fitted)["Data"])

    assert list(columns) == [
        "Wavelength (nm)",
        "Energy (eV)",
        "Wavenumber (cm⁻¹)",
        "Absorbance (A)",
        "Baseline",
        "Subtracted",
        "Peak 1",
        "Peak 2",
        "Peak 3",
        "Sum",
        "Residual",
        "Used in fit",
    ]
    wavelength = values(columns, "Wavelength (nm)")
    assert len(wavelength) == 601
    # Literals read from the file: its first data line is 800 nm, 0.053526.
    assert (wavelength[0], wavelength[-1]) == (200.0, 800.0)
    assert values(columns, "Absorbance (A)")[-1] == 0.053526
    assert values(columns, "Energy (eV)")[-1] == pytest.approx(1239.84193 / 800)


def test_the_data_sheet_holds_the_sessions_curves(fitted, export):
    columns = table(export(fitted)["Data"])

    subtraction = fitted.subtraction
    expected = {
        "Baseline": subtraction.baseline,
        "Subtracted": subtraction.subtracted,
        "Sum": fitted.model_values(),
        "Residual": fitted.residual_values(),
    }
    for number, peak in enumerate(fitted.peaks(), start=1):
        expected[f"Peak {number}"] = peak.values(fitted.x_values())
    for header, array in expected.items():
        assert same_cells(values(columns, header), numbers(array)), header
    used = values(columns, "Used in fit")
    assert used == fitted.fit_mask().tolist()
    # Outside the working range there is no residual: the cell is empty, not zero.
    residual = values(columns, "Residual")
    assert all((value is None) is not flag for value, flag in zip(residual, used))
    assert residual.count(None) > 0


def test_without_a_baseline_its_columns_stay_empty(perkinelmer_file, export):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_range(2.5, 4.2)
    session.add_peak(3.0, 1.2)
    session.fit()

    columns = table(export(session)["Data"])

    assert set(values(columns, "Baseline")) == {None}
    assert set(values(columns, "Subtracted")) == {None}


def test_a_custom_y_formula_gets_a_column_of_its_own(perkinelmer_file, export):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_y_formula("A*2")
    session.set_range(2.5, 4.2)
    session.add_peak(3.0, 2.4)
    session.fit()

    columns = table(export(session)["Data"])

    assert list(columns)[3:5] == ["Absorbance (A)", "Y = A*2"]
    assert values(columns, "Absorbance (A)")[-1] == 0.053526
    assert values(columns, "Y = A*2")[-1] == pytest.approx(0.107052)


def test_exporting_needs_a_spectrum(tmp_path):
    with pytest.raises(NoSpectrumError):
        AnalysisSession().export_excel(tmp_path / "results.xlsx")


def test_a_file_that_cannot_be_written_is_reported(fitted, tmp_path):
    with pytest.raises(ExportError) as refused:
        fitted.export_excel(tmp_path / "no such folder" / "results.xlsx")

    assert refused.value.reason is ExportErrorReason.CANNOT_WRITE
    assert refused.value.details["system_message"]


def test_a_failed_write_leaves_the_old_file_and_no_leftovers(fitted, tmp_path, monkeypatch):
    path = tmp_path / "results.xlsx"
    path.write_bytes(b"an earlier export")

    def disk_full(self, target):
        Path(target).write_bytes(b"half")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(openpyxl.Workbook, "save", disk_full)

    with pytest.raises(ExportError):
        fitted.export_excel(path)

    assert path.read_bytes() == b"an earlier export"
    assert list(tmp_path.iterdir()) == [path]


# The peak table: for each quantity its value, its standard error and its mark, as
# three columns. The attribute of PeakResult that each one shows:
QUANTITIES = {
    "Center (eV)": "center_ev",
    "Center (nm)": "center_nm",
    "Center (cm⁻¹)": "center_cm1",
    "Height": "height",
    "FWHM (eV)": "fwhm_ev",
    "FWHM (nm)": "fwhm_nm",
    "FWHM (cm⁻¹)": "fwhm_cm1",
    "Lorentzian fraction": "lorentzian_fraction",
    "Area (y·eV)": "area",
    "Area (%)": "area_percent",
}


def as_shown(cell):
    """The number Excel displays for a cell: its value in its number format.

    Where a number is rounded left of the point, Excel writes it with a power of ten
    ("2.90E+03" for the window's "2900"): that is given back in full here.
    """
    mantissa, scientific, _ = cell.number_format.partition("E+")
    decimals = len(mantissa.partition(".")[2])
    if not scientific:
        return f"{cell.value:.{decimals}f}"
    written = f"{cell.value:.{decimals}e}"
    large = 100 <= abs(float(written)) < 1e5
    return f"{float(written):.0f}" if large else written


def window_text(value, error, mark):
    """A row's three cells put together the way the Results window writes them."""
    text = "—" if value.value is None else as_shown(value)
    if error.value is not None:
        text += f" ± {'0' if error.value == 0 else as_shown(error)}"
    elif mark.value in ("‡", "?"):
        text += " ± —"
    return text if mark.value in (None, "—") else f"{text} {mark.value}"


def test_the_peak_table_has_values_errors_and_marks_in_separate_columns(fitted, export):
    columns = table(export(fitted)["Peaks"])

    assert list(columns) == [
        "Peak",
        "Shape",
        *(f"{name}{part}" for name in QUANTITIES for part in ("", " std. error", " mark")),
    ]
    assert values(columns, "Peak") == [1, 2, 3]
    assert values(columns, "Shape") == ["Gaussian", "Voigt", "Gaussian"]


@pytest.fixture
def with_every_kind_of_mark(fitted):
    """A locked width (so * and †), then a fit again."""
    fitted.set_peak_lock(fitted.peaks()[0].id, PeakParameter.FWHM, True)
    fitted.fit()
    return fitted


def test_the_peak_table_holds_the_sessions_numbers(with_every_kind_of_mark, export):
    columns = table(export(with_every_kind_of_mark)["Peaks"])

    results = with_every_kind_of_mark.fit_results()
    for row, peak in enumerate(results.peaks):
        for name, attribute in QUANTITIES.items():
            quantity = getattr(peak, attribute)
            value = columns[name][row].value
            error = columns[f"{name} std. error"][row].value
            if quantity is None:  # a Gaussian has no Lorentzian fraction
                assert (value, error, columns[f"{name} mark"][row].value) == (None,) * 3
                continue
            for cell, expected in ((value, quantity.value), (error, quantity.error)):
                if expected is None:
                    assert cell is None
                else:  # a number, not text, and not rounded
                    assert isinstance(cell, (int, float))
                    assert cell == pytest.approx(expected, rel=1e-12)


def test_excel_shows_the_numbers_as_the_results_window_does(with_every_kind_of_mark, export):
    columns = table(export(with_every_kind_of_mark)["Peaks"])

    results = with_every_kind_of_mark.fit_results()
    headers, rows = result_headers(results), result_rows(results)
    marks = set()
    for row, texts in enumerate(rows):
        for header, text in zip(headers[2:], texts[2:]):
            if text == "":
                continue
            cells = [columns[f"{header}{part}"][row] for part in ("", " std. error", " mark")]
            assert window_text(*cells) == text, header
            marks.add(cells[2].value)
    assert {"*", "†"} <= marks


def notes_of(sheet):
    """The texts below the table."""
    rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
    empty = next(i for i, row in enumerate(rows) if set(row) == {None})
    return "\n".join(row[0] for row in rows[empty + 1 :] if row[0])


def test_the_marks_are_explained_under_the_peak_table(with_every_kind_of_mark, export):
    sheet = export(with_every_kind_of_mark)["Peaks"]

    notes = notes_of(sheet)
    assert "one standard error" in notes
    assert "whole fit axis (eV)" in notes
    assert "\n† The error is computed as if these values were exactly known: " in notes
    assert "Peak 1 FWHM (locked)" in notes
    assert "\n* Not fitted (the value is locked), so it has no error." in notes
    # Exactly the marks that are in the table are explained.
    in_table = {
        cell.value for header, cells in table(sheet).items() if header.endswith(" mark")
        for cell in cells
    } - {None}
    assert {line.split()[0] for line in notes.splitlines()} & set("†‡*?—") == in_table


def test_a_value_at_a_limit_of_the_fit_has_no_error_and_says_why(perkinelmer_file, export):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_range(2.5, 3.0)  # on the flank of a band: the center runs to the edge
    session.add_peak(2.9, 1.0)
    session.fit()
    assert session.fit_result.warnings

    sheet = export(session)["Peaks"]

    columns = table(sheet)
    assert values(columns, "Center (eV) mark") == ["‡"]
    assert values(columns, "Center (eV) std. error") == [None]
    assert "‡ No error: " in notes_of(sheet)
    assert "Peak 1 center (at a limit)" in notes_of(sheet)


def named_rows(sheet):
    """{first cell: (second cell, third cell)} of a sheet that lists named values."""
    return {
        row[0].value: tuple(cell.value for cell in row[1:])
        for row in sheet.iter_rows()
        if row[0].value is not None
    }


def test_the_statistics_sheet_holds_the_sessions_statistics(fitted, export):
    rows = named_rows(export(fitted)["Fit statistics"])

    results = fitted.fit_results()
    statistics = results.statistics
    expected = {
        "R²": statistics.r_squared,
        "Adjusted R²": statistics.adjusted_r_squared,
        "Reduced χ² (unweighted)": statistics.reduced_chi_squared,
        "Points used": statistics.point_count,
        "Fitted parameters": statistics.free_parameter_count,
        "Lowest fitted x": statistics.x_range[0],
        "Highest fitted x": statistics.x_range[1],
        "Total area of all peaks": results.total_area,
    }
    for name, value in expected.items():
        assert rows[name][0] == pytest.approx(value, rel=1e-12), name
    assert rows["Points used"][0] == statistics.point_count
    assert rows["Lowest fitted x"][1] == "eV"
    assert rows["Total area of all peaks"][1] == "y·eV"


def test_excel_shows_the_statistics_as_the_results_window_does(fitted, export):
    sheet = export(fitted)["Fit statistics"]

    cells = {row[0].value: row[1] for row in sheet.iter_rows()}
    statistics = fitted.fit_results().statistics
    expected = {
        "Reduced χ² (unweighted)": format_reduced_chi_squared(statistics.reduced_chi_squared),
        "Lowest fitted x": format_value(statistics.x_range[0]),
        "Highest fitted x": format_value(statistics.x_range[1]),
    }
    for name, text in expected.items():
        # The same number; Excel may keep a trailing zero or write a capital E.
        assert float(as_shown(cells[name])) == float(text), name
    chi = cells["Reduced χ² (unweighted)"]
    assert as_shown(chi).lower() == expected["Reduced χ² (unweighted)"]


def test_excel_rounds_large_numbers_as_the_results_window_does(perkinelmer_file, export):
    """An error of 100 or more rounds the value to tens or more, left of the point."""
    session = AnalysisSession()
    session.set_axis(AxisUnit.NM)
    session.load(perkinelmer_file(SPECTRUM))
    session.set_y_formula("100000*A")
    session.set_range(260.0, 480.0)
    session.add_peak(340.0, 100000.0)
    session.fit()

    columns = table(export(session)["Peaks"])

    results = session.fit_results()
    headers, (texts,) = result_headers(results), result_rows(results)
    rounded_to_tens_or_more = 0
    for header, text in zip(headers[2:], texts[2:]):
        number, _, rest = text.partition(" ± ")
        error = rest.split()[0] if rest else "—"
        if error == "—":
            continue
        rounded_to_tens_or_more += float(error) >= 100
        assert float(as_shown(columns[header][0])) == float(number), header
        assert float(as_shown(columns[f"{header} std. error"][0])) == float(error), header
    assert rounded_to_tens_or_more >= 2  # the case this test is about really occurred


def test_the_formulas_sheet_has_every_formula_in_the_three_formats(fitted, export):
    columns = table(export(fitted)["Formulas"])

    formulas = fitted.formulas()
    equations = [*formulas.general, *formulas.peaks, formulas.total]
    assert list(columns) == ["Formula", "Plain text", "LaTeX", "Word (UnicodeMath)"]
    assert values(columns, "Plain text") == [e.text for e in equations]
    assert values(columns, "LaTeX") == [e.latex for e in equations]
    assert values(columns, "Word (UnicodeMath)") == [e.unicodemath for e in equations]
    titles = values(columns, "Formula")
    assert titles[0] == "General formula: Gaussian"
    assert "Peak 2: Voigt" in titles and titles[-1] == "Sum of all peaks"


def test_the_info_sheet_says_where_the_numbers_come_from(fitted, export):
    fitted.set_saturation_threshold(3.9)
    fitted.fit()

    sheet = export(fitted)["Info"]

    rows = named_rows(sheet)
    assert rows["Source file"][0] == SPECTRUM
    assert rows["Sample"][0] == "Synthetic A 0.1 gl"
    assert rows["Instrument"][0] == "Lambda 35"
    assert rows["Measured"][0] == datetime(2026, 1, 15, 10, 12, 48)
    assert rows["Fit axis"][0] == "Energy (eV)"
    assert rows["Working range, low"][:2] == (1.9, "eV")
    assert rows["Working range, high"][:2] == (5.6, "eV")
    assert rows["Saturation threshold (A)"][0] == 3.9
    assert rows["Y formula"][0] == "A"
    assert rows["Baseline subtracted"][0] == "yes"
    assert rows["Baseline interpolation"][0] == "Spline"
    assert rows["Snap to spectrum"][0] == "yes"
    anchors = [row for row in sheet.iter_rows(values_only=True) if row[0] in (1, 2)]
    # Placed at 800 and 600 nm, snapped to the data: A there is read from the file.
    assert [row[1] for row in anchors] == pytest.approx([1239.84193 / 800, 1239.84193 / 600])
    assert [row[2] for row in anchors] == pytest.approx([800, 600])
    assert [row[3] for row in anchors] == pytest.approx([1e7 / 800, 1e7 / 600])
    assert anchors[0][4] == pytest.approx(0.053526)


def test_the_info_sheet_without_a_baseline_threshold_or_trimmed_range(perkinelmer_file, export):
    session = AnalysisSession()
    session.set_axis(AxisUnit.NM)
    session.load(perkinelmer_file(SPECTRUM))
    session.add_peak(330.0, 1.2)
    session.fit()

    sheet = export(session)["Info"]

    rows = named_rows(sheet)
    assert rows["Fit axis"][0] == "Wavelength (nm)"
    assert rows["Working range, low"][:2] == (200, "nm")
    assert rows["Working range, high"][:2] == (800, "nm")
    assert rows["Saturation threshold (A)"][0] == "not set"
    assert rows["Baseline subtracted"][0] == "no"
    assert "Baseline interpolation" not in rows
    assert "Snap to spectrum" not in rows  # it only says how a baseline was drawn


def test_the_info_sheet_says_when_snap_to_spectrum_was_off(fitted, export):
    fitted.set_snap_to_spectrum(False)  # neither the subtraction nor the fit changes

    rows = named_rows(export(fitted)["Info"])

    assert rows["Snap to spectrum"][0] == "no"


def test_the_info_sheet_says_which_version_made_it_and_links_to_how_to_cite_it(
    fitted, export
):
    sheet = export(fitted)["Info"]

    rows = named_rows(sheet)
    assert rows["Program"][0] == f"SpecDecon {__version__}"
    assert rows["How to cite"][0] == CITE_URL
    link = next(row[1] for row in sheet.iter_rows() if row[0].value == "How to cite")
    assert link.hyperlink.target == CITE_URL


def test_no_person_is_credited_in_the_workbook(fitted, export):
    workbook = export(fitted)

    texts = [
        str(value)
        for sheet in workbook
        for row in sheet.iter_rows(values_only=True)
        for value in row
        # The link to How to cite holds the name of the repository's GitHub account.
        if value is not None and value != CITE_URL
    ]
    properties = workbook.properties
    assert properties.creator == "SpecDecon"
    texts += [str(properties.lastModifiedBy), str(properties.title), str(properties.description)]
    for forbidden in ("Amirkhanova", "Aruzhan", "Амирханова", "Аружан", "Analyst"):
        assert not [text for text in texts if forbidden.lower() in text.lower()], forbidden


def test_text_from_a_file_header_never_becomes_an_excel_formula(
    perkinelmer_file, tmp_path, export
):
    content = perkinelmer_file(SPECTRUM).read_bytes()
    hostile = tmp_path / "hostile"
    sample_name = b"\r\nSynthetic A 0.1 gl\r\n"
    assert content.count(sample_name) == 1
    hostile.write_bytes(content.replace(sample_name, b"\r\n=1+1\x01\r\n"))
    session = AnalysisSession()
    session.load(hostile)
    session.set_range(2.5, 4.2)
    session.add_peak(3.0, 1.2)
    session.fit()

    sheet = export(session)["Info"]

    cell = next(row[1] for row in sheet.iter_rows() if row[0].value == "Sample")
    assert (cell.value, cell.data_type) == ("=1+1", "s")


def test_the_figure_sheet_holds_the_png_figure_with_its_filled_peaks(fitted, tmp_path):
    path = tmp_path / "results.xlsx"
    fitted.export_excel(path)
    png = tmp_path / "figure.png"
    fitted.export_png(png)

    sheet = openpyxl.load_workbook(path)["Figure"]

    (image,) = sheet._images
    picture = image._data()
    assert picture.startswith(b"\x89PNG\r\n")
    assert picture == png.read_bytes()  # the same figure as Save PNG gives
    assert image.anchor._from.row == 0 and image.anchor._from.col == 0


def test_a_figure_too_large_to_draw_leaves_a_note_instead(fitted, tmp_path):
    from specdecon.core import PeakParameter

    fitted.set_peak_value(fitted.peaks()[0].id, PeakParameter.HEIGHT, 1e308)
    path = tmp_path / "results.xlsx"
    fitted.export_excel(path)

    sheet = openpyxl.load_workbook(path)["Figure"]

    assert not sheet._images
    assert "could not be drawn" in sheet["A1"].value
