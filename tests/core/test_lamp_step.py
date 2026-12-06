"""The lamp-change step: found in the raw data, corrected only when asked.

PerkinElmer exports name the wavelength where the lamp changes (326 nm in the made-up
spectra of tests/fixtures). The step is what the data on the long-wavelength side say at that place minus
what the data on the short side say: it is added to the short side.
"""

import json
from pathlib import Path

import numpy as np
import openpyxl
import pytest
from conftest import SYNTHETIC_WAVELENGTH

from specdecon.core import (
    Action,
    AnalysisSession,
    BaselineInterpolation,
    Batch,
    ExistingFiles,
    InputError,
    InputErrorReason,
    LampStepStatus,
    NoteKind,
    ProjectError,
    ProjectErrorReason,
    TemplateError,
    TemplateErrorReason,
    read_template,
    rows_from_projects,
    write_summary,
)
from test_project_file import edited, everything_visible, reopened

FIXTURES = Path(__file__).parents[1] / "fixtures"

NOISE = 0.0003  # A; about that of the dilute made-up spectra
# The standard error of a step measured from five points on each side with that noise,
# by the textbook formula for the difference of two extrapolated straight lines:
# each end, 2.5 nm beyond its points' middle, has variance (1/5 + 2.5²/10) noise².
STEP_ERROR = (2 * (1 / 5 + 2.5**2 / 10)) ** 0.5 * NOISE


def smooth_spectrum(wavelength):
    """Two broad bands on a sloping background, curving where the lamp changes."""
    return (
        0.05
        + 0.9 * np.exp(-(((wavelength - 355) / 45) ** 2))
        + 0.4 * np.exp(-(((wavelength - 270) / 25) ** 2))
    )


def measured(step, noise=NOISE, seed=20):
    """smooth_spectrum() as the instrument would give it: with noise, and with the short
    side (326 nm and below) lower by step."""
    wavelength = SYNTHETIC_WAVELENGTH
    scatter = np.random.default_rng(seed).normal(0.0, noise, len(wavelength))
    return smooth_spectrum(wavelength) + scatter - np.where(wavelength <= 326, step, 0.0)


def y_by_wavelength(session):
    return dict(zip(session.spectrum.wavelength_nm.tolist(), session.y_values().tolist()))


# Detection


@pytest.mark.parametrize("step", [0.004, -0.004])
def test_a_known_step_is_found(synthetic, step):
    session = synthetic(measured(step))

    found = session.lamp_step()

    assert found.status is LampStepStatus.FOUND
    assert found.at_nm == 326.0
    assert found.size == pytest.approx(step, abs=3 * STEP_ERROR)


@pytest.mark.parametrize("seed", range(12))
def test_without_a_step_none_is_found(synthetic, seed):
    session = synthetic(measured(0.0, seed=seed))

    assert session.lamp_step().status is LampStepStatus.NONE


def test_a_smooth_spectrum_without_any_noise_has_no_step(synthetic):
    session = synthetic(measured(0.0, noise=0.0))

    assert session.lamp_step().status is LampStepStatus.NONE


def test_a_file_that_names_no_lamp_change_is_not_looked_at(tmp_path):
    path = tmp_path / "plain.csv"
    rows = zip(SYNTHETIC_WAVELENGTH, measured(0.004), strict=True)
    path.write_text("".join(f"{wl:.0f},{a:.6f}\n" for wl, a in rows))
    session = AnalysisSession()
    session.load(path)

    assert session.lamp_step() is None
    assert session.lamp_correction is None


def test_without_a_spectrum_there_is_nothing_to_measure():
    assert AnalysisSession().lamp_step() is None


# Correction


@pytest.mark.parametrize("seed", range(8))
def test_the_correction_removes_the_step_to_within_the_noise(synthetic, seed):
    session = synthetic(measured(0.004, seed=seed))
    size = session.lamp_step().size

    session.correct_lamp_step()

    assert session.lamp_correction == size
    left = session.y_values() - smooth_spectrum(session.spectrum.wavelength_nm)
    below = session.spectrum.wavelength_nm <= 326
    # What is left on either side is the noise: no offset between them.
    assert np.abs(left).max() < 5 * NOISE
    assert abs(left[below].mean() - left[~below].mean()) < 3 * STEP_ERROR


def test_the_correction_is_added_at_and_below_the_lamp_change_only(synthetic):
    session = synthetic(measured(0.004))
    before = y_by_wavelength(session)

    session.correct_lamp_step()

    after = y_by_wavelength(session)
    added = session.lamp_correction
    for wavelength in (200.0, 325.0, 326.0):
        assert after[wavelength] == pytest.approx(before[wavelength] + added, abs=1e-12)
    for wavelength in (327.0, 500.0, 800.0):
        assert after[wavelength] == before[wavelength]


# The made-up spectra (scripts/make_synthetic_spectra.py)


def read_by_hand(path):
    """{wavelength: A} straight from the export's text, with none of the program's code."""
    rows = path.read_text(encoding="ascii").split("#DATA")[1].split()
    values = [float(text.replace(",", ".")) for text in rows]
    return dict(zip(values[0::2], values[1::2], strict=True))


def step_by_hand(a):
    """How a person reads the step off the numbers: the rise from 326 to 327 nm beyond
    the usual rise there, taken from the neighbouring 325–326 and 327–328 nm."""
    return (a[327] - a[326]) - ((a[326] - a[325]) + (a[328] - a[327])) / 2


# By hand, from the A at 325, 326, 327 and 328 nm in the files, in A:
#   A 0.01   0.151133 0.153502 0.157169 0.159350   +0.0014
#   A 0.02   0.243619 0.248719 0.257197 0.261708   +0.0037
#   A 0.05   0.527361 0.539776 0.557489 0.569154   +0.0057
# and what the program measures from five points on each side:
@pytest.mark.parametrize(
    "name, by_hand, measured_step",
    [
        ("Synthetic A 0.01 gl", 0.0014, 0.001448),
        ("Synthetic A 0.02 gl", 0.0037, 0.003579),
        ("Synthetic A 0.05 gl", 0.0057, 0.006123),
    ],
)
def test_the_step_in_a_spectrum_agrees_with_reading_it_by_hand(
    perkinelmer_file, name, by_hand, measured_step
):
    path = perkinelmer_file(name)
    assert step_by_hand(read_by_hand(path)) == pytest.approx(by_hand, abs=5e-5)
    session = AnalysisSession()
    session.load(path)

    found = session.lamp_step()

    assert found.status is LampStepStatus.FOUND
    assert found.at_nm == 326.0
    assert found.size == pytest.approx(measured_step, abs=5e-6)
    assert found.size == pytest.approx(by_hand, abs=0.0005)


def test_the_jump_lies_between_326_and_327_nm(perkinelmer_file):
    """So the point at 326 nm belongs to the short side, which is the one corrected."""
    a = read_by_hand(perkinelmer_file("Synthetic A 0.02 gl"))
    rises = {wl: a[wl + 1] - a[wl] for wl in range(322, 331)}

    # The rise is about 0.005 per nm on both sides, except for one jump of 0.0035 more.
    assert rises[325] == pytest.approx(0.0051, abs=5e-5)
    assert rises[326] == pytest.approx(0.0085, abs=5e-5)
    assert rises[327] == pytest.approx(0.0045, abs=5e-5)


@pytest.mark.parametrize("name", ["Synthetic A 0.1 gl", "Synthetic B 0.05 gl"])
def test_a_spectrum_without_a_step_beyond_its_noise_gets_none(perkinelmer_file, name):
    """By hand these read +0.0023 and −0.0008 A, but their increments scatter by as much
    from point to point: in A 0.1 they run 32, 28, 27, 26, 27, 22, 21 thousandths."""
    session = AnalysisSession()
    session.load(perkinelmer_file(name))

    assert session.lamp_step().status is LampStepStatus.NONE
    assert session.lamp_step().size is None


@pytest.mark.parametrize(
    "name, status",
    [
        # A 0.2 reaches A = 10 further into the UV; at 326 nm it is only too noisy
        # (A is 2.019, 2.061, 2.082, 2.152, 2.202 from 326 to 330 nm).
        ("Synthetic A 0.2 gl", LampStepStatus.TOO_NOISY),
        # A 0.5 reads 10.000000 at 324 nm: no light.
        ("Synthetic A 0.5 gl", LampStepStatus.SATURATED),
    ],
)
def test_in_a_saturated_spectrum_the_step_cannot_be_measured(perkinelmer_file, name, status):
    session = AnalysisSession()
    session.load(perkinelmer_file(name))

    assert session.lamp_step().status is status
    assert session.lamp_step().size is None


def test_points_above_the_saturation_threshold_are_not_measured_on(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.05 gl"))  # A is about 0.54 at 326 nm

    session.set_saturation_threshold(0.55)

    assert session.lamp_step().status is LampStepStatus.SATURATED

    session.set_saturation_threshold(1.0)

    assert session.lamp_step().status is LampStepStatus.FOUND


def test_data_that_end_beside_the_lamp_change_cannot_be_measured(tmp_path, perkinelmer_file):
    """A made-up export cut to 800–324 nm: three points are left below the lamp change."""
    header, marker, data = perkinelmer_file("Synthetic A 0.02 gl").read_bytes().partition(
        b"#DATA\r\n"
    )
    kept = data.splitlines(keepends=True)[: 800 - 324 + 1]
    path = tmp_path / "cut"
    path.write_bytes(header.replace(b"\r\n601\r\n", b"\r\n477\r\n") + marker + b"".join(kept))
    session = AnalysisSession()
    session.load(path)

    assert session.lamp_step().status is LampStepStatus.TOO_FEW_POINTS


@pytest.mark.parametrize(
    "name",
    ["Synthetic A 0.1 gl", "Synthetic A 0.2 gl", "Synthetic A 0.5 gl", "Synthetic B 0.05 gl"],
)
def test_without_a_clear_step_there_is_nothing_to_correct(perkinelmer_file, name):
    session = AnalysisSession()
    session.load(perkinelmer_file(name))
    before = session.y_values()

    with pytest.raises(InputError) as refused:
        session.correct_lamp_step()

    assert refused.value.reason is InputErrorReason.NO_LAMP_STEP
    assert session.lamp_correction is None
    assert session.y_values().tobytes() == before.tobytes()
    assert session.undo_action is None


# What the correction changes, and what it must not

STEPPED = "Synthetic A 0.02 gl"


def stepped(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(STEPPED))
    return session


def at_nm(session, wavelength):
    """The index of the point measured at this wavelength."""
    return int(np.flatnonzero(session.spectrum.wavelength_nm == wavelength)[0])


def energy(wavelength):
    return 1239.84193 / wavelength


def test_nothing_is_corrected_without_being_asked(tmp_path, perkinelmer_file):
    """Measuring, and all the work on a spectrum with a step, leave A as measured."""
    session = stepped(perkinelmer_file)
    assert session.lamp_step().status is LampStepStatus.FOUND
    for wavelength in (500, 360, 300):
        session.add_anchor(energy(wavelength), 0.0)
    session.subtract_baseline()
    session.add_peak(3.6, 0.1)
    session.fit()
    session.export_excel(tmp_path / "work.xlsx")
    session.save_project(tmp_path / "work.specdecon")
    reopened = AnalysisSession()
    reopened.open_project(tmp_path / "work.specdecon")

    for each in (session, reopened):
        assert each.lamp_correction is None
        assert each.y_values().tobytes() == each.spectrum.absorbance.tobytes()


def test_the_raw_data_stay_as_measured(perkinelmer_file):
    session = stepped(perkinelmer_file)
    raw = session.spectrum.absorbance.tobytes()

    session.correct_lamp_step()

    assert session.spectrum.absorbance.tobytes() == raw
    # The file reads 0.248719 at 326 nm; 0.003579 is added there.
    assert session.y_values()[at_nm(session, 326)] == pytest.approx(0.252298, abs=5e-6)
    assert session.y_values()[at_nm(session, 327)] == 0.257197


def test_the_y_formula_works_on_the_corrected_absorbance(perkinelmer_file):
    session = stepped(perkinelmer_file)
    session.set_y_formula("2*A + 1")

    session.correct_lamp_step()

    assert session.y_values()[at_nm(session, 326)] == pytest.approx(
        2 * 0.252298 + 1, abs=1e-5
    )


def test_a_new_formula_keeps_the_correction(perkinelmer_file):
    session = stepped(perkinelmer_file)
    session.correct_lamp_step()

    session.set_y_formula("2*A")

    assert session.lamp_correction == pytest.approx(0.003579, abs=5e-6)


def test_saturation_is_still_judged_on_the_measured_absorbance(perkinelmer_file):
    """The limit is the instrument's. A at 326 nm is 0.248719, corrected 0.252298."""
    session = stepped(perkinelmer_file)
    session.correct_lamp_step()

    session.set_saturation_threshold(0.25)

    assert not session.saturated_mask()[at_nm(session, 326)]


def test_the_step_is_still_measured_in_the_raw_data_after_the_correction(perkinelmer_file):
    session = stepped(perkinelmer_file)
    before = session.lamp_step()

    session.correct_lamp_step()

    assert session.lamp_step() == before


def with_baseline(perkinelmer_file):
    """Anchors on both sides of the lamp change, one of them free, subtracted."""
    session = stepped(perkinelmer_file)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    for wavelength in (500, 300, 250):
        session.add_anchor(energy(wavelength), 0.0)
    session.set_snap_to_spectrum(False)
    session.add_anchor(energy(280), 0.2)
    session.set_snap_to_spectrum(True)
    session.subtract_baseline()
    return session


def anchor_ys(session):
    """{wavelength of the anchor: its y}."""
    return {round(1239.84193 / anchor.x): anchor.y for anchor in session.anchors()}


def test_anchors_on_the_curve_move_with_it_and_free_ones_stay(perkinelmer_file):
    session = with_baseline(perkinelmer_file)
    before = anchor_ys(session)
    ids = [anchor.id for anchor in session.anchors()]

    session.correct_lamp_step()

    after = anchor_ys(session)
    added = session.lamp_correction
    for wavelength in (300, 250):  # snapped, below the lamp change
        assert after[wavelength] == pytest.approx(before[wavelength] + added, abs=1e-12)
    assert after[500] == before[500]  # snapped, above it
    assert after[280] == 0.2  # placed by hand
    assert [anchor.id for anchor in session.anchors()] == ids


def test_the_baseline_is_subtracted_again_from_the_corrected_data(perkinelmer_file):
    session = with_baseline(perkinelmer_file)
    before = session.subtraction.subtracted

    session.correct_lamp_step()

    subtracted = session.subtraction.subtracted
    assert subtracted.tobytes() == (session.y_values() - session.baseline_values()).tobytes()
    assert session.fit_y_values() is subtracted
    # On an anchor of the curve it stays zero; far from the short side nothing changed.
    assert subtracted[at_nm(session, 300)] == pytest.approx(0.0, abs=1e-12)
    assert subtracted[at_nm(session, 600)] == before[at_nm(session, 600)]


def test_without_a_subtraction_none_appears(perkinelmer_file):
    session = with_baseline(perkinelmer_file)
    session.set_baseline_interpolation(BaselineInterpolation.SPLINE)  # discards it

    session.correct_lamp_step()

    assert session.subtraction is None


def test_a_new_anchor_snaps_to_the_corrected_curve(perkinelmer_file):
    session = stepped(perkinelmer_file)
    session.correct_lamp_step()

    session.add_anchor(energy(326), 0.0)

    assert session.anchors()[0].y == pytest.approx(0.252298, abs=5e-6)


def everything_of_the_work(session):
    return (session.project_data(), everything_visible(session))


def fitted(perkinelmer_file):
    session = with_baseline(perkinelmer_file)
    session.add_peak(3.7, 0.1)
    session.add_peak(4.3, 0.3)
    session.set_range(2.5, 4.6)
    session.fit()
    return session


def test_a_fit_of_data_the_correction_changes_goes_out_of_date(perkinelmer_file):
    session = fitted(perkinelmer_file)

    session.correct_lamp_step()

    assert session.fit_result is None and session.fit_out_of_date
    assert session.results().manual
    assert len(session.peaks()) == 2  # the peaks are the user's: they stay


def test_a_fit_of_data_the_correction_leaves_alone_stays(perkinelmer_file):
    """All of the range and every anchor lie above the lamp change."""
    session = stepped(perkinelmer_file)
    session.set_range(2.0, 3.5)
    session.add_peak(2.9, 0.1)
    fit = session.fit()

    session.correct_lamp_step()

    assert session.fit_result is fit


@pytest.mark.parametrize("take_back", ["undo", "remove_lamp_correction"])
def test_undo_and_remove_bring_back_exactly_the_data_there_were(perkinelmer_file, take_back):
    session = with_baseline(perkinelmer_file)
    before = everything_of_the_work(session)

    session.correct_lamp_step()
    assert everything_of_the_work(session) != before
    getattr(session, take_back)()

    assert session.lamp_correction is None
    assert everything_of_the_work(session) == before


def test_correcting_and_removing_are_one_step_each(perkinelmer_file):
    session = fitted(perkinelmer_file)
    uncorrected, fit = everything_of_the_work(session), session.fit_result

    session.correct_lamp_step()
    corrected = everything_of_the_work(session)
    assert session.undo_action is Action.CORRECT_LAMP_STEP
    session.fit()
    session.remove_lamp_correction()
    assert session.undo_action is Action.REMOVE_LAMP_CORRECTION

    session.undo()
    assert session.lamp_correction is not None and session.fit_result is not None
    session.undo()  # the fit
    assert everything_of_the_work(session) == corrected
    session.undo()  # the correction
    assert everything_of_the_work(session) == uncorrected
    assert session.fit_result is fit


def test_correcting_twice_and_removing_nothing_are_no_steps(perkinelmer_file):
    session = stepped(perkinelmer_file)
    session.remove_lamp_correction()
    assert session.undo_action is None

    session.correct_lamp_step()
    corrected = session.y_values()
    session.correct_lamp_step()
    session.undo()

    assert session.undo_action is None
    assert session.lamp_correction is None
    session.redo()
    assert session.y_values().tobytes() == corrected.tobytes()


def test_another_spectrum_starts_uncorrected(perkinelmer_file):
    session = stepped(perkinelmer_file)
    session.correct_lamp_step()

    session.load(perkinelmer_file(STEPPED))

    assert session.lamp_correction is None
    assert session.y_values().tobytes() == session.spectrum.absorbance.tobytes()


def test_a_correction_stays_as_applied_when_the_threshold_changes(perkinelmer_file):
    session = stepped(perkinelmer_file)
    session.correct_lamp_step()
    added = session.lamp_correction

    session.set_saturation_threshold(0.2)  # now the step "cannot be measured"

    assert session.lamp_correction == added


# The project file


def version_of(session):
    return json.loads(session.project_data())["version"]


def test_a_project_keeps_the_correction_and_the_fit_made_with_it(tmp_path, perkinelmer_file):
    session = fitted(perkinelmer_file)
    session.correct_lamp_step()
    session.fit()

    fresh = reopened(session, tmp_path / "work.specdecon")

    assert everything_visible(fresh) == everything_visible(session)
    assert fresh.fit_result is not None and not fresh.fit_not_restored
    assert not fresh.has_unsaved_changes
    # The file holds the data as measured, and the correction beside them.
    document = json.loads(session.project_data())
    assert document["spectrum"]["absorbance"] == session.spectrum.absorbance.tolist()
    assert document["lamp_step_correction"] == session.lamp_correction

    fresh.remove_lamp_correction()
    assert fresh.y_values().tobytes() == session.spectrum.absorbance.tobytes()


def test_only_a_corrected_project_needs_the_new_format(perkinelmer_file):
    """An earlier SpecDecon would show the data without the correction, so it must
    refuse such a file. Others stay readable by it."""
    session = stepped(perkinelmer_file)
    assert version_of(session) == 1
    assert "lamp_step_correction" not in json.loads(session.project_data())

    session.correct_lamp_step()

    assert version_of(session) == 3


@pytest.mark.parametrize("take", ["correct_lamp_step", "remove_lamp_correction"])
def test_correcting_and_removing_are_unsaved_changes(tmp_path, perkinelmer_file, take):
    session = stepped(perkinelmer_file)
    if take == "remove_lamp_correction":
        session.correct_lamp_step()
    session.save_project(tmp_path / "work.specdecon")

    getattr(session, take)()

    assert session.has_unsaved_changes


DAMAGED = {
    "a correction that is no number": lambda d: d.update(lamp_step_correction="0.003"),
    "an empty correction": lambda d: d.update(lamp_step_correction=None),
    "a correction in an older format": lambda d: d.update(version=2),
    "no lamp change to correct": lambda d: d["spectrum"]["metadata"].update(
        lamp_change_nm=None
    ),
}


@pytest.mark.parametrize("change", DAMAGED.values(), ids=DAMAGED.keys())
def test_a_project_with_an_impossible_correction_is_refused(tmp_path, perkinelmer_file, change):
    session = stepped(perkinelmer_file)
    session.correct_lamp_step()
    session.save_project(tmp_path / "work.specdecon")
    path = edited(tmp_path / "work.specdecon", change)

    with pytest.raises(ProjectError) as refused:
        AnalysisSession().open_project(path)

    assert refused.value.reason is ProjectErrorReason.DAMAGED


def test_a_version_3_project_saved_on_a_mac_opens_with_its_correction_and_fit():
    """A committed file, saved on macOS: CI opens it on Windows too. Later versions of
    SpecDecon must keep opening it. Never rewrite it to make this pass; it was made, once,
    from a made-up spectrum by scripts/make_old_format_fixtures.py."""
    session = AnalysisSession()

    session.open_project(FIXTURES / "projects" / "version-3.specdecon")

    assert session.lamp_correction == 0.003578999999999888
    assert session.fit_result is not None and not session.fit_not_restored
    assert session.results().statistics.r_squared == 0.8268299578603089
    first, second = session.results().peaks
    assert (first.center_ev.value, second.center_ev.value) == (3.08883285515239, 3.655982606493795)


# Excel export


def workbook_of(session, path):
    session.export_excel(path)
    return openpyxl.load_workbook(path)


def column(sheet, title):
    titles = [cell.value for cell in sheet[1]]
    at = titles.index(title) + 1
    return [sheet.cell(row, at).value for row in range(2, 603)]


def info(book):
    return {row[0]: row[1:3] for row in book["Info"].iter_rows(values_only=True) if row[0]}


CORRECTED_COLUMN = "Absorbance, lamp-step corrected (A)"


def test_the_workbook_says_what_was_corrected(tmp_path, perkinelmer_file):
    session = fitted(perkinelmer_file)
    session.correct_lamp_step()
    session.fit()

    book = workbook_of(session, tmp_path / "work.xlsx")

    value, unit = info(book)["Lamp-step correction (A)"]
    assert value == pytest.approx(session.lamp_correction, rel=1e-12)  # Excel keeps ~16 digits
    assert unit == "added to the measured A at 326 nm and below"
    data = book["Data"]
    assert column(data, "Absorbance (A)") == session.spectrum.absorbance.tolist()
    # (Excel keeps about 16 digits.)
    assert column(data, CORRECTED_COLUMN) == pytest.approx(session.y_values().tolist(), rel=1e-12)


def test_the_charts_plot_the_corrected_absorbance(tmp_path, perkinelmer_file):
    session = stepped(perkinelmer_file)  # no subtraction: the peaks describe A itself
    session.add_peak(4.3, 0.3)
    session.correct_lamp_step()

    book = workbook_of(session, tmp_path / "work.xlsx")

    titles = [cell.value for cell in book["Data"][1]]
    letter = openpyxl.utils.get_column_letter(titles.index(CORRECTED_COLUMN) + 1)
    data_series = book["Chart"]._charts[0].series[0]
    assert data_series.yVal.numRef.f.startswith(f"'Data'!${letter}$")


def test_without_a_correction_the_workbook_does_not_mention_one(tmp_path, perkinelmer_file):
    session = fitted(perkinelmer_file)

    book = workbook_of(session, tmp_path / "work.xlsx")

    assert "Lamp-step correction (A)" not in info(book)
    assert CORRECTED_COLUMN not in [cell.value for cell in book["Data"][1]]


def test_a_corrected_workbook_opens_as_the_measured_spectrum(tmp_path, perkinelmer_file):
    session = fitted(perkinelmer_file)
    session.correct_lamp_step()
    session.export_excel(tmp_path / "work.xlsx")
    fresh = AnalysisSession()

    fresh.load(tmp_path / "work.xlsx")

    assert fresh.spectrum.absorbance.tolist() == session.spectrum.absorbance.tolist()


def test_an_export_from_before_the_correction_no_longer_shows_the_results(
    tmp_path, perkinelmer_file
):
    session = stepped(perkinelmer_file)
    session.add_peak(4.3, 0.3)
    session.export_excel(tmp_path / "work.xlsx")
    assert session.is_exported

    session.correct_lamp_step()

    assert not session.is_exported


# Templates


def template_from(session, path):
    session.save_template(path)
    return read_template(path)


def corrected_template(perkinelmer_file, path, anchors_at=(500, 300, 250)):
    """The way the 0.02 g/L spectrum was decomposed, with its step corrected."""
    session = stepped(perkinelmer_file)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    session.correct_lamp_step()
    for wavelength in anchors_at:
        session.add_anchor(energy(wavelength), 0.0)
    session.subtract_baseline()
    session.add_peak(4.3, 0.1)
    return template_from(session, path)


def opened(perkinelmer_file, name):
    session = AnalysisSession()
    session.load(perkinelmer_file(name))
    return session


def test_a_template_of_corrected_work_asks_for_the_correction(tmp_path, perkinelmer_file):
    template = corrected_template(perkinelmer_file, tmp_path / "t.specdecon-template")

    assert template.correct_lamp_step
    document = json.loads((tmp_path / "t.specdecon-template").read_text(encoding="utf-8"))
    # An earlier version would leave the step in, so it must refuse the file.
    assert document["version"] == 2 and document["correct_lamp_step"] is True


def test_a_template_of_uncorrected_work_is_written_as_before(tmp_path, perkinelmer_file):
    session = stepped(perkinelmer_file)
    session.add_peak(4.3, 0.1)

    template = template_from(session, tmp_path / "t.specdecon-template")

    assert not template.correct_lamp_step
    document = json.loads((tmp_path / "t.specdecon-template").read_text(encoding="utf-8"))
    assert document["version"] == 1 and "correct_lamp_step" not in document


def test_each_spectrum_gets_its_own_measured_step(tmp_path, perkinelmer_file):
    template = corrected_template(perkinelmer_file, tmp_path / "t.specdecon-template")
    session = opened(perkinelmer_file, "Synthetic A 0.05 gl")

    applied = session.apply_template(template)

    assert applied.lamp_step_left is None
    assert session.lamp_correction == pytest.approx(0.006123, abs=5e-6)  # not 0.003579
    # The baseline was drawn on the corrected curve: A at 300 nm plus the step.
    at_300 = read_by_hand(perkinelmer_file("Synthetic A 0.05 gl"))[300]
    assert anchor_ys(session)[300] == pytest.approx(at_300 + session.lamp_correction)
    assert session.subtraction.subtracted[at_nm(session, 300)] == pytest.approx(0, abs=1e-12)


@pytest.mark.parametrize(
    "name, why",
    [
        ("Synthetic A 0.1 gl", LampStepStatus.NONE),
        ("Synthetic A 0.2 gl", LampStepStatus.TOO_NOISY),
        ("Synthetic A 0.5 gl", LampStepStatus.SATURATED),
    ],
)
def test_where_no_step_is_clear_a_template_corrects_nothing_and_says_why(
    tmp_path, perkinelmer_file, name, why
):
    template = corrected_template(perkinelmer_file, tmp_path / "t.specdecon-template")
    session = opened(perkinelmer_file, name)

    applied = session.apply_template(template)

    assert session.lamp_correction is None
    assert applied.lamp_step_left is why


def test_a_file_that_names_no_lamp_change_takes_the_template_uncorrected(
    tmp_path, perkinelmer_file
):
    template = corrected_template(perkinelmer_file, tmp_path / "t.specdecon-template")
    raw = read_by_hand(perkinelmer_file(STEPPED))
    path = tmp_path / "plain.csv"
    path.write_text("".join(f"{wl:.0f},{a:.6f}\n" for wl, a in raw.items()))
    session = AnalysisSession()
    session.load(path)

    applied = session.apply_template(template)

    assert session.lamp_correction is None
    assert applied.lamp_step_left is LampStepStatus.NO_LAMP_CHANGE


@pytest.mark.parametrize("keep_baseline", [False, True])
def test_a_template_that_asks_for_no_correction_leaves_the_users(
    tmp_path, perkinelmer_file, keep_baseline
):
    source = stepped(perkinelmer_file)
    source.add_anchor(energy(500), 0.0)
    source.add_anchor(energy(300), 0.0)
    source.subtract_baseline()
    source.add_peak(4.3, 0.1)
    template = template_from(source, tmp_path / "t.specdecon-template")
    session = stepped(perkinelmer_file)
    session.correct_lamp_step()
    added = session.lamp_correction

    applied = session.apply_template(template, keep_baseline=keep_baseline)

    assert session.lamp_correction == added and applied.lamp_step_left is None


def test_keeping_the_baseline_its_anchors_on_the_curve_follow_the_correction(
    tmp_path, perkinelmer_file
):
    template = corrected_template(perkinelmer_file, tmp_path / "t.specdecon-template")
    session = with_baseline(perkinelmer_file)
    before = anchor_ys(session)
    ids = [anchor.id for anchor in session.anchors()]
    old = session.subtraction

    session.apply_template(template, keep_baseline=True)

    after = anchor_ys(session)
    assert after[300] == pytest.approx(before[300] + session.lamp_correction, abs=1e-12)
    assert after[500] == before[500] and after[280] == 0.2
    assert [anchor.id for anchor in session.anchors()] == ids
    assert session.subtraction is not old
    assert session.subtraction.subtracted.tobytes() == (
        session.y_values() - session.baseline_values()
    ).tobytes()


def test_applying_such_a_template_is_one_step_with_the_correction_in_it(
    tmp_path, perkinelmer_file
):
    template = corrected_template(perkinelmer_file, tmp_path / "t.specdecon-template")
    session = fitted(perkinelmer_file)
    before = everything_of_the_work(session)

    session.apply_template(template)
    assert session.lamp_correction is not None

    session.undo()

    assert everything_of_the_work(session) == before
    assert session.undo_action is Action.FIT


def test_a_correction_newly_applied_with_the_same_anchors_subtracts_again(
    tmp_path, perkinelmer_file
):
    """All anchors lie above the lamp change, so they do not move; the data still do."""
    template = corrected_template(
        perkinelmer_file, tmp_path / "t.specdecon-template", anchors_at=(600, 500)
    )
    session = stepped(perkinelmer_file)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    for wavelength in (600, 500):
        session.add_anchor(energy(wavelength), 0.0)
    session.subtract_baseline()

    session.apply_template(template)

    assert session.subtraction.subtracted.tobytes() == (
        session.y_values() - session.baseline_values()
    ).tobytes()


def test_a_template_saved_with_the_correction_goes_on_opening(perkinelmer_file):
    """Never rewrite the fixture to make this pass: later versions must read the files users
    have. (scripts/make_old_format_fixtures.py made it, once, from a made-up spectrum.)"""
    template = read_template(FIXTURES / "templates" / "version-2.specdecon-template")
    session = opened(perkinelmer_file, "Synthetic A 0.05 gl")

    session.apply_template(template)

    assert template.correct_lamp_step
    assert session.lamp_correction == pytest.approx(0.006123, abs=5e-6)
    assert [peak.center for peak in session.peaks()] == [4.3]
    assert len(session.anchors()) == 3 and session.subtraction is not None


@pytest.mark.parametrize(
    "damage",
    [
        lambda d: d.pop("correct_lamp_step"),
        lambda d: d.update(correct_lamp_step=1),
        lambda d: d.update(version=1),
    ],
    ids=["missing", "not a flag", "in the older format"],
)
def test_a_template_with_a_damaged_lamp_step_entry_is_refused(
    tmp_path, perkinelmer_file, damage
):
    path = tmp_path / "t.specdecon-template"
    corrected_template(perkinelmer_file, path)

    with pytest.raises(TemplateError) as refused:
        read_template(edited(path, damage))

    assert refused.value.reason is TemplateErrorReason.DAMAGED


# The batch and the summary

CORRECTION_COLUMN = "Lamp-step correction (A)"


def batch_template(perkinelmer_file, path, correct):
    """The batch tests' decomposition of the 0.02 g/L spectrum, its step corrected or not."""
    session = stepped(perkinelmer_file)
    if correct:
        session.correct_lamp_step()
    session.set_range(2.3, 5.4)
    session.set_saturation_threshold(4.0)
    for at in (1.6, 1.9, 2.15, 2.35):
        session.add_anchor(at, 0.0)
    session.subtract_baseline()
    for center in (3.03, 3.72, 4.52, 5.22):
        session.add_peak(center, 0.0)
    session.fit()
    return template_from(session, path)


def summary_table(path):
    sheet = openpyxl.load_workbook(path)["Summary"]
    headers = [cell.value for cell in sheet[1] if cell.value is not None]
    rows = {}
    for row in sheet.iter_rows(min_row=2):
        if row[0].value is None:
            break
        rows[row[0].value] = {title: cell.value for title, cell in zip(headers, row)}
    return headers, rows


def under_the_table(path):
    sheet = openpyxl.load_workbook(path)["Summary"]
    return " ".join(str(row[0].value) for row in sheet.iter_rows() if row[0].value)


SERIES = [f"Synthetic A {each} gl" for each in ("0.01", "0.02", "0.05", "0.1", "0.2", "0.5")]


def test_the_batch_corrects_each_spectrum_by_its_own_step_and_says_so(
    tmp_path, perkinelmer_file
):
    template = batch_template(perkinelmer_file, tmp_path / "t.specdecon-template", True)
    folder = tmp_path / "out"
    folder.mkdir()
    batch = Batch(
        template, [perkinelmer_file(name) for name in SERIES], folder,
        existing=ExistingFiles.SKIP,
    )

    batch.run()
    path = batch.write_summary()

    applied = [row.lamp_correction for row in batch.rows]
    assert applied[:3] == pytest.approx([0.001448, 0.003579, 0.006123], abs=5e-6)
    assert applied[3:] == [None, None, None]
    left = [
        [note.kind for note in row.notes if note.kind.value.startswith("lamp_step")]
        for row in batch.rows
    ]
    assert left == [
        [], [], [],
        [NoteKind.LAMP_STEP_NONE],
        [NoteKind.LAMP_STEP_TOO_NOISY],
        [NoteKind.LAMP_STEP_SATURATED],
    ]
    headers, rows = summary_table(path)
    in_cells = [  # Excel keeps about 16 digits
        None if each is None else pytest.approx(each, rel=1e-14) for each in applied
    ]
    assert [rows[name][CORRECTION_COLUMN] for name in SERIES] == in_cells
    assert headers.index(CORRECTION_COLUMN) == headers.index("Source file") - 1
    assert "the lamp change" in under_the_table(path)
    assert "Lamp-step correction not made" in rows["Synthetic A 0.5 gl"]["Notes"]
    for name, correction in zip(SERIES, applied, strict=True):
        project = AnalysisSession()
        project.open_project(folder / f"{name}.specdecon")
        assert project.lamp_correction == correction
        assert project.fit_result is not None and not project.fit_not_restored

    # Made again from the saved projects, the column is the same.
    again = rows_from_projects(folder)
    assert [row.lamp_correction for row in again] == applied
    write_summary(tmp_path / "again.xlsx", again)
    _, rows = summary_table(tmp_path / "again.xlsx")
    assert [rows[name][CORRECTION_COLUMN] for name in SERIES] == in_cells


def test_a_summary_of_uncorrected_work_has_no_column_for_it(tmp_path, perkinelmer_file):
    template = batch_template(perkinelmer_file, tmp_path / "t.specdecon-template", False)
    folder = tmp_path / "out"
    folder.mkdir()
    batch = Batch(
        template, [perkinelmer_file(SERIES[1])], folder, existing=ExistingFiles.SKIP
    )

    batch.run()

    headers, _ = summary_table(batch.write_summary())
    assert CORRECTION_COLUMN not in headers
    assert not any(note.kind.value.startswith("lamp_step") for note in batch.rows[0].notes)


@pytest.mark.parametrize(
    "status",
    [status for status in LampStepStatus if status is not LampStepStatus.FOUND],
)
def test_every_reason_for_leaving_a_step_has_a_note(status):
    assert NoteKind(f"lamp_step_{status.value}")
