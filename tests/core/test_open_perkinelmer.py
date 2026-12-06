"""Opening PerkinElmer UV WinLab ASCII files through the analysis session."""

from datetime import datetime

import pytest

from specdecon.core import AnalysisSession


def test_the_file_gives_601_points_from_200_to_800_nm(perkinelmer_file):
    session = AnalysisSession()

    spectrum = session.load(perkinelmer_file("Synthetic A 0.01 gl"))

    assert session.spectrum is spectrum
    assert len(spectrum.wavelength_nm) == len(spectrum.absorbance) == 601
    # The file runs 800 -> 200 nm; the session always keeps wavelength ascending.
    assert spectrum.wavelength_nm[0] == 200.0
    assert spectrum.wavelength_nm[-1] == 800.0
    assert (spectrum.wavelength_nm[1:] > spectrum.wavelength_nm[:-1]).all()


def test_decimal_commas_are_parsed_and_stay_paired_with_their_wavelength(perkinelmer_file):
    session = AnalysisSession()

    spectrum = session.load(perkinelmer_file("Synthetic A 0.01 gl"))

    # Literal values read from the file's own data lines.
    absorbance_at = dict(zip(spectrum.wavelength_nm.tolist(), spectrum.absorbance.tolist()))
    assert absorbance_at[800.0] == 0.049811
    assert absorbance_at[799.0] == 0.049677
    assert absorbance_at[200.0] == 0.641245


def test_header_metadata_includes_sample_name_and_lamp_change(perkinelmer_file):
    session = AnalysisSession()

    metadata = session.load(perkinelmer_file("Synthetic A 0.01 gl")).metadata

    assert metadata.sample_name == "Synthetic A 0.01 gl"
    assert metadata.lamp_change_nm == 326.0
    assert metadata.measured_at == datetime(2026, 1, 15, 10, 2, 11)
    assert metadata.analyst == "Analyst"
    assert metadata.instrument == "Lambda 35"
    assert metadata.instrument_serial == "000S00000000"
    assert metadata.software == "PerkinElmer UV WinLab 6.0.4.0738 / Lambda35 1.27"
    assert metadata.file_name == "Synthetic A 0.01 gl"


@pytest.mark.parametrize("concentration", ["0.01", "0.05", "0.1", "0.5"])
def test_every_committed_file_loads(perkinelmer_file, concentration):
    session = AnalysisSession()

    spectrum = session.load(perkinelmer_file(f"Synthetic A {concentration} gl"))

    assert len(spectrum.wavelength_nm) == 601
    assert (spectrum.wavelength_nm[0], spectrum.wavelength_nm[-1]) == (200.0, 800.0)
    assert spectrum.metadata.sample_name == f"Synthetic A {concentration} gl"
    assert spectrum.metadata.lamp_change_nm == 326.0


def test_saturated_file_keeps_its_plateau_at_the_instrument_limit(perkinelmer_file):
    session = AnalysisSession()

    spectrum = session.load(perkinelmer_file("Synthetic A 0.5 gl"))

    # 12 lines of this file read exactly 10,000000; nothing is clipped or dropped.
    assert (spectrum.absorbance == 10.0).sum() == 12


def test_raw_data_cannot_be_modified(perkinelmer_file):
    spectrum = AnalysisSession().load(perkinelmer_file("Synthetic A 0.01 gl"))

    with pytest.raises(ValueError):
        spectrum.absorbance[0] = 0.0


@pytest.mark.parametrize(
    ("file_name", "display_name"),
    [
        ("Synthetic A 0.1 gl", "Synthetic A 0.1 gl"),  # these dots are part of the name
        ("sample 0.1 gl.asc", "sample 0.1 gl"),
        ("SAMPLE.ASC", "SAMPLE"),
    ],
)
def test_the_display_name_is_the_file_name_without_its_extension(
    perkinelmer_file, tmp_path, file_name, display_name
):
    path = tmp_path / file_name
    path.write_bytes(perkinelmer_file("Synthetic A 0.1 gl").read_bytes())

    spectrum = AnalysisSession().load(path)

    assert spectrum.metadata.display_name == display_name
