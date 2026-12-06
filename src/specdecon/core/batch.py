"""One template over a series of spectra.

Every spectrum gets a session of its own: it is opened, the template is applied with
its baseline, and it is fitted. The work is saved as "<name>.specdecon" in the output
folder, with its Excel and PNG exports if they are asked for, and summary.py puts all
of them in one workbook. A file that fails is recorded in its row, and the batch goes
on with the next.

Nothing already in the folder is replaced unless ExistingFiles.REPLACE says so.
No spectrum of the batch is ever written over, whatever that says.

The batch does one file at a time (run_next()), so that a window can stay in use
between two files; run() does them all. cancel() takes effect between files.
"""

import os
from collections.abc import Callable, Sequence
from enum import StrEnum
from pathlib import Path

from specdecon.core import labels
from specdecon.core.errors import (
    BatchError,
    BatchErrorReason,
    ExportError,
    FitError,
    ProjectError,
    SpecDeconError,
    SpectrumReadError,
    TemplateError,
)
from specdecon.core.project_file import PROJECT_SUFFIX
from specdecon.core.session import AnalysisSession
from specdecon.core.spectrum import SpectrumMetadata
from specdecon.core.summary import (
    SUMMARY_NAME,
    Note,
    NoteKind,
    RowStatus,
    SummaryRow,
    check_bands,
    row_of,
    write_summary,
)
from specdecon.core.template_file import Template

_EXCEL, _PNG = ".xlsx", ".png"
# Added to the name of an export that would otherwise be written over a spectrum of
# the batch or over the summary, as the window does for a single spectrum.
_OWN_NAME = " SpecDecon"


class ExistingFiles(StrEnum):
    """What to do with files that are in the output folder already."""

    REPLACE = "replace"
    # Keep them. A spectrum whose project is there is not processed again: its row,
    # and any export still missing, come from that project. The summary gets a free
    # name, such as "summary (2).xlsx".
    SKIP = "skip"


class Batch:
    def __init__(
        self,
        template: Template,
        files: Sequence[str | os.PathLike],
        folder: str | os.PathLike,
        *,
        existing: ExistingFiles,
        excel: bool = False,
        png: bool = False,
    ) -> None:
        self._template = template
        self._files = tuple(Path(file) for file in files)
        self._folder = Path(folder)
        self._existing = ExistingFiles(existing)
        self._exports = tuple(
            ending for ending, wanted in ((_EXCEL, excel), (_PNG, png)) if wanted
        )
        self._rows: list[SummaryRow] = []
        self._claimed: dict[str, str] = {}  # casefolded name: the first file with it
        self._cancelled = False
        self._summary_path: Path | None = None

    @property
    def folder(self) -> Path:
        return self._folder

    @property
    def file_count(self) -> int:
        return len(self._files)

    @property
    def done_count(self) -> int:
        return len(self._rows)

    @property
    def next_file(self) -> Path | None:
        """The file run_next() would process. None when the batch is over."""
        if self._cancelled or len(self._rows) == len(self._files):
            return None
        return self._files[len(self._rows)]

    @property
    def cancelled(self) -> bool:
        """True if cancel() left some files unprocessed."""
        return self._cancelled and len(self._rows) < len(self._files)

    @property
    def rows(self) -> list[SummaryRow]:
        """A row for each file processed so far, in the order of the files."""
        return check_bands(self._rows)

    def existing_files(self) -> list[Path]:
        """The files this batch would write that are in the folder already.

        If there are any, ask the user what ExistingFiles to run with.
        """
        spectra = {_identity(file) for file in self._files}
        summary = self._folder / SUMMARY_NAME
        wanted = [] if _identity(summary) in spectra else [summary]
        for file in self._files:
            name = _name_of(file)
            wanted += [self._target(name, ending) for ending in (PROJECT_SUFFIX, *self._exports)]
        return [path for path in dict.fromkeys(wanted) if path.exists()]

    def cancel(self) -> None:
        """Stop after the file being processed. What was done stays."""
        self._cancelled = True

    def run_next(self) -> SummaryRow | None:
        """Process the next file and return its row. None when the batch is over."""
        file = self.next_file
        if file is None:
            return None
        name = _name_of(file)
        other = self._claimed.get(name.casefold())
        self._claimed.setdefault(name.casefold(), file.name)
        try:
            if other is not None:
                error = BatchError(BatchErrorReason.SAME_NAME, other=other)
                row = _failed(name, file, error)
            else:
                row = self._process(file, name)
        except Exception as error:  # whatever it is, the other files still count
            message = f"{type(error).__name__}: {error}"
            row = _failed(name, file, BatchError(BatchErrorReason.UNEXPECTED, message=message))
        self._rows.append(row)
        return self.rows[-1]

    def run(self, after_each: Callable[["Batch"], None] | None = None) -> None:
        """Process the files that are left. after_each, which may cancel(), is called
        after each of them."""
        while self.run_next() is not None:
            if after_each is not None:
                after_each(self)

    def write_summary(self) -> Path:
        """Save the summary of the rows in the output folder and return its path.

        Raises ExportError if it cannot be written.
        """
        path = self._summary_path or self._free_summary_path()
        footnotes = []
        if self.cancelled:
            note = labels.CANCELLED_BATCH_NOTE
            footnotes.append(note.format(done=self.done_count, total=self.file_count))
        write_summary(path, self.rows, footnotes)
        self._summary_path = path
        return path

    def _free_summary_path(self) -> Path:
        """summary.xlsx, or the first numbered name after it that may be written.

        Never a spectrum of the batch. A file that is there already may be replaced
        only if it is summary.xlsx itself, which existing_files() names, and
        ExistingFiles.REPLACE was chosen.
        """
        spectra = {_identity(file) for file in self._files}
        usual = path = self._folder / SUMMARY_NAME
        number = 2
        while _identity(path) in spectra or (
            path.exists() and (path != usual or self._existing is ExistingFiles.SKIP)
        ):
            path = self._folder / f"{usual.stem} ({number}){_EXCEL}"
            number += 1
        return path

    def _target(self, name: str, ending: str) -> Path:
        """Where the file of this kind goes: never onto a spectrum or the summary."""
        reserved = {_identity(file) for file in self._files}
        reserved.add(_identity(self._folder / SUMMARY_NAME))
        path = self._folder / f"{name}{ending}"
        while _identity(path) in reserved:
            name += _OWN_NAME
            path = self._folder / f"{name}{ending}"
        return path

    def _process(self, file: Path, name: str) -> SummaryRow:
        project = self._target(name, PROJECT_SUFFIX)
        keep = self._existing is ExistingFiles.SKIP
        session = AnalysisSession()
        if keep and project.exists():
            try:
                session.open_project(project)
            except ProjectError as error:
                return _failed(name, file, error, [Note(NoteKind.KEPT_PROJECT)])
            notes = [Note(NoteKind.KEPT_PROJECT), *self._export(session, name)]
            return row_of(session, name, project, notes)

        try:
            session.load(file)
            applied = session.apply_template(self._template, keep_baseline=False)
        except (SpectrumReadError, TemplateError) as error:
            return _failed(name, file, error, self._old_files(name))
        notes = []
        if applied.anchors_skipped:
            skipped = {"count": applied.anchors_skipped}
            notes.append(Note(NoteKind.ANCHORS_SKIPPED, skipped))
        if applied.lamp_step_left is not None:
            notes.append(Note(NoteKind(f"lamp_step_{applied.lamp_step_left.value}")))
        failure = None
        try:
            session.fit()
        except FitError as error:
            failure = error
        try:
            session.save_project(project)
        except ProjectError as error:
            return _failed(name, file, failure or error, self._old_files(name))
        if failure is not None:
            # The project holds the template's peaks, to be corrected by hand. Exports
            # of them would pass for results, so none are made.
            old = self._old_files(name, but=project)
            notes = [Note(NoteKind.UNFITTED_PROJECT), *old]
            return _failed(name, file, failure, notes, project=project)
        return row_of(session, name, project, [*notes, *self._export(session, name)])

    def _export(self, session: AnalysisSession, name: str) -> list[Note]:
        """Save the exports asked for. A note for each that was not."""
        notes = []
        saves = {_EXCEL: session.export_excel, _PNG: session.export_png}
        for ending in self._exports:
            path = self._target(name, ending)
            if self._existing is ExistingFiles.SKIP and path.exists():
                notes.append(Note(NoteKind.KEPT_FILE, {"file": path.name}))
                continue
            try:
                saves[ending](path)
            except ExportError as error:
                notes.append(Note(NoteKind.EXPORT_FAILED, {"file": path.name}, error))
        return notes

    def _old_files(self, name: str, but: Path | None = None) -> list[Note]:
        """A note on files of a failed spectrum that an earlier run left: they must
        not be taken for this batch's."""
        paths = [self._target(name, ending) for ending in (PROJECT_SUFFIX, *self._exports)]
        old = [path.name for path in paths if path != but and path.exists()]
        return [Note(NoteKind.OLD_FILES, {"files": ", ".join(old)})] if old else []


def _name_of(file: Path) -> str:
    """The name of a spectrum's files, as the window offers it when saving."""
    return SpectrumMetadata(file.name).display_name


def _identity(path: Path) -> str:
    """The same text for two spellings of one file, also where case does not matter."""
    return os.path.realpath(path).casefold()


def _failed(
    name: str,
    file: Path,
    error: SpecDeconError,
    notes: Sequence[Note] = (),
    project: Path | None = None,
) -> SummaryRow:
    return SummaryRow(
        name, RowStatus.FAILED, file.name, project=project, error=error, notes=tuple(notes)
    )
