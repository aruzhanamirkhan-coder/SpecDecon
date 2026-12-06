"""The main window.

Pattern for every user action: call an AnalysisSession operation, then refresh().
The session records undo steps by itself; only what takes many operations, such as
a drag, is bracketed by session.begin_interaction() and end_interaction().
Pattern for every string: set it in retranslate(), from the translation table.
"""

import contextlib
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QDockWidget,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QToolBar,
    QToolButton,
)

from specdecon import windows_association
from specdecon.core import (
    PROJECT_SUFFIX,
    SUMMARY_NAME,
    TEMPLATE_SUFFIX,
    AnalysisSession,
    AxisUnit,
    ExportError,
    ExportErrorReason,
    FitError,
    InputError,
    ProjectError,
    ReadErrorReason,
    RowStatus,
    SpectrumReadError,
    Template,
    TemplateError,
    TemplateErrorReason,
    project_files,
    read_template,
    rows_from_projects,
    write_summary,
)
from specdecon.core.labels import R_SQUARED_LABEL, format_r_squared, y_axis_label
from specdecon.error_text import error_text
from specdecon.gui.about_dialog import AboutDialog
from specdecon.gui.baseline_panel import HELD_HINT_KEY, BaselinePanel
from specdecon.gui.batch_dialog import BatchDialog
from specdecon.gui.guide_window import GuideWindow
from specdecon.gui.info_panel import SpectrumInfoPanel
from specdecon.gui.peak_table import PeakTable
from specdecon.gui.peaks_panel import PeaksPanel
from specdecon.gui.plot import EditMode, SpectrumPlot
from specdecon.gui.range_panel import RangePanel
from specdecon.gui.residual_plot import ResidualPlot
from specdecon.gui.results_window import ResultsWindow
from specdecon.gui.step_panel import StepPanel
from specdecon.gui.tour import Tour
from specdecon.gui.zoom_hint import ZoomHint
from specdecon.i18n import Language, Translator
from specdecon.windows_association import Association

_APP_NAME = "SpecDecon"
_RESIDUAL_SHARE = 0.28  # of what the plots get, when the residual is first shown
_TABLE_SLACK = 4  # pixels the table gets beyond its size hint
_MODE_BUTTON = "modeButton"
_MODE_BUTTON_STYLE = f"""
QToolButton#{_MODE_BUTTON}:checked {{
    background-color: #1a73e8;
    color: white;
    font-weight: bold;
    border: 1px solid #0b57d0;
    border-radius: 4px;
}}
"""
_ZOOM_STEP = 1.5  # one press of "Zoom in" or "Zoom out"
_EXPORT_FOLDER_KEY = "export/folder"
_PROJECT_FOLDER_KEY = "project/folder"
_TEMPLATE_FOLDER_KEY = "template/folder"
_SUMMARY_FOLDER_KEY = "batch/folder"  # the batch dialog's output folder


class MainWindow(QMainWindow):
    def __init__(
        self,
        session: AnalysisSession | None = None,
        translator: Translator | None = None,
        settings: QSettings | None = None,
        file_association: Association | None = None,
    ) -> None:
        super().__init__()
        self.session = session or AnalysisSession()
        self.translator = translator or Translator()
        # Preferences kept between launches (under the names app.py gives the application).
        self.settings = QSettings() if settings is None else settings
        self._opened_folder: Path | None = None  # of the last file opened here
        # Opening files by double-click, where the program has to set that up itself
        # (the Windows .exe). None elsewhere.
        self._file_association = file_association or windows_association.of_this_program()

        self.plot = SpectrumPlot()
        self.residual_plot = ResidualPlot(followed=self.plot)
        self.plots = QSplitter(Qt.Orientation.Vertical)
        self.plots.setChildrenCollapsible(False)
        self.plots.addWidget(self.plot)
        self.plots.addWidget(self.residual_plot)
        self.peak_table = PeakTable(self.session, self.translator)
        self.plots.addWidget(self.peak_table)
        self.residual_plot.hide()
        self.peak_table.hide()
        self._peak_views_sized = False
        self.peak_table.changed.connect(self.refresh)
        self.setCentralWidget(self.plots)

        self.info_panel = SpectrumInfoPanel(self.session, self.translator)
        self.info_panel.setMinimumWidth(240)
        self.info_dock = QDockWidget(self)
        self.info_dock.setObjectName("info_dock")
        self.info_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.info_dock.setWidget(self.info_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.info_dock)

        self._create_step_dock()  # added first, so it sits above the settings

        self.range_panel = RangePanel(
            self.session, self.translator, confirm_removing_peaks=self._confirm_removing_peaks
        )
        scroll = QScrollArea(widgetResizable=True)  # small laptop screens
        scroll.setWidget(self.range_panel)
        scroll.setMinimumWidth(260)
        self.range_dock = QDockWidget(self)
        self.range_dock.setObjectName("range_dock")
        self.range_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.range_dock.setWidget(scroll)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.range_dock)
        self.range_panel.changed.connect(self.refresh)
        self.range_panel.coordinates_changed.connect(self._show_new_coordinates)
        self.plot.range_dragged.connect(self._drag_range)
        self.plot.drag_started.connect(self.session.begin_interaction)
        self.plot.drag_finished.connect(self._end_drag)

        self._create_actions()
        self._create_baseline_panel()
        self._create_peaks_panel()
        self.results_window = ResultsWindow(self.session, self.translator, self)
        self.results_window.changed.connect(self.refresh)
        self.about_dialog = AboutDialog(self.translator, self)
        self.guide_window = GuideWindow(self.translator, self)
        self.batch_dialog = BatchDialog(
            self.translator, self.settings, self._open_from_batch, self
        )
        self._create_menus_and_toolbar()
        self._highlight_mode_buttons()
        self.tour = Tour(self)
        self.retranslate()
        self.refresh()
        self.resize(1200, 750)

    # User operations

    def choose_and_open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.translator("dialog.open.title"),
            "",
            self.translator("dialog.open.filter"),
        )
        if path:
            self.open_file(path)

    def open_file(self, path: str) -> None:
        if not self.may_discard_work():
            return
        try:
            if not self._load(path):
                return
        except SpectrumReadError as error:
            self._show_open_error(error)
            return
        self._opened_folder = Path(path).parent
        self.show_loaded_spectrum()
        self._tell_of_dropped_x_formula()

    def _tell_of_dropped_x_formula(self) -> None:
        """Say so if the custom axis could not be kept for the spectrum just opened."""
        formula = self.session.dropped_x_formula
        if formula is not None:  # the range panel goes on saying it
            tr = self.translator
            QMessageBox.information(
                self, tr("settings.x_formula"), tr("settings.x_formula_dropped", formula=formula)
            )

    def _load(self, path: str) -> bool:
        """Load a spectrum file, asking for the unit of x if the session needs to be told.

        False if the user cancels that question. Raises SpectrumReadError.
        """
        try:
            self.session.load(path)
        except SpectrumReadError as error:
            if error.reason is not ReadErrorReason.X_UNIT_UNCLEAR:
                raise
            unit = self._ask_x_unit(error)
            if unit is None:
                return False
            self.session.load(path, x_unit=unit)
        return True

    def _ask_x_unit(self, error: SpectrumReadError) -> AxisUnit | None:
        """Ask what the x values of the file are. None if the user cancels."""
        tr = self.translator
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("dialog.x_unit.title"))
        box.setTextFormat(Qt.TextFormat.PlainText)  # the name comes from a file
        wavenumbers = error.details["looks_like"] == AxisUnit.CM1
        question = "dialog.x_unit.question_cm1" if wavenumbers else "dialog.x_unit.question"
        box.setText(tr(question, file=error.path.name, **error.details))
        # Own buttons, as in _confirm_removing_peaks().
        units = {
            box.addButton(tr(key), QMessageBox.ButtonRole.AcceptRole): unit
            for unit, key in (
                (AxisUnit.NM, "dialog.x_unit.nm"),
                (AxisUnit.EV, "dialog.x_unit.ev"),
                (AxisUnit.CM1, "dialog.x_unit.cm1"),
            )
        }
        cancel = box.addButton(tr("dialog.x_unit.cancel"), QMessageBox.ButtonRole.RejectRole)
        # Neither unit is a default: Enter must not choose one by itself.
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return units.get(box.clickedButton())

    def show_loaded_spectrum(self) -> None:
        """Bring the window up to date after the session took on another spectrum."""
        self._clear_errors()
        self.peak_table.clear_rows()
        self.refresh()
        self.plot.reset_view()
        self.plot.include_subtracted()  # an opened project may bring a subtraction

    def _clear_errors(self) -> None:
        self.range_panel.clear_errors()
        self.baseline_panel.clear_error()
        self.peak_table.clear_error()

    def open_given_file(self, path: str) -> None:
        """Open a file the system hands over: double-clicked, or on the command line.

        A project opens as with Open project…, a template goes through Apply
        template…; any other file is opened as a spectrum, which may have any name:
        PerkinElmer exports often have no extension.
        """
        self._come_to_front()
        name = path.lower()
        if name.endswith(TEMPLATE_SUFFIX):
            self._apply_given_template(Path(path))
        elif name.endswith(PROJECT_SUFFIX):
            self.open_project(path)
        else:
            self.open_file(path)

    def _apply_given_template(self, path: Path) -> None:
        # As for fit(): a value still being typed counts, as a step before this one.
        if not self._commit_edits():
            return
        if self.session.spectrum is None and not self._open_spectrum_for(path):
            return
        self.apply_template(path)

    def _open_spectrum_for(self, template: Path) -> bool:
        """There is no spectrum to apply the template to (in the menu, Apply template…
        is then disabled): have the user open one. False if that does not happen."""
        try:
            read_template(template)  # no question for the sake of a file that is no use
        except TemplateError as error:
            self._show_apply_template_error(template, error)
            return False
        tr = self.translator
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("dialog.apply_template.title"))
        box.setTextFormat(Qt.TextFormat.PlainText)  # the name comes from a file
        box.setText(tr("template.needs_spectrum", file=template.name))
        # Own buttons, as in _confirm_removing_peaks().
        choose = box.addButton(
            tr("template.choose_spectrum"), QMessageBox.ButtonRole.AcceptRole
        )
        cancel = box.addButton(tr("template.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(choose)
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() != choose:
            return False
        self.choose_and_open_file()
        return self.session.spectrum is not None

    def choose_and_open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.translator("dialog.open_project.title"),
            str(self._project_folder()),
            self.translator("dialog.open_project.filter"),
        )
        if path:
            self.open_project(path)

    def open_project(self, path: str) -> None:
        if not self.may_discard_work():
            return
        try:
            self.session.open_project(path)
        except ProjectError as error:
            self._show_open_error(error)
            return
        self._opened_folder = Path(path).parent
        self.settings.setValue(_PROJECT_FOLDER_KEY, str(self._opened_folder))
        self.show_loaded_spectrum()
        if self.session.fit_not_restored:
            self.peaks_dock.raise_()  # where the same is said for as long as it holds
            tr = self.translator
            QMessageBox.information(
                self, tr("project.fit_not_restored_title"), tr("project.fit_not_restored")
            )

    def save_project(self) -> bool:
        """Save to the project's file, asking for one the first time. True if saved."""
        return self._save_project(ask_where=False)

    def save_project_as(self) -> bool:
        return self._save_project(ask_where=True)

    def _save_project(self, ask_where: bool) -> bool:
        # As for fit(): a value still being typed counts.
        if self.session.spectrum is None or not self._commit_edits():
            return False
        path = self.session.project_path
        if ask_where or path is None:
            offered = path or self._project_folder() / (
                self.session.spectrum.metadata.display_name + PROJECT_SUFFIX
            )
            path = self._choose_save_path("save_project", PROJECT_SUFFIX, offered)
            if path is None:
                self.refresh()
                return False
        try:
            self.session.save_project(path)
        except ProjectError as error:
            self.refresh()
            QMessageBox.warning(
                self,
                self.translator("error.save_project.title"),
                error_text(self.translator, error),
            )
            return False
        self.settings.setValue(_PROJECT_FOLDER_KEY, str(path.parent))
        self.refresh()
        return True

    def may_discard_work(self) -> bool:
        """Whether the current work may be given up. Asks first about unsaved changes.

        For closing the window and for opening something else. False if the user
        cancels, or chooses to save and the work is then not saved.
        """
        # A value still being typed is a change too.
        if not self._commit_edits():
            return False
        if not self.session.has_unsaved_changes:
            return True
        tr = self.translator
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr("project.unsaved_title"))
        box.setTextFormat(Qt.TextFormat.PlainText)  # the name may come from a file
        box.setText(tr("project.unsaved_question", name=self._work_name()))
        # Own buttons, as in _confirm_removing_peaks().
        save = box.addButton(tr("project.unsaved_save"), QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton(
            tr("project.unsaved_discard"), QMessageBox.ButtonRole.DestructiveRole
        )
        cancel = box.addButton(tr("project.unsaved_cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(save)
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() == save:
            return self.save_project()
        return box.clickedButton() == discard

    def closeEvent(self, event) -> None:
        if self.may_discard_work():
            self.batch_dialog.cancel()  # what it has done gets its summary
            super().closeEvent(event)
        else:
            event.ignore()

    def show_batch(self) -> None:
        self.batch_dialog.show()
        self.batch_dialog.raise_()
        self.batch_dialog.activateWindow()

    def _open_from_batch(self, path: str) -> None:
        self.open_project(path)
        self._come_to_front()

    def _come_to_front(self) -> None:
        if self.isMinimized():  # it comes back as it was, maximised or not
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def choose_and_build_summary(self) -> None:
        """Make the summary workbook of the projects in a folder, as they are saved."""
        # As for fit(): a value still being typed counts.
        if not self._commit_edits():
            return
        chosen = QFileDialog.getExistingDirectory(
            self,
            self.translator("dialog.summary_folder.title"),
            str(self._remembered_folder(_SUMMARY_FOLDER_KEY)),
        )
        if not chosen:
            self.refresh()
            return
        folder = Path(chosen)
        if not project_files(folder):  # don't ask for a name in vain
            self.refresh()
            self._show_summary_error(ExportError(ExportErrorReason.NO_PROJECTS))
            return
        if not self._saved_for_summary(folder):
            self.refresh()
            return
        path = self._choose_save_path("save_summary", ".xlsx", folder / SUMMARY_NAME)
        if path is None:
            self.refresh()
            return
        self.settings.setValue(_SUMMARY_FOLDER_KEY, str(folder))
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        failure = None
        try:
            rows = rows_from_projects(folder)
            write_summary(path, rows)
        except ExportError as error:
            failure = error
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.refresh()
        if failure is not None:
            self._show_summary_error(failure)
            return
        tr = self.translator
        failed = sum(row.status is RowStatus.FAILED for row in rows)
        body = tr("summary.done_body", count=len(rows), failed=failed, path=str(path))
        QMessageBox.information(self, tr("summary.done_title"), body)

    def _saved_for_summary(self, folder: Path) -> bool:
        """The summary reads files: ask about changes to a project in the folder that
        are only in the window. False if the user cancels, or saving fails."""
        project = self.session.project_path
        if not (
            self.session.has_unsaved_changes
            and project is not None
            and project.parent.resolve() == folder.resolve()
        ):
            return True
        tr = self.translator
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("summary.unsaved_title"))
        box.setTextFormat(Qt.TextFormat.PlainText)  # the name comes from a file
        box.setText(tr("summary.unsaved_question", name=project.name))
        # Own buttons, as in _confirm_removing_peaks().
        save = box.addButton(tr("summary.unsaved_save"), QMessageBox.ButtonRole.AcceptRole)
        as_saved = box.addButton(
            tr("summary.unsaved_as_saved"), QMessageBox.ButtonRole.AcceptRole
        )
        cancel = box.addButton(tr("summary.unsaved_cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(save)
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() == save:
            return self.save_project()
        return box.clickedButton() == as_saved

    def save_template(self) -> None:
        # As for fit(): a value still being typed counts.
        if not self._commit_edits():
            return
        if not self.session.peaks():  # don't ask for a name in vain
            self.refresh()
            self._show_save_template_error(TemplateError(TemplateErrorReason.NO_PEAKS))
            return
        offered = self._template_folder() / (
            self.session.spectrum.metadata.display_name + TEMPLATE_SUFFIX
        )
        path = self._choose_save_path("save_template", TEMPLATE_SUFFIX, offered)
        if path is None:
            self.refresh()
            return
        try:
            self.session.save_template(path)
        except TemplateError as error:
            self.refresh()
            self._show_save_template_error(error)
            return
        self.settings.setValue(_TEMPLATE_FOLDER_KEY, str(path.parent))
        self.refresh()
        tr = self.translator
        QMessageBox.information(
            self, tr("template.saved_title"), tr("template.saved_body", path=str(path))
        )

    def choose_and_apply_template(self) -> None:
        # As for fit(): a value still being typed counts, as a step before this one.
        if not self._commit_edits():
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.translator("dialog.apply_template.title"),
            str(self._template_folder()),
            self.translator("dialog.apply_template.filter"),
        )
        if path:
            self.apply_template(Path(path))
        else:
            self.refresh()

    def apply_template(self, path: Path) -> None:
        """Read a template, ask what to take from it, and apply it."""
        try:
            template = read_template(path)
        except TemplateError as error:
            self.refresh()
            self._show_apply_template_error(path, error)
            return
        self.settings.setValue(_TEMPLATE_FOLDER_KEY, str(path.parent))
        answer = self._ask_what_to_take(template, path.name)
        if answer is None:
            self.refresh()
            return
        keep_baseline, correct_lamp_step = answer
        template = replace(template, correct_lamp_step=correct_lamp_step)
        try:
            applied = self._change_and_redraw(
                lambda: self.session.apply_template(template, keep_baseline=keep_baseline)
            )
        except TemplateError as error:
            self.refresh()
            self._show_apply_template_error(path, error)
            return
        self.peaks_dock.raise_()  # Fit, which comes next, is there
        tr = self.translator
        if applied.anchors_skipped:
            QMessageBox.information(
                self,
                tr("template.skipped_title"),
                tr("template.skipped_body", count=applied.anchors_skipped),
            )
        if applied.lamp_step_left is not None:
            reason = tr(f"template.lamp_left.{applied.lamp_step_left.value}")
            QMessageBox.information(
                self,
                tr("template.lamp_left_title"),
                tr("template.lamp_left_body", reason=reason),
            )

    def _ask_what_to_take(self, template: Template, file_name: str) -> tuple[bool, bool] | None:
        """(whether to keep the user's baseline, whether to correct the lamp-change step
        as the template says). None if the user cancels.
        """
        tr = self.translator
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("dialog.apply_template.title"))
        box.setTextFormat(Qt.TextFormat.PlainText)  # the name comes from a file
        # Own buttons, as in _confirm_removing_peaks().
        if template.anchor_energies_ev:
            box.setText(tr("template.question", file=file_name))
            choices = (("template.baseline_and_peaks", False), ("template.peaks_only", True))
        else:  # it says nothing about the baseline: there is nothing to choose
            box.setText(tr("template.question_no_baseline", file=file_name))
            choices = (("template.apply", True),)
        buttons = {
            box.addButton(tr(key), QMessageBox.ButtonRole.AcceptRole): keep_baseline
            for key, keep_baseline in choices
        }
        cancel = box.addButton(tr("template.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(next(iter(buttons)))
        box.setEscapeButton(cancel)
        # The step is never corrected without the user's say-so.
        correct = None
        if template.correct_lamp_step:
            correct = QCheckBox(tr("template.correct_lamp_step"))
            correct.setChecked(True)
            box.setCheckBox(correct)
        box.exec()
        keep_baseline = buttons.get(box.clickedButton())
        if keep_baseline is None:
            return None
        return keep_baseline, correct is not None and correct.isChecked()

    def set_axis(self, unit: AxisUnit) -> None:
        if unit is self.session.axis:
            return
        # As for fit(): a value still being typed counts, and a typed bound or center
        # is meant in the axis it was typed in. A formula may remove the peaks.
        if not self._commit_edits() or (
            self.session.peaks() and not self._confirm_removing_peaks()
        ):
            self._show_axis_choice()
            return
        self.session.set_axis(unit)
        self.range_panel.clear_error("x_formula")
        self._show_new_coordinates()

    def undo(self) -> None:
        self._go_through_history(self.session.undo)

    def redo(self) -> None:
        self._go_through_history(self.session.redo)

    def _go_through_history(self, move) -> None:
        # Not in the middle of a drag, whose later moves would become steps of their
        # own. As for fit(): a value still being typed counts, as the latest step.
        if self.plot.is_dragging or not self._commit_edits():
            return
        self._change_and_redraw(move)

    def _change_and_redraw(self, change):
        """For an operation that may change anything at once. Returns what it does;
        if it raises, nothing is redrawn.
        """
        coordinates = self._coordinates()
        subtraction = self.session.subtraction
        result = change()
        self._clear_errors()  # they were about what has just been left
        self.refresh()
        if self._coordinates() != coordinates:
            self.plot.reset_view()  # the data's coordinates changed
        if self.session.subtraction is not subtraction:
            self.plot.include_subtracted()
        return result

    def _coordinates(self) -> tuple:
        """What decides the numbers along the plot's two axes."""
        axis = self.session.fit_axis
        return axis.unit, axis.formula, self.session.y_formula

    def _end_drag(self) -> None:
        self.session.end_interaction()
        self.refresh()  # only now is the drag a step that Undo offers

    def subtract(self) -> None:
        # As for fit(): never with the y or the range that a typed value is replacing.
        if self._commit_edits():
            self.baseline_panel.subtract_baseline()

    def _change_baseline(self, operation) -> None:
        """Another kind of baseline, once what is still typed has been submitted."""
        if self._commit_edits():
            self.baseline_panel.apply(operation)

    def _change_suggestions(self, operation) -> None:
        """Look for suggestions or accept them, once what is still typed is submitted."""
        if self._commit_edits():
            operation()
            self.refresh()

    def fit(self) -> None:
        if not self._commit_edits():
            return
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        failure = None
        try:
            self.session.fit()
        except FitError as error:
            failure = error
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.peaks_dock.raise_()  # the result is shown there
        self.refresh()
        if failure is not None:
            self._show_fit_error(failure)

    def _commit_edits(self) -> bool:
        """Submit a value still being typed anywhere. False if it was refused.

        Toolbar buttons and menus do not take the focus, so it may not be submitted yet.
        Only the field with the focus can be in that state: leaving a field submits it.
        """
        return self.range_panel.commit_edits() and self.peak_table.commit_edits()

    def show_results(self) -> None:
        # As for fit(): a value still being typed counts before the results are read.
        if not self._commit_edits():
            return
        self.results_window.show()
        self.results_window.raise_()
        self.results_window.activateWindow()
        self.refresh()

    def export_excel(self) -> None:
        self._export("export_excel", ".xlsx", self.session.export_excel)

    def export_png(self) -> None:
        self._export("export_png", ".png", self.session.export_png)

    def _export(self, kind: str, ending: str, save) -> None:
        # As for fit(): a value still being typed counts, and may retire the fit.
        if not self._commit_edits():
            return
        if not self.session.peaks():  # don't ask for a name in vain
            self.refresh()
            self._show_export_error(ExportError(ExportErrorReason.NO_PEAKS))
            return
        metadata = self.session.spectrum.metadata
        name = metadata.display_name
        # Never offer to write the results over the spectrum itself, a workbook.
        if f"{name}{ending}".lower() == metadata.file_name.lower():
            name += f" {_APP_NAME}"
        path = self._choose_save_path(kind, ending, self._export_folder() / f"{name}{ending}")
        if path is None:
            return
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        failure = None
        try:
            save(path)
        except ExportError as error:
            failure = error
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.refresh()
        if failure is not None:
            self._show_export_error(failure)
            return
        self.settings.setValue(_EXPORT_FOLDER_KEY, str(path.parent))
        tr = self.translator
        # A value submitted as the export started may have retired the fit: say what was saved.
        body = "export.done_body" if self.session.fit_result else "export.done_body_manual"
        QMessageBox.information(self, tr("export.done_title"), tr(body, path=str(path)))

    def _choose_save_path(self, kind: str, ending: str, offered: Path) -> Path | None:
        """Ask where to save, starting at the offered path. None if cancelled."""
        while True:
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                self.translator(f"dialog.{kind}.title"),
                str(offered),
                self.translator(f"dialog.{kind}.filter"),
            )
            if not chosen:
                return None
            if chosen.lower().endswith(ending):
                return Path(chosen)
            completed = Path(chosen + ending)
            if not completed.exists():
                return completed
            # The dialog has not asked about replacing this file: let it.
            offered = completed

    def _export_folder(self) -> Path:
        return self._remembered_folder(_EXPORT_FOLDER_KEY)

    def _project_folder(self) -> Path:
        return self._remembered_folder(_PROJECT_FOLDER_KEY)

    def _template_folder(self) -> Path:
        return self._remembered_folder(_TEMPLATE_FOLDER_KEY)

    def _remembered_folder(self, key: str) -> Path:
        """The last folder kept under key; before there is one, that of what was
        opened."""
        last = self.settings.value(key, "", type=str)
        if last and Path(last).is_dir():
            return Path(last)
        return self._opened_folder or Path.home()

    def _work_name(self) -> str:
        """The project's name; before it has one, the sample's or the spectrum file's."""
        if self.session.project_path is not None:
            return self.session.project_path.stem
        metadata = self.session.spectrum.metadata
        return metadata.sample_name or metadata.display_name

    def show_about(self) -> None:
        self.about_dialog.open()

    def choose_file_association(self) -> None:
        """Have a double-click on SpecDecon's files open them with this program, or
        take that back, as the user says."""
        association = self._file_association
        tr = self.translator
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("association.title"))
        box.setTextFormat(Qt.TextFormat.PlainText)  # the .exe's path is in it
        box.setText(tr("association.explanation", path=association.executable))
        # Own buttons, as in _confirm_removing_peaks().
        register = box.addButton(tr("association.register"), QMessageBox.ButtonRole.AcceptRole)
        remove = box.addButton(
            tr("association.remove"), QMessageBox.ButtonRole.DestructiveRole
        )
        cancel = box.addButton(tr("association.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(register)
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() == register:
            change, done = association.register, "association.registered"
        elif box.clickedButton() == remove:
            change, done = association.remove, "association.removed"
        else:
            return
        try:
            change()
        except OSError as error:
            QMessageBox.warning(
                self,
                tr("association.title"),
                tr("association.failed", details=error.strerror or str(error)),
            )
            return
        QMessageBox.information(self, tr("association.title"), tr(done))

    def _show_held_hint(self, on: bool) -> None:
        """The Settings switch: for every project, and kept between launches."""
        self.settings.setValue(HELD_HINT_KEY, on)
        self.baseline_panel.refresh()

    def set_language(self, language: Language) -> None:
        self.translator.set_language(language)
        self.retranslate()

    def _drag_range(self, low: float, high: float) -> None:
        """Pass the dragged marker on to the session, leaving the other bound exact."""
        old_low, old_high = self.session.range_bounds()
        low = None if low == old_low else low
        high = None if high == old_high else high
        # While a drag passes through an impossible range (the markers on top of each
        # other) the session refuses it and keeps the last good one.
        with contextlib.suppress(InputError):
            self.session.set_range(low, high)
            self.range_panel.clear_error("range")
            self.refresh()

    def _add_anchor(self, x: float, y: float) -> None:
        self.baseline_panel.apply(lambda: self.session.add_anchor(x, y))

    def _move_anchor(self, anchor_id: int, x: float, y: float) -> None:
        # A refused step of a drag leaves the anchor at its last good place.
        self.baseline_panel.apply(lambda: self.session.move_anchor(anchor_id, x, y))

    def _delete_anchor(self, anchor_id: int) -> None:
        self.baseline_panel.apply(lambda: self.session.delete_anchor(anchor_id))

    def _add_peak(self, x: float, y: float) -> None:
        self.peak_table.apply(lambda: self.session.add_peak(x, y))

    def _move_peak(self, peak_id: int, x: float, y: float) -> None:
        self.peak_table.apply(lambda: self.session.move_peak(peak_id, x, y))

    def _resize_peak(self, peak_id: int, side_x: float) -> None:
        self.peak_table.apply(lambda: self.session.resize_peak(peak_id, side_x))

    def _delete_peak(self, peak_id: int) -> None:
        self.peak_table.apply(lambda: self.session.remove_peak(peak_id))

    def _set_zoom_box(self, on: bool) -> None:
        self.plot.set_zoom_box(on)
        self._retranslate_zoom_hint()

    def _apply_edit_mode(self) -> None:
        if self.action_peak_mode.isChecked():
            mode, dock = EditMode.PEAKS, self.peaks_dock
        elif self.action_baseline_mode.isChecked():
            mode, dock = EditMode.BASELINE, self.baseline_dock
        else:
            mode, dock = None, None
        self.plot.set_edit_mode(mode)
        if dock is not None:
            dock.raise_()
            # Whoever turns editing on wants to click: the magnifier would be in the way.
            self.action_zoom_box.setChecked(False)
        self.refresh()

    def _show_subtraction(self) -> None:
        self.refresh()
        self.plot.include_subtracted()
        self.baseline_panel.reveal_warning(self.baseline_scroll)

    def _show_new_coordinates(self) -> None:
        """After a change of x or y. It may have removed the peaks."""
        self.peak_table.clear_error()
        self.refresh()
        if self.session.spectrum is not None:
            self.plot.reset_view()  # the data cover different numbers

    # Drawing

    def refresh(self) -> None:
        """Redraw everything from the session's state, keeping the user's zoom."""
        spectrum = self.session.spectrum
        axis = self.session.fit_axis
        has_scale = spectrum is not None or not axis.is_custom
        self.plot.set_axis(axis, self.session.x_scale if has_scale else None)
        self.plot.set_y_label(y_axis_label(self.session.y_formula))
        if spectrum is not None:
            x, y = self.session.x_values(), self.session.y_values()
            saturated = self.session.saturated_mask()
            self.plot.set_spectrum(x, y)
            self.plot.set_range(*self.session.range_bounds())
            self.plot.set_highlighted(x[saturated], y[saturated])
            self.plot.set_anchors([(a.id, a.x, a.y) for a in self.session.anchors()])
            self.plot.set_baseline(self.session.baseline_drawing())
            compared = self.baseline_panel.background.preview()
            self.plot.set_background_preview(
                None if compared is None else self.session.background_curve(compared)
            )
            subtraction = self.session.subtraction
            self.plot.set_subtracted(None if subtraction is None else (x, subtraction.subtracted))
            self.plot.set_peaks(self.session.peaks(), self.session.peak_curves())
            found = self.session.peak_suggestions
            self.plot.set_suggestions(
                []
                if found is None
                else [(f"S{each.number}", each.center, each.height) for each in found.peaks]
            )
            self.plot.update_legend()
            self._refresh_residual()
            self._show_peak_views()
        for action in (self.action_zoom_box, self.action_zoom_in, self.action_zoom_out):
            action.setEnabled(spectrum is not None)
        for action in (self.action_save_project, self.action_save_project_as):
            action.setEnabled(spectrum is not None)
        self.action_apply_template.setEnabled(spectrum is not None)
        self.action_save_template.setEnabled(bool(self.session.peaks()))
        self.action_baseline_mode.setEnabled(spectrum is not None)
        self.action_peak_mode.setEnabled(spectrum is not None)
        self.action_fit.setEnabled(spectrum is not None and bool(self.session.peaks()))
        for action in (self.action_results, self.action_export_excel, self.action_export_png):
            action.setEnabled(bool(self.session.peaks()))
        self._show_axis_choice()
        if self.results_window.isVisible():
            self.results_window.refresh()
        self.info_panel.refresh()
        self.range_panel.refresh()
        self.baseline_panel.refresh()
        self.peaks_panel.refresh()
        self.peak_table.refresh()
        self.step_panel.refresh()
        self._show_history()
        self._refresh_title()

    def _show_axis_choice(self) -> None:
        """The chosen built-in unit is pressed in; none of them on a custom axis."""
        for unit, action in self.action_axis.items():
            action.setChecked(unit is self.session.axis)

    def _show_history(self) -> None:
        """Undo and redo: whether there is anything to, and what it is."""
        tr = self.translator
        for action, key, step in (
            (self.action_undo, "action.undo", self.session.undo_action),
            (self.action_redo, "action.redo", self.session.redo_action),
        ):
            action.setEnabled(step is not None)
            action.setText(
                tr(key) if step is None else tr(f"{key}_step", step=tr(f"history.{step.value}"))
            )

    def _refresh_title(self) -> None:
        if self.session.spectrum is None:
            self.setWindowTitle(_APP_NAME)
        else:
            # "[*]" is where Qt shows that there are unsaved changes: an asterisk on
            # Windows, a dot in the close button on macOS. Doubled, it is plain text.
            name = self._work_name().replace("[*]", "[*][*]")
            self.setWindowTitle(f"{name}[*] — {_APP_NAME}")
        self.setWindowModified(self.session.has_unsaved_changes)

    def _refresh_residual(self) -> None:
        residual = self.session.residual_values()
        self.residual_plot.set_residual(
            None if residual is None else (self.session.x_values(), residual)
        )
        result = self.session.fit_result
        self.residual_plot.set_r_squared(
            ""
            if result is None
            else R_SQUARED_LABEL.format(value=format_r_squared(result.r_squared))
        )

    def _show_peak_views(self) -> None:
        """The residual and the peak table, under the spectrum."""
        # Shown already in peak mode, before the first peak: appearing then would move
        # the spectrum from under the mouse.
        shown = bool(self.session.peaks()) or self.action_peak_mode.isChecked()
        self.residual_plot.setVisible(shown)
        self.peak_table.setVisible(shown)
        if shown and not self._peak_views_sized:
            table = self.peak_table.sizeHint().height()
            # The real height once the window is laid out: a stand-in larger than it
            # would be scaled down, the table with it, and a smaller screen would see a
            # peak less. Without the handles between the three, so the table gets it all.
            laid_out = self.plots.isVisible() and self.plots.height() > table + 150
            height = self.plots.height() if laid_out else 500
            height -= 2 * self.plots.handleWidth()
            residual = int((height - table) * _RESIDUAL_SHARE)
            # A few pixels to spare for the table, from the residual: a header with
            # "cm⁻¹" can be a little taller than measured (Windows).
            spare = min(_TABLE_SLACK, residual // 4)
            self.plots.setSizes([height - table - residual, residual - spare, table + spare])
            self._peak_views_sized = True

    def retranslate(self) -> None:
        tr = self.translator
        for widget, key in self._translated_texts:
            widget.setText(tr(key))
        self.file_menu.setTitle(tr("menu.file"))
        self.edit_menu.setTitle(tr("menu.edit"))
        self._show_history()
        self.view_menu.setTitle(tr("menu.view"))
        self.settings_menu.setTitle(tr("menu.settings"))
        self.language_menu.setTitle(tr("menu.language"))
        self.help_menu.setTitle(tr("menu.help"))
        self.toolbar.setWindowTitle(tr("toolbar.main"))
        self.zoom_toolbar.setWindowTitle(tr("toolbar.zoom"))
        self._retranslate_zoom_hint()
        self.info_dock.setWindowTitle(tr("info.title"))
        self.range_dock.setWindowTitle(tr("settings.title"))
        self.baseline_dock.setWindowTitle(tr("baseline.title"))
        self.peaks_dock.setWindowTitle(tr("peaks.title"))
        self.step_dock.setWindowTitle(tr("guide.title"))
        self.action_language[tr.language].setChecked(True)
        self.info_panel.retranslate()
        self.range_panel.retranslate()
        self.baseline_panel.retranslate()
        self.peaks_panel.retranslate()
        self.peak_table.retranslate()
        self.step_panel.retranslate()
        self.results_window.retranslate()
        self.about_dialog.retranslate()
        self.guide_window.retranslate()
        self.batch_dialog.retranslate()
        self.tour.retranslate()

    def _retranslate_zoom_hint(self) -> None:
        key = "zoom.hint_box_on" if self.action_zoom_box.isChecked() else "zoom.hint"
        self.zoom_hint.setText(self.translator(key))

    def _show_open_error(self, error: SpectrumReadError | ProjectError) -> None:
        reason = error_text(self.translator, error)
        QMessageBox.warning(
            self,
            self.translator("error.open.title"),
            self.translator("error.open.body", file=error.path.name, reason=reason),
        )

    def _show_export_error(self, error: ExportError) -> None:
        QMessageBox.warning(
            self,
            self.translator("error.export.title"),
            error_text(self.translator, error),
        )

    def _show_summary_error(self, error: ExportError) -> None:
        QMessageBox.warning(
            self,
            self.translator("error.summary.title"),
            error_text(self.translator, error),
        )

    def _show_save_template_error(self, error: TemplateError) -> None:
        QMessageBox.warning(
            self,
            self.translator("error.save_template.title"),
            error_text(self.translator, error),
        )

    def _show_apply_template_error(self, path: Path, error: TemplateError) -> None:
        reason = error_text(self.translator, error)
        QMessageBox.warning(
            self,
            self.translator("error.apply_template.title"),
            self.translator("error.apply_template.body", file=path.name, reason=reason),
        )

    def _show_fit_error(self, error: FitError) -> None:
        reason = error_text(self.translator, error)
        QMessageBox.warning(
            self,
            self.translator("error.fit.title"),
            self.translator("error.fit.body", reason=reason),
        )

    def _confirm_removing_peaks(self) -> bool:
        tr = self.translator
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr("peaks.axis_title"))
        box.setText(tr("peaks.axis_question"))
        # Own buttons: Qt's standard Yes and No would stay English in the Russian interface.
        confirm = box.addButton(tr("peaks.axis_confirm"), QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(tr("peaks.axis_cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton() == confirm

    # Construction

    def _create_step_dock(self) -> None:
        self.step_panel = StepPanel(self.session, self.translator, self.settings)
        self.step_dock = QDockWidget(self)
        self.step_dock.setObjectName("step_dock")
        self.step_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.step_dock.setWidget(self.step_panel)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.step_dock)
        self.step_panel.changed.connect(self.refresh)

    def _create_baseline_panel(self) -> None:
        self.baseline_panel = BaselinePanel(
            self.session, self.translator, self.action_baseline_mode, self.settings
        )
        self.baseline_scroll = QScrollArea(widgetResizable=True)
        self.baseline_scroll.setWidget(self.baseline_panel)
        self.baseline_dock = QDockWidget(self)
        self.baseline_dock.setObjectName("baseline_dock")
        self.baseline_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.baseline_dock.setWidget(self.baseline_scroll)
        # Below the spectrum information.
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.baseline_dock)
        self.baseline_panel.changed.connect(self.refresh)
        self.baseline_panel.subtracted.connect(self._show_subtraction)
        self.baseline_panel.subtract_requested.connect(self.subtract)
        self.baseline_panel.operation_requested.connect(self._change_baseline)
        self.plot.anchor_added.connect(self._add_anchor)
        self.plot.anchor_moved.connect(self._move_anchor)
        self.plot.anchor_deleted.connect(self._delete_anchor)

    def _create_peaks_panel(self) -> None:
        self.peaks_panel = PeaksPanel(
            self.session,
            self.translator,
            self.action_peak_mode,
            self.action_fit,
            self.action_results,
            (self.action_export_excel, self.action_export_png),
        )
        self.peaks_panel.suggestions.changed.connect(self.refresh)
        self.peaks_panel.suggestions.operation_requested.connect(self._change_suggestions)
        self.peaks_scroll = QScrollArea(widgetResizable=True)
        self.peaks_scroll.setWidget(self.peaks_panel)
        self.peaks_dock = QDockWidget(self)
        self.peaks_dock.setObjectName("peaks_dock")
        self.peaks_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.peaks_dock.setWidget(self.peaks_scroll)
        # In tabs with the baseline: the editing mode that is on brings its tab forward.
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.peaks_dock)
        self.tabifyDockWidget(self.baseline_dock, self.peaks_dock)
        self.setTabPosition(Qt.DockWidgetArea.RightDockWidgetArea, QTabWidget.TabPosition.North)
        self.baseline_dock.raise_()
        self.plot.peak_added.connect(self._add_peak)
        self.plot.peak_moved.connect(self._move_peak)
        self.plot.peak_side_moved.connect(self._resize_peak)
        self.plot.peak_deleted.connect(self._delete_peak)

    def _action(self, key: str, on_trigger=None) -> QAction:
        action = self._untranslated_action(on_trigger)
        self._translated_texts.append((action, key))
        return action

    def _untranslated_action(self, on_trigger=None) -> QAction:
        """An action whose text is set elsewhere, because it changes."""
        action = QAction(self)
        # On macOS, Qt would otherwise move actions to other menus by guessing from their text.
        action.setMenuRole(QAction.MenuRole.NoRole)
        if on_trigger is not None:
            action.triggered.connect(lambda _checked=False: on_trigger())
        return action

    def _choice(self, options: dict, on_choose) -> dict:
        """A set of checkable actions of which exactly one is checked."""
        group = QActionGroup(self)
        actions = {}
        for value, key in options.items():
            action = self._action(key, lambda value=value: on_choose(value))
            action.setCheckable(True)
            group.addAction(action)
            actions[value] = action
        return actions

    def _create_actions(self) -> None:
        self._translated_texts: list[tuple[QAction, str]] = []

        self.action_open = self._action("action.open", self.choose_and_open_file)
        self.action_open.setShortcut(QKeySequence.StandardKey.Open)
        self.action_open_project = self._action(
            "action.open_project", self.choose_and_open_project
        )
        self.action_open_project.setShortcut(QKeySequence("Ctrl+Shift+O"))
        self.action_save_project = self._action("action.save_project", self.save_project)
        self.action_save_project.setShortcut(QKeySequence.StandardKey.Save)
        self.action_save_project_as = self._action(
            "action.save_project_as", self.save_project_as
        )
        # Spelled out: Windows has no standard key for "Save as".
        self.action_save_project_as.setShortcut(QKeySequence("Ctrl+Shift+S"))
        self.action_save_template = self._action("action.save_template", self.save_template)
        self.action_apply_template = self._action(
            "action.apply_template", self.choose_and_apply_template
        )
        self.action_batch = self._action("action.batch", self.show_batch)
        self.action_build_summary = self._action(
            "action.build_summary", self.choose_and_build_summary
        )
        self.action_quit = self._action("action.quit", self.close)
        self.action_quit.setShortcut(QKeySequence.StandardKey.Quit)
        self.action_quit.setMenuRole(QAction.MenuRole.QuitRole)
        self.action_undo = self._untranslated_action(self.undo)
        self.action_undo.setShortcuts(QKeySequence.StandardKey.Undo)
        self.action_redo = self._untranslated_action(self.redo)
        self.action_redo.setShortcuts(QKeySequence.StandardKey.Redo)
        self.action_reset_view = self._action(
            "action.reset_view", lambda: self.plot.reset_view()
        )
        self.action_zoom_box = self._action("action.zoom_box")
        self.action_zoom_box.setCheckable(True)
        self.action_zoom_box.toggled.connect(self._set_zoom_box)
        self.action_zoom_in = self._action(
            "action.zoom_in", lambda: self.plot.zoom_by(_ZOOM_STEP)
        )
        self.action_zoom_out = self._action(
            "action.zoom_out", lambda: self.plot.zoom_by(1 / _ZOOM_STEP)
        )
        self.action_baseline_mode = self._action("action.baseline_mode")
        self.action_peak_mode = self._action("action.peak_mode")
        editing_modes = QActionGroup(self)  # at most one at a time; both may be off
        editing_modes.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        for action in (self.action_baseline_mode, self.action_peak_mode):
            action.setCheckable(True)
            editing_modes.addAction(action)
            action.toggled.connect(lambda _on: self._apply_edit_mode())
        self.action_user_guide = self._action(
            "action.user_guide", lambda: self.guide_window.show_guide()
        )
        self.action_tour = self._action("action.tour", lambda: self.tour.start())
        self.action_about = self._action("action.about", self.show_about)
        # On macOS it goes where every program has it: the menu named after the program.
        self.action_about.setMenuRole(QAction.MenuRole.AboutRole)
        self.action_file_association = self._action(
            "action.file_association", self.choose_file_association
        )
        self.action_file_association.setVisible(self._file_association is not None)
        self.action_held_hint = self._action("action.held_hint")
        self.action_held_hint.setCheckable(True)
        self.action_held_hint.setChecked(self.settings.value(HELD_HINT_KEY, True, type=bool))
        self.action_held_hint.triggered.connect(self._show_held_hint)
        self.action_fit = self._action("action.fit", self.fit)
        self.action_results = self._action("action.results", self.show_results)
        self.action_export_excel = self._action("action.export_excel", self.export_excel)
        self.action_export_png = self._action("action.export_png", self.export_png)
        self.action_axis = self._choice(
            {
                AxisUnit.EV: "action.axis_ev",
                AxisUnit.NM: "action.axis_nm",
                AxisUnit.CM1: "action.axis_cm1",
            },
            self.set_axis,
        )
        self.action_language = self._choice(
            {Language.RU: "language.ru", Language.EN: "language.en"}, self.set_language
        )

    def mode_buttons(self, action: QAction) -> list[QToolButton]:
        """Every button of the window that switches the mode of action on and off."""
        return [
            button
            for button in self.findChildren(QToolButton)
            if button.defaultAction() is action
        ]

    def _highlight_mode_buttons(self) -> None:
        """Make the buttons of the editing modes bright while their mode is on.

        In some styles, the macOS dark mode among them, a checked button is hard to tell
        from an unchecked one, and the user must see at a glance what a click will do.
        """
        for action in (self.action_baseline_mode, self.action_peak_mode, self.action_zoom_box):
            for button in self.mode_buttons(action):
                button.setObjectName(_MODE_BUTTON)
        self.setStyleSheet(_MODE_BUTTON_STYLE)

    def _create_menus_and_toolbar(self) -> None:
        self.file_menu = self.menuBar().addMenu("")
        self.file_menu.addActions([self.action_open, self.action_open_project])
        self.file_menu.addSeparator()
        self.file_menu.addActions([self.action_save_project, self.action_save_project_as])
        self.file_menu.addSeparator()
        self.file_menu.addActions([self.action_save_template, self.action_apply_template])
        self.file_menu.addSeparator()
        self.file_menu.addActions([self.action_batch, self.action_build_summary])
        self.file_menu.addSeparator()
        self.file_menu.addActions([self.action_export_excel, self.action_export_png])
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.action_quit)

        self.edit_menu = self.menuBar().addMenu("")
        self.edit_menu.addActions([self.action_undo, self.action_redo])

        self.view_menu = self.menuBar().addMenu("")
        self.view_menu.addActions(list(self.action_axis.values()))
        self.view_menu.addSeparator()
        zoom_actions = [
            self.action_zoom_box,
            self.action_zoom_in,
            self.action_zoom_out,
            self.action_reset_view,
        ]
        self.view_menu.addActions(zoom_actions)
        self.view_menu.addSeparator()
        self.view_menu.addActions([self.action_baseline_mode, self.action_peak_mode])
        self.view_menu.addActions([self.action_fit, self.action_results])

        self.settings_menu = self.menuBar().addMenu("")
        self.settings_menu.addAction(self.action_held_hint)

        self.language_menu = self.menuBar().addMenu("")
        self.language_menu.addActions(list(self.action_language.values()))

        self.help_menu = self.menuBar().addMenu("")
        self.help_menu.addActions([self.action_user_guide, self.action_tour])
        self.help_menu.addSeparator()
        self.help_menu.addActions([self.action_file_association, self.action_about])

        self.toolbar = QToolBar(self)
        self.toolbar.setObjectName("main_toolbar")
        self.toolbar.setMovable(False)
        self.toolbar.addAction(self.action_open)
        self.toolbar.addSeparator()
        self.toolbar.addActions(list(self.action_axis.values()))
        self.toolbar.addSeparator()
        self.toolbar.addActions([self.action_baseline_mode, self.action_peak_mode])
        self.toolbar.addSeparator()
        self.toolbar.addActions([self.action_fit, self.action_results])
        self.addToolBar(self.toolbar)

        # A row of its own: beside the others, a small screen would hide them behind ».
        self.zoom_toolbar = QToolBar(self)
        self.zoom_toolbar.setObjectName("zoom_toolbar")
        self.zoom_toolbar.setMovable(False)
        self.zoom_toolbar.addActions(zoom_actions)
        self.zoom_toolbar.addSeparator()
        self.zoom_hint = ZoomHint()
        self.zoom_toolbar.addWidget(self.zoom_hint)
        self.addToolBarBreak()
        self.addToolBar(self.zoom_toolbar)
        # Without this, Qt's right-click menu could hide a toolbar with no way to restore it.
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
