"""Reader for Excel .xlsx workbooks.

The first sheet's first two numeric columns are the spectrum: the first row with two
numbers starts the data and settles which columns they are. The rows before it are the
header; in every row after it both columns hold a number, or both are empty.

A formula counts by the value that Excel saved with it. Programs that do not calculate
save none, and such a cell would read as empty, so where that could change which cells
are the data, the file is refused. So are numbers stored as text.

A workbook that SpecDecon exported is the exception: its first columns are the
wavelength and the energy, so its measured spectrum is read from the columns named
"Wavelength (nm)" and "Absorbance (A)" instead. Only the spectrum comes back, not the
baseline or the peaks: a project file keeps those.
"""

import io
import sys
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

from specdecon.core import labels
from specdecon.core.errors import ReadErrorReason, SpectrumReadError
from specdecon.core.readers.columns import is_number_text, spectrum_from_columns
from specdecon.core.spectrum import Spectrum
from specdecon.core.units import AxisUnit

# A cell's place: its row, counted from 1 as Excel does, and its column, from 0.
_Place = tuple[int, int]


def read_xlsx(path: Path, x_unit: AxisUnit | None = None) -> Spectrum:
    """Read one workbook. Raises SpectrumReadError for anything it cannot read in full.

    x_unit: see spectrum_from_columns().
    """
    try:
        content = path.read_bytes()  # at once: the file is not kept open
    except OSError as error:
        raise SpectrumReadError(
            ReadErrorReason.CANNOT_OPEN, path, system_message=error.strerror or str(error)
        ) from error
    try:
        sheet_names, cells, empty = _first_sheet(content, formulas=False)
        formulas = _first_sheet(content, formulas=True)[1]
    except Exception as error:  # a damaged file can fail in many ways inside openpyxl
        raise SpectrumReadError(ReadErrorReason.NOT_XLSX, path) from error
    # Formulas without a saved value. One that gave an empty text has one.
    uncalculated = sorted(set(formulas) - set(cells) - empty)
    exported = _exported_columns(sheet_names, cells)
    if exported is not None:
        x_unit = AxisUnit.NM
    x, y, rows = _columns(path, cells, uncalculated, exported)
    several = len(sheet_names) > 1
    return spectrum_from_columns(
        path,
        x,
        y,
        rows,
        x_unit,
        sheet_name=sheet_names[0] if several else "",
        sheet_count=len(sheet_names) if several else None,
    )


def _first_sheet(content: bytes, formulas: bool) -> tuple[list[str], dict, set[_Place]]:
    """The names of the sheets, and what the first one holds.

    formulas=False: the cells with a value (a formula's is the saved one), and the places
    of formulas whose saved value is an empty text. formulas=True: the formula cells.
    """
    book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=not formulas)
    try:
        names = [sheet.title for sheet in book.worksheets]  # not the chart sheets
        cells: dict[_Place, object] = {}
        empty: set[_Place] = set()
        if names:
            sheet = book.worksheets[0]
            sheet.reset_dimensions()  # the size a file states may cover only a part
            for row_number, row in enumerate(sheet.iter_rows(), start=1):
                for column, cell in enumerate(row):
                    if cell.value is None:
                        if getattr(cell, "data_type", None) == "str":
                            empty.add((row_number, column))
                    elif not formulas or cell.data_type == "f":
                        cells[row_number, column] = cell.value
        return names, cells, empty
    finally:
        book.close()


def _exported_columns(
    sheet_names: list[str], cells: dict[_Place, object]
) -> tuple[int, int] | None:
    """The wavelength and absorbance columns, if SpecDecon exported the workbook."""
    if sheet_names[:1] != [labels.DATA_SHEET] or labels.INFO_SHEET not in sheet_names:
        return None
    header = {value: column for (row, column), value in cells.items() if row == 1}
    wavelength = header.get(labels.X_AXIS_LABELS[AxisUnit.NM])
    absorbance = header.get(labels.ABSORBANCE_LABEL)
    if wavelength is None or absorbance is None:
        return None
    return wavelength, absorbance


def _columns(
    path: Path,
    cells: dict[_Place, object],
    uncalculated: list[_Place],
    chosen: tuple[int, int] | None = None,
) -> tuple[list[float], list[float], list[int]]:
    """x, y and the number of the row each point stands in.

    chosen: the x and y columns, when they are known; otherwise the first two numeric ones.
    """

    def refuse(reason: ReadErrorReason, place: _Place) -> SpectrumReadError:
        row, column = place
        return SpectrumReadError(reason, path, cell=f"{get_column_letter(column + 1)}{row}")

    rows: dict[int, dict[int, object]] = {}  # in the order of the sheet
    for (row, column), value in cells.items():
        rows.setdefault(row, {})[column] = value

    def numbers_in(row: dict[int, object]) -> list[int]:
        return [column for column, value in row.items() if _is_number(value)]

    start = next((number for number, row in rows.items() if len(numbers_in(row)) >= 2), None)
    if start is None:
        if uncalculated:
            raise refuse(ReadErrorReason.FORMULA_NOT_CALCULATED, uncalculated[0])
        for place, value in cells.items():
            if is_number_text(value):
                raise refuse(ReadErrorReason.NUMBER_AS_TEXT, place)
        one_column = any(map(numbers_in, rows.values()))
        reason = ReadErrorReason.ONE_COLUMN if one_column else ReadErrorReason.NO_NUMERIC_DATA
        raise SpectrumReadError(reason, path)
    x_column, y_column = chosen or numbers_in(rows[start])[:2]

    # Up to the second column, a formula without a value may stand for a number that
    # makes another column or an earlier row part of the data.
    for place in uncalculated:
        if place[1] <= y_column:
            raise refuse(ReadErrorReason.FORMULA_NOT_CALCULATED, place)
    # So may numbers stored as text, which would else pass for a header or a note.
    for number, row in rows.items():
        if number > start:
            break
        texts = [c for c, value in row.items() if c <= y_column and is_number_text(value)]
        numbers = [column for column in numbers_in(row) if column <= y_column]
        if texts and (number == start or len(texts) + len(numbers) >= 2):
            raise refuse(ReadErrorReason.NUMBER_AS_TEXT, (number, texts[0]))

    x, y, row_numbers = [], [], []
    for number, row in rows.items():
        if number < start:
            continue
        pair = [row.get(x_column), row.get(y_column)]
        if all(map(_is_blank, pair)):
            continue
        for column, value in zip((x_column, y_column), pair):
            if not _is_number(value):
                as_text = is_number_text(value)
                reason = ReadErrorReason.NUMBER_AS_TEXT if as_text else ReadErrorReason.BAD_CELL
                raise refuse(reason, (number, column))
        x.append(float(pair[0]))
        y.append(float(pair[1]))
        row_numbers.append(number)
    return x, y, row_numbers


def _is_number(value: object) -> bool:
    # TRUE is not one. Comparing works for a whole number too large to be a float.
    return type(value) in (int, float) and -sys.float_info.max <= value <= sys.float_info.max


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())
