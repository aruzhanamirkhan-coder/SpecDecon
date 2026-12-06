"""Reader for PerkinElmer UV WinLab ASCII exports.

Layout: a first line starting with ``PE UV``, header lines, a ``#DATA`` marker, then
``wavelength<TAB>value`` pairs with decimal commas, usually in descending wavelength
order. The header has no field names: each value is identified by its position.
"""

import codecs
import math
import os
from datetime import datetime
from pathlib import Path

import numpy as np

from specdecon.core.errors import ReadErrorReason, SpectrumReadError
from specdecon.core.spectrum import Spectrum, SpectrumMetadata

_MAGIC = b"PE UV"

# 1-based header line numbers, as written by UV WinLab 6 for the Lambda 35.
_SAMPLE_NAME_LINE = 3
_DATE_LINE = 4  # YY/MM/DD
_TIME_LINE = 5
_ANALYST_LINE = 8
_INSTRUMENT_LINE = 12
_SERIAL_LINE = 13
_SOFTWARE_LINE = 14
_LAMP_CHANGE_LINE = 43

# Positions counted from the "#GR" line, which describes the data block.
_GR_X_UNIT = 1
_GR_Y_UNIT = 2
_GR_POINT_COUNT = 7


def read_perkinelmer(path: str | os.PathLike) -> Spectrum:
    """Read one export. Raises SpectrumReadError for anything it cannot read in full."""
    path = Path(path)
    lines = _text_lines(path)
    data_marker = _index_of(lines, "#DATA")
    if data_marker is None:
        raise SpectrumReadError(ReadErrorReason.NO_DATA_MARKER, path)
    header = lines[:data_marker]
    data_block = _data_block_description(header)
    _check_units(path, data_block)

    wavelength, absorbance = _data_rows(path, lines, first=data_marker + 1)
    _check_point_count(path, data_block, found=len(wavelength))

    order = np.argsort(wavelength)
    wavelength, absorbance = wavelength[order], absorbance[order]
    if wavelength[0] <= 0 or np.any(np.diff(wavelength) <= 0):
        raise SpectrumReadError(ReadErrorReason.INVALID_WAVELENGTHS, path)
    return Spectrum(wavelength, absorbance, _metadata(header, path.name, wavelength))


def is_perkinelmer(path: Path) -> bool:
    """Whether the file starts like an export. False for what cannot be read."""
    try:
        with path.open("rb") as file:
            start = file.read(len(codecs.BOM_UTF8) + len(_MAGIC))
    except OSError:
        return False
    return start.removeprefix(codecs.BOM_UTF8).startswith(_MAGIC)


def _text_lines(path: Path) -> list[str]:
    try:
        content = path.read_bytes()
    except OSError as error:
        raise SpectrumReadError(
            ReadErrorReason.CANNOT_OPEN, path, system_message=error.strerror or str(error)
        ) from error
    content = content.removeprefix(codecs.BOM_UTF8)
    if not content.startswith(_MAGIC):
        raise SpectrumReadError(ReadErrorReason.NOT_PERKINELMER, path)
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        # Russian-language Windows writes sample names in cp1251.
        text = content.decode("cp1251", errors="replace")
    return text.splitlines()


def _index_of(lines: list[str], marker: str) -> int | None:
    return next((i for i, line in enumerate(lines) if line.strip() == marker), None)


def _data_rows(path: Path, lines: list[str], first: int) -> tuple[np.ndarray, np.ndarray]:
    rows = []
    for number, line in enumerate(lines[first:], start=first + 1):  # 1-based
        if not line.strip():
            continue
        try:
            x, y = (_number(field) for field in line.split("\t"))
        except ValueError:
            raise SpectrumReadError(ReadErrorReason.BAD_DATA_LINE, path, line=number) from None
        if not (math.isfinite(x) and math.isfinite(y)):
            raise SpectrumReadError(ReadErrorReason.BAD_DATA_LINE, path, line=number)
        rows.append((x, y))
    if not rows:
        raise SpectrumReadError(ReadErrorReason.NO_DATA, path)
    wavelength, absorbance = np.array(rows).T
    return wavelength, absorbance


def _data_block_description(header: list[str]) -> dict[int, str]:
    """The lines after "#GR", keyed by their distance from it. Empty if there is none."""
    start = _index_of(header, "#GR")
    if start is None:
        return {}
    return {offset: line.strip() for offset, line in enumerate(header[start:])}


def _check_units(path: Path, data_block: dict[int, str]) -> None:
    x_unit = data_block.get(_GR_X_UNIT, "nm")
    y_unit = data_block.get(_GR_Y_UNIT, "A")
    if x_unit.lower() != "nm" or y_unit != "A":
        raise SpectrumReadError(
            ReadErrorReason.UNSUPPORTED_UNITS, path, x_unit=x_unit, y_unit=y_unit
        )


def _check_point_count(path: Path, data_block: dict[int, str], found: int) -> None:
    declared = data_block.get(_GR_POINT_COUNT, "")
    if declared.isdecimal() and int(declared) != found:
        raise SpectrumReadError(
            ReadErrorReason.INCOMPLETE_DATA, path, expected=int(declared), found=found
        )


def _metadata(header: list[str], file_name: str, wavelength: np.ndarray) -> SpectrumMetadata:
    def line(number: int) -> str:
        return header[number - 1].strip() if number <= len(header) else ""

    return SpectrumMetadata(
        file_name=file_name,
        sample_name=line(_SAMPLE_NAME_LINE),
        measured_at=_timestamp(line(_DATE_LINE), line(_TIME_LINE)),
        analyst=line(_ANALYST_LINE),
        instrument=line(_INSTRUMENT_LINE),
        instrument_serial=line(_SERIAL_LINE),
        software=line(_SOFTWARE_LINE),
        lamp_change_nm=_lamp_change(line(_LAMP_CHANGE_LINE), wavelength),
    )


def _timestamp(date: str, time: str) -> datetime | None:
    try:
        return datetime.strptime(f"{date} {time}", "%y/%m/%d %H:%M:%S.%f")
    except ValueError:
        return None


def _lamp_change(text: str, wavelength: np.ndarray) -> float | None:
    try:
        value = _number(text)
    except ValueError:
        return None
    # A value outside the measured range is not a lamp change in this spectrum.
    return value if wavelength[0] <= value <= wavelength[-1] else None


def _number(text: str) -> float:
    return float(text.strip().replace(",", "."))
