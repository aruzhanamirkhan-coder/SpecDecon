"""File → Batch…: one template over several spectra.

The dialog only collects the choices and drives core.Batch, which does each file in a
session of its own: the main window's work is never touched. It does one file per
turn of the event loop, so between two files the window answers and Cancel works.

The dialog is not modal and keeps its list of results, so that a project in it can be
opened in the main window and corrected by hand.
"""

from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from specdecon.batch_text import notes_text, status_text
from specdecon.core import (
    Batch,
    ExistingFiles,
    ExportError,
    RowStatus,
    SummaryRow,
    TemplateError,
    read_template,
)
from specdecon.error_text import error_text
from specdecon.gui.fields import set_text, show_text, text_field, text_label
from specdecon.i18n import Translator

_FOLDER_KEY = "batch/folder"
_SPECTRA_FOLDER_KEY = "batch/spectra_folder"
_TEMPLATE_FOLDER_KEY = "template/folder"  # the main window's, for templates
# Long enough for what the file just done changed to be drawn, and for a click on
# Cancel to arrive, before the next one starts.
_PAUSE_MS = 20
_MOST_NAMED = 6  # existing files that the question names
_STATUS_COLUMN_WIDTH = 220


class BatchDialog(QDialog):
    def __init__(
        self,
        translator: Translator,
        settings: QSettings,
        open_project: Callable[[str], None],
        parent=None,
    ) -> None:
        super().__init__(parent)  # not modal: the results are for going through
        self._translator = translator
        self._settings = settings
        self._open_project = open_project
        self._template: Path | None = None
        self._folder: Path | None = None
        self._files: list[Path] = []
        self._batch: Batch | None = None
        self._running = False
        self._summary: Path | None = None
        self._timer = QTimer(self, singleShot=True, interval=_PAUSE_MS)
        self._timer.timeout.connect(self._process_next)
        self._texts: list[tuple] = []  # (a widget's setText, its translation key)

        self.template_field = text_field()
        self.folder_field = text_field()
        for field in (self.template_field, self.folder_field):
            field.setReadOnly(True)
        self.template_button = self._button("batch.choose", self.choose_template)
        self.folder_button = self._button("batch.choose_folder", self.choose_folder)
        self.file_list = QListWidget()
        self.file_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.file_list.itemSelectionChanged.connect(self._enable)
        self.add_button = self._button("batch.add_files", self.choose_files)
        self.remove_button = self._button("batch.remove_files", self.remove_selected)

        choices = QGridLayout()
        choices.addWidget(self._label("batch.template"), 0, 0)
        choices.addWidget(self.template_field, 0, 1)
        choices.addWidget(self.template_button, 0, 2)
        choices.addWidget(self._label("batch.spectra"), 1, 0, Qt.AlignmentFlag.AlignTop)
        choices.addWidget(self.file_list, 1, 1)
        file_buttons = QVBoxLayout()
        file_buttons.addWidget(self.add_button)
        file_buttons.addWidget(self.remove_button)
        file_buttons.addStretch()
        choices.addLayout(file_buttons, 1, 2)
        choices.addWidget(self._label("batch.folder"), 2, 0)
        choices.addWidget(self.folder_field, 2, 1)
        choices.addWidget(self.folder_button, 2, 2)

        self.excel_box = QCheckBox()
        self.png_box = QCheckBox()
        self._texts += [
            (self.excel_box.setText, "batch.excel"),
            (self.png_box.setText, "batch.png"),
        ]
        exports = QHBoxLayout()
        exports.addWidget(self.excel_box)
        exports.addWidget(self.png_box)
        exports.addStretch()

        self.run_button = self._button("batch.run", self.start)
        self.cancel_button = self._button("batch.cancel", self.cancel)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        running = QHBoxLayout()
        running.addWidget(self.run_button)
        running.addWidget(self.cancel_button)
        running.addWidget(self.progress, stretch=1)
        self._message = text_label()
        self._message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.table = QTableWidget(0, 3)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)  # English only
        self.table.setWordWrap(True)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.resizeSection(1, _STATUS_COLUMN_WIDTH)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._enable)
        self.table.cellDoubleClicked.connect(lambda row, _column: self.open_row(row))
        self.open_button = self._button("batch.open", self._open_selected)
        self._hint = text_label()

        layout = QVBoxLayout(self)
        layout.addLayout(choices, stretch=2)
        layout.addLayout(exports)
        layout.addLayout(running)
        layout.addWidget(self._message)
        layout.addWidget(self.table, stretch=3)
        layout.addWidget(self._hint)
        layout.addWidget(self.open_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.resize(950, 680)
        self.retranslate()

    def _button(self, key: str, on_click: Callable[[], object]) -> QPushButton:
        button = QPushButton(autoDefault=False)  # Enter must not start anything
        button.clicked.connect(lambda _checked=False: on_click())
        self._texts.append((button.setText, key))
        return button

    def _label(self, key: str) -> QLabel:
        label = QLabel()
        self._texts.append((label.setText, key))
        return label

    # The choices

    def choose_template(self) -> None:
        tr = self._translator
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("dialog.batch_template.title"),
            str(self._remembered(_TEMPLATE_FOLDER_KEY)),
            tr("dialog.apply_template.filter"),
        )
        if path:
            self.set_template(Path(path))

    def set_template(self, path: Path) -> None:
        """Take a template, unless it cannot be read: then say why."""
        try:
            read_template(path)
        except TemplateError as error:
            self._warn_of_template(path, error)
            return
        self._template = path
        self._settings.setValue(_TEMPLATE_FOLDER_KEY, str(path.parent))
        show_text(self.template_field, str(path))
        self._enable()

    def choose_files(self) -> None:
        tr = self._translator
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("dialog.batch_files.title"),
            str(self._remembered(_SPECTRA_FOLDER_KEY)),
            tr("dialog.open.filter"),
        )
        if paths:
            self.add_files([Path(path) for path in paths])

    def add_files(self, paths: Sequence[Path]) -> None:
        """Add spectra to the list, which is kept sorted by name."""
        found = {*self._files, *paths}
        self._files = sorted(found, key=lambda path: (path.name.casefold(), str(path)))
        self._settings.setValue(_SPECTRA_FOLDER_KEY, str(paths[-1].parent))
        self._show_files()

    def remove_selected(self) -> None:
        selected = {index.row() for index in self.file_list.selectedIndexes()}
        self._files = [file for row, file in enumerate(self._files) if row not in selected]
        self._show_files()

    def _show_files(self) -> None:
        self.file_list.clear()
        for file in self._files:
            self.file_list.addItem(file.name)
            self.file_list.item(self.file_list.count() - 1).setToolTip(str(file))
        self._enable()

    def choose_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self,
            self._translator("dialog.batch_folder.title"),
            str(self._remembered(_FOLDER_KEY)),
        )
        if path:
            self.set_folder(Path(path))

    def set_folder(self, folder: Path) -> None:
        self._folder = folder
        self._settings.setValue(_FOLDER_KEY, str(folder))
        show_text(self.folder_field, str(folder))
        self._enable()

    def _remembered(self, key: str) -> Path:
        last = self._settings.value(key, "", type=str)
        return Path(last) if last and Path(last).is_dir() else Path.home()

    # Running

    @property
    def running(self) -> bool:
        return self._running

    @property
    def rows(self) -> list[SummaryRow]:
        return [] if self._batch is None else self._batch.rows

    @property
    def summary_path(self) -> Path | None:
        """Where the last batch's summary was saved. None before, or if it was not."""
        return self._summary

    def start(self) -> None:
        if self._running or not self._ready():
            return
        try:
            template = read_template(self._template)  # as the file is now
        except TemplateError as error:
            self._warn_of_template(self._template, error)
            return
        if not self._folder.is_dir():
            tr = self._translator
            body = tr("batch.no_folder", folder=str(self._folder))
            QMessageBox.warning(self, tr("batch.title"), body)
            return

        def batch_with(existing: ExistingFiles) -> Batch:
            return Batch(
                template,
                self._files,
                self._folder,
                existing=existing,
                excel=self.excel_box.isChecked(),
                png=self.png_box.isChecked(),
            )

        batch = batch_with(ExistingFiles.SKIP)
        existing = batch.existing_files()
        if existing:
            chosen = self._ask_about_existing(existing)
            if chosen is None:
                return
            batch = batch_with(chosen)
        self._batch, self._running, self._summary = batch, True, None
        self.progress.setRange(0, batch.file_count)
        self._show_progress()
        self._timer.start()

    def _ready(self) -> bool:
        return self._template is not None and self._folder is not None and bool(self._files)

    def _ask_about_existing(self, existing: list[Path]) -> ExistingFiles | None:
        """What to do with files that are there already. None if the user cancels."""
        tr = self._translator
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr("batch.existing_title"))
        box.setTextFormat(Qt.TextFormat.PlainText)  # the names come from files
        names = [path.name for path in existing[:_MOST_NAMED]]
        if len(existing) > _MOST_NAMED:
            names.append("…")
        box.setText(tr("batch.existing_question", count=len(existing), names="\n".join(names)))
        # Own buttons: Qt's standard ones would stay English in the Russian interface.
        policies = {
            box.addButton(tr(key), QMessageBox.ButtonRole.AcceptRole): policy
            for key, policy in (
                ("batch.replace_all", ExistingFiles.REPLACE),
                ("batch.skip_existing", ExistingFiles.SKIP),
            )
        }
        cancel = box.addButton(tr("batch.existing_cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)  # Enter must not replace anything
        box.setEscapeButton(cancel)
        box.exec()
        return policies.get(box.clickedButton())

    def _process_next(self) -> None:
        if not self._running:
            return
        QGuiApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
        try:
            self._batch.run_next()
        finally:
            QGuiApplication.restoreOverrideCursor()
        if self._batch.next_file is None:
            self._finish()
        else:
            self._timer.start()  # first, so that cancel() can stop it at any time
            self._show_progress()

    def cancel(self) -> None:
        """Process no more files. What was done stays, and gets its summary."""
        if self._running:
            self._batch.cancel()
            self._finish()

    def _finish(self) -> None:
        self._timer.stop()
        self._running = False
        failure = None
        if self._batch.done_count:
            try:
                self._summary = self._batch.write_summary()
            except ExportError as error:
                failure = error
        self._show_progress()
        if failure is not None:
            tr = self._translator
            body = tr("batch.summary_failed", reason=error_text(tr, failure))
            QMessageBox.warning(self, tr("batch.title"), body)

    def done(self, result: int) -> None:
        # Closing the dialog, or Esc: a batch that nobody watches must not run on.
        self.cancel()
        super().done(result)

    # The results

    def open_row(self, row: int) -> None:
        """Open a result's project in the main window, if it has one."""
        project = self.rows[row].project
        if project is not None and not self._running:
            self._open_project(str(project))

    def _open_selected(self) -> None:
        row = self._selected_row()
        if row is not None:
            self.open_row(row)

    def _selected_row(self) -> int | None:
        selected = self.table.selectionModel().selectedRows()
        return selected[0].row() if selected else None

    def table_rows(self) -> list[list[str]]:
        """What is on screen, for tests."""
        return [
            [self.table.item(row, column).text() for column in range(self.table.columnCount())]
            for row in range(self.table.rowCount())
        ]

    def message_text(self) -> str:
        return self._message.text()

    # Drawing

    def retranslate(self) -> None:
        tr = self._translator
        self.setWindowTitle(tr("batch.title"))
        for set_widget_text, key in self._texts:
            set_widget_text(tr(key))
        self.table.setHorizontalHeaderLabels(
            [tr("batch.column_name"), tr("batch.column_status"), tr("batch.column_notes")]
        )
        self._hint.setText(tr("batch.hint"))
        self._show_progress()

    def _show_progress(self) -> None:
        """The progress, what is said about it and the table of results."""
        batch = self._batch
        self.progress.setValue(0 if batch is None else batch.done_count)
        set_text(self._message, self._describe_progress())
        self._show_rows()
        self._enable()

    def _describe_progress(self) -> str:
        tr, batch = self._translator, self._batch
        if batch is None:
            return ""
        if self._running:
            return tr(
                "batch.processing",
                file=batch.next_file.name,
                number=batch.done_count + 1,
                total=batch.file_count,
            )
        statuses = [row.status for row in batch.rows]
        counts = {status.value: statuses.count(status) for status in RowStatus}
        key = "batch.stopped" if batch.cancelled else "batch.finished"
        text = tr(key, done=batch.done_count, total=batch.file_count, **counts)
        if self._summary is not None:
            text += "\n" + tr("batch.summary_saved", path=str(self._summary))
        return text

    def _show_rows(self) -> None:
        tr = self._translator
        selected = self._selected_row()
        rows = self.rows
        self.table.setRowCount(len(rows))
        for line, row in enumerate(rows):
            texts = (row.name, status_text(tr, row), notes_text(tr, row))
            for column, text in enumerate(texts):
                item = QTableWidgetItem(text)
                item.setToolTip(_wrapped(text))
                if row.status is RowStatus.FAILED:
                    item.setForeground(Qt.GlobalColor.red)
                self.table.setItem(line, column, item)
        self.table.resizeRowsToContents()
        if selected is not None and selected < len(rows):
            self.table.selectRow(selected)

    def _enable(self) -> None:
        idle = not self._running
        for widget in (
            self.template_button,
            self.folder_button,
            self.add_button,
            self.file_list,
            self.excel_box,
            self.png_box,
        ):
            widget.setEnabled(idle)
        self.remove_button.setEnabled(idle and bool(self.file_list.selectedIndexes()))
        self.run_button.setEnabled(idle and self._ready())
        self.cancel_button.setEnabled(self._running)
        row = self._selected_row()
        rows = self.rows
        self.open_button.setEnabled(
            idle and row is not None and row < len(rows) and rows[row].project is not None
        )

    def _warn_of_template(self, path: Path, error: TemplateError) -> None:
        tr = self._translator
        reason = error_text(tr, error)
        body = tr("batch.bad_template", file=path.name, reason=reason)
        QMessageBox.warning(self, tr("batch.title"), body)


def _wrapped(text: str) -> str:
    """As a tooltip that breaks long lines, with nothing read as markup."""
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"<qt>{escaped}</qt>"
