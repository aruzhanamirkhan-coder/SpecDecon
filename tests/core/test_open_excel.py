"""Opening Excel .xlsx spectra through the analysis session.

The workbooks are made in the tests, mostly from a PerkinElmer export of tests/fixtures.
"""

import re
import zipfile

import openpyxl
import pytest

from specdecon.core import AnalysisSession, AxisUnit, ReadErrorReason, SpectrumReadError

SPECTRUM = "Synthetic A 0.1 gl"


def spectrum_numbers(path) -> list[list[float]]:
    """The (wavelength, absorbance) pairs of a PerkinElmer export, not read by the program."""
    data = path.read_text(encoding="ascii").split("#DATA")[1].split()
    values = [float(text.replace(",", ".")) for text in data]
    return [list(pair) for pair in zip(values[0::2], values[1::2], strict=True)]


def table(count=11, start=350):
    return [[x + 0.5, x / 1000] for x in range(start, start + count)]


def workbook(tmp_path, rows, name="spectrum.xlsx", more_sheets=()):
    book = openpyxl.Workbook()
    book.active.title = "Data"
    for sheet, content in [(book.active, rows), *((book.create_sheet(t), c) for t, c in more_sheets)]:
        for number, row in enumerate(content, start=1):
            for column, value in enumerate(row, start=1):
                if value is not None:
                    sheet.cell(number, column, value)
    path = tmp_path / name
    book.save(path)
    return path


def rewritten(path, pattern: bytes, replacement: bytes):
    """The workbook with its first sheet's XML changed, as another program might write it."""
    changed = path.with_name("rewritten " + path.name)
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(changed, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "xl/worksheets/sheet1.xml":
                content, count = re.subn(pattern, replacement, content)
                assert count, pattern
            target.writestr(name, content)
    return changed


def read_error(path) -> SpectrumReadError:
    with pytest.raises(SpectrumReadError) as caught:
        AnalysisSession().load(path)
    return caught.value


def assert_the_table(spectrum, rows=None):
    rows = table() if rows is None else rows
    assert spectrum.wavelength_nm.tolist() == [x for x, _ in rows]
    assert spectrum.absorbance.tolist() == [y for _, y in rows]


@pytest.mark.parametrize("header", [[], [["Wavelength (nm)", "Abs"]]], ids=["bare", "header-row"])
def test_a_spectrum_as_xlsx_gives_exactly_the_same_data(tmp_path, perkinelmer_file, header):
    path = workbook(tmp_path, header + spectrum_numbers(perkinelmer_file(SPECTRUM)))
    original = AnalysisSession().load(perkinelmer_file(SPECTRUM))

    spectrum = AnalysisSession().load(path)

    assert len(spectrum.wavelength_nm) == 601
    assert spectrum.wavelength_nm.tobytes() == original.wavelength_nm.tobytes()
    assert spectrum.absorbance.tobytes() == original.absorbance.tobytes()


def test_a_workbook_has_its_names_and_no_other_header_information(tmp_path):
    path = workbook(tmp_path, table(), "sample 0.1 gl.xlsx")

    metadata = AnalysisSession().load(path).metadata

    assert metadata.file_name == "sample 0.1 gl.xlsx"
    assert metadata.sample_name == metadata.display_name == "sample 0.1 gl"
    assert metadata.measured_at is None and metadata.lamp_change_nm is None
    assert (metadata.analyst, metadata.instrument, metadata.software) == ("", "", "")
    assert metadata.sheet_name == "" and metadata.sheet_count is None  # only one sheet


def test_of_several_sheets_the_first_is_read_and_this_is_recorded(tmp_path):
    other = [[x, 9.0] for x in range(200, 220)]
    path = workbook(tmp_path, table(), more_sheets=[("Notes", other), ("Лист3", [])])

    spectrum = AnalysisSession().load(path)

    assert_the_table(spectrum)
    assert spectrum.metadata.sheet_name == "Data"
    assert spectrum.metadata.sheet_count == 3


@pytest.mark.parametrize(
    "rows",
    [
        table()[::-1],
        [["Sample 7"], ["measured", "2026-12-01"], [], ["nm", "A"], *table()],
        [[601], *table()],  # a number alone is still the header
        [[None, None, x, y] for x, y in table()],  # further to the right
        [["id", x, "note", y] for x, y in table()],  # with text columns between
        [[x, y, x * 2, "more"] for x, y in table()],  # later columns are not read
        [[x, True, y] for x, y in table()],  # TRUE is not a number
        [*table()[:5], [], [None, None, "a remark"], *table()[5:]],  # empty rows
    ],
    ids=["descending", "header", "count", "offset", "text-between", "more", "flags", "gaps"],
)
def test_the_first_two_numeric_columns_are_read(tmp_path, rows):
    assert_the_table(AnalysisSession().load(workbook(tmp_path, rows)))


def test_whole_numbers_are_numbers(tmp_path):
    rows = [[x, 1] for x in range(350, 361)]

    assert_the_table(AnalysisSession().load(workbook(tmp_path, rows)), rows)


def test_energies_need_their_unit(tmp_path):
    path = workbook(tmp_path, [[1.5 + x / 10, 0.5] for x in range(20)])

    assert read_error(path).reason is ReadErrorReason.X_UNIT_UNCLEAR
    spectrum = AnalysisSession().load(path, x_unit=AxisUnit.EV)
    assert spectrum.wavelength_nm[-1] == pytest.approx(1239.84193 / 1.5, rel=1e-15)


def test_a_sheet_whose_stated_size_is_wrong_is_still_read_whole(tmp_path):
    # Some programs write a size that covers only part of the cells.
    path = rewritten(workbook(tmp_path, table()), rb'<dimension ref="[^"]*"\s*/>',
                     b'<dimension ref="A1:B3"/>')  # fmt: skip

    assert_the_table(AnalysisSession().load(path))


# Formulas


def with_saved_value(path, cell: str, formula: str, value: str, kind: str = ""):
    """As Excel saves a formula: with the value it last had."""
    attribute = f' t="{kind}"' if kind else ""
    xml = f'<c r="{cell}"{attribute}><f>{formula}</f><v>{value}</v></c>'
    return rewritten(path, rf'<c r="{cell}"[^>]*>.*?</c>'.encode(), xml.encode())


def test_a_formula_is_read_by_its_saved_value(tmp_path):
    rows = table()
    rows[2] = [rows[2][0], "=B2*2"]
    path = with_saved_value(workbook(tmp_path, rows), "B3", "B2*2", "0.702")

    spectrum = AnalysisSession().load(path)

    assert spectrum.absorbance[2] == 0.702


@pytest.mark.parametrize(
    ("change", "cell"),
    [
        (lambda rows: rows[3].__setitem__(1, "=A1"), "B4"),  # one value among numbers
        (lambda rows: rows[0].__setitem__(0, "=A1"), "A1"),  # the first row
        (lambda rows: rows[10].__setitem__(0, "=A1"), "A11"),
        (lambda rows: [row.__setitem__(1, "=1/2") for row in rows], "B1"),  # a column
        (lambda rows: [row.__setitem__(slice(None), ["=1", "=2"]) for row in rows], "A1"),
    ],
    ids=["one", "first-row", "last-row", "column", "everything"],
)
def test_a_formula_without_a_saved_value_is_named_not_skipped(tmp_path, change, cell):
    # openpyxl, like other programs that do not calculate, saves formulas without values.
    rows = table()
    change(rows)

    error = read_error(workbook(tmp_path, rows))

    assert error.reason is ReadErrorReason.FORMULA_NOT_CALCULATED
    assert error.details == {"cell": cell}


def test_a_column_of_uncalculated_formulas_is_not_replaced_by_the_next_one(tmp_path):
    rows = [[x, "=A1*2", 7.0] for x, _ in table()]

    error = read_error(workbook(tmp_path, rows))

    assert error.reason is ReadErrorReason.FORMULA_NOT_CALCULATED
    assert error.details == {"cell": "B1"}


def test_formulas_beside_the_data_do_not_matter(tmp_path):
    rows = [[x, y, "=A1+B1"] for x, y in table()]

    assert_the_table(AnalysisSession().load(workbook(tmp_path, rows)))


def test_a_formula_that_gave_an_empty_text_leaves_an_empty_cell(tmp_path):
    # As in sheets prepared with =IF(...;"";...) below the data.
    rows = [*table(), ['=""', '=""']]
    path = workbook(tmp_path, rows)
    path = with_saved_value(path, "A12", '""', "", kind="str")
    path = with_saved_value(path, "B12", '""', "", kind="str")

    assert_the_table(AnalysisSession().load(path))


# What cannot be read


@pytest.mark.parametrize(
    "rows", [[], [["nm", "A"]], [["nm", "A"], ["x", "y"]]], ids=["empty", "header", "text"]
)
def test_a_sheet_without_numbers(tmp_path, rows):
    assert read_error(workbook(tmp_path, rows)).reason is ReadErrorReason.NO_NUMERIC_DATA


def test_data_on_a_later_sheet_only_are_not_looked_for(tmp_path):
    path = workbook(tmp_path, [["see the next sheet"]], more_sheets=[("two", table())])

    assert read_error(path).reason is ReadErrorReason.NO_NUMERIC_DATA


def test_a_sheet_with_one_numeric_column(tmp_path):
    rows = [["sample", x] for x, _ in table()]

    assert read_error(workbook(tmp_path, rows)).reason is ReadErrorReason.ONE_COLUMN


@pytest.mark.parametrize(
    ("row", "cell"),
    [
        ([353.5, "abc"], "B6"),
        ([353.5, None], "B6"),
        ([None, 0.5], "A6"),
        (["[Comments]"], "A6"),
        ([353.5, "#N/A"], "B6"),
    ],
)
def test_a_wrong_cell_after_the_data_started_is_named(tmp_path, row, cell):
    rows = [["nm", "A"], *table()]
    rows[5] = row

    error = read_error(workbook(tmp_path, rows))

    assert error.reason is ReadErrorReason.BAD_CELL
    assert error.details == {"cell": cell}


def test_a_whole_number_too_large_to_calculate_with_is_a_wrong_cell(tmp_path):
    huge = b'<c r="B6"><v>1' + b"0" * 400 + b"</v></c>"
    path = rewritten(workbook(tmp_path, [["nm", "A"], *table()]), rb'<c r="B6"[^>]*>.*?</c>', huge)

    error = read_error(path)

    assert error.reason is ReadErrorReason.BAD_CELL
    assert error.details == {"cell": "B6"}


@pytest.mark.parametrize(
    ("rows", "cell"),
    [
        # Every number stored as text, as after some imports.
        ([[str(x), str(y)] for x, y in table()], "A1"),
        # The absorbance as text, with another column of numbers after it.
        ([[x, str(y).replace(".", ","), 7.0] for x, y in table()], "B1"),
        # Only the first rows: they must not pass for a header and be left out.
        ([["nm", "A"], [350.5, "0,35"], [351.5, "0,351"], *table()[2:]], "B2"),
        ([[x, str(y)] for x, y in table()], "B1"),
    ],
    ids=["all", "column-before-another", "first-rows", "one-column"],
)
def test_numbers_stored_as_text_are_pointed_out(tmp_path, rows, cell):
    error = read_error(workbook(tmp_path, rows))

    assert error.reason is ReadErrorReason.NUMBER_AS_TEXT
    assert error.details == {"cell": cell}


@pytest.mark.parametrize(
    ("rows", "reason", "row"),
    [
        ([*table()[:5], table()[4], *table()[5:]], ReadErrorReason.X_DUPLICATED, 6),
        ([*table(), [100.0, 0.5]], ReadErrorReason.X_NOT_MONOTONIC, 12),
        ([[0.0, 0.5], *table()], ReadErrorReason.X_NOT_POSITIVE, 1),
    ],
)
def test_impossible_x_is_named_by_its_row(tmp_path, rows, reason, row):
    error = read_error(workbook(tmp_path, [["nm", "A"], *rows]))

    assert error.reason is reason
    assert error.details["row"] == row + 1  # below the header row


def test_too_few_points(tmp_path):
    error = read_error(workbook(tmp_path, table(4)))

    assert error.reason is ReadErrorReason.TOO_FEW_POINTS
    assert error.details == {"found": 4, "needed": 10}


@pytest.mark.parametrize(
    "content",
    [b"", b"350,0.5\n351,0.6\n", b"PK\x03\x04 cut off", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],
    ids=["empty", "csv-renamed", "damaged", "old-or-protected"],
)
def test_a_file_that_is_not_a_workbook(tmp_path, content):
    path = tmp_path / "spectrum.xlsx"
    path.write_bytes(content)

    assert read_error(path).reason is ReadErrorReason.NOT_XLSX


def test_a_workbook_with_a_damaged_sheet(tmp_path):
    path = rewritten(workbook(tmp_path, table()), rb"</sheetData>.*", b"")

    assert read_error(path).reason is ReadErrorReason.NOT_XLSX


def test_another_zip_file_named_xlsx(tmp_path):
    path = tmp_path / "spectrum.xlsx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("readme.txt", "hello")

    assert read_error(path).reason is ReadErrorReason.NOT_XLSX


def test_a_missing_workbook(tmp_path):
    assert read_error(tmp_path / "missing.xlsx").reason is ReadErrorReason.CANNOT_OPEN


def test_the_file_is_closed_after_reading(tmp_path):
    # Windows would not let the user delete or save over a file that is still open.
    path = workbook(tmp_path, table())
    AnalysisSession().load(path)
    path.rename(tmp_path / "renamed.xlsx")
    bad = workbook(tmp_path, [["text"]])
    read_error(bad)
    bad.unlink()


@pytest.mark.parametrize("subtracted", [False, True], ids=["raw", "with-baseline-and-peaks"])
def test_a_specdecon_export_opens_as_its_measured_spectrum(
    tmp_path, perkinelmer_file, subtracted
):
    # Its first numeric columns are wavelength and energy: the absorbance is further on.
    original = AnalysisSession()
    measured = original.load(perkinelmer_file(SPECTRUM))
    if subtracted:
        for nm in (800.0, 600.0):
            original.add_anchor(1239.84193 / nm, 0.0)
        original.subtract_baseline()
    original.add_peak(3.0, 0.5)
    exported = tmp_path / "export.xlsx"
    original.export_excel(exported)

    spectrum = AnalysisSession().load(exported)

    assert spectrum.wavelength_nm.tolist() == measured.wavelength_nm.tolist()
    assert spectrum.absorbance.tolist() == measured.absorbance.tolist()
