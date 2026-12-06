"""What the generic formats (text, Excel) share: two columns of numbers made a spectrum.

Such files have no header that SpecDecon understands, so the only things known about the
measurement are the names. Nothing else is made up.
"""

import re
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from specdecon.core.errors import ReadErrorReason, SpectrumReadError
from specdecon.core.labels import format_setting
from specdecon.core.spectrum import Spectrum, SpectrumMetadata
from specdecon.core.units import BUILT_IN_SCALES, AxisUnit

# A number as text, with a decimal point or a decimal comma.
POINT_NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")
COMMA_NUMBER = re.compile(r"[+-]?\d+,\d+([eE][+-]?\d+)?")  # digits on both sides

# Fewer are not a spectrum: more likely a table of something else.
MIN_POINTS = 10
# If every x lies between a pair of these, they may well not be wavelengths in nm: they
# may be photon energies in eV, or wavenumbers in cm⁻¹ (UV-Vis: about 12 500 to 53 000).
_MAY_BE = {AxisUnit.EV: (0.5, 10.0), AxisUnit.CM1: (1000.0, 100_000.0)}


def spectrum_from_columns(
    path: Path,
    x: Sequence[float],
    y: Sequence[float],
    rows: Sequence[int],
    x_unit: AxisUnit | None,
    sheet_name: str = "",
    sheet_count: int | None = None,
) -> Spectrum:
    """The spectrum of two columns of finite numbers, x ascending or descending.

    rows: where in the file each point stands, counted from 1, for error messages.
    x_unit: what x is, one of the built-in units. None stands for wavelength in nm,
    except that values which look like energies or wavenumbers are then refused
    (X_UNIT_UNCLEAR): the unit is never guessed.
    sheet_name, sheet_count: see SpectrumMetadata.
    """
    x, absorbance = np.array(x, dtype=float), np.array(y, dtype=float)
    _check_x(path, x, rows)
    wavelength = _wavelength_nm(path, x, x_unit)
    order = np.argsort(wavelength)
    wavelength, absorbance = wavelength[order], absorbance[order]
    # Numbers far beyond any real ones may not survive the conversion.
    if not (np.isfinite(wavelength).all() and np.all(np.diff(wavelength) > 0)):
        raise SpectrumReadError(ReadErrorReason.INVALID_WAVELENGTHS, path)
    name = SpectrumMetadata(file_name=path.name).display_name
    metadata = SpectrumMetadata(
        file_name=path.name, sample_name=name, sheet_name=sheet_name, sheet_count=sheet_count
    )
    return Spectrum(wavelength, absorbance, metadata)


def is_number_text(value: object) -> bool:
    """Whether a value is a text that reads as a number, with either decimal mark."""
    if not isinstance(value, str):
        return False
    text = value.strip()
    return bool(POINT_NUMBER.fullmatch(text) or COMMA_NUMBER.fullmatch(text))


def _wavelength_nm(path: Path, x: np.ndarray, x_unit: AxisUnit | None) -> np.ndarray:
    if x_unit is None:
        low, high = x.min(), x.max()
        for unit, (least, most) in _MAY_BE.items():
            if least <= low and high <= most:
                raise SpectrumReadError(
                    ReadErrorReason.X_UNIT_UNCLEAR,
                    path,
                    low=format_setting(low),
                    high=format_setting(high),
                    looks_like=unit.value,
                )
        return x
    unit = AxisUnit(x_unit)
    if unit not in BUILT_IN_SCALES:
        raise ValueError("the x values of a file are in nm, eV or cm⁻¹")
    with np.errstate(over="ignore"):
        return BUILT_IN_SCALES[unit].to_nm(x)


def _check_x(path: Path, x: np.ndarray, rows: Sequence[int]) -> None:
    """x must be above zero and go one way only: it is never sorted into shape."""
    if len(x) < MIN_POINTS:
        raise SpectrumReadError(
            ReadErrorReason.TOO_FEW_POINTS, path, found=len(x), needed=MIN_POINTS
        )
    if np.any(x <= 0):
        raise SpectrumReadError(
            ReadErrorReason.X_NOT_POSITIVE, path, row=rows[int(np.argmax(x <= 0))]
        )
    steps = np.sign(np.diff(x))
    if np.any(steps == 0):
        index = int(np.argmax(steps == 0)) + 1
        raise SpectrumReadError(
            ReadErrorReason.X_DUPLICATED, path, row=rows[index], x=format_setting(x[index])
        )
    # The way most steps go is the file's; the first step the other way is the fault.
    against = steps != (1 if steps.sum() >= 0 else -1)
    if np.any(against):
        raise SpectrumReadError(
            ReadErrorReason.X_NOT_MONOTONIC, path, row=rows[int(np.argmax(against)) + 1]
        )
