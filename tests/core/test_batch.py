"""The batch: one template over a series of spectra, and the summary workbook.

The series is the made-up spectra "Synthetic A 0.01 … 0.5 gl" of tests/fixtures. Its
template is made as a user would make one: from the 0.02 g/L spectrum, decomposed and
fitted. 0.2 and 0.5 g/L reach the instrument's limit of A = 10, so the template leaves
out what is above A = 4 as saturated.
"""

from dataclasses import replace
from pathlib import Path

import numpy as np
import openpyxl
import pytest

from specdecon import CITE_URL, __version__
from specdecon.core import (
    AnalysisSession,
    Batch,
    BatchErrorReason,
    ExistingFiles,
    ExportError,
    ExportErrorReason,
    FitErrorReason,
    NoteKind,
    PeakParameter,
    PeakShape,
    ReadErrorReason,
    RowStatus,
    TemplateErrorReason,
    read_template,
    rows_from_projects,
    write_summary,
)
from specdecon.core.labels import MANUAL_LABEL

PERKINELMER = Path(__file__).parents[1] / "fixtures" / "perkinelmer"

SERIES = [f"Synthetic A {concentration} gl" for concentration in
          ("0.01", "0.02", "0.05", "0.1", "0.2", "0.5")]
UNSATURATED = SERIES[:4]


def make_template(perkinelmer_file, path, threshold=4.0):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.02 gl"))
    session.set_range(2.3, 5.4)
    session.set_saturation_threshold(threshold)
    for energy in (1.6, 1.9, 2.15, 2.35):
        session.add_anchor(energy, 0.0)
    session.subtract_baseline()
    for center in (3.08, 3.68, 4.55, 5.2):
        session.add_peak(center, 0.0)
    session.fit()
    session.save_template(path)
    return read_template(path)


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    path = tmp_path_factory.mktemp("template") / "series.specdecon-template"
    return make_template(PERKINELMER.joinpath, path)


def run(template, files, folder, existing=ExistingFiles.SKIP, **options):
    batch = Batch(template, files, folder, existing=existing, **options)
    batch.run()
    return batch


def sheet_rows(path):
    """{name in the first column: {header: cell}} of the summary's table."""
    sheet = openpyxl.load_workbook(path)["Summary"]
    # The notes under the table can reach further right than it does.
    headers = [cell.value for cell in sheet[1] if cell.value is not None]
    assert len(headers) == len(set(headers))
    rows = {}
    for row in sheet.iter_rows(min_row=2):
        if row[0].value is None:  # the notes follow an empty row
            break
        rows[row[0].value] = dict(zip(headers, row))
    return rows


def full(number):
    """A number as a cell holds it: Excel keeps about 16 significant digits."""
    return number if number is None else pytest.approx(number, rel=1e-14)


def notes_of(row):
    return {note.kind: note for note in row.notes}


def copy_of(name, folder, new_name=None):
    path = folder / (new_name or name)
    path.write_bytes((PERKINELMER / name).read_bytes())
    return path


# The series


@pytest.fixture(scope="module")
def series(template, tmp_path_factory):
    """One batch over the whole series, shared by the tests that only read it."""
    folder = tmp_path_factory.mktemp("series")
    batch = run(template, [PERKINELMER / name for name in SERIES], folder)
    summary = batch.write_summary()
    return folder, batch, summary


def test_the_series_gives_one_project_per_spectrum_and_the_summary(series):
    folder, batch, summary = series

    assert sorted(path.name for path in folder.iterdir()) == sorted(
        [f"{name}.specdecon" for name in SERIES] + ["summary.xlsx"]
    )
    assert summary == folder / "summary.xlsx"
    assert [row.name for row in batch.rows] == SERIES
    assert [row.status for row in batch.rows] == [RowStatus.FITTED] * 6


def test_each_project_reopens_with_the_results_of_the_batch(series, template, perkinelmer_file):
    _, batch, _ = series
    for name, row in zip(SERIES, batch.rows, strict=True):
        reopened = AnalysisSession()
        reopened.open_project(row.project)
        # What the same steps give by hand, on a session of their own.
        by_hand = AnalysisSession()
        by_hand.load(perkinelmer_file(name))
        by_hand.apply_template(template)
        by_hand.fit()

        assert reopened.fit_result is not None and not reopened.fit_not_restored
        assert reopened.results() == row.results == by_hand.results()


def test_every_spectrum_gets_its_own_baseline(series):
    _, batch, _ = series
    anchor_heights = set()
    for row in batch.rows:
        session = AnalysisSession()
        session.open_project(row.project)
        anchor_heights.add(tuple(anchor.y for anchor in session.anchors()))

    assert len(anchor_heights) == 6


def test_the_unsaturated_spectra_give_the_same_four_bands(series):
    _, batch, _ = series
    for row in batch.rows[:4]:
        centers = [peak.center_ev.value for peak in row.results.peaks]

        assert centers == pytest.approx([3.08, 3.68, 4.545, 5.215], abs=0.02)
        assert row.results.statistics.r_squared > 0.997


def test_the_summary_has_a_row_per_spectrum_with_every_number_of_every_peak(series):
    _, batch, summary = series
    rows = sheet_rows(summary)

    assert list(rows) == SERIES
    for name, row in zip(SERIES, batch.rows, strict=True):
        cells = rows[name]
        assert cells["Status"].value == "fitted"
        assert cells["Source file"].value == name
        statistics = row.results.statistics
        assert cells["R²"].value == full(statistics.r_squared)
        assert cells["Adjusted R²"].value == full(statistics.adjusted_r_squared)
        for peak in row.results.peaks:
            number = peak.number
            for header, quantity in (
                ("Center (eV)", peak.center_ev),
                ("Center (nm)", peak.center_nm),
                ("FWHM (eV)", peak.fwhm_ev),
                ("FWHM (nm)", peak.fwhm_nm),
                ("Height", peak.height),
                ("Area (y·eV)", peak.area),
                ("Area (%)", peak.area_percent),
            ):
                header = f"Peak {number} {header}"
                assert cells[header].value == full(quantity.value)
                assert cells[f"{header} std. error"].value == full(quantity.error)
    assert "Peak 5 Center (eV)" not in rows[SERIES[0]]


def test_the_summary_rounds_and_marks_numbers_as_the_results_do(series, tmp_path):
    _, batch, summary = series
    # The same spectrum's own export, whose cells follow the Results window.
    session = AnalysisSession()
    session.open_project(batch.rows[0].project)
    session.export_excel(tmp_path / "one.xlsx")
    sheet = openpyxl.load_workbook(tmp_path / "one.xlsx")["Peaks"]
    headers = [cell.value for cell in sheet[1]]
    first_peak = dict(zip(headers, sheet[2]))
    cells = sheet_rows(summary)[SERIES[0]]

    for header, cell in first_peak.items():
        if header in ("Peak", "Shape") or "cm⁻¹" in header:
            continue
        same = cells[f"Peak 1 {header}"]
        assert (same.value, same.number_format) == (cell.value, cell.number_format), header
    # Area (%) is computed with the others' values at limits taken as exact (†) or from
    # the fit alone: whichever, the mark is the export's.
    assert cells["Peak 1 Area (%) mark"].value == first_peak["Area (%) mark"].value


def test_the_header_row_and_the_names_stay_in_view(series):
    _, _, summary = series

    sheet = openpyxl.load_workbook(summary)["Summary"]

    assert sheet.freeze_panes == "B2"
    assert sheet["A1"].value == "Spectrum"


def test_the_last_note_of_the_summary_says_which_version_made_it_and_how_to_cite_it(series):
    _, _, summary = series

    sheet = openpyxl.load_workbook(summary)["Summary"]

    texts = [row[0] for row in sheet.iter_rows(values_only=True) if row[0] is not None]
    assert texts[-1] == f"Made with SpecDecon {__version__}. How to cite it: {CITE_URL}"


def test_saturated_spectra_say_how_many_points_were_left_out(series):
    _, _, summary = series
    rows = sheet_rows(summary)

    assert "17 saturated points left out" in rows["Synthetic A 0.2 gl"]["Notes"].value
    assert "160 saturated points left out" in rows["Synthetic A 0.5 gl"]["Notes"].value
    for name in UNSATURATED:
        assert "saturated" not in (rows[name]["Notes"].value or "")


def test_columns_that_may_hold_other_bands_are_pointed_out(series):
    """Fit knows no band's identity. Without its saturated points, the 0.5 g/L spectrum
    ends with peaks 3 and 4 each nearer another peak's place in the other spectra."""
    _, batch, summary = series
    rows = sheet_rows(summary)

    for name in UNSATURATED + SERIES[4:5]:
        assert "other bands" not in (rows[name]["Notes"].value or "")
    assert "other bands" in rows["Synthetic A 0.5 gl"]["Notes"].value
    assert "Check peaks 3, 4" in rows["Synthetic A 0.5 gl"]["Notes"].value
    centers = [peak.center_ev.value for peak in batch.rows[5].results.peaks]
    # Peak 3 is at 2.97 eV, nearer the place of peak 1 (3.08 eV) than that of its own (4.54).
    assert centers[2] == pytest.approx(2.97, abs=0.05)
    # Peak 4 is at 4.34 eV, nearer the place of peak 3 (4.54 eV) than that of its own (5.22).
    assert centers[3] == pytest.approx(4.34, abs=0.05)


def test_two_spectra_that_disagree_are_both_pointed_out(template, tmp_path):
    batch = run(template, [PERKINELMER / SERIES[1], PERKINELMER / SERIES[5]], tmp_path)

    assert all(NoteKind.OTHER_BAND in notes_of(row) for row in batch.rows)


def test_the_baseline_warning_is_passed_on(template, tmp_path):
    """A dip of 0.06 A at 480 nm, beyond the template's last anchor (528 nm), where the
    baseline stays level: it runs above the spectrum there."""
    lines = (PERKINELMER / SERIES[1]).read_bytes().splitlines(keepends=True)
    start = lines.index(b"#DATA\r\n") + 1
    for at, line in enumerate(lines[start:], start=start):
        wavelength, absorbance = (float(each.replace(b",", b".")) for each in line.split())
        dip = 0.06 * np.exp(-(((wavelength - 480) / 15) ** 2))
        lines[at] = f"{wavelength:.6f}\t{absorbance - dip:.6f}\r\n".replace(".", ",").encode()
    dipped = tmp_path / "dipped gl"
    dipped.write_bytes(b"".join(lines))
    out = tmp_path / "out"
    out.mkdir()

    batch = run(template, [dipped, PERKINELMER / SERIES[0]], out)

    assert NoteKind.BASELINE_ABOVE in notes_of(batch.rows[0])
    assert NoteKind.BASELINE_ABOVE not in notes_of(batch.rows[1])


# Failures


def test_a_broken_file_is_recorded_and_the_batch_goes_on(template, tmp_path):
    broken = tmp_path / "broken gl"
    broken.write_text("hello", encoding="ascii")
    out = tmp_path / "out"
    out.mkdir()

    batch = run(template, [PERKINELMER / SERIES[0], broken, PERKINELMER / SERIES[1]], out)
    rows = sheet_rows(batch.write_summary())

    assert [row.status for row in batch.rows] == [
        RowStatus.FITTED, RowStatus.FAILED, RowStatus.FITTED,
    ]
    assert batch.rows[1].error.reason is ReadErrorReason.NOT_PERKINELMER
    assert batch.rows[1].project is None
    cells = rows["broken gl"]
    assert cells["Status"].value.startswith("failed: The file cannot be opened. ")
    assert "PerkinElmer" in cells["Status"].value
    assert cells["Source file"].value == "broken gl"
    assert cells["R²"].value is None and cells["Peak 1 Center (eV)"].value is None
    assert rows[SERIES[1]]["Status"].value == "fitted"
    assert not (out / "broken gl.specdecon").exists()


def test_a_missing_file_is_recorded(template, tmp_path):
    batch = run(template, [tmp_path / "gone gl"], tmp_path)

    assert batch.rows[0].error.reason is ReadErrorReason.CANNOT_OPEN


def test_a_spectrum_the_template_does_not_fit_is_recorded(template, tmp_path):
    narrow = tmp_path / "narrow.csv"
    narrow.write_text("".join(f"{nm},0.5\n" for nm in range(500, 600)), encoding="ascii")

    batch = run(template, [narrow], tmp_path)
    rows = sheet_rows(batch.write_summary())

    assert batch.rows[0].error.reason is TemplateErrorReason.RANGE_OUTSIDE_DATA
    assert rows["narrow"]["Status"].value.startswith("failed: The template cannot be applied.")


def test_after_a_failed_fit_the_unfitted_project_is_there_to_correct(template, tmp_path):
    every = frozenset({PeakParameter.CENTER, PeakParameter.HEIGHT, PeakParameter.FWHM})
    locked = replace(template, peaks=tuple(replace(p, locked=every) for p in template.peaks))

    batch = run(locked, [PERKINELMER / name for name in SERIES[:2]], tmp_path, excel=True)
    rows = sheet_rows(batch.write_summary())

    for row in batch.rows:
        assert row.status is RowStatus.FAILED
        assert row.error.reason is FitErrorReason.ALL_LOCKED
        assert NoteKind.UNFITTED_PROJECT in notes_of(row)
        session = AnalysisSession()
        session.open_project(row.project)
        assert len(session.peaks()) == 4 and session.fit_result is None
    assert rows[SERIES[0]]["Status"].value.startswith("failed: Fit failed.")
    assert "Peak 1 Center (eV)" not in rows[SERIES[0]]  # no row has numbers
    assert not list(tmp_path.glob(f"{SERIES[0]}*.xlsx"))  # no export of unfitted peaks


def test_something_unforeseen_in_one_file_does_not_stop_the_batch(
    template, tmp_path, monkeypatch
):
    real = AnalysisSession.fit
    calls = []

    def fit(session):
        calls.append(session)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return real(session)

    monkeypatch.setattr(AnalysisSession, "fit", fit)

    batch = run(template, [PERKINELMER / name for name in SERIES[:2]], tmp_path)

    assert batch.rows[0].error.reason is BatchErrorReason.UNEXPECTED
    assert "boom" in sheet_rows(batch.write_summary())[SERIES[0]]["Status"].value
    assert batch.rows[1].status is RowStatus.FITTED
    assert calls[0] is not calls[1]  # a session of its own for every file


def test_two_files_of_one_name_do_not_write_over_each_other(template, tmp_path):
    for folder in ("a", "b", "out"):
        (tmp_path / folder).mkdir()
    first = copy_of(SERIES[0], tmp_path / "a", "same gl")
    second = copy_of(SERIES[1], tmp_path / "b", "SAME gl")

    batch = run(template, [first, second], tmp_path / "out")

    assert batch.rows[0].status is RowStatus.FITTED
    assert batch.rows[1].error.reason is BatchErrorReason.SAME_NAME
    assert batch.rows[1].project is None
    session = AnalysisSession()
    session.open_project(batch.rows[0].project)
    assert session.spectrum.metadata.file_name == "same gl"


# Exports and what is in the folder already


def test_excel_and_figures_are_saved_when_asked_for(template, tmp_path):
    batch = run(template, [PERKINELMER / SERIES[0]], tmp_path, excel=True, png=True)
    batch.write_summary()

    assert sorted(path.name for path in tmp_path.iterdir()) == sorted(
        [f"{SERIES[0]}{ending}" for ending in (".specdecon", ".xlsx", ".png")]
        + ["summary.xlsx"]
    )
    session = AnalysisSession()
    session.open_project(batch.rows[0].project)
    assert session.fit_result is not None


@pytest.mark.parametrize("existing", list(ExistingFiles))
def test_a_spectrum_of_the_batch_is_never_written_over(template, tmp_path, existing):
    # Named like its own Excel export, and like the summary; both are spectra.
    session = AnalysisSession()
    session.load(PERKINELMER / SERIES[0])
    spectra = []
    for name in ("sample.xlsx", "summary.xlsx"):
        book = openpyxl.Workbook()
        for pair in zip(
            session.spectrum.wavelength_nm.tolist(), session.spectrum.absorbance.tolist()
        ):
            book.active.append(pair)
        book.save(tmp_path / name)
        spectra.append(tmp_path / name)
    before = [path.read_bytes() for path in spectra]

    batch = run(template, spectra, tmp_path, existing=existing, excel=True)
    summary = batch.write_summary()

    assert [path.read_bytes() for path in spectra] == before
    assert [row.status for row in batch.rows] == [RowStatus.FITTED] * 2
    assert (tmp_path / "sample SpecDecon.xlsx").exists()
    assert (tmp_path / "summary SpecDecon.xlsx").exists()
    assert summary not in spectra


def test_the_batch_says_which_files_it_would_write_over(template, tmp_path):
    files = [PERKINELMER / name for name in SERIES[:2]]
    batch = Batch(template, files, tmp_path, existing=ExistingFiles.SKIP, excel=True)
    assert batch.existing_files() == []

    (tmp_path / f"{SERIES[1]}.xlsx").write_bytes(b"mine")
    (tmp_path / f"{SERIES[0]}.png").write_bytes(b"not asked for")
    (tmp_path / "summary.xlsx").write_bytes(b"mine")

    assert sorted(path.name for path in batch.existing_files()) == sorted(
        [f"{SERIES[1]}.xlsx", "summary.xlsx"]
    )


def test_skipping_keeps_every_file_and_takes_the_rows_from_the_kept_projects(
    template, tmp_path
):
    file = PERKINELMER / SERIES[0]
    run(template, [file], tmp_path).write_summary()
    session = AnalysisSession()
    session.open_project(tmp_path / f"{SERIES[0]}.specdecon")
    session.remove_peak(session.peaks()[3].id)  # corrected by hand
    session.fit()
    session.save_project(session.project_path)
    (tmp_path / f"{SERIES[1]}.xlsx").write_bytes(b"mine")
    kept = {path: path.read_bytes() for path in tmp_path.iterdir()}

    batch = run(template, [file, PERKINELMER / SERIES[1]], tmp_path, excel=True)
    summary = batch.write_summary()

    assert all(path.read_bytes() == data for path, data in kept.items())
    assert summary.name == "summary (2).xlsx"
    assert batch.write_summary() == summary  # written again, not a third one
    first, second = batch.rows
    assert first.results == session.results()
    assert NoteKind.KEPT_PROJECT in notes_of(first)
    assert (tmp_path / f"{SERIES[0]}.xlsx").exists()  # the export that was missing
    assert second.status is RowStatus.FITTED
    assert notes_of(second)[NoteKind.KEPT_FILE].details == {"file": f"{SERIES[1]}.xlsx"}


def test_skipping_a_project_that_cannot_be_opened_says_so(template, tmp_path):
    path = tmp_path / f"{SERIES[0]}.specdecon"
    path.write_bytes(b"{")

    batch = run(template, [PERKINELMER / SERIES[0]], tmp_path)

    assert batch.rows[0].status is RowStatus.FAILED and batch.rows[0].project is None
    assert path.read_bytes() == b"{"


def test_replacing_writes_over_projects_exports_and_summary(template, tmp_path):
    names = [f"{SERIES[0]}.specdecon", f"{SERIES[0]}.xlsx", "summary.xlsx"]
    for name in names:
        (tmp_path / name).write_bytes(b"old")

    batch = run(
        template, [PERKINELMER / SERIES[0]], tmp_path,
        existing=ExistingFiles.REPLACE, excel=True,
    )

    assert batch.write_summary() == tmp_path / "summary.xlsx"
    assert all((tmp_path / name).read_bytes() != b"old" for name in names)
    assert batch.rows[0].status is RowStatus.FITTED


def test_files_left_by_an_earlier_run_of_a_failed_spectrum_are_named(template, tmp_path):
    broken = tmp_path / "broken gl"
    broken.write_text("hello", encoding="ascii")
    (tmp_path / "broken gl.specdecon").write_bytes(b"old")

    batch = run(template, [broken], tmp_path, existing=ExistingFiles.REPLACE)

    assert notes_of(batch.rows[0])[NoteKind.OLD_FILES].details == {
        "files": "broken gl.specdecon"
    }
    assert (tmp_path / "broken gl.specdecon").read_bytes() == b"old"


def test_a_project_that_cannot_be_saved_gives_a_failed_row(template, tmp_path):
    batch = run(template, [PERKINELMER / SERIES[0]], tmp_path / "no such folder")

    assert batch.rows[0].status is RowStatus.FAILED
    with pytest.raises(ExportError) as caught:
        batch.write_summary()
    assert caught.value.reason is ExportErrorReason.CANNOT_WRITE


# Cancel


def test_cancel_stops_after_the_current_file_and_keeps_what_was_done(template, tmp_path):
    files = [PERKINELMER / name for name in UNSATURATED]
    batch = Batch(template, files, tmp_path, existing=ExistingFiles.SKIP)

    def after_each(running):
        if running.done_count == 2:
            running.cancel()

    batch.run(after_each)
    summary = batch.write_summary()

    assert batch.cancelled and batch.next_file is None and batch.run_next() is None
    assert [row.name for row in batch.rows] == UNSATURATED[:2]
    assert sorted(path.name for path in tmp_path.glob("*.specdecon")) == sorted(
        f"{name}.specdecon" for name in UNSATURATED[:2]
    )
    assert list(sheet_rows(summary)) == UNSATURATED[:2]
    sheet = openpyxl.load_workbook(summary)["Summary"]
    texts = [str(row[0].value) for row in sheet.iter_rows()]
    assert "The batch was cancelled: 2 of 4 spectra were processed." in texts


def test_one_file_at_a_time(template, tmp_path):
    files = [PERKINELMER / name for name in SERIES[:2]]
    batch = Batch(template, files, tmp_path, existing=ExistingFiles.SKIP)

    assert (batch.file_count, batch.done_count, batch.next_file) == (2, 0, files[0])
    assert batch.run_next().name == SERIES[0]
    assert (batch.done_count, batch.next_file) == (1, files[1])
    assert batch.run_next().name == SERIES[1]
    assert batch.run_next() is None and not batch.cancelled
    batch.cancel()  # too late to leave anything out
    assert not batch.cancelled


# The summary rebuilt from the projects


def test_the_summary_from_the_projects_is_that_of_the_batch(series, tmp_path):
    folder, batch, summary = series

    rows = rows_from_projects(folder)
    write_summary(tmp_path / "again.xlsx", rows)

    assert rows == batch.rows

    def values(path):
        sheet = openpyxl.load_workbook(path)["Summary"]
        return [[cell.value for cell in row] for row in sheet.iter_rows()]

    assert values(tmp_path / "again.xlsx") == values(summary)


def test_the_summary_from_the_projects_has_the_corrections_made_by_hand(template, tmp_path):
    run(template, [PERKINELMER / name for name in UNSATURATED[:3]], tmp_path)
    first, second, third = (tmp_path / f"{name}.specdecon" for name in UNSATURATED[:3])
    # One peak deleted, another added by hand, one made a Voigt, and fitted again.
    session = AnalysisSession()
    session.open_project(first)
    peaks = session.peaks()
    session.remove_peak(peaks[1].id)
    session.add_peak(3.75, 0.1)
    session.set_peak_shape(peaks[2].id, PeakShape.VOIGT)
    session.fit()
    session.save_project(first)
    corrected = session.results()
    # Another only changed, not fitted again.
    other = AnalysisSession()
    other.open_project(second)
    other.set_peak_value(other.peaks()[0].id, PeakParameter.HEIGHT, 0.5)
    other.save_project(second)

    rows = rows_from_projects(tmp_path)
    write_summary(tmp_path / "summary.xlsx", rows)
    table = sheet_rows(tmp_path / "summary.xlsx")

    assert list(table) == UNSATURATED[:3]
    assert [row.status for row in rows] == [RowStatus.FITTED, RowStatus.MANUAL, RowStatus.FITTED]
    cells = table[UNSATURATED[0]]
    by_id = {peak.peak_id: peak for peak in corrected.peaks}
    assert cells["Peak 2 Center (eV)"].value is None
    assert cells["Peak 3 Center (eV)"].value == full(by_id[peaks[2].id].center_ev.value)
    assert cells["Peak 4 Center (eV)"].value == full(by_id[peaks[3].id].center_ev.value)
    added = corrected.peaks[-1]
    assert cells["Added peak 1 Center (eV)"].value == full(added.center_ev.value)
    assert cells["Added peak 1 Area (%)"].value == full(added.area_percent.value)
    fraction = cells["Peak 3 Lorentzian fraction"].value
    assert fraction == full(by_id[peaks[2].id].lorentzian_fraction.value)
    assert table[UNSATURATED[2]]["Peak 3 Lorentzian fraction"].value is None
    # Where the Results window has it, although the first peaks are not Voigts.
    titles = [title for title in cells if title.startswith("Peak 3 ")]
    assert titles[::3] == [
        f"Peak 3 {header}"
        for header in (
            "Center (eV)", "Center (nm)", "Height", "FWHM (eV)", "FWHM (nm)",
            "Lorentzian fraction", "Area (y·eV)", "Area (%)",
        )
    ]
    assert "Template peaks deleted: 2." in cells["Notes"].value
    assert "added by hand" in cells["Notes"].value

    manual = table[UNSATURATED[1]]
    assert manual["Status"].value == "manual"
    assert manual["Peak 1 Height"].value == 0.5
    assert manual["Peak 1 Height std. error"].value is None
    assert manual["Peak 1 Height mark"].value == "§"
    assert "Changed after the last fit" in manual["Notes"].value
    sheet = openpyxl.load_workbook(tmp_path / "summary.xlsx")["Summary"]
    texts = [str(row[0].value) for row in sheet.iter_rows()]
    assert MANUAL_LABEL in texts
    assert any(text.startswith("§ ") for text in texts)


def test_a_project_without_a_template_has_its_peaks_in_its_own_order(tmp_path):
    session = AnalysisSession()
    session.load(PERKINELMER / SERIES[0])
    session.add_peak(3.7, 0.1)
    session.add_peak(3.0, 0.1)
    session.save_project(tmp_path / "by hand.specdecon")

    (row,) = rows_from_projects(tmp_path)
    write_summary(tmp_path / "summary.xlsx", [row])
    cells = sheet_rows(tmp_path / "summary.xlsx")["by hand"]

    assert NoteKind.NO_TEMPLATE in notes_of(row)
    assert (cells["Peak 1 Center (eV)"].value, cells["Peak 2 Center (eV)"].value) == (3.7, 3.0)
    assert cells["Source file"].value == SERIES[0]


def test_projects_are_listed_by_name_and_a_damaged_one_has_a_failed_row(
    template, tmp_path
):
    run(template, [PERKINELMER / SERIES[0]], tmp_path)
    (tmp_path / "A damaged.specdecon").write_bytes(b"{")
    (tmp_path / "._hidden.specdecon").write_bytes(b"left by macOS on a USB stick")
    (tmp_path / "folder.specdecon").mkdir()

    rows = rows_from_projects(tmp_path)
    write_summary(tmp_path / "summary.xlsx", rows)

    assert [row.name for row in rows] == ["A damaged", SERIES[0]]
    assert sheet_rows(tmp_path / "summary.xlsx")["A damaged"]["Status"].value.startswith(
        "failed: "
    )


def test_a_folder_without_projects_has_no_summary(tmp_path):
    for folder in (tmp_path, tmp_path / "missing"):
        with pytest.raises(ExportError) as caught:
            rows_from_projects(folder)

        assert caught.value.reason is ExportErrorReason.NO_PROJECTS


def test_no_person_or_folder_is_named_in_the_summary(series):
    _, _, summary = series
    workbook = openpyxl.load_workbook(summary)
    session = AnalysisSession()
    session.load(PERKINELMER / SERIES[0])
    texts = [str(cell.value) for row in workbook["Summary"].iter_rows() for cell in row]

    assert workbook.properties.creator == "SpecDecon"
    analyst = session.spectrum.metadata.analyst
    assert not any((analyst and analyst in text) or str(PERKINELMER) in text for text in texts)
