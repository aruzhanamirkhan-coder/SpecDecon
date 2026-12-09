"""The summary of several spectra: one row for each, and the workbook of the rows.

A row is what one session's work shows: its status, results(), which template peak
each peak is, and notes on what to look at. The batch (batch.py) makes rows as it
goes; rows_from_projects() makes them from saved projects, so that corrections made
by hand are in them.

Peaks of different spectra share a column if they have the same template number
(AnalysisSession.template_peak_numbers). Peaks added by hand have none and get
columns of their own. A project no template was applied to has no numbers at all:
its peaks take their places in its own order, and its row says so.

The workbook's numbers, marks and number formats are those of a spectrum's own
export (excel_export.py). All its texts are English.
"""

import math
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from statistics import median

from openpyxl import Workbook

from specdecon import CITE_URL, __version__
from specdecon.batch_text import notes_text, status_text
from specdecon.core import labels
from specdecon.core.errors import ExportError, ExportErrorReason, ProjectError, SpecDeconError
from specdecon.core.excel_export import (
    WARNING_FONT,
    put_cell,
    put_header,
    put_notes,
    put_quantity,
    set_widths,
)
from specdecon.core.export_file import write_file
from specdecon.core.project_file import PROJECT_SUFFIX
from specdecon.core.results import PeakResult, Quantity, Results
from specdecon.core.session import AnalysisSession
from specdecon.core.units import AxisUnit
from specdecon.i18n import Language, Translator

SUMMARY_NAME = "summary.xlsx"

_NAME_WIDTH = 30
_STATUS_WIDTH = 14
_NUMBER_WIDTH = 15
_MARK_WIDTH = 7
_NOTES_WIDTH = 60
_FOOTNOTE_COLUMNS = 8
_MOST_PLACES = 3  # stretches of a too high baseline that a note names


class RowStatus(StrEnum):
    FITTED = "fitted"  # the numbers are those of a fit
    MANUAL = "manual"  # peaks that are not fitted, or none
    FAILED = "failed"  # no numbers: see the row's error


class NoteKind(StrEnum):
    """What a row's reader should know. Each needs a batch.note.<value> string."""

    SATURATED = "saturated"  # details: count
    ANCHORS_SKIPPED = "anchors_skipped"  # details: count
    BASELINE_ABOVE = "baseline_above"  # details: places, unit
    FIT_NOT_RESTORED = "fit_not_restored"
    FIT_OUT_OF_DATE = "fit_out_of_date"
    NO_PEAKS = "no_peaks"
    # details: peaks, the columns' names, e.g. "Peak 5"
    EDGE_BANDS_LEFT_OUT = "edge_bands_left_out"
    EDGE_BANDS_COUNTED = "edge_bands_counted"
    NO_TEMPLATE = "no_template"
    MISSING_PEAKS = "missing_peaks"  # details: peaks, e.g. "2, 3"
    ADDED_PEAKS = "added_peaks"  # details: count
    OTHER_BAND = "other_band"  # details: peaks; see check_bands()
    KEPT_PROJECT = "kept_project"
    KEPT_FILE = "kept_file"  # details: file
    EXPORT_FAILED = "export_failed"  # details: file; error
    UNFITTED_PROJECT = "unfitted_project"
    OLD_FILES = "old_files"  # details: files
    # The template asked for the lamp-change step to be corrected, and it was not:
    # "lamp_step_" and the LampStepStatus that says why.
    LAMP_STEP_NONE = "lamp_step_none"
    LAMP_STEP_SATURATED = "lamp_step_saturated"
    LAMP_STEP_TOO_NOISY = "lamp_step_too_noisy"
    LAMP_STEP_TOO_FEW_POINTS = "lamp_step_too_few_points"
    LAMP_STEP_NO_LAMP_CHANGE = "lamp_step_no_lamp_change"


@dataclass(frozen=True)
class Note:
    kind: NoteKind
    details: Mapping[str, object] = field(default_factory=dict)
    error: SpecDeconError | None = None


@dataclass(frozen=True)
class SummaryRow:
    """One spectrum of a summary."""

    name: str  # that of its project file, without the ending
    status: RowStatus
    source_file: str  # the spectrum file's name; "" if that is not known
    project: Path | None = None  # the project file that holds this work, if any
    results: Results | None = None  # None for a failed row and without peaks
    # {peak id: template number} of results' peaks; those added by hand are not in it.
    template_numbers: Mapping[int, int] = field(default_factory=dict)
    # How many peaks the template had; 0 if no template was applied.
    template_peak_count: int = 0
    # The lamp-step correction applied to the spectrum, in A; None without one.
    lamp_correction: float | None = None
    error: SpecDeconError | None = None  # of a failed row
    notes: tuple[Note, ...] = ()

    def numbered_peaks(self) -> dict[int, PeakResult]:
        """{column number: the peak}, for the peaks in the template's columns."""
        if self.results is None:
            return {}
        if not self.template_peak_count:
            return {peak.number: peak for peak in self.results.peaks}
        return {
            self.template_numbers[peak.peak_id]: peak
            for peak in self.results.peaks
            if peak.peak_id in self.template_numbers
        }

    def added_peaks(self) -> list[PeakResult]:
        """The peaks that are not in the template's columns."""
        if self.results is None or not self.template_peak_count:
            return []
        return [p for p in self.results.peaks if p.peak_id not in self.template_numbers]


def row_of(
    session: AnalysisSession, name: str, project: Path | None, notes: Sequence[Note] = ()
) -> SummaryRow:
    """The row of a session's work as it is now. notes come first among its notes."""
    results = session.results()
    fitted = results is not None and not results.manual
    row = SummaryRow(
        name=name,
        status=RowStatus.FITTED if fitted else RowStatus.MANUAL,
        source_file=session.spectrum.metadata.file_name,
        project=project,
        results=results,
        template_numbers=session.template_peak_numbers(),
        template_peak_count=session.template_peak_count,
        lamp_correction=session.lamp_correction,
    )
    return replace(row, notes=(*notes, *_notes_on(session, row)))


def _notes_on(session: AnalysisSession, row: SummaryRow) -> list[Note]:
    notes = []
    if session.fit_not_restored:
        notes.append(Note(NoteKind.FIT_NOT_RESTORED))
    elif session.fit_out_of_date:
        notes.append(Note(NoteKind.FIT_OUT_OF_DATE))
    if row.results is None:
        notes.append(Note(NoteKind.NO_PEAKS))
    elif not row.template_peak_count:
        notes.append(Note(NoteKind.NO_TEMPLATE))
    missing = set(range(1, row.template_peak_count + 1)) - set(row.numbered_peaks())
    if missing:
        peaks = ", ".join(map(str, sorted(missing)))
        notes.append(Note(NoteKind.MISSING_PEAKS, {"peaks": peaks}))
    if row.added_peaks():
        notes.append(Note(NoteKind.ADDED_PEAKS, {"count": len(row.added_peaks())}))
    edge_bands = _edge_band_columns(row)
    if edge_bands:
        counted = row.results.edge_bands_in_percent
        kind = NoteKind.EDGE_BANDS_COUNTED if counted else NoteKind.EDGE_BANDS_LEFT_OUT
        notes.append(Note(kind, {"peaks": ", ".join(edge_bands)}))
    saturated = int((session.saturated_mask() & session.range_mask()).sum())
    if saturated:
        notes.append(Note(NoteKind.SATURATED, {"count": saturated}))
    regions = session.baseline_above_regions()
    if regions:
        axis = session.fit_axis
        places = labels.format_places(regions, axis.unit, _MOST_PLACES)
        details = {"places": places, "unit": labels.axis_symbol(axis)}
        notes.append(Note(NoteKind.BASELINE_ABOVE, details))
    return notes


def _edge_band_columns(row: SummaryRow) -> list[str]:
    """The names, as the summary's columns have them, of the row's edge bands."""
    template = [
        labels.PEAK_LABEL.format(number=number)
        for number, peak in sorted(row.numbered_peaks().items())
        if peak.edge_band
    ]
    added = [
        labels.ADDED_PEAK_NAME.format(number=number)
        for number, peak in enumerate(row.added_peaks(), start=1)
        if peak.edge_band
    ]
    return template + added


def check_bands(rows: Sequence[SummaryRow]) -> list[SummaryRow]:
    """The rows, with a note on each whose columns may hold other bands than the rest.

    Fit knows no band's identity: on its way two peaks can change places, or each
    can move on to the next band. A peak is named if its center in eV is nearer to
    where another number lies in the other rows (their median) than to where its own
    number does.
    """
    centers = [
        {
            number: peak.center_ev.value
            for number, peak in row.numbered_peaks().items()
            # Without a template, the numbers do not say which band is which.
            if row.template_peak_count and peak.center_ev.value is not None
        }
        for row in rows
    ]
    checked = []
    for index, row in enumerate(rows):
        others: dict[int, list[float]] = {}
        for other_index, other in enumerate(centers):
            if other_index != index:
                for number, center in other.items():
                    others.setdefault(number, []).append(center)
        usual = {number: median(found) for number, found in others.items()}
        doubtful = [
            number
            for number, center in sorted(centers[index].items())
            if number in usual
            and min(abs(center - place) for place in usual.values())
            < abs(center - usual[number])
        ]
        if doubtful:
            peaks = ", ".join(map(str, doubtful))
            row = replace(row, notes=(Note(NoteKind.OTHER_BAND, {"peaks": peaks}), *row.notes))
        checked.append(row)
    return checked


def project_files(folder: str | os.PathLike) -> list[Path]:
    """The project files of a folder, sorted by name. Hidden files are left alone."""
    try:
        found = [
            path
            for path in Path(folder).iterdir()
            if path.name.lower().endswith(PROJECT_SUFFIX)
            and not path.name.startswith(".")
            and path.is_file()
        ]
    except OSError:
        return []
    return sorted(found, key=lambda path: (path.name.casefold(), path.name))


def rows_from_projects(folder: str | os.PathLike) -> list[SummaryRow]:
    """A row for each project file in a folder, from the work as it is saved.

    A project that cannot be opened gives a failed row. Raises ExportError
    (NO_PROJECTS) if the folder has none.
    """
    paths = project_files(folder)
    if not paths:
        raise ExportError(ExportErrorReason.NO_PROJECTS)
    rows = []
    for path in paths:
        name = path.name[: -len(PROJECT_SUFFIX)]
        session = AnalysisSession()
        try:
            session.open_project(path)
        except ProjectError as error:
            rows.append(SummaryRow(name, RowStatus.FAILED, "", error=error))
        else:
            rows.append(row_of(session, name, path))
    return check_bands(rows)


def write_summary(
    path: str | os.PathLike, rows: Sequence[SummaryRow], footnotes: Sequence[str] = ()
) -> None:
    """Save the rows as a workbook. Rows are written as given: see check_bands().

    Raises ExportError, leaving any file at path as it was, if it cannot be written.
    """
    workbook = _build_workbook(rows, footnotes)
    write_file(path, workbook.save)


# A column of the table: its title, and which quantity of which peak it holds.
_Key = tuple[bool, int, str]  # (added by hand, number, the quantity's header)


def _headers(results: Results) -> list[str]:
    """The quantities a summary compares, headed as in a spectrum's own export. Of
    the centers and widths, those in eV and nm."""
    left_out = {
        labels.unit_header(quantity, unit, results.axis)
        for quantity in ("Center", "FWHM")
        for unit in (AxisUnit.CM1, AxisUnit.CUSTOM)
    }
    return [h for h in labels.result_headers(results)[2:] if h not in left_out]


def _quantities(row: SummaryRow) -> dict[_Key, Quantity]:
    if row.results is None:
        return {}
    wanted = set(_headers(row.results))
    peaks = [(False, number, peak) for number, peak in row.numbered_peaks().items()]
    peaks += [(True, number, peak) for number, peak in enumerate(row.added_peaks(), start=1)]
    return {
        (added, number, header): quantity
        for added, number, peak in peaks
        for header, quantity in zip(
            labels.result_headers(row.results)[2:],  # after "Peak" and "Shape"
            labels.result_quantities(row.results, peak),
            strict=True,
        )
        if quantity is not None and header in wanted
    }


def _columns(rows: Sequence[SummaryRow], quantities: Sequence[dict]) -> list[_Key]:
    """Every quantity of every peak column, peak by peak, in the order of an export."""
    count = max((row.template_peak_count for row in rows), default=0)
    peaks = {(False, number) for number in range(1, count + 1)}
    peaks |= {(added, number) for found in quantities for added, number, _ in found}
    # The order of an export's headers. A header only some rows have, such as the
    # Lorentzian fraction, goes after the one it follows there.
    headers: list[str] = []
    for row in rows:
        place = 0
        for header in [] if row.results is None else _headers(row.results):
            if header not in headers:
                headers.insert(place, header)
            place = headers.index(header) + 1
    present: dict[tuple[bool, int], set[str]] = {}
    for found in quantities:
        for added, number, header in found:
            present.setdefault((added, number), set()).add(header)
    everywhere = set().union(*present.values())
    return [
        (*peak, header)
        for peak in sorted(peaks)
        for header in headers
        # A template peak no row has still gets its columns, empty.
        if header in present.get(peak, everywhere)
    ]


def _build_workbook(rows: Sequence[SummaryRow], footnotes: Sequence[str]) -> Workbook:
    english = Translator(Language.EN)
    quantities = [_quantities(row) for row in rows]
    columns = _columns(rows, quantities)

    workbook = Workbook()
    # openpyxl would name itself as the file's creator. No person is named.
    workbook.properties.creator = labels.PROGRAM_NAME
    sheet = workbook.active
    sheet.title = labels.SUMMARY_SHEET

    titles = [labels.SPECTRUM_LABEL, labels.STATUS_INFO]
    titles += [labels.R_SQUARED_NAME, labels.ADJUSTED_R_SQUARED_NAME]
    widths = [_NAME_WIDTH, _STATUS_WIDTH, _NUMBER_WIDTH, _NUMBER_WIDTH]
    for added, number, header in columns:
        title = (labels.ADDED_PEAK_COLUMN if added else labels.PEAK_COLUMN).format(
            number=number, header=header
        )
        titles += [title, labels.ERROR_COLUMN.format(header=title)]
        titles.append(labels.MARK_COLUMN.format(header=title))
        widths += [_NUMBER_WIDTH, _NUMBER_WIDTH, _MARK_WIDTH]
    corrected = any(row.lamp_correction is not None for row in rows)
    if corrected:
        titles.append(labels.LAMP_CORRECTION_INFO)
        widths.append(_NUMBER_WIDTH)
    titles += [labels.SOURCE_FILE_INFO, labels.NOTES_COLUMN]
    widths += [_NAME_WIDTH, _NOTES_WIDTH]
    put_header(sheet, titles)
    sheet.freeze_panes = "B2"  # the headers and the names stay in view

    for line, (row, found) in enumerate(zip(rows, quantities), start=2):
        put_cell(sheet, line, 1, row.name)
        status = put_cell(sheet, line, 2, status_text(english, row))
        if row.status is not RowStatus.FITTED:
            status.font = WARNING_FONT
        if row.results is not None:
            statistics = row.results.statistics
            values = (statistics.r_squared, statistics.adjusted_r_squared)
            for column, value in enumerate(values, start=3):
                cell = put_cell(sheet, line, column, float(value))
                if math.isfinite(value):
                    cell.number_format = labels.number_format_like(
                        labels.format_r_squared(value)
                    )
        for index, key in enumerate(columns):
            if key in found:
                put_quantity(sheet, line, 5 + 3 * index, found[key])
        if row.lamp_correction is not None:
            cell = put_cell(sheet, line, len(titles) - 2, float(row.lamp_correction))
            cell.number_format = labels.LAMP_CORRECTION_NUMBER_FORMAT
        put_cell(sheet, line, len(titles) - 1, row.source_file)
        put_cell(sheet, line, len(titles), notes_text(english, row))

    set_widths(sheet, widths)
    manual = any(row.results is not None and row.results.manual for row in rows)
    marks = {quantity.basis for found in quantities for quantity in found.values()}
    notes = [*footnotes, *labels.summary_notes(marks)]
    if any(row.results is not None and row.results.edge_band_numbers for row in rows):
        notes.append(labels.SUMMARY_EDGE_BAND_NOTE)
    if corrected:
        notes.append(labels.SUMMARY_LAMP_CORRECTION_NOTE)
    notes.append(labels.MADE_WITH_NOTE.format(version=__version__, url=CITE_URL))
    put_notes(sheet, notes, columns=_FOOTNOTE_COLUMNS, manual=manual)
    return workbook
