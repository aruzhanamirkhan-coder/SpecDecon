"""Opening two-column text spectra through the analysis session.

The files are made in the tests, mostly by converting a PerkinElmer export of tests/fixtures.
"""

import numpy as np
import pytest

from specdecon.core import AnalysisSession, AxisUnit, ReadErrorReason, SpectrumReadError

SPECTRUM = "Synthetic A 0.1 gl"


def spectrum_rows(path) -> list[tuple[str, str]]:
    """The (wavelength, absorbance) texts of a PerkinElmer export, with point decimals.

    Read here, not by the program, so that it is an independent source of the values.
    """
    data = path.read_text(encoding="ascii").split("#DATA")[1].split()
    values = [text.replace(",", ".") for text in data]
    return list(zip(values[0::2], values[1::2], strict=True))


def write(tmp_path, content: str | bytes, name="spectrum.csv"):
    path = tmp_path / name
    path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return path


def same_data(first, second) -> bool:
    """Bit for bit, not approximately."""
    return (
        first.wavelength_nm.tobytes() == second.wavelength_nm.tobytes()
        and first.absorbance.tobytes() == second.absorbance.tobytes()
    )


def test_a_spectrum_as_csv_gives_exactly_the_same_data(tmp_path, perkinelmer_file):
    rows = spectrum_rows(perkinelmer_file(SPECTRUM))
    csv = "".join(f"{x},{y}\r\n" for x, y in rows)
    original = AnalysisSession().load(perkinelmer_file(SPECTRUM))

    spectrum = AnalysisSession().load(write(tmp_path, csv))

    assert len(spectrum.wavelength_nm) == 601
    assert same_data(spectrum, original)


def test_a_text_file_has_its_names_and_no_other_header_information(tmp_path, perkinelmer_file):
    csv = "".join(f"{x},{y}\n" for x, y in spectrum_rows(perkinelmer_file(SPECTRUM)))

    metadata = AnalysisSession().load(write(tmp_path, csv, "sample 0.1 gl.csv")).metadata

    assert metadata.file_name == "sample 0.1 gl.csv"
    assert metadata.sample_name == metadata.display_name == "sample 0.1 gl"
    assert metadata.measured_at is None and metadata.lamp_change_nm is None
    assert (metadata.analyst, metadata.instrument, metadata.instrument_serial) == ("", "", "")
    assert metadata.software == ""


# Every separator and decimal mark

# Written out by hand: what each file below must give, in ascending wavelength.
WAVELENGTHS = [350.5, 351.0, 351.5, 352.0, 352.5, 353.0, 353.5, 354.0, 354.5, 355.0, 355.5]
ABSORBANCES = [0.123, 0.25, -0.004, 1.5, 10.0, 0.0, 0.7, 0.0012, 2.0, 0.5, 0.321]
TEXTS = [
    ("350.5", "0.123"),
    ("351.0", "0.25"),
    ("351.5", "-0.004"),
    ("352.0", "1.5"),
    ("352.5", "10.0"),
    ("353.0", "0"),
    ("353.5", "+0.7"),
    ("354.0", "1.2E-3"),
    ("354.5", "2."),
    ("355.0", ".5"),
    ("355.5", "3.21e-01"),
]
SEPARATORS = {
    "tab": "\t",
    "semicolon": ";",
    "semicolon-space": "; ",
    "comma": ",",
    "comma-space": ", ",
    "space": " ",
    "spaces": "    ",
    "space-tab": " \t",
}
COMBINATIONS = [
    pytest.param(separator, mark, id=f"{name}-{'point' if mark == '.' else 'comma'}")
    for name, separator in SEPARATORS.items()
    for mark in ".,"
    if not (mark == "," and separator.startswith(","))  # a comma cannot be both
]


def table(separator, mark, texts=TEXTS, end="\n"):
    lines = []
    for x, y in texts:
        if mark == ",":
            # "2." and ".5" have no comma form: a decimal comma stands between digits.
            y = {"2.": "2.0", ".5": "0.5"}.get(y, y)
        lines.append(f"{x}{separator}{y}".replace(".", mark))
    return end.join(lines) + end


def assert_the_table(spectrum):
    assert spectrum.wavelength_nm.tolist() == WAVELENGTHS
    assert spectrum.absorbance.tolist() == ABSORBANCES


@pytest.mark.parametrize(("separator", "mark"), COMBINATIONS)
@pytest.mark.parametrize("descending", [False, True], ids=["ascending", "descending"])
def test_every_separator_and_decimal_mark_in_either_order(tmp_path, separator, mark, descending):
    texts = TEXTS[::-1] if descending else TEXTS

    spectrum = AnalysisSession().load(write(tmp_path, table(separator, mark, texts)))

    assert_the_table(spectrum)


@pytest.mark.parametrize(
    "name",
    ["a.txt", "a.csv", "a.dat", "a.asc", "a.tsv", "a.prn", "a.xy", "UPPER.CSV"],
)
def test_the_text_endings(tmp_path, name):
    spectrum = AnalysisSession().load(write(tmp_path, table("\t", "."), name))

    assert_the_table(spectrum)
    assert spectrum.metadata.display_name == name.rsplit(".", 1)[0]


@pytest.mark.parametrize(
    "header",
    [
        "Wavelength,Absorbance\n",
        "wavelength; A\n\n",
        '"Wavelength (nm)"\t"Abs"\n',
        # Lines with numbers in them that are not two numbers alone.
        "Sample 7\n2026-12-01 10:15\n601\nScan from 200 to 800 nm, step 0,5\nnm\tA\n\n",
        "Углеродные точки; серия A\nДлина волны;Поглощение\n",
    ],
)
@pytest.mark.parametrize("separator", ["\t", ";", " "])
def test_header_lines_are_skipped_until_the_numbers_start(tmp_path, header, separator):
    spectrum = AnalysisSession().load(write(tmp_path, header + table(separator, ",")))

    assert_the_table(spectrum)


@pytest.mark.parametrize(
    "content",
    [
        table(",", ".", end="\r\n"),  # Windows line endings
        table(",", ".", end="\r"),
        table(",", ".").rstrip("\n"),  # no end of line at the end
        table(",", ".").replace("\n", "\n\n"),  # empty lines
        table(",", ".") + "\n\n",
        table(";", ",").replace("\n", ";\n"),  # a separator at the end of every line
        table(",", ".").replace("\n", ",,\n"),  # empty columns, as spreadsheets write them
        "".join(f'"{x}","{y}"\n' for x, y in TEXTS),  # every value in quotes
        "".join(f"   {x}   {y}  \n" for x, y in TEXTS),  # aligned in columns
        "".join(f"{x}\t\t{y}\n" for x, y in TEXTS),  # aligned with tabs
    ],
)
def test_other_ways_of_writing_the_same_table(tmp_path, content):
    spectrum = AnalysisSession().load(write(tmp_path, content))

    assert_the_table(spectrum)


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "cp1251"])
def test_other_encodings(tmp_path, encoding):
    content = ("Длина волны\tA\n" + table("\t", ",")).encode(encoding)

    spectrum = AnalysisSession().load(write(tmp_path, content))

    assert_the_table(spectrum)


@pytest.mark.parametrize(
    "header",
    ["Slit width\n2,0\nnm\n", "2,0\n\n", "Resolution\n0,5\n"],
    ids=["before-text", "right-before-the-data", "last-header-line"],
)
@pytest.mark.parametrize("separator", ["\t", ";", " "])
def test_a_lone_number_with_a_decimal_comma_in_the_header_is_not_taken_for_data(
    tmp_path, header, separator
):
    # "2,0" alone could be the comma-separated pair 2 and 0, but the next line is not one.
    spectrum = AnalysisSession().load(write(tmp_path, header + table(separator, ",")))

    assert_the_table(spectrum)


def test_a_first_comma_separated_row_with_whole_numbers_is_data(tmp_path):
    content = "nm,A\n350,1\n" + "".join(f"{x},0.5\n" for x in range(351, 361))

    spectrum = AnalysisSession().load(write(tmp_path, content))

    assert spectrum.wavelength_nm.tolist() == list(range(350, 361))
    assert spectrum.absorbance[0] == 1.0


# The tricky cases of the ticket, each line as it stands in a file of its own.


@pytest.mark.parametrize(
    "line",
    [
        "{x},5;0,123",  # semicolon separator, decimal commas
        "{x}.5,0.123",  # comma separator, decimal points
        "{x},5\t0,123",  # tab separator, decimal commas
        "{x},5 0,123",  # space separator, decimal commas
        "{x}.5;0.123",
        "{x},5 ; 0,123",
        "{x}.5 , 0.123",
        "{x}.5,\t0.123",
    ],
)
def test_the_comma_is_a_decimal_mark_only_where_it_does_not_separate(tmp_path, line):
    content = "".join(line.format(x=x) + "\n" for x in range(350, 361))

    spectrum = AnalysisSession().load(write(tmp_path, content))

    assert spectrum.wavelength_nm.tolist() == [x + 0.5 for x in range(350, 361)]
    assert spectrum.absorbance.tolist() == [0.123] * 11


def test_whole_wavelengths_beside_decimal_points_are_read_with_the_comma_separating(tmp_path):
    content = "".join(f"{x},0.{x}\n" for x in range(350, 361))

    spectrum = AnalysisSession().load(write(tmp_path, content))

    assert spectrum.wavelength_nm.tolist() == list(range(350, 361))
    assert spectrum.absorbance[0] == 0.35


# What cannot be read, and why


def points(count=11, start=350, row="{x},0.{x}"):
    return "".join(row.format(x=x) + "\n" for x in range(start, start + count))


def read_error(tmp_path, content, name="spectrum.csv") -> SpectrumReadError:
    with pytest.raises(SpectrumReadError) as caught:
        AnalysisSession().load(write(tmp_path, content, name))
    return caught.value


@pytest.mark.parametrize(
    "content",
    [
        "",
        "\n\n",
        "not a spectrum",
        "wavelength,absorbance\n",
        "a,b\nc,d\n",
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x01\x02\xff",
    ],
    ids=["empty", "blank", "prose", "header-only", "letters", "binary"],
)
def test_a_file_without_numbers(tmp_path, content):
    assert read_error(tmp_path, content).reason is ReadErrorReason.NO_NUMERIC_DATA


@pytest.mark.parametrize("content", ["Absorbance\n0.1\n0.2\n0.3\n", points(row="{x}")])
def test_a_file_with_one_column(tmp_path, content):
    assert read_error(tmp_path, content).reason is ReadErrorReason.ONE_COLUMN


@pytest.mark.parametrize(
    "row", ["{x},5", "0,{x}"], ids=["one-column-of-decimal-commas", "small-values"]
)
def test_commas_that_could_be_either_are_not_guessed(tmp_path, row):
    # 350,5 might be the number 350.5, or the pair 350 and 5.
    error = read_error(tmp_path, points(row=row))

    assert error.reason is ReadErrorReason.AMBIGUOUS_COMMA


@pytest.mark.parametrize(
    "row", ["{x}\t0.1\t0.2", "1,{x}.5,0.1", "{x},5,0,123", "{x} 1 000,5"]
)
def test_more_than_two_columns_are_refused_not_cut(tmp_path, row):
    error = read_error(tmp_path, "header\n" + points(row=row))

    assert error.reason is ReadErrorReason.TOO_MANY_COLUMNS
    assert error.details["row"] == 2
    assert error.details["count"] >= 3


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        ("353,abc", ReadErrorReason.BAD_ROW),
        ("353", ReadErrorReason.BAD_ROW),
        ("353,", ReadErrorReason.BAD_ROW),
        (",0.5", ReadErrorReason.BAD_ROW),
        ("353,nan", ReadErrorReason.BAD_ROW),
        ("353,1e999", ReadErrorReason.BAD_ROW),
        ("353;0.5", ReadErrorReason.BAD_ROW),  # not the separator of the other lines
        ("[Comments]", ReadErrorReason.BAD_ROW),  # nor is text after the data skipped
        ("353,0.5,0.6", ReadErrorReason.TOO_MANY_COLUMNS),
    ],
)
def test_a_line_that_is_wrong_after_the_data_started_is_named(tmp_path, bad, reason):
    lines = points(row="{x}.0,0.{x}").splitlines()
    lines[3] = bad

    error = read_error(tmp_path, "nm,A\n" + "\n".join(lines))

    assert error.reason is reason
    assert error.details["row"] == 5  # 1-based, the header line counted


def test_points_and_commas_as_decimal_marks_in_one_file_are_refused(tmp_path):
    # As when "1,000" is a thousand: reading it as 1.0 would be silently wrong.
    content = points(row="{x}.0\t0.{x}") + "361,0\t0.5\n"

    error = read_error(tmp_path, content)

    assert error.reason is ReadErrorReason.MIXED_DECIMAL_MARKS
    assert error.details["row"] == 12


@pytest.mark.parametrize("descending", [False, True], ids=["ascending", "descending"])
def test_a_repeated_x_is_named(tmp_path, descending):
    lines = points().splitlines()
    lines.insert(5, lines[4])
    if descending:
        lines.reverse()

    error = read_error(tmp_path, "\n".join(lines))

    assert error.reason is ReadErrorReason.X_DUPLICATED
    assert error.details == {"x": "354", "row": 8 if descending else 6}


@pytest.mark.parametrize(
    ("descending", "index", "value"),
    [
        (False, 0, 399),
        (False, 5, 399),
        (False, 10, 300),
        (True, 0, 300),
        (True, 5, 300),
        (True, 10, 399),
    ],
)
def test_x_that_goes_back_and_forth_is_refused_where_it_turns(tmp_path, descending, index, value):
    lines = points(row="{x}.0,0.{x}").splitlines()
    if descending:
        lines.reverse()
    lines[index] = f"{value}.0,0.5"

    error = read_error(tmp_path, "\n".join(lines))

    assert error.reason is ReadErrorReason.X_NOT_MONOTONIC
    # The line that stands out, or the one after it, 1-based.
    assert error.details["row"] - (index + 1) in (0, 1)


def test_two_scans_in_one_file_are_not_merged(tmp_path):
    error = read_error(tmp_path, points() + points())

    assert error.reason is ReadErrorReason.X_NOT_MONOTONIC
    assert error.details["row"] == 12


@pytest.mark.parametrize("start", [0, -5])
def test_x_must_be_above_zero(tmp_path, start):
    error = read_error(tmp_path, points(start=start, row="{x}.0,0.5"))

    assert error.reason is ReadErrorReason.X_NOT_POSITIVE
    assert error.details["row"] == 1


@pytest.mark.parametrize("count", [1, 2, 9])
def test_too_few_points(tmp_path, count):
    error = read_error(tmp_path, points(count))

    assert error.reason is ReadErrorReason.TOO_FEW_POINTS
    assert error.details == {"found": count, "needed": 10}


def test_ten_points_are_enough(tmp_path):
    spectrum = AnalysisSession().load(write(tmp_path, points(10)))

    assert len(spectrum.wavelength_nm) == 10


def test_a_missing_text_file(tmp_path):
    with pytest.raises(SpectrumReadError) as caught:
        AnalysisSession().load(tmp_path / "missing.csv")

    assert caught.value.reason is ReadErrorReason.CANNOT_OPEN


def test_a_folder_named_like_a_text_file(tmp_path):
    (tmp_path / "folder.csv").mkdir()

    with pytest.raises(SpectrumReadError) as caught:
        AnalysisSession().load(tmp_path / "folder.csv")

    assert caught.value.reason is ReadErrorReason.CANNOT_OPEN


def test_a_perkinelmer_export_is_one_whatever_its_name(tmp_path, perkinelmer_file):
    copy = write(tmp_path, perkinelmer_file(SPECTRUM).read_bytes(), "export.csv")

    spectrum = AnalysisSession().load(copy)

    assert spectrum.metadata.instrument == "Lambda 35"
    assert same_data(spectrum, AnalysisSession().load(perkinelmer_file(SPECTRUM)))


def test_a_file_that_cannot_be_read_keeps_the_work(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    spectrum = session.load(perkinelmer_file(SPECTRUM))
    session.add_peak(3.0, 0.5)
    before = session.project_data()

    with pytest.raises(SpectrumReadError):
        session.load(write(tmp_path, points(3)))

    assert session.spectrum is spectrum
    assert session.project_data() == before
    assert session.undo_action is not None and session.has_unsaved_changes


# The unit of x


def energies(first=1.5, count=21, step=0.2):
    return "".join(f"{first + index * step:.2f},{index / 100}\n" for index in range(count))


def test_x_is_wavelength_in_nm_unless_said_otherwise(tmp_path):
    spectrum = AnalysisSession().load(write(tmp_path, table(",", ".")))

    assert spectrum.wavelength_nm.tolist() == WAVELENGTHS


def test_x_that_looks_like_energies_is_not_guessed(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    before = session.load(perkinelmer_file(SPECTRUM))

    with pytest.raises(SpectrumReadError) as caught:
        session.load(write(tmp_path, energies()))

    assert caught.value.reason is ReadErrorReason.X_UNIT_UNCLEAR
    assert caught.value.details == {"low": "1.5", "high": "5.5", "looks_like": "eV"}
    assert session.spectrum is before


@pytest.mark.parametrize("descending", [False, True], ids=["ascending", "descending"])
def test_x_said_to_be_in_ev_is_read_as_energy(tmp_path, descending):
    lines = energies().splitlines(keepends=True)
    if descending:
        lines.reverse()
    session = AnalysisSession()

    spectrum = session.load(write(tmp_path, "".join(lines)), x_unit=AxisUnit.EV)

    assert spectrum.wavelength_nm[0] == pytest.approx(1239.84193 / 5.5, rel=1e-15)
    assert spectrum.wavelength_nm[-1] == pytest.approx(1239.84193 / 1.5, rel=1e-15)
    assert spectrum.absorbance[0] == 0.2 and spectrum.absorbance[-1] == 0.0
    # On the energy axis the file's own numbers are back, to rounding in the last digit.
    assert session.x_values()[0] == pytest.approx(5.5, rel=1e-15)
    assert session.x_values()[-1] == pytest.approx(1.5, rel=1e-15)


def test_x_said_to_be_in_nm_is_read_as_wavelength_even_if_small(tmp_path):
    spectrum = AnalysisSession().load(write(tmp_path, energies()), x_unit=AxisUnit.NM)

    assert spectrum.wavelength_nm[0] == 1.5 and spectrum.wavelength_nm[-1] == 5.5


def test_a_spectrum_in_ev_comes_back_on_both_axes(tmp_path, perkinelmer_file):
    rows = spectrum_rows(perkinelmer_file(SPECTRUM))
    csv = "".join(f"{1239.84193 / float(x)!r},{y}\n" for x, y in rows)
    original = AnalysisSession().load(perkinelmer_file(SPECTRUM))

    spectrum = AnalysisSession().load(write(tmp_path, csv), x_unit=AxisUnit.EV)

    assert spectrum.wavelength_nm == pytest.approx(original.wavelength_nm, rel=1e-14)
    assert spectrum.absorbance.tobytes() == original.absorbance.tobytes()


@pytest.mark.parametrize(
    ("first", "step", "unclear"),
    [
        (0.5, 0.475, True),  # 0.5 to 10: every x could be an energy
        (0.4, 0.2, False),  # below 0.5
        (6.0, 0.25, False),  # up to 11
        (0.5, 20.0, False),  # one small value is not enough
    ],
)
def test_which_x_look_like_energies(tmp_path, first, step, unclear):
    path = write(tmp_path, energies(first=first, step=step))

    if unclear:
        with pytest.raises(SpectrumReadError):
            AnalysisSession().load(path)
    else:
        assert AnalysisSession().load(path).wavelength_nm[0] == pytest.approx(first)


def wavenumbers(first=12500, step=250, count=21):
    return "".join(f"{first + index * step},0.{index + 10}\n" for index in range(count))


def test_x_that_looks_like_wavenumbers_is_not_guessed(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    before = session.load(perkinelmer_file(SPECTRUM))

    with pytest.raises(SpectrumReadError) as caught:
        session.load(write(tmp_path, wavenumbers()))

    assert caught.value.reason is ReadErrorReason.X_UNIT_UNCLEAR
    assert caught.value.details == {"low": "12500", "high": "17500", "looks_like": "cm-1"}
    assert session.spectrum is before


@pytest.mark.parametrize("descending", [False, True], ids=["ascending", "descending"])
def test_x_said_to_be_in_wavenumbers_is_read_as_wavenumbers(tmp_path, descending):
    lines = wavenumbers().splitlines(keepends=True)
    if descending:
        lines.reverse()
    session = AnalysisSession()

    spectrum = session.load(write(tmp_path, "".join(lines)), x_unit=AxisUnit.CM1)

    assert spectrum.wavelength_nm[0] == pytest.approx(1e7 / 17500, rel=1e-15)
    assert spectrum.wavelength_nm[-1] == pytest.approx(1e7 / 12500, rel=1e-15)
    assert spectrum.absorbance[0] == 0.3 and spectrum.absorbance[-1] == 0.1
    session.set_axis(AxisUnit.CM1)
    assert session.x_values()[0] == pytest.approx(17500, rel=1e-15)
    assert session.x_values()[-1] == pytest.approx(12500, rel=1e-15)


def test_x_said_to_be_in_nm_is_read_as_wavelength_even_if_large(tmp_path):
    spectrum = AnalysisSession().load(write(tmp_path, wavenumbers()), x_unit=AxisUnit.NM)

    assert spectrum.wavelength_nm[0] == 12500 and spectrum.wavelength_nm[-1] == 17500


@pytest.mark.parametrize(
    ("first", "step", "unclear"),
    [
        (1000, 100, True),  # from 1000 on every x could be a wavenumber
        (80000, 1000, True),  # up to 100000
        (999, 100, False),  # below 1000: a UV-Vis-NIR spectrum in nm starts lower
        (90000, 1000, False),  # up to 110000
    ],
)
def test_which_x_look_like_wavenumbers(tmp_path, first, step, unclear):
    path = write(tmp_path, wavenumbers(first=first, step=step))

    if unclear:
        with pytest.raises(SpectrumReadError) as caught:
            AnalysisSession().load(path)
        assert caught.value.details["looks_like"] == "cm-1"
    else:
        assert AnalysisSession().load(path).wavelength_nm[0] == pytest.approx(first)


def test_a_custom_axis_is_not_a_unit_a_file_can_be_in(tmp_path):
    with pytest.raises(ValueError):
        AnalysisSession().load(write(tmp_path, table(",", ".")), x_unit=AxisUnit.CUSTOM)


def test_a_file_that_cannot_be_read_does_not_ask_about_the_unit(tmp_path):
    error = read_error(tmp_path, energies(count=3))

    assert error.reason is ReadErrorReason.TOO_FEW_POINTS


def test_a_perkinelmer_export_states_its_unit_itself(perkinelmer_file):
    session = AnalysisSession()

    spectrum = session.load(perkinelmer_file(SPECTRUM), x_unit=AxisUnit.EV)

    assert spectrum.wavelength_nm[0] == 200.0


@pytest.mark.parametrize("suffix", [".xlsx", ".png"])
def test_the_results_of_a_text_spectrum_can_be_exported(tmp_path, perkinelmer_file, suffix):
    csv = "".join(f"{x},{y}\n" for x, y in spectrum_rows(perkinelmer_file(SPECTRUM)))
    session = AnalysisSession()
    session.load(write(tmp_path, csv))
    session.add_peak(3.0, 0.5)
    path = tmp_path / f"results{suffix}"

    (session.export_excel if suffix == ".xlsx" else session.export_png)(path)

    assert path.stat().st_size > 0


def test_text_after_the_data_ends_it(tmp_path):
    # Instruments such as Cary write their method settings after the numbers.
    footer = "\nMethod:\nCollection Time: 12/1/2026 10:15:00\nScan rate,600.0\nAve time (sec),0.1\n"
    content = "nm,A\n" + points(row="{x}.0,0.{x}") + footer

    spectrum = AnalysisSession().load(write(tmp_path, content))
    plain_file = write(tmp_path, "nm,A\n" + points(row="{x}.0,0.{x}"), "plain.csv")

    plain = AnalysisSession().load(plain_file)
    assert np.array_equal(spectrum.wavelength_nm, plain.wavelength_nm)
    assert np.array_equal(spectrum.absorbance, plain.absorbance)
