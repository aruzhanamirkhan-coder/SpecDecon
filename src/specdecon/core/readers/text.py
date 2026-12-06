"""Reader for two-column text: .txt, .csv and the like.

Columns may be separated by tabs, semicolons, commas or spaces, and numbers may have a
decimal point or a decimal comma; a comma is a decimal mark only where it is not what
separates the columns. Which it is follows from the data: the first line made of numbers
alone, at least two, starts the data and settles the separator. The lines before it are
the header; every line after it must be an x and a y, separated the same way, up to a
line of text after which no x and y follow: that line and the rest are a footer, such as
the method settings some instruments write after the numbers, and are skipped. One
exception: "2,0" alone, which could also be a single number of a header, starts the data
only if the next line is a pair separated by a comma too.
"""

import codecs
import math
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from specdecon.core.errors import ReadErrorReason, SpectrumReadError
from specdecon.core.readers.columns import (
    COMMA_NUMBER,
    POINT_NUMBER,
    spectrum_from_columns,
)
from specdecon.core.spectrum import Spectrum
from specdecon.core.units import AxisUnit

_SPACES = None  # as str.split() takes it: any run of spaces and tabs


class _Row(NamedTuple):
    separator: str | None
    values: list[float]
    marks: set[str]  # the decimal marks used: "." and ",", neither for whole numbers


def read_text(path: Path, x_unit: AxisUnit | None = None) -> Spectrum:
    """Read one file. Raises SpectrumReadError for anything it cannot read in full.

    x_unit: see spectrum_from_columns().
    """
    x, y, rows = _columns(path, _lines(path))
    return spectrum_from_columns(path, x, y, rows, x_unit)


def _lines(path: Path) -> list[str]:
    try:
        content = path.read_bytes()
    except OSError as error:
        raise SpectrumReadError(
            ReadErrorReason.CANNOT_OPEN, path, system_message=error.strerror or str(error)
        ) from error
    if content.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return content.decode("utf-16", errors="replace").splitlines()
    content = content.removeprefix(codecs.BOM_UTF8)
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        # Russian-language Windows writes in cp1251. Only a header can hold such letters.
        text = content.decode("cp1251", errors="replace")
    return text.splitlines()


def _columns(path: Path, lines: list[str]) -> tuple[list[float], list[float], list[int]]:
    """x, y and the number of the line each point stands on."""
    x, y, rows = [], [], []
    separator: str | None = None
    marks: set[str] = set()
    one_column = False
    filled = [(number, line) for number, line in enumerate(lines, start=1) if line.strip()]
    for index, (number, line) in enumerate(filled):
        if not rows:  # still in the header
            following = filled[index + 1][1] if index + 1 < len(filled) else None
            row = _first_data_row(line, following)
            if row is None:
                one_column = one_column or _is_one_number(line)
                continue
            separator = row.separator
        else:
            row = _row(line, separator)
            if row is None and _is_footer(filled[index:], separator):
                break
            if row is None or len(row.values) < 2:
                raise SpectrumReadError(ReadErrorReason.BAD_ROW, path, row=number)
        if len(row.values) > 2:  # which two are meant would be a guess
            raise SpectrumReadError(
                ReadErrorReason.TOO_MANY_COLUMNS, path, row=number, count=len(row.values)
            )
        if not all(map(math.isfinite, row.values)):
            raise SpectrumReadError(ReadErrorReason.BAD_ROW, path, row=number)
        marks |= row.marks
        if len(marks) > 1:  # as when "1,000" means a thousand beside "0.5"
            raise SpectrumReadError(ReadErrorReason.MIXED_DECIMAL_MARKS, path, row=number)
        x.append(row.values[0])
        y.append(row.values[1])
        rows.append(number)
    if not rows:
        reason = ReadErrorReason.ONE_COLUMN if one_column else ReadErrorReason.NO_NUMERIC_DATA
        raise SpectrumReadError(reason, path)
    # With no point anywhere, "350,5" may be one number with a decimal comma.
    if separator == "," and not marks:
        raise SpectrumReadError(ReadErrorReason.AMBIGUOUS_COMMA, path)
    return x, y, rows


def _is_footer(rest: list[tuple[int, str]], separator: str | None) -> bool:
    """Whether the data ended: rest starts with a line of text, and no point follows it.

    Instruments such as Cary write their method settings after the numbers. A line of
    text with data after it is a broken file, not a footer.
    """
    first = rest[0][1].strip()
    if not first or not first[0].isalpha() and first[0] not in "[#(":
        return False
    return not any(
        (row := _row(line, separator)) is not None and len(row.values) == 2
        for _, line in rest[1:]
    )


def _is_one_number(line: str) -> bool:
    return any(_row(line, separator) is not None for separator in _separators(line))


def _separators(line: str) -> Iterator[str | None]:
    """What might separate the numbers of this line, the likeliest first."""
    if "\t" in line:
        yield "\t"
    if ";" in line:
        yield ";"
    else:
        yield _SPACES
    if "," in line:
        yield ","


def _first_data_row(line: str, following: str | None) -> _Row | None:
    """The line as two or more numbers, or None if it is not that.

    following: the next line that is not empty, if there is one.
    """
    for separator in _separators(line):
        row = _row(line, separator)
        if row is not None and len(row.values) >= 2:
            if separator == "," and following is not None:
                alone = _row(line, _SPACES)  # "2,0" as one number with a decimal comma
                if alone is not None and len(alone.values) == 1 and not _is_pair(following, ","):
                    return None
            return row
    return None


def _is_pair(line: str, separator: str) -> bool:
    row = _row(line, separator)
    return row is not None and len(row.values) == 2


def _row(line: str, separator: str | None) -> _Row | None:
    """The numbers of a line separated like this, or None if not all of it is numbers."""
    fields = [_unquoted(field) for field in line.strip().split(separator)]
    while fields and not fields[-1]:  # a separator at the end, or empty columns
        fields.pop()
    values, marks = [], set()
    for field in fields:
        if POINT_NUMBER.fullmatch(field):
            marks.update("." if "." in field else "")
        elif separator != "," and COMMA_NUMBER.fullmatch(field):
            marks.add(",")
        else:
            return None
        values.append(float(field.replace(",", ".")))
    return _Row(separator, values, marks) if values else None


def _unquoted(field: str) -> str:
    field = field.strip()
    if len(field) >= 2 and field[0] == field[-1] == '"':
        return field[1:-1].strip()
    return field
