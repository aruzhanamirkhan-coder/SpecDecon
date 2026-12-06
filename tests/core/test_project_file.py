"""Saving the work as a project file and opening it again, through the analysis session."""

import json
import os
import shutil
from pathlib import Path

import numpy as np
import openpyxl
import pytest

from specdecon import AUTHOR_CYRILLIC, AUTHOR_LATIN
from specdecon.core import (
    AnalysisSession,
    AxisUnit,
    BackgroundModel,
    BaselineInterpolation,
    EdgeBand,
    FitWarningReason,
    NoSpectrumError,
    PeakParameter,
    PeakShape,
    ProjectError,
    ProjectErrorReason,
    read_template,
)

SPECTRUM = "Synthetic A 0.1 gl"
FIXTURES = Path(__file__).parents[1] / "fixtures"


def reopened(session, path):
    """Save the session's work, and open it in a session that has seen nothing else."""
    session.save_project(path)
    fresh = AnalysisSession()
    fresh.open_project(path)
    return fresh


def everything_visible(session):
    """All that the session shows of the work, with arrays as bytes: compared bit for bit."""

    def exact(array):
        return None if array is None else np.asarray(array).tobytes()

    subtraction = session.subtraction
    return {
        "metadata": session.spectrum.metadata,
        "wavelength": exact(session.spectrum.wavelength_nm),
        "absorbance": exact(session.spectrum.absorbance),
        "axis": session.axis,
        "fit_axis": session.fit_axis,
        "secondary_axis": session.secondary_axis,
        "y_formula": session.y_formula,
        "lamp_correction": session.lamp_correction,
        "x": exact(session.x_values()),
        "y": exact(session.y_values()),
        "is_range_set": session.is_range_set,
        "range": session.range_bounds(),
        "threshold": session.saturation_threshold,
        "in_range": exact(session.range_mask()),
        "fit_mask": exact(session.fit_mask()),
        "interpolation": session.baseline_interpolation,
        "snap": session.snap_to_spectrum,
        "anchors": [(anchor.x, anchor.y) for anchor in session.anchors()],
        "baseline_hint_dismissed": session.baseline_hint_dismissed,
        "edge_bands_in_percent": session.edge_bands_in_percent,
        "background": session.background_baseline,
        "baseline": exact(session.baseline_values()),
        "subtracted": exact(None if subtraction is None else subtraction.subtracted),
        "subtracted_baseline": exact(None if subtraction is None else subtraction.baseline),
        "fit_y": exact(session.fit_y_values()),
        "peaks": session.peaks(),  # ids too: a peak keeps its colour
        "template_numbers": session.template_peak_numbers(),
        "fit_result": session.fit_result,
        "fit_out_of_date": session.fit_out_of_date,
        "results": session.results(),
        "formulas": session.formulas(),
    }


def prepared(perkinelmer_file, name=SPECTRUM):
    """Work half done: every setting away from its default, a baseline and three peaks."""
    session = AnalysisSession()
    session.load(perkinelmer_file(name))
    session.set_range(2.3, 4.9)
    session.set_saturation_threshold(3.5)
    session.set_baseline_interpolation(BaselineInterpolation.BSPLINE)
    for energy in (2.3, 2.62, 4.9):
        session.add_anchor(energy, 0.0)
    session.set_snap_to_spectrum(False)
    session.add_anchor(4.35, 0.1234567890123)  # a free one, below the curve
    session.use_background(BackgroundModel.EXPONENTIAL, constant=True)
    session.subtract_baseline()
    session.dismiss_baseline_hint()
    first, removed, second, third = (
        session.add_peak(x, 0.7) for x in (2.9, 3.1, 3.6, 4.4)
    )
    session.remove_peak(removed)  # so that the ids have a gap
    session.set_peak_shape(second, PeakShape.LORENTZIAN)
    session.set_peak_shape(third, PeakShape.VOIGT)
    session.set_peak_value(first, PeakParameter.CENTER, 2.8765432101234)
    session.set_peak_lock(second, PeakParameter.CENTER, True)
    session.set_peak_lock(third, PeakParameter.LORENTZIAN_FRACTION, True)
    session.set_peak_lock(third, PeakParameter.FWHM, True)
    session.set_edge_bands_in_percent(True)
    return session


def test_settings_baseline_and_peaks_come_back_exactly(tmp_path, perkinelmer_file):
    session = prepared(perkinelmer_file)

    fresh = reopened(session, tmp_path / "work.specdecon")

    assert everything_visible(fresh) == everything_visible(session)
    assert fresh.subtraction is not None
    assert [peak.shape for peak in fresh.peaks()] == ["gaussian", "lorentzian", "voigt"]
    assert fresh.peaks()[2].locked == {"fwhm", "lorentzian_fraction"}


def test_a_formula_the_nm_axis_and_an_unsubtracted_baseline_come_back(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    session.set_axis(AxisUnit.NM)
    session.set_y_formula("A*E/λ")
    session.load(perkinelmer_file(SPECTRUM))
    session.set_range(251.3, 612.7)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    session.add_anchor(260.5, 0)
    session.add_anchor(600.25, 0)
    session.add_peak(350.0, 0.004)

    fresh = reopened(session, tmp_path / "work.specdecon")

    assert everything_visible(fresh) == everything_visible(session)
    assert fresh.subtraction is None and len(fresh.anchors()) == 2
    # The bounds stay exact on either axis: a conversion could drop the end points.
    for each in (session, fresh):
        each.set_axis(AxisUnit.EV)
    assert fresh.range_bounds() == session.range_bounds()
    assert fresh.range_mask().tolist() == session.range_mask().tolist()


def test_work_goes_on_in_a_reopened_project_as_it_would_have(tmp_path, perkinelmer_file):
    session = prepared(perkinelmer_file)
    fresh = reopened(session, tmp_path / "work.specdecon")

    for each in (session, fresh):
        each.add_peak(3.9, 0.3)
        each.move_anchor(each.anchors()[1].id, 2.7, 0.2)
        each.subtract_baseline()

    assert everything_visible(fresh) == everything_visible(session)
    assert len({peak.id for peak in fresh.peaks()}) == 4


def test_a_project_without_any_work_yet_comes_back_as_it_was(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))

    fresh = reopened(session, tmp_path / "work.specdecon")

    assert everything_visible(fresh) == everything_visible(session)
    assert not fresh.is_range_set and fresh.peaks() == [] and fresh.anchors() == []


def test_a_project_replaces_whatever_the_session_held(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.save_project(tmp_path / "plain.specdecon")
    expected = everything_visible(session)

    busy = prepared(perkinelmer_file, "Synthetic B 0.05 gl")
    busy.set_axis(AxisUnit.NM)
    busy.open_project(tmp_path / "plain.specdecon")

    assert everything_visible(busy) == expected
    assert busy.guide.step == session.guide.step


def test_a_project_opens_without_the_original_spectrum_file(tmp_path, perkinelmer_file):
    copy = shutil.copy(perkinelmer_file(SPECTRUM), tmp_path / SPECTRUM)
    session = AnalysisSession()
    original = session.load(copy)
    session.save_project(tmp_path / "work.specdecon")
    (tmp_path / SPECTRUM).unlink()

    fresh = AnalysisSession()
    fresh.open_project(tmp_path / "work.specdecon")

    # Not approximately: every number must come back bit for bit.
    assert fresh.spectrum.wavelength_nm.tobytes() == original.wavelength_nm.tobytes()
    assert fresh.spectrum.absorbance.tobytes() == original.absorbance.tobytes()
    assert fresh.spectrum.metadata == original.metadata
    assert len(fresh.spectrum.wavelength_nm) == 601
    assert fresh.spectrum.metadata.lamp_change_nm == 326.0
    np.testing.assert_array_equal(fresh.x_values(), session.x_values())


# Spectra from two-column text and Excel files


def converted_to_csv(perkinelmer_file, tmp_path, x_of=str):
    """A made-up spectrum as a CSV file. x_of gives the text of each x from its nm text."""
    data = perkinelmer_file(SPECTRUM).read_text(encoding="ascii").split("#DATA")[1].split()
    values = [text.replace(",", ".") for text in data]
    path = tmp_path / "образец A.csv"
    rows = zip(values[0::2], values[1::2], strict=True)
    path.write_text("".join(f"{x_of(x)},{y}\n" for x, y in rows), encoding="utf-8")
    return path


def converted_to_xlsx(perkinelmer_file, tmp_path):
    source = converted_to_csv(perkinelmer_file, tmp_path)
    book = openpyxl.Workbook()
    book.active.title = "Spectrum 1"
    for line in source.read_text(encoding="utf-8").splitlines():
        book.active.append([float(value) for value in line.split(",")])
    book.create_sheet("notes")
    path = tmp_path / "образец A.xlsx"
    book.save(path)
    return path


def converted_to_ev(perkinelmer_file, tmp_path):
    return converted_to_csv(perkinelmer_file, tmp_path, lambda nm: repr(1239.84193 / float(nm)))


@pytest.mark.parametrize(
    ("convert", "x_unit"),
    [(converted_to_csv, None), (converted_to_xlsx, None), (converted_to_ev, AxisUnit.EV)],
    ids=["csv", "xlsx", "csv-in-ev"],
)
def test_a_project_embeds_a_text_or_excel_spectrum(tmp_path, perkinelmer_file, convert, x_unit):
    source = convert(perkinelmer_file, tmp_path)
    session = AnalysisSession()
    session.load(source, x_unit=x_unit)
    session.set_range(2.3, 4.0)
    for energy in (2.3, 4.0):
        session.add_anchor(energy, 0.0)
    session.subtract_baseline()
    for x, height in ((2.8, 0.3), (3.6, 1.0)):
        session.add_peak(x, height)
    session.fit()

    session.save_project(tmp_path / "work.specdecon")
    source.unlink()
    fresh = AnalysisSession()
    fresh.open_project(tmp_path / "work.specdecon")

    assert fresh.fit_result is not None
    assert everything_visible(fresh) == everything_visible(session)
    assert fresh.spectrum.metadata.sample_name == "образец A"
    assert not fresh.has_unsaved_changes
    if convert is converted_to_xlsx:
        metadata = fresh.spectrum.metadata
        assert (metadata.sheet_name, metadata.sheet_count) == ("Spectrum 1", 2)


def test_a_project_saved_before_workbooks_could_be_opened_has_no_sheet(tmp_path):
    text = (FIXTURES / "projects" / "version-1.specdecon").read_text(encoding="utf-8")
    assert "sheet_name" not in text
    session = AnalysisSession()

    session.open_project(FIXTURES / "projects" / "version-1.specdecon")

    assert session.spectrum.metadata.sheet_name == ""
    assert session.spectrum.metadata.sheet_count is None


@pytest.mark.parametrize(("name", "value"), [("sheet_name", 3), ("sheet_count", "two")])
def test_a_damaged_sheet_entry_is_refused(tmp_path, perkinelmer_file, name, value):
    session = AnalysisSession()
    session.load(converted_to_xlsx(perkinelmer_file, tmp_path))
    document = json.loads(session.project_data())
    document["spectrum"]["metadata"][name] = value
    damaged = tmp_path / "damaged.specdecon"
    damaged.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ProjectError) as caught:
        AnalysisSession().open_project(damaged)

    assert caught.value.reason is ProjectErrorReason.DAMAGED


# The fit


def fitted_01(perkinelmer_file):
    """A plain, good fit: two Gaussians on a subtracted baseline, nothing at a limit."""
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_range(2.3, 4.0)
    for energy in (2.3, 4.0):
        session.add_anchor(energy, 0.0)
    session.subtract_baseline()
    for x, height in ((2.8, 0.3), (3.6, 1.0)):
        session.add_peak(x, height)
    session.fit()
    assert not session.fit_result.warnings and session.fit_result.r_squared > 0.99
    return session


def fitted_with_voigt_and_locks(perkinelmer_file):
    session = fitted_01(perkinelmer_file)
    first, second = (peak.id for peak in session.peaks())
    third = session.add_peak(3.95, 0.1)
    session.set_peak_shape(first, PeakShape.LORENTZIAN)
    session.set_peak_shape(second, PeakShape.VOIGT)
    session.set_peak_lock(third, PeakParameter.CENTER, True)
    session.fit()
    return session


def fitted_with_values_at_limits(perkinelmer_file):
    """Weak bands, and a peak that Fit pushes against its limits."""
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic B 0.05 gl"))
    session.set_range(2.2, 4.5)
    for x in (2.25, 3.0, 3.7, 4.4):
        session.add_peak(x, 0.1)
    session.fit()
    assert session.fit_result.warnings  # else this case tests nothing new
    return session


def fitted_in_nm_with_a_formula(perkinelmer_file):
    session = AnalysisSession()
    session.set_axis(AxisUnit.NM)
    session.set_y_formula("2.303*A")
    session.load(perkinelmer_file("Synthetic A 0.05 gl"))
    session.set_range(260, 500)
    session.set_saturation_threshold(1.5)
    session.add_peak(340.0, 0.8)
    session.add_peak(280.0, 1.0)
    session.fit()
    return session


FITS = [fitted_01, fitted_with_voigt_and_locks, fitted_with_values_at_limits,
        fitted_in_nm_with_a_formula]


@pytest.mark.parametrize("fitted", FITS)
def test_a_fitted_project_reopens_with_identical_results(tmp_path, perkinelmer_file, fitted):
    session = fitted(perkinelmer_file)
    assert session.fit_result is not None

    fresh = reopened(session, tmp_path / "work.specdecon")

    assert fresh.fit_result is not None and not fresh.fit_not_restored
    assert not fresh.results().manual
    # Equality of the dataclasses is equality of every float: nothing is approximate.
    assert fresh.results() == session.results()
    assert fresh.fit_results() == session.fit_results()
    assert everything_visible(fresh) == everything_visible(session)


def test_a_restored_fit_still_goes_out_of_date_with_a_change(tmp_path, perkinelmer_file):
    fresh = reopened(fitted_01(perkinelmer_file), tmp_path / "work.specdecon")

    fresh.set_saturation_threshold(10.0)  # excludes nothing: the data stays as fitted
    assert fresh.fit_result is not None
    fresh.set_saturation_threshold(1.0)

    assert fresh.fit_result is None and fresh.fit_out_of_date
    assert fresh.results().manual


def test_a_fit_that_was_out_of_date_stays_so(tmp_path, perkinelmer_file):
    session = fitted_01(perkinelmer_file)
    session.set_range(high=3.9)
    assert session.fit_out_of_date

    fresh = reopened(session, tmp_path / "work.specdecon")

    assert fresh.fit_result is None and fresh.fit_out_of_date and not fresh.fit_not_restored
    assert fresh.results().manual
    assert everything_visible(fresh) == everything_visible(session)


def test_a_version_1_project_saved_on_a_mac_opens_with_its_fit_on_every_system():
    """A committed file, saved on macOS: CI opens it on Windows too, as another computer.

    Later versions of SpecDecon must keep opening it. The numbers expected here are
    those the session showed when the file was saved.
    """
    session = AnalysisSession()

    session.open_project(FIXTURES / "projects" / "version-1.specdecon")

    assert len(session.spectrum.wavelength_nm) == 601
    assert session.spectrum.metadata.lamp_change_nm == 326.0
    assert session.fit_result is not None and not session.fit_not_restored
    results = session.results()
    assert not results.manual
    assert results.statistics.point_count == 230
    assert results.statistics.r_squared == 0.9555733330736688
    assert results.statistics.reduced_chi_squared == 0.009861241272562403
    first, second, third = results.peaks
    assert [peak.shape for peak in results.peaks] == ["lorentzian", "voigt", "gaussian"]
    assert (first.center_ev.value, first.center_ev.error) == (
        3.055004645678475,
        0.0044110593491581175,
    )
    assert (second.center_ev.value, second.center_ev.error) == (
        3.4999222098626044,
        0.035025181986330846,
    )
    assert second.lorentzian_fraction.value == 5.482632237097107e-09  # at its limit, zero
    assert (third.center_ev.value, third.center_ev.basis) == (3.95, "locked")


# A saved fit that the stored work does not give is not shown


def edited(path, change):
    """The project file at path, changed by hand or by damage that leaves it readable."""
    document = json.loads(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def nudge(numbers, key, factor=1.001):
    numbers[key] *= factor


STALE = {
    "a peak was moved": lambda d: nudge(d["peaks"][1], "center"),
    "the data differ": lambda d: nudge(d["spectrum"]["absorbance"], 250),
    "R² was edited": lambda d: nudge(d["fit"], "r_squared", 0.999),
    "the sum of squares was edited": lambda d: nudge(d["fit"], "residual_sum_squares"),
    "a standard error was edited": lambda d: nudge(d["fit"]["standard_errors"][0], 2),
    "a standard error was invented": lambda d: d["fit"]["standard_errors"][0].__setitem__(2, None),
    "a covariance was edited": lambda d: nudge(d["fit"]["covariances"][1], 4, 1.5),
    "a warning was added": lambda d: d["fit"]["warnings"].append(
        [d["peaks"][0]["id"], "height_zero"]
    ),
    "the point count was edited": lambda d: d["fit"].__setitem__("point_count", 100),
    "a peak got a lock": lambda d: d["peaks"][0]["locked"].append("center"),
}


@pytest.mark.parametrize("change", STALE.values(), ids=STALE.keys())
def test_a_fit_that_does_not_match_the_stored_work_opens_as_not_fitted(
    tmp_path, perkinelmer_file, change
):
    session = fitted_01(perkinelmer_file)
    path = tmp_path / "work.specdecon"
    session.save_project(path)

    fresh = AnalysisSession()
    fresh.open_project(edited(path, change))

    assert fresh.fit_result is None and fresh.fit_results() is None
    assert fresh.fit_not_restored and fresh.fit_out_of_date
    results = fresh.results()
    assert results.manual
    assert all(peak.center_ev.error is None for peak in results.peaks)


def test_pressing_fit_ends_the_not_restored_state(tmp_path, perkinelmer_file):
    path = tmp_path / "work.specdecon"
    fitted_01(perkinelmer_file).save_project(path)
    session = AnalysisSession()
    session.open_project(edited(path, STALE["R² was edited"]))

    session.fit()

    assert session.fit_result is not None and not session.fit_not_restored


# Files that cannot be opened


def refused(path, session):
    """Open path in a session with work in it. Returns the error; the work must stay."""
    before = everything_visible(session)
    with pytest.raises(ProjectError) as caught:
        session.open_project(path)
    assert everything_visible(session) == before
    assert caught.value.path == path
    return caught.value


@pytest.fixture
def saved(tmp_path, perkinelmer_file):
    """A good project file with everything in it: baseline, peaks and a fit."""
    path = tmp_path / "work.specdecon"
    fitted_01(perkinelmer_file).save_project(path)
    return path


@pytest.fixture
def busy(perkinelmer_file):
    return prepared(perkinelmer_file, "Synthetic B 0.05 gl")


def test_a_project_of_a_newer_version_is_refused_by_its_number(saved, busy):
    def newer(document):
        # A later format may be entirely different: only these two keys can be relied on.
        document.clear()
        document.update(format="SpecDecon project", version=6, anything={"else": 1})

    error = refused(edited(saved, newer), busy)

    assert error.reason is ProjectErrorReason.NEWER_VERSION
    assert error.details == {"version": 6, "supported": 5}


@pytest.mark.parametrize(
    "content",
    [b"[1, 2, 3]", b'{"some": "other JSON"}', b'"SpecDecon project"', b"{}", b"42"],
)
def test_json_that_is_not_a_project_is_refused(tmp_path, busy, content):
    path = tmp_path / "other.specdecon"
    path.write_bytes(content)

    assert refused(path, busy).reason is ProjectErrorReason.NOT_PROJECT


@pytest.mark.parametrize(
    "damage",
    [
        lambda data: b"",
        lambda data: data[: len(data) // 2],
        lambda data: data[:-1],
        lambda data: b"\x00\xff\xfe" + data,
        lambda data: bytes(range(256)),
        lambda data: b"[" * 100_000,
        lambda data: data.replace(b'"version": 1', b'"version": ' + b"9" * 10_000),
    ],
    ids=["empty", "cut in half", "last byte lost", "bad bytes", "binary", "deeply nested",
         "endless number"],
)
def test_a_file_that_is_not_readable_json_is_reported_as_damaged(saved, busy, damage):
    saved.write_bytes(damage(saved.read_bytes()))

    assert refused(saved, busy).reason is ProjectErrorReason.DAMAGED


def test_another_kind_of_file_is_refused(perkinelmer_file, busy):
    assert refused(perkinelmer_file(SPECTRUM), busy).reason is ProjectErrorReason.DAMAGED


def test_a_missing_file_is_reported_with_the_systems_reason(tmp_path, busy):
    error = refused(tmp_path / "gone.specdecon", busy)

    assert error.reason is ProjectErrorReason.CANNOT_OPEN
    assert error.details["system_message"]


def put(*where_and_value):
    """A change of one entry: put("axis", "THz"), put("peaks", 0, "fwhm", -1)."""
    *where, key, value = where_and_value

    def change(document):
        for step in where:
            document = document[step]
        document[key] = value

    return change


NONSENSE = {
    "no version": lambda d: d.pop("version"),
    "version zero": put("version", 0),
    "version as text": put("version", "1"),
    "version true": put("version", True),
    "no spectrum": lambda d: d.pop("spectrum"),
    "no peaks": lambda d: d.pop("peaks"),
    "no baseline": put("baseline", None),
    "no metadata": lambda d: d["spectrum"].pop("metadata"),
    "a name that is a number": put("spectrum", "metadata", "sample_name", 5),
    "a broken character in a name": put("spectrum", "metadata", "sample_name", "\ud800"),
    "a bad date": put("spectrum", "metadata", "measured_at", "yesterday"),
    "a bad lamp change": put("spectrum", "metadata", "lamp_change_nm", "326"),
    "arrays of different lengths": lambda d: d["spectrum"]["absorbance"].pop(),
    "no points": lambda d: d["spectrum"].update(wavelength_nm=[], absorbance=[]),
    "a wavelength twice": put("spectrum", "wavelength_nm", 3, 202.0),
    "a negative wavelength": put("spectrum", "wavelength_nm", 0, -200.0),
    "text among the numbers": put("spectrum", "absorbance", 3, "0.5"),
    "a missing number": put("spectrum", "absorbance", 3, None),
    "NaN in the data": put("spectrum", "absorbance", 3, float("nan")),
    "a huge integer": put("spectrum", "absorbance", 3, 10**400),
    "nested arrays": put("spectrum", "absorbance", [[1.0, 2.0]]),
    "an unknown axis": put("axis", "THz"),
    "a formula that is code": put("y_formula", "__import__('os')"),
    "a formula that is a number": put("y_formula", 5),
    "a range end without a unit": put("working_range", "short_end", {"value": 3.0}),
    "a range end at zero": put("working_range", "short_end", {"value": 0.0, "unit": "eV"}),
    "a range with no points": put(
        "working_range", "short_end", {"value": 2.0, "unit": "eV"}
    ),
    "a threshold that is text": put("saturation_threshold", "high"),
    "an unknown interpolation": put("baseline", "interpolation", "Cubist"),
    "snap that is text": put("baseline", "snap_to_spectrum", "yes"),
    "an anchor without x": put("baseline", "anchors", 0, "x", None),
    "an anchor far outside the data": put("baseline", "anchors", 0, "x", "value", 1e300),
    "two anchors at one x": lambda d: d["baseline"]["anchors"].append(
        dict(d["baseline"]["anchors"][0])
    ),
    "subtracted without a baseline": put("baseline", "anchors", []),
    "an anchor too high to calculate with": put("baseline", "anchors", 0, "y", float("inf")),
    "two peaks with one id": put("peaks", 1, "id", 1),
    "a peak id of zero": put("peaks", 0, "id", 0),
    "a peak id that is a fraction": put("peaks", 0, "id", 1.5),
    "a peak outside the data": put("peaks", 0, "center", 0.0),
    "a negative height": put("peaks", 0, "height", -1.0),
    "no width": put("peaks", 0, "fwhm", 0.0),
    "an unknown shape": put("peaks", 0, "shape", "triangle"),
    "a Voigt without a fraction": put("peaks", 0, "shape", "voigt"),
    "a Gaussian with a fraction": put("peaks", 0, "lorentzian_fraction", 0.5),
    "an unknown lock": put("peaks", 0, "locked", ["colour"]),
    "a lock the shape lacks": put("peaks", 0, "locked", ["lorentzian_fraction"]),
    "locks that are text": put("peaks", 0, "locked", "center"),
    "peaks that are not a list": put("peaks", {}),
    "no fit entry": lambda d: d.pop("fit"),
    "a fit that is text": put("fit", "good"),
    "a fit of an unknown parameter": put("fit", "standard_errors", 0, 1, "colour"),
    "a fit with a bad error": put("fit", "standard_errors", 0, 2, "small"),
    "a fit with an unknown warning": put("fit", "warnings", [[1, "too_pretty"]]),
    "a fit with a short x range": put("fit", "x_range", [1.0]),
    "a fit with a fractional count": put("fit", "point_count", 2.5),
    "out of date as text": put("fit_out_of_date", "no"),
}


@pytest.mark.parametrize("change", NONSENSE.values(), ids=NONSENSE.keys())
def test_a_project_with_impossible_contents_is_reported_as_damaged(saved, busy, change):
    assert refused(edited(saved, change), busy).reason is ProjectErrorReason.DAMAGED


def test_a_project_whose_results_cannot_be_computed_is_refused(tmp_path, perkinelmer_file, busy):
    session = fitted_01(perkinelmer_file)
    flat = session.add_peak(3.95, 0.1)  # where the data have nothing to give it
    session.set_peak_lock(flat, PeakParameter.CENTER, True)
    session.set_peak_lock(flat, PeakParameter.FWHM, True)
    session.fit()
    assert [
        warning.peak_id
        for warning in session.fit_result.warnings
        if warning.reason is FitWarningReason.HEIGHT_ZERO
    ] == [flat]  # a peak the fit left without height
    assert session.peaks()[-1].id == flat
    path = tmp_path / "work.specdecon"
    session.save_project(path)

    # Its width changes nothing the saved fit can be checked by, and overflows its area.
    error = refused(edited(path, put("peaks", 2, "fwhm", 1e200)), busy)

    assert error.reason is ProjectErrorReason.DAMAGED


def test_a_refused_project_leaves_a_session_without_work_empty(tmp_path):
    session = AnalysisSession()
    path = tmp_path / "broken.specdecon"
    path.write_bytes(b'{"format": "SpecDecon project", "version": 1}')

    with pytest.raises(ProjectError):
        session.open_project(path)

    assert session.spectrum is None


# The project's file, and changes not saved to it


def test_saving_and_opening_name_the_project_and_a_new_spectrum_ends_it(
    tmp_path, perkinelmer_file
):
    session = AnalysisSession()
    assert session.project_path is None
    session.load(perkinelmer_file(SPECTRUM))
    assert session.project_path is None

    session.save_project(tmp_path / "first.specdecon")
    assert session.project_path == tmp_path / "first.specdecon"
    session.save_project(str(tmp_path / "second.specdecon"))
    assert session.project_path == tmp_path / "second.specdecon"
    session.open_project(tmp_path / "first.specdecon")
    assert session.project_path == tmp_path / "first.specdecon"

    session.load(perkinelmer_file("Synthetic A 0.05 gl"))
    assert session.project_path is None


def test_nothing_is_unsaved_before_the_user_has_done_anything(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    session.set_axis(AxisUnit.NM)
    session.set_snap_to_spectrum(False)
    assert not session.has_unsaved_changes  # no spectrum: nothing a file could hold

    session.load(perkinelmer_file(SPECTRUM))

    assert not session.has_unsaved_changes
    session.guide.next()  # looking around is not work
    session.results()
    assert not session.has_unsaved_changes


CHANGES = {
    "axis": lambda s: s.set_axis(AxisUnit.NM),
    "wavenumber axis": lambda s: s.set_axis(AxisUnit.CM1),
    "custom axis": lambda s: s.set_custom_axis("1/λ"),
    "formula": lambda s: s.set_y_formula("2*A"),
    "range": lambda s: s.set_range(high=3.9),
    "threshold": lambda s: s.set_saturation_threshold(9.0),
    "interpolation": lambda s: s.set_baseline_interpolation(BaselineInterpolation.LINE),
    "snap": lambda s: s.set_snap_to_spectrum(not s.snap_to_spectrum),
    "new anchor": lambda s: s.add_anchor(3.3, 0.1),
    "moved anchor": lambda s: s.move_anchor(s.anchors()[0].id, 2.35, 0.1),
    "deleted anchor": lambda s: s.delete_anchor(s.anchors()[0].id),
    "new peak": lambda s: s.add_peak(3.2, 0.1),
    "moved peak": lambda s: s.move_peak(s.peaks()[0].id, 2.9, 1.0),
    "shape": lambda s: s.set_peak_shape(s.peaks()[0].id, PeakShape.VOIGT),
    "lock": lambda s: s.set_peak_lock(s.peaks()[0].id, PeakParameter.CENTER, True),
    "removed peak": lambda s: s.remove_peak(s.peaks()[0].id),
    "dismissed hint": lambda s: s.dismiss_baseline_hint(),
    "edge band": lambda s: s.set_edge_band(s.peaks()[0].id, EdgeBand()),
    "edge bands in percent": lambda s: s.set_edge_bands_in_percent(True),
}


@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES.keys())
def test_every_change_of_the_work_is_unsaved_until_saved(tmp_path, perkinelmer_file, change):
    session = reopened(fitted_01(perkinelmer_file), tmp_path / "work.specdecon")
    assert not session.has_unsaved_changes

    change(session)

    assert session.has_unsaved_changes
    session.save_project(tmp_path / "work.specdecon")
    assert not session.has_unsaved_changes


def test_template_peak_numbers_are_a_change_on_their_own(tmp_path, perkinelmer_file):
    session = prepared(perkinelmer_file)
    session.save_template(tmp_path / "own.specdecon-template")
    session.save_project(tmp_path / "work.specdecon")

    # The same peaks, range and settings; only the peaks' template numbers are new.
    session.apply_template(
        read_template(tmp_path / "own.specdecon-template"), keep_baseline=True
    )

    assert sorted(session.template_peak_numbers().values()) == [1, 2, 3]
    assert session.has_unsaved_changes
    fresh = reopened(session, tmp_path / "work.specdecon")
    assert everything_visible(fresh) == everything_visible(session)


def test_a_fit_is_a_change(tmp_path, perkinelmer_file):
    session = fitted_01(perkinelmer_file)
    session.set_range(high=3.9)  # the fit goes out of date
    session.save_project(tmp_path / "work.specdecon")

    session.fit()

    assert session.has_unsaved_changes


def test_subtracting_is_a_change(tmp_path, perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    for energy in (2.3, 4.0):
        session.add_anchor(energy, 0)
    session.save_project(tmp_path / "work.specdecon")

    session.subtract_baseline()

    assert session.has_unsaved_changes
    session.save_project(tmp_path / "work.specdecon")
    session.subtract_baseline()  # the same again
    assert not session.has_unsaved_changes


def test_a_change_taken_back_leaves_nothing_to_save(tmp_path, perkinelmer_file):
    session = prepared(perkinelmer_file)
    session.save_project(tmp_path / "work.specdecon")
    peak = session.peaks()[0]

    session.set_snap_to_spectrum(True)
    session.set_peak_value(peak.id, PeakParameter.HEIGHT, 2.0)
    assert session.has_unsaved_changes
    session.set_snap_to_spectrum(False)
    session.set_peak_value(peak.id, PeakParameter.HEIGHT, peak.height)

    assert not session.has_unsaved_changes


def test_work_on_a_spectrum_that_was_never_saved_counts_as_unsaved(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))

    session.add_peak(3.0, 1.0)

    assert session.has_unsaved_changes
    session.load(perkinelmer_file(SPECTRUM))
    assert not session.has_unsaved_changes


def test_a_project_opened_without_its_fit_has_nothing_to_save(tmp_path, perkinelmer_file):
    path = tmp_path / "work.specdecon"
    fitted_01(perkinelmer_file).save_project(path)
    session = AnalysisSession()

    session.open_project(edited(path, STALE["R² was edited"]))

    # The file still holds everything, so closing now loses nothing.
    assert session.fit_not_restored and not session.has_unsaved_changes


def test_a_project_that_cannot_be_saved_leaves_the_old_file_and_stays_unsaved(
    tmp_path, perkinelmer_file, monkeypatch
):
    session = prepared(perkinelmer_file)
    path = tmp_path / "work.specdecon"
    session.save_project(path)
    kept = path.read_bytes()
    session.add_peak(3.9, 0.2)

    def disk_full(source, target):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", disk_full)
    with pytest.raises(ProjectError) as caught:
        session.save_project(tmp_path / "other.specdecon")
    with pytest.raises(ProjectError):
        session.save_project(path)

    assert caught.value.reason is ProjectErrorReason.CANNOT_WRITE
    assert "No space left" in caught.value.details["system_message"]
    assert path.read_bytes() == kept
    assert [file.name for file in tmp_path.iterdir()] == ["work.specdecon"]
    assert session.has_unsaved_changes and session.project_path == path


def test_there_is_nothing_to_save_without_a_spectrum(tmp_path):
    with pytest.raises(NoSpectrumError):
        AnalysisSession().save_project(tmp_path / "work.specdecon")
    assert list(tmp_path.iterdir()) == []


def test_the_file_is_versioned_json_that_names_no_folder_and_not_the_author(
    tmp_path, perkinelmer_file
):
    path = tmp_path / "work.specdecon"
    fitted_01(perkinelmer_file).save_project(path)

    text = path.read_text(encoding="utf-8")
    document = json.loads(text, parse_constant=pytest.fail)  # strict JSON

    assert (document["format"], document["version"]) == ("SpecDecon project", 1)
    assert str(perkinelmer_file(SPECTRUM).parent) not in text
    assert AUTHOR_LATIN not in text and AUTHOR_CYRILLIC not in text
