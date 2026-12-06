"""Write the project and template files that the tests keep to prove that old formats open.

tests/fixtures/projects/version-1 … 5.specdecon are project files of each format
version, and tests/fixtures/templates/version-1 … 4.specdecon-template are template
files of each. The tests open them to check that every later SpecDecon goes on reading
what an earlier one wrote.

They are made here from the made-up spectra of tests/fixtures/perkinelmer (see
make_synthetic_spectra.py): the program loads a spectrum, is given the settings of that
format version, fits, and saves. The current writer writes a format version only as high
as the features of the work need, so each setup below uses exactly the feature that
introduced its version. The one change by hand is the file of version 1, which was
written before workbooks could be opened: its metadata have no "sheet_name" and
"sheet_count".

Nothing in these files comes from a measurement: the spectra, and with them the
anchors, the fitted peaks and the statistics, are made up.

Run it from the repository root; it rewrites the files:

    python scripts/make_old_format_fixtures.py

A file that a released SpecDecon has written must never be replaced by a newer one just
to make a test pass. These files stand for such files, and are rewritten only when the
made-up spectra change; then the numbers that the tests expect from them change with them.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from specdecon.core import (  # noqa: E402
    AnalysisSession,
    AxisUnit,
    BackgroundModel,
    BaselineInterpolation,
    EdgeBand,
    PeakParameter,
    PeakShape,
    read_template,
)

SPECTRA = ROOT / "tests" / "fixtures" / "perkinelmer"
PROJECTS = ROOT / "tests" / "fixtures" / "projects"
TEMPLATES = ROOT / "tests" / "fixtures" / "templates"
EV_NM = 1239.84193


def opened(name: str) -> AnalysisSession:
    session = AnalysisSession()
    session.load(SPECTRA / name)
    return session


def place_anchors(session: AnalysisSession, *energies: float) -> None:
    """Anchors at these places, snapped onto the spectrum (the program's default)."""
    for energy in energies:
        session.add_anchor(energy, 0.0)


def shaped(session: AnalysisSession, key: int, shape: PeakShape) -> int:
    session.set_peak_shape(key, shape)
    return key


def version_1() -> AnalysisSession:
    """The first format: the eV axis, a range, a spline, three peaks of three shapes, one
    of them with a locked centre and no height left after the fit."""
    session = opened("Synthetic A 0.1 gl")
    session.set_range(2.3, 4.0)
    place_anchors(session, 2.3, 4.0)
    session.subtract_baseline()
    shaped(session, session.add_peak(3.08, 1.5), PeakShape.LORENTZIAN)
    shaped(session, session.add_peak(3.68, 0.9), PeakShape.VOIGT)
    flat = session.add_peak(3.95, 0.1)
    session.set_peak_lock(flat, PeakParameter.CENTER, True)
    session.fit()
    return session


def version_2() -> AnalysisSession:
    """Format 2 added the custom axis: here 1/λ, with a range given in cm⁻¹ and anchors on
    the nm axis and on the custom one."""
    session = opened("Synthetic A 0.1 gl")
    session.set_axis(AxisUnit.CM1)
    session.set_range(1e7 / 650, 1e7 / 300)
    session.set_axis(AxisUnit.NM)
    session.add_anchor(780.0, 0.0)
    session.set_custom_axis("1/λ", "Inverse wavelength", "nm⁻¹")
    session.add_anchor(1 / 610, 0.0)
    session.subtract_baseline()
    shaped(session, session.add_peak(1 / 402, 0.0025), PeakShape.LORENTZIAN)
    shaped(session, session.add_peak(1 / 338, 0.0025), PeakShape.VOIGT)
    session.fit()
    return session


def version_3() -> AnalysisSession:
    """Format 3 added the lamp-step correction."""
    session = opened("Synthetic A 0.02 gl")
    session.set_range(2.5, 4.6)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    place_anchors(session, EV_NM / 500, EV_NM / 300, EV_NM / 250)
    session.correct_lamp_step()
    session.subtract_baseline()
    session.add_peak(3.08, 0.2)
    session.add_peak(3.7, 0.1)
    session.fit()
    return session


def version_4() -> AnalysisSession:
    """Format 4 added edge bands: the last of five peaks lies beyond the data's high end."""
    session = opened("Synthetic A 0.02 gl")
    place_anchors(session, EV_NM / 800, EV_NM / 650, EV_NM / 540)
    session.subtract_baseline()
    for centre, height in ((3.08, 0.25), (3.68, 0.2), (4.55, 0.17), (5.2, 0.2)):
        session.add_peak(centre, height)
    edge = session.add_peak(session.x_values().max(), 0.8)
    session.set_edge_band(edge, EdgeBand(margin_ev=1.5, max_fwhm_ev=3.0))
    session.fit()
    return session


def version_5() -> AnalysisSession:
    """Format 5 added the fitted background as the baseline, here an exponential with a
    constant, through seven anchors."""
    session = opened("Synthetic A 0.02 gl")
    session.set_range(2.2, 5.4)
    place_anchors(session, 1.55, 1.8, 2.1, 4.1, 5.9, 6.0, EV_NM / 200)
    session.use_background(BackgroundModel.EXPONENTIAL, constant=True)
    session.subtract_baseline()
    for centre, height in ((3.08, 0.25), (3.68, 0.2), (4.55, 0.17), (5.2, 0.2)):
        session.add_peak(centre, height)
    session.fit()
    return session


def template_1() -> AnalysisSession:
    """Format 1: no lamp-step correction, no edge band, no background. The numbers are
    round ones, as typed in."""
    session = opened("Synthetic A 0.02 gl")
    session.set_range(2.2, 4.8)
    session.set_saturation_threshold(3.0)
    session.set_baseline_interpolation(BaselineInterpolation.BSPLINE)
    place_anchors(session, 2.2, 2.5, 3.2, 4.8)
    first = session.add_peak(2.9, 0.2)
    session.set_peak_value(first, PeakParameter.FWHM, 0.45)
    session.set_peak_lock(first, PeakParameter.CENTER, True)
    second = shaped(session, session.add_peak(3.6, 0.1), PeakShape.VOIGT)
    session.set_peak_value(second, PeakParameter.FWHM, 0.6)
    session.set_peak_value(second, PeakParameter.LORENTZIAN_FRACTION, 0.5)
    return session


def template_2() -> AnalysisSession:
    """Format 2 added the request to correct each spectrum's lamp-change step."""
    session = opened("Synthetic A 0.02 gl")
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    place_anchors(session, EV_NM / 500, EV_NM / 300, EV_NM / 250)
    session.correct_lamp_step()
    session.add_peak(4.3, 0.1)
    return session


def write_project(session: AnalysisSession, version: int) -> None:
    document = json.loads(session.project_data())
    assert document["version"] == version, (document["version"], version)
    if version == 1:  # written before workbooks could be opened
        for name in ("sheet_name", "sheet_count"):
            document["spectrum"]["metadata"].pop(name)
    (PROJECTS / f"version-{version}.specdecon").write_text(
        json.dumps(document, ensure_ascii=False), encoding="utf-8"
    )


def write_template(session: AnalysisSession, version: int) -> None:
    path = TEMPLATES / f"version-{version}.specdecon-template"
    session.save_template(path)
    assert read_template(path) and json.loads(path.read_text("utf-8"))["version"] == version


def main() -> None:
    PROJECTS.mkdir(parents=True, exist_ok=True)
    TEMPLATES.mkdir(parents=True, exist_ok=True)
    for version, make in enumerate((version_1, version_2, version_3, version_4, version_5), 1):
        session = make()
        assert session.fit_result is not None, version
        write_project(session, version)
        print(f"project {version}: R² {session.fit_result.r_squared:.6f},",
              f"warnings {[(w.peak_id, w.reason.value) for w in session.fit_result.warnings]}")
        if version == 4:
            write_template(session, 3)
        if version == 5:
            write_template(session, 4)
    write_template(template_1(), 1)
    write_template(template_2(), 2)


if __name__ == "__main__":
    main()
