"""Make the screenshots of the user guide from the real window, with no display.

    python scripts/guide_screenshots.py [--out FOLDER]

The program is driven the way a user would work on a made-up spectrum of the repository
(tests/fixtures/perkinelmer, written by make_synthetic_spectra.py), once in Russian and once in English, and the pictures are
saved as <FOLDER>/ru/<name>.png and <FOLDER>/en/<name>.png. By default FOLDER is
src/specdecon/help/images, which the guide pages and the builds read. Run it again
after a change to the window, then look at the pictures and commit them.

Nothing is drawn or edited by hand: a picture shows what the program shows, with
these numbers and this machine's fonts. Only the repository's own files are read.
"""

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).parent.parent
try:
    import specdecon  # noqa: F401
except ImportError:  # run from a checkout that is not installed
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np
from PySide6.QtCore import QPoint, QRect, QSettings
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QTableWidget, QWidget

from specdecon.core import BaselineInterpolation, EdgeBand
from specdecon.core.units import BUILT_IN_SCALES, AxisUnit
from specdecon.gui.main_window import MainWindow
from specdecon.i18n import Language

FIXTURES = ROOT / "tests" / "fixtures" / "perkinelmer"
SPECTRUM = FIXTURES / "Synthetic A 0.02 gl"  # four bands and a clear rise towards 200 nm
# A series: three concentrations, and a weak spectrum whose fit needs a second look.
SERIES = [FIXTURES / f"Synthetic {sample} gl" for sample in ("A 0.01", "A 0.02", "A 0.05", "B 0.05")]
DEFAULT_OUT = ROOT / "src" / "specdecon" / "help" / "images"
WINDOW_SIZE = (1280, 800)

# A published way to put a baseline: through the places without absorption and down to
# 200 nm (Zhylkybayeva et al., Sci. Rep. 14, 27812, 2024). The anchor at 303 nm is in the
# valley between the two bands at 338 and 272 nm; the others follow the steep rise towards 200 nm
# closely enough for the baseline to run under the spectrum everywhere.
ANCHORS_TO_200_NM = (800, 700, 600, 540, 303, 296, 230, 225, 220, 217, 214, 212, 209, 206, 203, 200)
# Only where there is no absorption: beyond the last one the baseline is held level.
ANCHORS_WITHOUT_ABSORPTION_NM = (800, 700, 600, 540)
BANDS_NM = (402, 338, 272, 241)  # where the four bands of the made-up spectrum lie
EDGE_BAND_NM = 205

# The pictures, as the guide pages name them.
NAMES = (
    "window",
    "baseline-held",
    "baseline-to-200",
    "suggest",
    "fit",
    "results",
    "edge-band",
    "batch",
)


def energy(nm: float) -> float:
    return float(BUILT_IN_SCALES[AxisUnit.EV].from_nm(nm))


class Studio:
    """The window, and what is needed to photograph it."""

    def __init__(self, app: QApplication, settings_file: Path, language: Language) -> None:
        self.app = app
        settings = QSettings(str(settings_file), QSettings.Format.IniFormat)
        self.window = MainWindow(settings=settings)
        self.window.set_language(language)
        self.window.resize(*WINDOW_SIZE)
        self.window.show()
        self.settle()

    @property
    def session(self):
        return self.window.session

    def settle(self) -> None:
        """Let the window be laid out and drawn."""
        for _ in range(6):
            self.app.processEvents()
            time.sleep(0.03)

    def open_spectrum(self, path: Path) -> None:
        self.session.load(path)
        self.window.show_loaded_spectrum()
        self.settle()

    def put_baseline(self, wavelengths, interpolation=BaselineInterpolation.LINE) -> None:
        self.session.set_baseline_interpolation(interpolation)
        for nm in wavelengths:
            self.session.add_anchor(energy(nm), 0.0)  # snaps onto the spectrum
        self.window.refresh()

    def subtract(self) -> None:
        self.session.subtract_baseline()
        self.window.refresh()
        self.window.plot.include_subtracted()
        self.settle()

    def add_peaks(self, wavelengths) -> list[int]:
        subtracted = self.session.fit_y_values()
        nm = self.session.spectrum.wavelength_nm
        ids = []
        for place in wavelengths:
            height = float(subtracted[np.argmin(abs(nm - place))])
            ids.append(self.session.add_peak(energy(place), height))
        self.window.refresh()
        return ids

    def fit(self) -> None:
        self.window.fit()
        self.settle()

    @staticmethod
    def grab(*widgets: QWidget, upto: int | None = None) -> QImage:
        """The part of a window that holds the widgets, down to the row `upto` if given."""
        window = widgets[0].window()
        area = QRect()
        for widget in widgets:
            area |= QRect(widget.mapTo(window, QPoint()), widget.size())
        if upto is not None:
            area.setBottom(upto)
        return window.grab(area).toImage()


def scenes(studio: Studio, language: Language, output: Path, folder: Path):
    """Yield (name, image) in the order of NAMES."""
    window = studio.window
    plots = window.plots

    studio.open_spectrum(SPECTRUM)
    yield "window", window.grab().toImage()

    # The anchors stop short of 200 nm: the baseline is held level (dashed), and a hint
    # says so. (The spectrum's own information is on the right; it names no person.)
    studio.put_baseline(ANCHORS_WITHOUT_ABSORPTION_NM)
    window.baseline_dock.raise_()
    studio.settle()
    window.baseline_scroll.ensureWidgetVisible(window.baseline_panel.hide_hint)
    studio.settle()
    yield "baseline-held", studio.grab(plots, window.baseline_dock)
    for anchor in list(studio.session.anchors()):
        studio.session.delete_anchor(anchor.id)

    # The published way: anchors down to 200 nm.
    studio.put_baseline(ANCHORS_TO_200_NM)
    studio.subtract()
    window.baseline_scroll.verticalScrollBar().setValue(0)
    studio.settle()
    yield "baseline-to-200", studio.grab(plots, window.baseline_dock)

    # Suggestions only propose: nothing is added until one is accepted.
    window.peaks_dock.raise_()
    window.peaks_panel.suggestions.suggest.click()
    studio.settle()
    yield "suggest", studio.grab(plots, window.peaks_dock)
    studio.session.clear_peak_suggestions()
    window.refresh()

    studio.add_peaks(BANDS_NM)
    studio.fit()
    window.peaks_dock.raise_()
    studio.settle()
    yield "fit", studio.grab(plots, window.peaks_dock)

    window.show_results()
    studio.settle()
    results = window.results_window
    table = results.findChild(QTableWidget)
    rows = sum(table.rowHeight(row) for row in range(table.rowCount()))
    bottom = table.mapTo(results, QPoint()).y() + table.horizontalHeader().height() + rows
    yield "results", studio.grab(results, upto=bottom + 12)
    results.hide()

    template = folder / "template.specdecon-template"
    studio.session.save_template(template)

    # The other way: anchors only where there is no absorption, and an edge band.
    studio.open_spectrum(SPECTRUM)
    studio.put_baseline(ANCHORS_WITHOUT_ABSORPTION_NM, BaselineInterpolation.SPLINE)
    studio.subtract()
    ids = studio.add_peaks((*BANDS_NM, EDGE_BAND_NM))
    studio.session.set_edge_band(ids[-1], EdgeBand())
    studio.fit()
    window.peaks_dock.raise_()
    window.action_zoom_box.setChecked(False)
    studio.settle()
    yield "edge-band", studio.grab(plots, window.peaks_dock)

    batch = window.batch_dialog
    batch.set_template(template)
    batch.add_files(SERIES)
    batch.set_folder(output)
    window.show_batch()
    batch.start()
    deadline = time.monotonic() + 120
    while batch.running and time.monotonic() < deadline:
        studio.app.processEvents()
        time.sleep(0.01)
    studio.settle()
    # Only the table: the paths of the dialog's other fields are those of this machine.
    table = batch.table
    rows = sum(table.rowHeight(row) for row in range(table.rowCount()))
    bottom = table.mapTo(batch, QPoint()).y() + table.horizontalHeader().height() + rows
    yield "batch", studio.grab(table, upto=bottom + 6)
    batch.close()


def make(out: Path) -> list[Path]:
    """Write every picture, in both languages. Returns their paths."""
    app = QApplication.instance() or QApplication([])
    written = []
    with tempfile.TemporaryDirectory() as temporary:
        for language in (Language.RU, Language.EN):
            folder = Path(temporary, language.value)
            output = folder / "batch"
            output.mkdir(parents=True)
            studio = Studio(app, folder / "settings.ini", language)
            studio.window.may_discard_work = lambda: True
            target = out / language.value
            target.mkdir(parents=True, exist_ok=True)
            for name, image in scenes(studio, language, output, folder):
                path = target / f"{name}.png"
                if not image.save(str(path)):
                    raise SystemExit(f"Cannot write {path}")
                written.append(path)
            studio.window.close()
    assert [path.stem for path in written[: len(NAMES)]] == list(NAMES)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="where the pictures go")
    for path in make(parser.parse_args().out):
        print(path)


if __name__ == "__main__":
    main()
