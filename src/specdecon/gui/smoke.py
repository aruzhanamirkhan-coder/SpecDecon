"""Smoke mode: the program checks itself, without anyone at the keyboard.

    SpecDecon [PROJECT] --smoke-test SPECTRUM [--smoke-log FILE]

It starts the real window, runs STEPS on the given spectrum and exits: 0 if every step
passed, 1 otherwise. With a PROJECT, named as Windows names a double-clicked file, a
step before the others checks that the program, so started, opens it. CI runs it on each built program (see packaging/run_smoke.py), so
that a build with a missing library or Qt plugin fails there and not on a user's computer.
It shows no dialogs and does not touch the user's preferences.

A windowed Windows .exe has no console, so the progress also goes to --smoke-log. It is
written as it happens: after a crash or a hang, the last line says how far it got.

The steps expect the repository's fixture "Synthetic A 0.1 gl". To check more of the
program, append to STEPS; files a step writes belong in SmokeRun.output_dir.
"""

import sys
import tempfile
import time
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import openpyxl
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from specdecon import __version__, help_pages
from specdecon.core import (
    PROJECT_SUFFIX,
    TEMPLATE_SUFFIX,
    AnalysisSession,
    AxisUnit,
    PeakParameter,
    RowStatus,
    read_template,
    rows_from_projects,
    write_summary,
)
from specdecon.gui.main_window import MainWindow
from specdecon.gui.open_requests import command_line_files

FLAG = "--smoke-test"
LOG_FLAG = "--smoke-log"
PASSED = "smoke test passed"

# Where the fixture has a band that one Gaussian on a straight baseline can be fitted to.
_BAND_EV = (2.5, 4.2)


@dataclass(frozen=True)
class SmokeRequest:
    spectrum: Path
    log: Path | None = None
    arguments: tuple[str, ...] = ()  # the command line without the smoke run's options


@dataclass(frozen=True)
class SmokeRun:
    """What a step works with."""

    window: MainWindow
    spectrum: Path
    output_dir: Path  # empty at the start, deleted at the end
    given: tuple[str, ...] = ()  # the files named on the command line


def requested(argv: Sequence[str]) -> SmokeRequest | None:
    """The smoke run asked for on the command line, or None for a normal start."""
    if FLAG not in argv:
        return None

    def value_of(flag: str) -> Path | None:
        if flag not in argv:
            return None
        following = argv[argv.index(flag) + 1 :]
        return Path(following[0]) if following else None

    own = set()  # the places of the smoke run's options and their values
    for flag in (FLAG, LOG_FLAG):
        if flag in argv:
            own |= {argv.index(flag), argv.index(flag) + 1}
    arguments = tuple(argument for place, argument in enumerate(argv) if place not in own)
    # A missing file name becomes a path that cannot be opened, so the run fails.
    return SmokeRequest(value_of(FLAG) or Path(), value_of(LOG_FLAG), arguments)


def _check(condition: object, problem: str) -> None:
    if not condition:  # not assert: that can be switched off
        raise RuntimeError(problem)


def _given_file(run: SmokeRun) -> None:
    """The project named on the command line, which the program opens by itself."""
    path = run.given[0]
    # Tried on the side first: what the window cannot open, or only in part, it says
    # in a box that waits for a click.
    trial = AnalysisSession()
    trial.open_project(path)
    _check(not trial.fit_not_restored, "the given project's fit is not restored")
    requests = QApplication.instance().open_requests
    deadline = time.monotonic() + 60
    while requests.waiting and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.005)
    opened = run.window.session.project_path
    _check(opened == Path(path), f"the given project was not opened, but {opened}")


def _tour(run: SmokeRun) -> None:
    """The first launch's tour, which has every part to show; and Help → Tour again."""
    tour = run.window.tour
    _check(tour.isVisible(), "the tour did not open at the first launch")
    steps = 0
    while tour.isVisible():
        _check(tour.highlighted_widgets() or tour.step_key() in ("project", "template"),
               f"the tour step {tour.step_key()} shows nothing")
        tour.next_button.click()
        steps += 1
        _check(steps < 100, "the tour does not end")
    _check(steps >= 10, f"the tour has only {steps} steps")
    run.window.action_tour.trigger()
    _check(tour.isVisible() and tour.step_key() == "open", "Help → Tour does not start it")
    tour.skip_button.click()
    _check(not tour.isVisible(), "the tour cannot be skipped")


def _open(run: SmokeRun) -> None:
    # Not window.open_file(): it reports a bad file in a dialog that waits for a click.
    run.window.session.load(run.spectrum)
    run.window.show_loaded_spectrum()
    _check(run.window.session.spectrum.wavelength_nm.size, "the spectrum has no points")


def _suggest(run: SmokeRun) -> None:
    """Peak suggestions, drawn: they bring a part of SciPy that nothing else uses."""
    session = run.window.session
    _check(session.suggest_peaks().peaks, "no peaks were suggested")
    run.window.refresh()
    _check(run.window.plot.suggestion_markers(), "the suggestions are not on the plot")
    run.window.grab()
    session.clear_peak_suggestions()
    run.window.refresh()


def _baseline(run: SmokeRun) -> None:
    session = run.window.session
    session.set_range(*_BAND_EV)
    for energy in _BAND_EV:
        session.add_anchor(energy, 0.0)  # snaps onto the spectrum
    session.subtract_baseline()
    run.window.refresh()


def _fit(run: SmokeRun) -> None:
    session = run.window.session
    usable = np.flatnonzero(session.fit_mask())
    y = session.fit_y_values()
    top = usable[np.argmax(y[usable])]
    session.add_peak(float(session.x_values()[top]), float(y[top]))
    session.fit()
    run.window.show_results()
    _check(session.fit_results() and session.formulas(), "the fit gave no results")


def _export(run: SmokeRun) -> None:
    """Both files, written and read back: their libraries load only when they are used."""
    session = run.window.session
    # A name outside ASCII, as folders and files on users' computers may have.
    workbook_path = run.output_dir / "результаты.xlsx"
    figure_path = run.output_dir / "график.png"
    # Not window.export_excel(): that asks for a name in a dialog that waits for a click.
    session.export_excel(workbook_path)
    session.export_png(figure_path)
    run.window.refresh()
    sheets = openpyxl.load_workbook(workbook_path).sheetnames
    _check(len(sheets) == 7, f"the workbook has the sheets {sheets}")
    header = figure_path.read_bytes()[:24]
    _check(header.startswith(b"\x89PNG\r\n"), "the figure is not a PNG file")
    width = int.from_bytes(header[16:20])
    _check(width >= 1800, f"the figure is only {width} pixels wide")
    _check(session.is_exported, "the export was not recorded")


def _undo(run: SmokeRun) -> None:
    """One change, taken back and done again through the window's Undo and Redo."""
    window, session = run.window, run.window.session
    results = session.results()
    peak = session.peaks()[0]
    session.set_peak_value(peak.id, PeakParameter.HEIGHT, peak.height / 2)
    window.refresh()
    changed = session.results()
    _check(changed != results, "the change did not change the results")
    window.action_undo.trigger()
    _check(session.results() == results, "undo did not bring the fit's results back")
    _check(session.is_exported, "after undo the exported files should be current again")
    window.action_redo.trigger()
    _check(session.results() == changed, "redo did not do the change again")
    window.action_undo.trigger()  # the steps after this one expect the fit
    _check(session.results() == results, "the second undo did not bring the fit back")


def _project(run: SmokeRun) -> None:
    """Save the work, and open it again: in a session of its own and in the window."""
    session = run.window.session
    results = session.results()
    path = run.output_dir / f"проект{PROJECT_SUFFIX}"
    # Not window.save_project(): that asks for a name in a dialog that waits for a click.
    session.save_project(path)
    fresh = AnalysisSession()
    fresh.open_project(path)
    _check(fresh.fit_result is not None, "the reopened project has lost the fit")
    _check(fresh.results() == results, "the reopened project gives other results")
    session.open_project(path)
    run.window.show_loaded_spectrum()
    run.window.show_results()
    _check(session.results() == results, "the window's results changed on reopening")
    # Closing the window would otherwise ask about them, and wait for a click.
    _check(not session.has_unsaved_changes, "the saved project counts as unsaved")


def _template(run: SmokeRun) -> None:
    """Save how the spectrum was decomposed, apply it to the same one opened afresh,
    and in the window to changed work, which Undo then takes back."""
    window, session = run.window, run.window.session
    results = session.results()
    path = run.output_dir / f"шаблон{TEMPLATE_SUFFIX}"
    # Not window.save_template() and apply_template(): they wait for clicks.
    session.save_template(path)
    template = read_template(path)
    fresh = AnalysisSession()
    fresh.load(run.spectrum)
    applied = fresh.apply_template(template)
    _check(not applied.anchors_skipped, "anchors were left out on the same spectrum")
    _check(fresh.peaks() == session.peaks(), "the template gave other peaks")
    same = np.array_equal(fresh.subtraction.subtracted, session.subtraction.subtracted)
    _check(same, "the template gave another baseline")

    peak = session.peaks()[0]
    session.set_peak_value(peak.id, PeakParameter.HEIGHT, peak.height / 2)
    session.apply_template(template, keep_baseline=True)
    window.refresh()
    _check(session.peaks()[0].height == peak.height, "the template's height is not back")
    for _ in range(2):  # the template and the change before it
        window.action_undo.trigger()
    _check(session.results() == results, "undo did not bring the fit back")


def _batch(run: SmokeRun) -> None:
    """A batch of two files through its dialog, and the summary made again from the
    projects. The window's own work stays as it was."""
    window, session = run.window, run.window.session
    results = session.results()
    template = run.output_dir / f"серия{TEMPLATE_SUFFIX}"
    session.save_template(template)
    folder = run.output_dir / "пакет"
    folder.mkdir()
    copy = run.output_dir / "второй спектр"
    copy.write_bytes(run.spectrum.read_bytes())

    dialog = window.batch_dialog
    window.show_batch()
    dialog.set_template(template)
    dialog.add_files([run.spectrum, copy])
    dialog.set_folder(folder)  # an empty one: no question that waits for a click
    dialog.excel_box.setChecked(True)
    dialog.start()
    deadline = time.monotonic() + 60
    while dialog.running and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.005)
    _check(not dialog.running, "the batch did not end")
    statuses = [row.status for row in dialog.rows]
    _check(statuses == [RowStatus.FITTED] * 2, f"the batch gave {dialog.table_rows()}")
    _check(len(list(folder.glob(f"*{PROJECT_SUFFIX}"))) == 2, "a project is missing")
    _check(len(list(folder.glob("*.xlsx"))) == 3, "an Excel file is missing")
    _check(dialog.summary_path is not None, "no summary was saved")
    rows = rows_from_projects(folder)
    _check(rows == dialog.rows, "the summary from the projects differs")
    again = run.output_dir / "сводка.xlsx"
    write_summary(again, rows)
    sheet = openpyxl.load_workbook(again)["Summary"]
    _check(sheet.max_row > 2 and sheet.freeze_panes == "B2", "the summary has no table")
    dialog.close()
    _check(session.results() == results, "the batch changed the window's work")


def _wavenumbers(run: SmokeRun) -> None:
    """The same work on the cm⁻¹ axis, then on an axis of the user's own."""
    window, session = run.window, run.window.session
    subtracted = session.subtraction.subtracted.tobytes()
    # The button asks about the peaks in a box that waits for a click.
    window._confirm_removing_peaks = lambda: True
    window.action_axis[AxisUnit.CM1].trigger()
    _check(session.axis is AxisUnit.CM1, "the axis is not cm⁻¹")
    _check(session.subtraction.subtracted.tobytes() == subtracted, "the baseline changed")
    _fit_and_export(run, "волновое число")
    top = session.results().peaks[0]
    wavelength = 1e7 / session.peaks()[0].center
    _check(np.isclose(top.center_nm.value, wavelength), "cm⁻¹ did not convert to nm")

    session.set_custom_axis("1/λ", "1/λ", "nm⁻¹")
    window.show_loaded_spectrum()
    _check(session.subtraction.subtracted.tobytes() == subtracted, "the baseline changed")
    _fit_and_export(run, "своя ось")
    wavelength = 1 / session.peaks()[0].center
    top = session.results().peaks[0]
    _check(np.isclose(top.center_nm.value, wavelength), "the formula was not inverted")
    path = run.output_dir / f"своя ось{PROJECT_SUFFIX}"
    session.save_project(path)
    fresh = AnalysisSession()
    fresh.open_project(path)
    _check(fresh.results() == session.results(), "the custom axis did not come back")


def _fit_and_export(run: SmokeRun, name: str) -> None:
    _fit(run)
    session = run.window.session
    workbook_path = run.output_dir / f"{name}.xlsx"
    session.export_excel(workbook_path)
    session.export_png(run.output_dir / f"{name}.png")
    run.window.refresh()
    headers = [cell.value for cell in openpyxl.load_workbook(workbook_path)["Peaks"][1]]
    for header in ("Center (eV)", "Center (nm)", "Center (cm⁻¹)", "FWHM (cm⁻¹)"):
        _check(header in headers, f"the workbook has no column {header}")


def _csv(run: SmokeRun) -> None:
    """The same data as two-column text, which must open as exactly the same spectrum."""
    session = run.window.session
    original = session.spectrum
    path = run.output_dir / "спектр.csv"
    rows = zip(original.wavelength_nm.tolist(), original.absorbance.tolist(), strict=True)
    path.write_text("".join(f"{x!r},{y!r}\n" for x, y in rows), encoding="utf-8")
    session.load(path)
    run.window.show_loaded_spectrum()
    for name in ("wavelength_nm", "absorbance"):
        same = np.array_equal(getattr(session.spectrum, name), getattr(original, name))
        _check(same, f"the CSV file gave another {name}")


def _licenses(run: SmokeRun) -> None:
    """A build must carry the third-party notices, and About must be able to show them."""
    about = run.window.about_dialog
    run.window.show_about()
    about.notices_dialog.open()
    text = about.notices_dialog.text()
    _check("GNU LESSER GENERAL PUBLIC LICENSE" in text, "the LGPL is not in the notices")
    if getattr(sys, "frozen", False):  # a build, which adds the libraries' own texts
        _check("##### numpy " in text, "the libraries' license texts are not in the build")
    about.notices_dialog.close()
    about.close()


def _guide(run: SmokeRun) -> None:
    """The user guide in both languages: its pages and every picture are in the build."""
    from specdecon.i18n import Language

    window = run.window
    for language in (Language.RU, Language.EN):
        window.set_language(language)
        window.action_user_guide.trigger()
        guide = window.guide_window
        for kind in (help_pages.GUIDE, help_pages.ORIGIN):
            guide._open(help_pages.page(kind, language))  # FileNotFoundError: not bundled
            text = guide.browser.toPlainText()
            _check(len(text) > 1000, f"the {kind} page in {language.value} is empty")
            for name in guide.picture_names():
                _check(not guide.picture(name).isNull(), f"{name} is not in the build")
        guide._show_contents()
        _check(len(guide.picture_names()) >= 8, "the guide has lost its pictures")
        guide.close()
    window.set_language(Language.RU)


# Name and function, run in this order on one window.
STEPS: list[tuple[str, Callable[[SmokeRun], None]]] = [
    ("tour", _tour),
    ("open", _open),
    ("suggest", _suggest),
    ("baseline", _baseline),
    ("fit", _fit),
    ("export", _export),
    ("undo", _undo),
    ("project", _project),
    ("template", _template),
    ("batch", _batch),
    ("wavenumbers", _wavenumbers),
    ("csv", _csv),
    ("licenses", _licenses),
    ("guide", _guide),
]


def run(
    request: SmokeRequest, app: QApplication, start: Callable[[QSettings], MainWindow]
) -> int:
    """Run every step, stopping at the first that fails. Returns the exit code.

    start shows the window the way a normal start does, with the given preferences.
    """
    log = None if request.log is None else request.log.open("w", encoding="utf-8")

    def report(line: str) -> None:
        for stream in (log, sys.stdout):  # stdout is None in a windowed .exe
            if stream is not None:
                print(line, file=stream, flush=True)

    # Qt does not pass on an exception from an event handler (drawing, say): it hands it
    # to the excepthook and carries on. A step during which that happens has failed too.
    unhandled: list[str] = []
    previous_hook = sys.excepthook
    sys.excepthook = lambda *error: unhandled.append("".join(traceback.format_exception(*error)))
    try:
        report(f"SpecDecon {__version__}, Qt platform: {app.platformName()}")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            output_dir = Path(folder, "output")
            output_dir.mkdir()
            settings = QSettings(str(Path(folder, "settings.ini")), QSettings.Format.IniFormat)
            window = start(settings)
            given = tuple(command_line_files(request.arguments))
            smoke_run = SmokeRun(window, request.spectrum, output_dir, given)
            steps = [("given file", _given_file), *STEPS] if given else STEPS
            for name, step in steps:
                report(f"{name}: running")
                try:
                    step(smoke_run)
                    app.processEvents()
                    window.grab()  # draws everything, even if the window is covered
                    _check(not unhandled, "an error was raised while the window was working")
                except Exception:
                    report(f"{name}: FAILED\n{''.join(unhandled)}{traceback.format_exc()}")
                    return 1
                report(f"{name}: ok")
            window.may_discard_work = lambda: True  # no question that waits for a click
            window.close()
        report(PASSED)
        return 0
    except Exception:
        report(f"smoke test FAILED\n{traceback.format_exc()}")
        return 1
    finally:
        sys.excepthook = previous_hook
        if log is not None:
            log.close()
