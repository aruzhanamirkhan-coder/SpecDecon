"""One module per file format. read_spectrum() chooses the reader of a file."""

import os
from pathlib import Path

from specdecon.core.readers.excel import read_xlsx
from specdecon.core.readers.perkinelmer import is_perkinelmer, read_perkinelmer
from specdecon.core.readers.text import read_text
from specdecon.core.spectrum import EXCEL_SUFFIX, TEXT_SUFFIXES, Spectrum
from specdecon.core.units import AxisUnit


def read_spectrum(path: str | os.PathLike, x_unit: AxisUnit | None = None) -> Spectrum:
    """Read a spectrum file. Raises SpectrumReadError for anything it cannot read in full.

    x_unit says what the x column of a text or Excel file holds. None stands for
    wavelength in nm; values that look like energies or wavenumbers are then refused
    with X_UNIT_UNCLEAR, and the file must be read again with the unit. A PerkinElmer export
    states its unit itself.

    A PerkinElmer export is recognised by its first line, whatever its name: real ones
    often have no extension, or dots that are part of the name. Any other file is read
    as its extension says. What has neither is refused by the PerkinElmer reader.
    """
    path = Path(path)
    if not is_perkinelmer(path):
        suffix = path.suffix.lower()
        if suffix == EXCEL_SUFFIX:
            return read_xlsx(path, x_unit)
        if suffix in TEXT_SUFFIXES:
            return read_text(path, x_unit)
    return read_perkinelmer(path)
