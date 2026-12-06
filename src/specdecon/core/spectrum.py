"""The common spectrum object every file reader returns."""

from dataclasses import dataclass
from datetime import datetime

import numpy as np

# The file name endings of the generic formats; readers/ chooses its reader by them.
# PerkinElmer exports are recognised by their first line instead.
TEXT_SUFFIXES = (".txt", ".csv", ".dat", ".asc", ".tsv", ".prn", ".xy")
EXCEL_SUFFIX = ".xlsx"


@dataclass(frozen=True)
class SpectrumMetadata:
    """What the file header says about the measurement. Missing text fields are ""."""

    file_name: str
    sample_name: str = ""
    measured_at: datetime | None = None
    analyst: str = ""
    instrument: str = ""
    instrument_serial: str = ""
    software: str = ""
    lamp_change_nm: float | None = None
    # Set for a workbook with several sheets: the one that was read, its first.
    sheet_name: str = ""
    sheet_count: int | None = None

    @property
    def display_name(self) -> str:
        """The file name without its extension, if it is that of a spectrum format.

        Other dots, as in "Synthetic A 0.1 gl", are part of the name.
        """
        stem, dot, ending = self.file_name.rpartition(".")
        if stem and dot + ending.lower() in (*TEXT_SUFFIXES, EXCEL_SUFFIX):
            return stem
        return self.file_name


@dataclass(frozen=True, eq=False)
class Spectrum:
    """One measured spectrum. Raw data: the arrays are read-only and never modified."""

    wavelength_nm: np.ndarray  # strictly ascending
    absorbance: np.ndarray  # same order as wavelength_nm
    metadata: SpectrumMetadata

    def __post_init__(self) -> None:
        for name in ("wavelength_nm", "absorbance"):
            array = np.array(getattr(self, name), dtype=float)  # private copy
            array.flags.writeable = False
            object.__setattr__(self, name, array)
