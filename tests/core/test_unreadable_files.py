"""A file that cannot be read raises SpectrumReadError and leaves the session untouched.

Broken files are made here from an export of tests/fixtures, never committed as fixtures.
"""

import pytest

from specdecon.core import AnalysisSession, ReadErrorReason, SpectrumReadError


@pytest.fixture
def export_bytes(perkinelmer_file) -> bytes:
    return perkinelmer_file("Synthetic A 0.01 gl").read_bytes()


def load_error(path) -> SpectrumReadError:
    with pytest.raises(SpectrumReadError) as caught:
        AnalysisSession().load(path)
    return caught.value


def write(tmp_path, content: bytes):
    path = tmp_path / "broken file"
    path.write_bytes(content)
    return path


def test_missing_file(tmp_path):
    error = load_error(tmp_path / "does not exist")

    assert error.reason is ReadErrorReason.CANNOT_OPEN
    assert "does not exist" in str(error)


def test_folder_instead_of_a_file(tmp_path):
    assert load_error(tmp_path).reason is ReadErrorReason.CANNOT_OPEN


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"Shopping list\r\nmilk\r\n",
        b"wavelength,absorbance\n200,0.5\n201,0.4\n",
        b"#DATA\n200,000000\t0,5\n",
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x01\x02\xff",
    ],
    ids=["empty", "text", "csv", "data-without-header", "binary"],
)
def test_unrelated_file(tmp_path, content):
    assert load_error(write(tmp_path, content)).reason is ReadErrorReason.NOT_PERKINELMER


def test_header_without_data_section(tmp_path, export_bytes):
    header_only = export_bytes.split(b"#DATA")[0]

    assert load_error(write(tmp_path, header_only)).reason is ReadErrorReason.NO_DATA_MARKER


def test_data_section_with_no_rows(tmp_path, export_bytes):
    no_rows = export_bytes.split(b"#DATA")[0] + b"#DATA\r\n"

    assert load_error(write(tmp_path, no_rows)).reason is ReadErrorReason.NO_DATA


@pytest.mark.parametrize(
    "bad_row",
    [b"799,000000\tabc", b"799,000000", b"799,000000\t0,1\t0,2", b"799,000000\tnan"],
    ids=["not-a-number", "one-column", "three-columns", "not-finite"],
)
def test_damaged_data_row_is_reported_by_line_number(tmp_path, export_bytes, bad_row):
    damaged = export_bytes.replace(b"799,000000\t0,049677", bad_row)

    error = load_error(write(tmp_path, damaged))

    assert error.reason is ReadErrorReason.BAD_DATA_LINE
    # "#DATA" is line 90 of the file, so the second data row is line 92.
    assert error.details["line"] == 92


def test_cut_off_file_is_not_silently_loaded_with_fewer_points(tmp_path, export_bytes):
    first_rows_only = b"\r\n".join(export_bytes.split(b"\r\n")[:190]) + b"\r\n"

    error = load_error(write(tmp_path, first_rows_only))

    assert error.reason is ReadErrorReason.INCOMPLETE_DATA
    assert error.details == {"expected": 601, "found": 100}


def test_transmittance_export_is_not_mistaken_for_absorbance(tmp_path, export_bytes):
    transmittance = export_bytes.replace(b"\r\nnm\r\nA\r\n", b"\r\nnm\r\n%T\r\n")

    error = load_error(write(tmp_path, transmittance))

    assert error.reason is ReadErrorReason.UNSUPPORTED_UNITS
    assert error.details == {"x_unit": "nm", "y_unit": "%T"}


@pytest.mark.parametrize(
    "bad_wavelength", [b"800,000000", b"0,000000", b"-5,000000"], ids=["repeated", "zero", "negative"]
)
def test_impossible_wavelengths(tmp_path, export_bytes, bad_wavelength):
    damaged = export_bytes.replace(b"799,000000\t", bad_wavelength + b"\t")

    assert load_error(write(tmp_path, damaged)).reason is ReadErrorReason.INVALID_WAVELENGTHS


def test_a_failed_load_keeps_the_open_spectrum(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    spectrum = session.load(perkinelmer_file("Synthetic A 0.01 gl"))

    with pytest.raises(SpectrumReadError):
        session.load(write(tmp_path, b"not a spectrum"))

    assert session.spectrum is spectrum


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1251"])
def test_russian_sample_name_and_unix_line_endings_still_load(tmp_path, export_bytes, encoding):
    text = export_bytes.decode("ascii").replace("\r\n", "\n")
    text = text.replace("Synthetic A 0.01 gl", "Углеродные точки A")

    spectrum = AnalysisSession().load(write(tmp_path, text.encode(encoding)))

    assert spectrum.metadata.sample_name == "Углеродные точки A"
    assert len(spectrum.wavelength_nm) == 601
