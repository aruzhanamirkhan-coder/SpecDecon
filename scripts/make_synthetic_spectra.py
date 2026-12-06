"""Write the made-up spectra the tests use, in PerkinElmer UV WinLab ASCII format.

The tests need spectra that behave like those a Lambda 35 gives for carbon dots
against air: a floor of about 0.05 A from the cuvette and water, a few broad bands, a
steep rise towards 200 nm, a small step at the lamp change (326 nm), noise that grows
with absorbance, and, at high concentration, the instrument's ceiling: readings that
level off near 4 A and a few lines that read exactly 10.

None of these numbers come from a measurement. The bands sit where carbon dots from
citric acid and urea are commonly reported to absorb, with made-up heights and widths.

What the tests rely on: A 0.01, 0.02 and 0.05 have a clear lamp step; A 0.1 and B 0.05
have none beyond the noise; A 0.2 is too noisy at 326 nm to tell; A 0.5 is saturated
there and has 12 lines that read exactly 10, A 0.2 two. The four bands (402, 338, 272
and 241 nm) are narrow enough to be told apart by their second derivative, as a fit of
four peaks and a series of spectra need.

Run it from the repository root; it rewrites tests/fixtures/perkinelmer:

    python scripts/make_synthetic_spectra.py

The output is the same on every run (fixed random seeds). If you change it, rerun the
tests and update the numbers they expect.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "perkinelmer"
EV_NM = 1239.84
WAVELENGTH = np.arange(800.0, 199.0, -1.0)  # nm, in the order the instrument writes
LAMP_CHANGE_NM = 326.0
FLOOR = 0.048  # A: cuvette and water against air
CEILING = 10.0  # what the instrument writes where no light is left


@dataclass(frozen=True)
class Sample:
    name: str
    concentration: float  # g/L; band heights below are per 0.01 g/L
    bands: tuple[tuple[float, float, float], ...]  # (centre nm, height A, sigma eV)
    lamp_step: float  # A: how much lower the short-wavelength side reads
    at_ceiling: tuple[int, ...]  # wavelengths (nm) whose lines read exactly 10
    seed: int
    time: str


BANDS_A = ((402.0, 0.150, 0.20), (338.0, 0.100, 0.22), (272.0, 0.170, 0.17), (241.0, 0.190, 0.20))
BANDS_B = ((402.0, 0.120, 0.20), (338.0, 0.070, 0.22), (272.0, 0.160, 0.17), (241.0, 0.200, 0.20))

SAMPLES = (
    Sample("Synthetic A 0.01 gl", 0.01, BANDS_A, 0.0012, (), 101, "10:02:11.00"),
    Sample("Synthetic A 0.02 gl", 0.02, BANDS_A, 0.0035, (), 107, "10:05:37.00"),
    Sample("Synthetic A 0.05 gl", 0.05, BANDS_A, 0.0045, (), 105, "10:09:02.00"),
    Sample("Synthetic A 0.1 gl", 0.1, BANDS_A, 0.0010, (), 110, "10:12:48.00"),
    Sample("Synthetic A 0.2 gl", 0.2, BANDS_A, 0.0060, (247, 256), 120, "10:16:20.00"),
    Sample(
        "Synthetic A 0.5 gl",
        0.5,
        BANDS_A,
        0.0080,
        (219, 226, 238, 244, 255, 262, 266, 273, 324, 351, 371, 378),
        150,
        "10:19:55.00",
    ),
    Sample("Synthetic B 0.05 gl", 0.05, BANDS_B, 0.0002, (), 205, "10:24:30.00"),
)


def true_absorbance(sample: Sample) -> np.ndarray:
    """What an ideal instrument would read: floor, scattering, bands and the UV edge."""
    energy = EV_NM / WAVELENGTH
    scale = sample.concentration / 0.01
    a = np.full_like(WAVELENGTH, FLOOR) + 0.0015 * (energy / 1.55) ** 2  # cuvette, water
    a += scale * 0.0004 * (energy / 1.55) ** 4  # scattering by the dots
    for centre_nm, height, sigma in sample.bands:
        a += scale * height * np.exp(-0.5 * ((energy - EV_NM / centre_nm) / sigma) ** 2)
    a += scale * 0.50 * np.exp(-0.5 * ((energy - 6.40) / 0.55) ** 2)  # the edge below 230 nm
    return a


def read(sample: Sample) -> np.ndarray:
    """What the instrument writes: noise grows with A, readings level off near 4 A."""
    rng = np.random.default_rng(sample.seed)
    true = true_absorbance(sample)
    noise = np.minimum(1e-4 * 10.0**true, 0.06)
    knee = 3.3
    levelled = np.where(true > knee, knee + 0.9 * (1 - np.exp(-(true - knee))), true)
    a = levelled + noise * rng.standard_normal(true.size)
    a[WAVELENGTH <= LAMP_CHANGE_NM] -= sample.lamp_step
    for nm in sample.at_ceiling:
        a[WAVELENGTH == nm] = CEILING
    return np.round(a, 6)


def number(value: float) -> str:
    return f"{value:.6f}".replace(".", ",")


def header(sample: Sample, absorbance: np.ndarray) -> list[str]:
    """The lines before #DATA, as UV WinLab 6 writes them for a Lambda 35 scan."""
    blank_or_zero = (
        "0 0 0 0 _ _ 0 0 0 0 0 _ _ _ 0 _ 0 326 0 _ 0 _ _ _ 0 0 0 _ 0 _ _ _ 0 _ _ 0 0 0 0 0 "
        "_ _ _ _ 0 0"
    ).split()
    return [
        "PE UV       SUBTECH     SPECTRUM    ASCII       PEDS        4.00        ",
        "   -1",
        sample.name,
        "26/01/15",
        sample.time,
        "26/01/15",
        sample.time,
        "Analyst",
        "",
        number(200.0),
        "1",
        "Lambda 35",
        "000S00000000",
        "PerkinElmer UV WinLab 6.0.4.0738 / Lambda35 1.27",
        "",
        "480",
        "2",
        "1",
        "0",
        "0",
        "Both on",
        "1",
        "1",
        "1",
        "None",
        *(" " if item == "_" else item for item in blank_or_zero),
        "",
        "",
        "0",
        "0",
        "#HDR",
        "-1",
        "-1",
        "#GR",
        "nm",
        "A",
        "1.0",
        "0.0",
        number(WAVELENGTH[0]),
        number(WAVELENGTH[1] - WAVELENGTH[0]),
        str(WAVELENGTH.size),
        "8",
        number(float(absorbance.max())),
        number(float(absorbance.min())),
    ]


def write(sample: Sample) -> Path:
    absorbance = read(sample)
    lines = header(sample, absorbance) + ["#DATA"]
    lines += [f"{number(wl)}\t{number(a)}" for wl, a in zip(WAVELENGTH, absorbance, strict=True)]
    path = OUT / sample.name
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))
    return path


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for each in SAMPLES:
        print(write(each))
