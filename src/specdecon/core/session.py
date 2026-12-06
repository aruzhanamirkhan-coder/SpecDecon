"""The headless analysis session: the one object that tests and the GUI drive."""

import contextlib
import functools
import itertools
import math
import os
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, fields, replace
from pathlib import Path

import numpy as np

from specdecon.core.background import (
    BackgroundBaseline,
    BackgroundFit,
    BackgroundModel,
    fit_at_anchors,
    fitted_baseline,
    restored_baseline,
)
from specdecon.core.baseline import (
    MIN_ANCHORS,
    Anchor,
    BaselineDrawing,
    BaselineInterpolation,
    Subtraction,
    UncoveredEnd,
    interpolate,
    spectrum_y_at,
    too_high,
    uncovered_ends,
)
from specdecon.core.custom_axis import (
    MAX_LABEL_LENGTH,
    custom_scale,
    parse_x_formula,
    scale_of,
    tidy_label,
)
from specdecon.core.edge_band import EdgeLimits, beyond_end, edge_limits, width_on_axis
from specdecon.core.errors import (
    ExportError,
    ExportErrorReason,
    FormulaError,
    FormulaErrorReason,
    InputError,
    InputErrorReason,
    NoSpectrumError,
    ProjectError,
    ProjectErrorReason,
    TemplateError,
    TemplateErrorReason,
)
from specdecon.core.excel_export import build_workbook
from specdecon.core.export_file import write_file
from specdecon.core.figure_export import save_figure
from specdecon.core.fitting import FitResult, fit_peaks, still_describes
from specdecon.core.formula import DEFAULT_FORMULA, Formula
from specdecon.core.guide import StepGuide
from specdecon.core.history import Action, History
from specdecon.core.lamp_step import (
    LampStep,
    LampStepStatus,
    anchors_following,
    corrected_absorbance,
)
from specdecon.core.lamp_step import measure as measure_lamp_step
from specdecon.core.labels import format_setting
from specdecon.core.peak_formulas import PeakFormulas, build_formulas
from specdecon.core.peaks import (
    DEFAULT_LORENTZIAN_FRACTION,
    EdgeBand,
    Peak,
    PeakCurves,
    PeakParameter,
    PeakShape,
    sample_curves,
    sum_of_peaks,
)
from specdecon.core.project_file import Project, encode_project, read_project
from specdecon.core.readers import read_spectrum
from specdecon.core.results import Results, build_manual_results, build_results
from specdecon.core.spectrum import Spectrum
from specdecon.core.suggestions import (
    SMALLEST_WINDOW,
    PeakSuggestion,
    PeakSuggestions,
    default_window,
    find_candidates,
)
from specdecon.core.template_apply import place_template
from specdecon.core.template_file import Template, encode_template, template_of
from specdecon.core.units import (
    BUILT_IN_SCALES,
    EV_SCALE,
    AxisPosition,
    AxisUnit,
    FitAxis,
    Scale,
    convert,
    nm_to_ev,
)
from specdecon.core.working_range import WorkingRange

# How closely a typed value must reach a limit to count as that limit: messages and
# the table show limits rounded to six significant digits.
_TYPED_LIMIT_TOLERANCE = 1e-5
# A new peak's width, as a fraction of the working range.
_NEW_PEAK_WIDTH = 0.1
# A new peak's height if neither the place nor the data there gives a positive one,
# as a fraction of the largest value in the data.
_NEW_PEAK_FALLBACK_HEIGHT = 0.1


@dataclass(frozen=True)
class AppliedTemplate:
    """What apply_template() has to tell the user."""

    anchors_skipped: int  # anchors of the template that lie outside this spectrum
    # Why the lamp-step correction the template asks for was not made. None if it was,
    # or the template does not ask.
    lamp_step_left: LampStepStatus | None = None


# Undo. A snapshot of the work is what a project file holds, and a little that the
# file leaves to be worked out again but undo must put back exactly as it was.


@dataclass(frozen=True, eq=False)
class _Snapshot:
    """The work at one moment.

    Cheap to take and to keep: all of it is immutable, so it is shared with the
    session and with other snapshots, and no array is ever copied.
    """

    work: Project
    anchor_ids: tuple[int, ...]  # of work.anchors: a file does not number them
    subtraction: Subtraction | None  # the file only says that there is one
    fitted_data: tuple[bool, np.ndarray, np.ndarray] | None  # what work.fit was made from
    fit_not_restored: bool


def _comparable(work: Project) -> tuple:
    """Everything a project file holds, in a form that tells whether two are the same."""
    parts = {field.name: getattr(work, field.name) for field in fields(work)}
    # Which anchor was placed first is no part of the work.
    parts["anchors"] = frozenset(parts["anchors"])
    return tuple(parts.values())


def _undo_step(action: Action) -> Callable:
    """Make a public operation one undo step. Every one that changes the work needs it.

    This is the only place where steps are recorded. Within an interaction (see
    begin_interaction), or within another such operation, it is part of that step.
    An operation that changes nothing, or raises without changing anything, leaves
    the history as it was.
    """

    def decorate(operation: Callable) -> Callable:
        @functools.wraps(operation)
        def recorded(self: "AnalysisSession", *args, **kwargs):
            with self._recorded_as(action):
                return operation(self, *args, **kwargs)

        recorded.undo_step = action
        return recorded

    return decorate


class AnalysisSession:
    """The state of the analysis of one spectrum, changed only through its methods."""

    def __init__(self) -> None:
        self._spectrum: Spectrum | None = None
        self._axis = FitAxis()
        self._dropped_x_formula: str | None = None
        self._formula = Formula(DEFAULT_FORMULA)
        self._lamp_correction: float | None = None
        self._range = WorkingRange()
        self._saturation_threshold: float | None = None
        self._interpolation = BaselineInterpolation.SPLINE
        self._snap = True
        self._anchors: dict[int, tuple[AxisPosition, float]] = {}  # id: (x, y)
        self._anchor_ids = itertools.count(1)
        self._subtraction: Subtraction | None = None
        self._baseline_hint_dismissed = False
        self._background: BackgroundBaseline | None = None  # None: the manual baseline
        self._peaks: dict[int, Peak] = {}  # in the order they were added
        self._peak_ids = itertools.count(1)
        self._template_peak_ids: tuple[int, ...] = ()  # see template_peak_numbers()
        self._edge_bands_in_percent = False
        self._fit: FitResult | None = None
        self._fitted_data: tuple[bool, np.ndarray, np.ndarray] | None = None
        self._fit_out_of_date = False
        self._fit_not_restored = False
        # Suggestions are no part of the work: not saved, not undone. _suggested_from
        # is the data they were computed from (see peak_suggestions).
        self._suggestions: PeakSuggestions | None = None
        self._suggested_from: tuple[bool, np.ndarray, np.ndarray] | None = None
        self._exported: FitResult | tuple | None = None  # _export_state() last saved
        self._exported_in_percent = False  # edge_bands_in_percent in that file
        self._project_path: Path | None = None
        self._saved_state: tuple | None = None  # _work_state() that needs no saving
        self._history: History[_Snapshot] = History()
        self._guide = StepGuide(self)

    @property
    def guide(self) -> StepGuide:
        """Where the user is in the step-by-step guide."""
        return self._guide

    @property
    def spectrum(self) -> Spectrum | None:
        """The raw spectrum, or None before the first successful load."""
        return self._spectrum

    def load(self, path: str | os.PathLike, x_unit: AxisUnit | None = None) -> Spectrum:
        """Open a file, replacing the current spectrum. A failed load changes nothing.

        PerkinElmer ASCII, two-column text and Excel files are read. x_unit says what
        the x column of a text or Excel file holds: without it that is wavelength in nm,
        but values that look like energies or wavenumbers raise
        SpectrumReadError(X_UNIT_UNCLEAR), so that the user can be asked.

        The chosen axis, Y formula, baseline interpolation and snap setting are kept.
        A custom X formula that cannot be an axis on this spectrum is the exception:
        the axis is then eV, and dropped_x_formula says so. The working range, the
        saturation threshold, the baseline and the peaks are decisions about one
        spectrum's data, so they start unset. The step guide and the undo history
        start again.
        """
        spectrum = read_spectrum(path, x_unit)
        self._dropped_x_formula = None
        if self._axis.is_custom:
            try:
                custom_scale(self._axis.formula, spectrum.wavelength_nm)
            except FormulaError:
                self._dropped_x_formula, self._axis = self._axis.formula, FitAxis()
        self._spectrum = spectrum
        self._history = History()  # its steps were about the other spectrum
        self._lamp_correction = None
        self._range = WorkingRange()
        self._saturation_threshold = None
        self._clear_baseline()
        self._baseline_hint_dismissed = False
        self._clear_peaks()
        self._edge_bands_in_percent = False
        self.clear_peak_suggestions()
        self._exported = None
        self._project_path = None
        self._saved_state = self._work_state()  # nothing of the user's to lose yet
        self._guide.restart()
        return self._spectrum

    # Project file
    #
    # What it holds is the work. _as_project() collects all of it and _put_work()
    # puts it back. Saving, opening, finding changes that are not saved and undo all
    # go through these two, so state that is new in the session and belongs to the
    # work goes into Project (project_file.py) and into both of them.

    @property
    def project_path(self) -> Path | None:
        """The file the work was last saved to or opened from. None for a new one."""
        return self._project_path

    @property
    def has_unsaved_changes(self) -> bool:
        """True while closing the work would lose something the user has done.

        False without a spectrum, and for a spectrum just opened: its file is still
        there. A change that is taken back exactly leaves nothing to save.
        """
        return self._spectrum is not None and self._work_state() != self._saved_state

    def save_project(self, path: str | os.PathLike) -> None:
        """Save the work as a project file, which becomes the project's own.

        Raises ProjectError, leaving any file at path as it was, if it cannot be written.
        """
        data = self.project_data()
        try:
            write_file(path, lambda target: target.write_bytes(data))
        except ExportError as error:
            raise ProjectError(ProjectErrorReason.CANNOT_WRITE, path, **error.details) from error
        self._project_path = Path(path)
        self._saved_state = self._work_state()

    def project_data(self) -> bytes:
        """What save_project() would write now."""
        return encode_project(self._as_project())

    def open_project(self, path: str | os.PathLike) -> None:
        """Replace the current work with that of a project file.

        Raises ProjectError, changing nothing, if the file cannot be used.
        """
        project = read_project(path)
        # Put together on the side, so that nothing is lost if that fails after all.
        restored = AnalysisSession()
        try:
            restored._restore(project)
            restored.results()  # work that cannot be shown is refused now, not later
        except (ArithmeticError, ValueError) as error:  # numbers beyond calculating with
            raise ProjectError(ProjectErrorReason.DAMAGED, path) from error
        restored._project_path = Path(path)
        restored._saved_state = restored._work_state()
        self._adopt(restored)

    def _adopt(self, other: "AnalysisSession") -> None:
        """Take over all of another session's state. The guide starts again."""
        guide = self._guide
        vars(self).update(vars(other))
        self._guide = guide
        guide.restart()

    def _work_state(self) -> tuple:
        """What a project file would hold now, in a form that is quick to compare."""
        return _comparable(self._as_project())

    def _as_project(self) -> Project:
        return Project(
            spectrum=self._require_spectrum(),
            axis=self._axis,
            y_formula=self._formula.text,
            working_range=self._range,
            saturation_threshold=self._saturation_threshold,
            interpolation=self._interpolation,
            snap_to_spectrum=self._snap,
            anchors=tuple(self._anchors.values()),
            subtracted=self._subtraction is not None,
            peaks=tuple(self._peaks.values()),
            fit=self._fit,
            fit_out_of_date=self._fit_out_of_date,
            template_peak_ids=self._template_peak_ids,
            lamp_correction=self._lamp_correction,
            baseline_hint_dismissed=self._baseline_hint_dismissed,
            edge_bands_in_percent=self._edge_bands_in_percent,
            background=self._background,
        )

    def _put_work(self, work: Project, anchor_ids: Iterable[int]) -> None:
        """Take over a project's work, except what has to be worked out from it.

        That is the subtraction and what is known about the fit: _restore() computes
        them from a file, _return_to() puts back those of a snapshot.
        """
        self._spectrum = work.spectrum
        self._axis = work.axis
        self._formula = Formula(work.y_formula)
        self._lamp_correction = work.lamp_correction
        self._range = work.working_range
        self._saturation_threshold = work.saturation_threshold
        self._interpolation = work.interpolation
        self._snap = work.snap_to_spectrum
        self._anchors = dict(zip(anchor_ids, work.anchors, strict=True))
        self._background = work.background
        self._baseline_hint_dismissed = work.baseline_hint_dismissed
        self._peaks = {peak.id: peak for peak in work.peaks}
        self._template_peak_ids = work.template_peak_ids
        self._edge_bands_in_percent = work.edge_bands_in_percent
        self._fit_out_of_date = work.fit_out_of_date

    def _restore(self, project: Project) -> None:
        """Fill this session, which must be a new one, with a project's work."""
        self._put_work(project, [next(self._anchor_ids) for _ in project.anchors])
        if project.background is not None:  # its numbers are checked: see background.py
            self._refit_background()
            self._background = restored_baseline(project.background, self._background)
        if project.subtracted:
            if self.baseline_values() is None:
                raise ValueError("subtracted, but there is no baseline")
            self._subtraction = self._computed_subtraction()
        # New peaks must not take the id of one that is there, or of a removed one
        # that came from a template: it would take its template number.
        taken = max((*self._peaks, *self._template_peak_ids), default=0)
        self._peak_ids = itertools.count(taken + 1)
        if project.fit is not None:
            self._restore_fit(project.fit)

    def _restore_fit(self, saved: FitResult) -> None:
        """Take a saved fit result only if the restored peaks and data give it.

        Otherwise the work opens as not fitted: see project_file.py.
        """
        subtracted, x, y = self._data_to_fit()
        if self._peaks and still_describes(
            saved,
            x,
            y,
            self.peaks(),
            self.range_bounds(),
            self._min_peak_width(),
            self._edge_limits(),
        ):
            self._fit, self._fitted_data = saved, (subtracted, x, y)
            self._fit_out_of_date = False
        else:
            self._fit_out_of_date = bool(self._peaks)
            self._fit_not_restored = bool(self._peaks)

    @property
    def fit_not_restored(self) -> bool:
        """True when the opened project held a fit that could not be shown again.

        Until the next fit or change of the peaks. The peaks are there, not fitted.
        """
        return self._fit_not_restored

    # Undo and redo
    #
    # The history holds snapshots of the work. Putting one back computes nothing: the
    # subtraction and the fit result are the very objects there were, so results and
    # is_exported are what they were too. The ids that new anchors and peaks get are
    # not taken back, so an id never comes to mean another one.

    @property
    def undo_action(self) -> Action | None:
        """What undo() would take back. None if there is nothing to."""
        return self._history.undo_action

    @property
    def redo_action(self) -> Action | None:
        """What redo() would do again. None if there is nothing to."""
        return self._history.redo_action

    def undo(self) -> None:
        """Put the work back as it was before the last step. Nothing if there is none.

        An interaction that is still going on ends first, and is that step.
        """
        self.end_interaction()
        if self._history.undo_action is not None:
            self._return_to(self._history.undo(self._snapshot()))

    def redo(self) -> None:
        """Do again what was last undone. Nothing if there is nothing to."""
        self.end_interaction()
        if self._history.redo_action is not None:
            self._return_to(self._history.redo(self._snapshot()))

    def begin_interaction(self) -> None:
        """Make all that follows, up to end_interaction(), one undo step.

        For what the user does in one go but the session sees as many operations,
        such as a drag of the mouse: call this at the press and end_interaction() at
        the release. The step is named after its first operation. One that is still
        going on is ended first.
        """
        self.end_interaction()
        self._open_step()

    def end_interaction(self) -> None:
        """End what begin_interaction() began. Does nothing if nothing was."""
        self._history.end(lambda before: _comparable(before.work) != self._work_state())

    def _open_step(self) -> None:
        if self._spectrum is not None:  # without one there is no work to take back
            self._history.begin(self._snapshot())

    @contextlib.contextmanager
    def _recorded_as(self, action: Action) -> Iterator[None]:
        """What happens inside is an undo step, or part of the one already open."""
        its_own = not self._history.is_open
        if its_own:
            self._open_step()
        self._history.name(action)
        try:
            yield
        finally:  # also after an error: whatever did change must be undoable
            if its_own:
                self.end_interaction()

    def _snapshot(self) -> _Snapshot:
        return _Snapshot(
            work=self._as_project(),
            anchor_ids=tuple(self._anchors),
            subtraction=self._subtraction,
            fitted_data=self._fitted_data,
            fit_not_restored=self._fit_not_restored,
        )

    def _return_to(self, snapshot: _Snapshot) -> None:
        self._put_work(snapshot.work, snapshot.anchor_ids)
        self._subtraction = snapshot.subtraction
        self._fit, self._fitted_data = snapshot.work.fit, snapshot.fitted_data
        self._fit_not_restored = snapshot.fit_not_restored

    # The fit axis: what runs along x. See units.py.

    @property
    def axis(self) -> AxisUnit:
        """Which quantity runs along x (energy by default)."""
        return self._axis.unit

    @property
    def fit_axis(self) -> FitAxis:
        """The axis in full: for a custom one, also its formula and labels."""
        return self._axis

    @property
    def secondary_axis(self) -> AxisUnit:
        """The unit shown along the top of the plot."""
        return self._axis.companion

    @property
    def x_scale(self) -> Scale:
        """The fit axis as a scale: how x follows from the wavelength and back.

        A custom one exists only on a spectrum.
        """
        if not self._axis.is_custom:
            return BUILT_IN_SCALES[self._axis.unit]
        return scale_of(self._axis, self._require_spectrum().wavelength_nm)

    @property
    def dropped_x_formula(self) -> str | None:
        """The X formula that was kept for a newly loaded spectrum but could not be its
        axis. None otherwise, and again once an axis is chosen.
        """
        return self._dropped_x_formula

    @_undo_step(Action.AXIS)
    def set_axis(self, unit: AxisUnit) -> None:
        """Choose a built-in fit axis. A different one removes the peaks, which live on it.

        Everything else is kept, and the baseline does not change at all: it is always
        interpolated against eV. Ask the user first when there are peaks.
        A custom axis is chosen with set_custom_axis().
        """
        unit = AxisUnit(unit)
        if unit not in BUILT_IN_SCALES:
            raise ValueError("a custom axis needs a formula: see set_custom_axis()")
        self._change_axis(FitAxis(unit))

    @_undo_step(Action.CUSTOM_AXIS)
    def set_custom_axis(self, formula: str, name: str = "", unit_name: str = "") -> None:
        """Make x = formula of λ (nm) and E (eV) the fit axis, with the user's labels.

        A blank formula leaves a custom axis for eV, and does nothing on a built-in one.
        A different formula removes the peaks, as another built-in unit does; new
        labels for the same formula keep them. The baseline does not change: it is
        interpolated against eV on every axis.

        Raises FormulaError, keeping the previous axis, if the formula is not allowed,
        or does not give a finite value that strictly increases or strictly decreases
        over the whole spectrum; InputError for a name or unit that is too long.
        Without a spectrum only the writing is checked, and load() checks the rest.
        """
        if not formula.strip():
            if self._axis.is_custom:
                self._change_axis(FitAxis())
            return
        name, unit_name = tidy_label(name), tidy_label(unit_name)
        if max(len(name), len(unit_name)) > MAX_LABEL_LENGTH:
            raise InputError(InputErrorReason.AXIS_LABEL_TOO_LONG, limit=MAX_LABEL_LENGTH)
        self.check_custom_axis(formula)
        text = parse_x_formula(formula).text
        self._change_axis(FitAxis(AxisUnit.CUSTOM, text, name, unit_name))

    def check_custom_axis(self, formula: str) -> None:
        """Raise the FormulaError set_custom_axis() would, changing nothing.

        So that the user can be asked about the peaks only for a formula that works.
        """
        if not formula.strip():
            return
        if self._spectrum is None:
            parse_x_formula(formula)
        else:
            custom_scale(formula, self._spectrum.wavelength_nm)

    def _change_axis(self, new: FitAxis) -> None:
        """Peaks go with any change of what x is; new labels alone keep them."""
        if (new.unit, new.formula) != (self._axis.unit, self._axis.formula):
            self._clear_peaks()
        self._axis = new
        self._dropped_x_formula = None

    def x_values(self) -> np.ndarray:
        """x on the fit axis, in order of ascending wavelength (so eV and cm⁻¹ descend)."""
        wavelength = self._require_spectrum().wavelength_nm
        # Always derived from the raw nm data, so switching axes cannot accumulate error.
        return self.x_scale.from_nm(wavelength)

    @property
    def y_formula(self) -> str:
        """What y_values() shows: "A" (the default) or the user's formula."""
        return self._formula.text

    @_undo_step(Action.Y_FORMULA)
    def set_y_formula(self, text: str) -> None:
        """Use a formula of A, E (eV) and λ (nm) as y. Blank text means plain A.

        A different formula removes the baseline and the peaks: anchors and peak
        heights are in the old y's units.
        Raises FormulaError, keeping the previous formula, for anything that is not
        arithmetic and math functions, or that has no value anywhere on the spectrum.
        """
        formula = Formula(text)
        if self._spectrum is not None and not np.isfinite(self._evaluate(formula)).any():
            raise FormulaError(FormulaErrorReason.NO_VALUES)
        if formula.text != self._formula.text:
            self._clear_baseline()
            self._clear_peaks()
        self._formula = formula

    def y_values(self) -> np.ndarray:
        """y in the same order as x_values(). NaN where the Y formula is undefined."""
        return self._evaluate(self._formula)

    def _evaluate(self, formula: Formula) -> np.ndarray:
        """The one place where y follows from the measured absorbance."""
        absorbance = self.absorbance_values()
        wavelength = self._spectrum.wavelength_nm
        return formula.evaluate(absorbance, nm_to_ev(wavelength), wavelength)

    def absorbance_values(self) -> np.ndarray:
        """The A that y is made from: as measured, with the lamp-step correction on top
        if one is applied. In the order of x_values().
        """
        return corrected_absorbance(self._require_spectrum(), self._lamp_correction)

    # The lamp-change step. See lamp_step.py.

    def lamp_step(self) -> LampStep | None:
        """The step where the instrument changes lamps, measured in the raw data (with
        or without a correction). None without a spectrum, or if its file names no
        lamp change. This only measures: nothing is corrected without being asked to.
        """
        if self._spectrum is None:
            return None
        return measure_lamp_step(self._spectrum, self._saturation_threshold)

    @property
    def lamp_correction(self) -> float | None:
        """What is added to the measured absorbance at the lamp-change wavelength and
        below, in A. None (the default): nothing.
        """
        return self._lamp_correction

    @_undo_step(Action.CORRECT_LAMP_STEP)
    def correct_lamp_step(self) -> None:
        """Add the measured step to the short-wavelength side, so that the two meet.

        Anchors on the curve move with it, a subtraction is done again from the
        corrected data, and the peaks stay. A fit goes out of date if the points it
        used changed.

        Does nothing if a correction is there already. Raises InputError, changing
        nothing, if lamp_step() does not find a clear step.
        """
        self._require_spectrum()
        if self._lamp_correction is not None:
            return
        step = self.lamp_step()
        if step is None or step.status is not LampStepStatus.FOUND:
            raise InputError(InputErrorReason.NO_LAMP_STEP)
        self._change_lamp_correction(step.size)

    @_undo_step(Action.REMOVE_LAMP_CORRECTION)
    def remove_lamp_correction(self) -> None:
        """Show and analyse the data as measured again."""
        if self._lamp_correction is not None:
            self._change_lamp_correction(None)

    def _change_lamp_correction(self, correction: float | None) -> None:
        """Anchors on the curve and a subtraction follow the data: see anchors_following().
        """
        old_y = self.y_values()
        self._lamp_correction = correction
        moved = anchors_following(
            tuple(self._anchors.values()),
            self._spectrum.wavelength_nm,
            old_y,
            self.y_values(),
        )
        self._anchors = dict(zip(self._anchors, moved, strict=True))
        self._refit_background()
        if self._subtraction is not None:
            # A background may no longer fit the corrected data: then there is nothing
            # to subtract.
            self._subtraction = (
                None if self.baseline_values() is None else self._computed_subtraction()
            )
        self._check_fitted_data()

    # Working range

    @property
    def is_range_set(self) -> bool:
        """False while neither side of the spectrum is trimmed."""
        return self._range.is_set

    def range_bounds(self) -> tuple[float, float]:
        """(low, high) of the working range on the fit axis."""
        return self._range.bounds(self._require_spectrum().wavelength_nm, self.x_scale)

    @_undo_step(Action.RANGE)
    def set_range(self, low: float | None = None, high: float | None = None) -> None:
        """Choose the working range on the fit axis. None keeps that bound.

        A bound at or beyond the end of the data leaves that side untrimmed. Raises
        InputError, changing nothing, if low is not below high or fewer than two
        points would remain.
        """
        wavelength = self._require_spectrum().wavelength_nm
        self._change_range(self._range.changed(wavelength, self.x_scale, low, high))

    @_undo_step(Action.RESET_RANGE)
    def reset_range(self) -> None:
        """Use the whole spectrum again."""
        self._change_range(WorkingRange())

    def _change_range(self, new: WorkingRange) -> None:
        """A fit goes with any change of the bounds, even one that keeps the same points:
        the limits of the centers, the narrowest width and the warnings came from them.
        """
        old, self._range = self._range, new
        if self._fit is not None and not self._same_bounds(old, new):
            self._retire_fit()

    def _same_bounds(self, first: WorkingRange, second: WorkingRange) -> bool:
        wavelength = self._require_spectrum().wavelength_nm
        scale = self.x_scale
        return all(
            math.isclose(a, b, rel_tol=1e-12)
            for a, b in zip(first.bounds(wavelength, scale), second.bounds(wavelength, scale))
        )

    # Saturation

    @property
    def saturation_threshold(self) -> float | None:
        """The absorbance above which points are saturated, or None (the default)."""
        return self._saturation_threshold

    @_undo_step(Action.SATURATION)
    def set_saturation_threshold(self, absorbance: float | None) -> None:
        """Mark points whose raw A is above this value. None marks nothing."""
        self._require_spectrum()
        if absorbance is not None:
            if not math.isfinite(absorbance):
                raise InputError(InputErrorReason.NOT_A_NUMBER)
            absorbance = float(absorbance)
        self._saturation_threshold = absorbance
        self._check_fitted_data()

    # Which points take part in the analysis. All masks are in the order of x_values().

    def range_mask(self) -> np.ndarray:
        """True for the points inside the working range."""
        return self._range.mask(self._require_spectrum().wavelength_nm)

    def saturated_mask(self) -> np.ndarray:
        """True for the points excluded as saturated. They are never deleted.

        The test is on the measured absorbance, since the limit is the instrument's.
        """
        absorbance = self._require_spectrum().absorbance
        if self._saturation_threshold is None:
            return np.zeros(len(absorbance), dtype=bool)
        return absorbance > self._saturation_threshold

    def undefined_mask(self) -> np.ndarray:
        """True for the points where the Y formula has no value."""
        return np.isnan(self.y_values())

    def fit_mask(self) -> np.ndarray:
        """True for the points a fit may use: in range, not saturated, y defined."""
        return self.range_mask() & ~self.saturated_mask() & ~self.undefined_mask()

    # Baseline
    #
    # One rule keeps it consistent: a subtraction exists only while it matches the
    # anchors, interpolation, Y formula and spectrum it was computed from. Changing
    # any of them discards it (a new formula or file also removes the anchors). The
    # axis is not among them: the baseline is defined against eV, whatever is shown.
    # The lamp-step correction is the one change that computes it again instead.
    #
    # The baseline is the manual one, drawn through the anchors, or a background fitted
    # at their x positions (background.py). Either follows the anchors as they are.

    @property
    def baseline_interpolation(self) -> BaselineInterpolation:
        return self._interpolation

    @_undo_step(Action.INTERPOLATION)
    def set_baseline_interpolation(self, kind: BaselineInterpolation) -> None:
        kind = BaselineInterpolation(kind)
        if kind is not self._interpolation:
            self._interpolation = kind
            if self._background is None:  # a fitted background has no use for it
                self._discard_subtraction()

    @property
    def snap_to_spectrum(self) -> bool:
        """Whether an anchor that is added or moved takes the spectrum's y at its x."""
        return self._snap

    @_undo_step(Action.SNAP)
    def set_snap_to_spectrum(self, on: bool) -> None:
        """Anchors already placed stay where they are."""
        self._snap = bool(on)

    def anchors(self) -> list[Anchor]:
        """The baseline's anchors, x on the fit axis, in ascending x."""
        if not self._anchors:  # without a spectrum a custom axis has no scale yet
            return []
        scale = self.x_scale
        found = (Anchor(key, at.value_in(scale), y) for key, (at, y) in self._anchors.items())
        return sorted(found, key=lambda anchor: anchor.x)

    @_undo_step(Action.ADD_ANCHOR)
    def add_anchor(self, x: float, y: float) -> int:
        """Add an anchor at x (on the fit axis) and return its id.

        With snap on, y is ignored and the spectrum's y at x is used. An x beyond the
        data is moved to its end. Raises InputError, adding nothing, for a value that
        is not a number, an x another anchor already has, or snapping where the Y
        formula has no value.
        """
        place = self._anchor_place(x, y, moving=None)
        key = next(self._anchor_ids)
        self._anchors[key] = place
        self._after_the_anchors_changed()
        return key

    @_undo_step(Action.MOVE_ANCHOR)
    def move_anchor(self, anchor_id: int, x: float, y: float) -> None:
        """Move an anchor; x, y, snap and errors are as for add_anchor()."""
        old_at, old_y = self._anchors[anchor_id]
        at, new_y = self._anchor_place(x, y, moving=anchor_id)
        if new_y == old_y and _same_energy(at, old_at):
            return
        self._anchors[anchor_id] = (at, new_y)
        self._after_the_anchors_changed()

    @_undo_step(Action.DELETE_ANCHOR)
    def delete_anchor(self, anchor_id: int) -> None:
        del self._anchors[anchor_id]
        self._after_the_anchors_changed()

    def _anchor_place(self, x: float, y: float, moving: int | None) -> tuple[AxisPosition, float]:
        wavelength = self._require_spectrum().wavelength_nm
        if not (math.isfinite(x) and (self._snap or math.isfinite(y))):
            raise InputError(InputErrorReason.NOT_A_NUMBER)
        first, last = sorted(self.x_values()[[0, -1]].tolist())
        at = AxisPosition(float(min(max(x, first), last)), self.x_scale)

        if any(key != moving and _same_energy(at, other) for key, (other, _) in self._anchors.items()):
            raise InputError(InputErrorReason.ANCHOR_SAME_X)
        energy = at.value_in(EV_SCALE)

        if self._snap:
            y = spectrum_y_at(energy, wavelength, self.y_values())
            if not math.isfinite(y):
                raise InputError(InputErrorReason.ANCHOR_NO_Y)
        return at, float(y)

    @property
    def background_baseline(self) -> BackgroundBaseline | None:
        """The fitted background while it is the baseline; None while the baseline is
        the manual one, drawn through the anchors.
        """
        return self._background

    def fit_background(self, model: BackgroundModel, constant: bool = False) -> BackgroundFit:
        """Fit a smooth background to the spectrum at the anchors' x positions, changing
        nothing: to look at beside the manual baseline. See background.py.

        The y fitted to is y_values() at each anchor's x (between two points, on the
        straight segment joining them), whatever height the anchor itself has. Raises
        InputError with fewer anchors than the form's parameters + 1, an anchor where
        the Y formula has no value, or points no such rising curve describes.
        """
        wavelength = self._require_spectrum().wavelength_nm
        return fit_at_anchors(
            model, constant, tuple(self._anchors.values()), wavelength, self.y_values()
        )

    def background_points(self) -> list[Anchor]:
        """The points a background is fitted to: each anchor's id and x, with the
        spectrum's y there in the place of the anchor's own. In ascending x.
        """
        if not self._anchors:
            return []
        wavelength, y = self._spectrum.wavelength_nm, self.y_values()
        energies = {key: at.value_in(EV_SCALE) for key, (at, _) in self._anchors.items()}
        return [
            replace(anchor, y=spectrum_y_at(energies[anchor.id], wavelength, y))
            for anchor in self.anchors()
        ]

    def background_curve(self, fit: BackgroundFit) -> tuple[np.ndarray, np.ndarray]:
        """(x, y) for drawing a background over all the data, in the order of
        x_values().
        """
        wavelength = self._require_spectrum().wavelength_nm
        return self.x_values(), fit.at_energy(nm_to_ev(wavelength))

    @_undo_step(Action.USE_BACKGROUND)
    def use_background(self, model: BackgroundModel, constant: bool = False) -> None:
        """Make fit_background(model, constant) the baseline, in the place of the
        manual one. The anchors and their settings stay, and from now on it is fitted
        to them again whenever they, or the data under them, change; use_manual_baseline()
        goes back. A subtraction of another baseline is discarded: press Subtract.

        Raises InputError as fit_background() does, changing nothing.
        """
        fit = self.fit_background(model, constant)
        chosen = BackgroundBaseline(fit.model, fit.constant, fit)
        if chosen != self._background:
            self._background = chosen
            self._discard_subtraction()

    @_undo_step(Action.USE_MANUAL_BASELINE)
    def use_manual_baseline(self) -> None:
        """The baseline drawn through the anchors again. Does nothing if it is that."""
        if self._background is not None:
            self._background = None
            self._discard_subtraction()

    def _after_the_anchors_changed(self) -> None:
        self._refit_background()
        self._discard_subtraction()

    def _refit_background(self) -> None:
        """Fit a background that is the baseline to the anchors and data as they are."""
        if self._background is not None:
            self._background = fitted_baseline(
                self._background.model,
                self._background.constant,
                tuple(self._anchors.values()),
                self._spectrum.wavelength_nm,
                self.y_values(),
            )

    def baseline_at(self, x) -> np.ndarray | None:
        """The baseline at x (on the fit axis), or None with fewer than two anchors."""
        x = np.asarray(x, dtype=float)
        return self._baseline_at_ev(convert(x, self.x_scale, EV_SCALE))

    def baseline_values(self) -> np.ndarray | None:
        """The baseline at each point of x_values(), following the anchors as they are now."""
        if self._spectrum is None:
            return None
        return self._baseline_at_ev(nm_to_ev(self._spectrum.wavelength_nm))

    def baseline_curve(self) -> tuple[np.ndarray, np.ndarray] | None:
        """(x, y) for drawing: the data's x and the anchors' x, in the order of x_values().

        With the anchors' own x included, the drawn line passes through them even when
        they lie between two measured points. None while there is no baseline.
        """
        if self._background is not None:  # it passes through no anchor in particular
            fit = self._background.fit
            return None if fit is None else self.background_curve(fit)
        if len(self._anchors) < MIN_ANCHORS:
            return None
        at_anchors = [anchor.x for anchor in self.anchors()]
        x = self._in_x_order(np.union1d(self.x_values(), at_anchors))
        return x, self.baseline_at(x)

    def baseline_drawing(self) -> BaselineDrawing | None:
        """baseline_curve(), with what is held towards an uncovered end set apart."""
        curve = self.baseline_curve()
        if curve is None:
            return None
        x, y = curve
        joined = np.ones(len(x), dtype=bool)
        held = []
        for end in self.uncovered_baseline_ends():
            from_anchor_on = (x - end.anchor_x) * (end.end_x - end.anchor_x) >= 0
            held.append((x[from_anchor_on], y[from_anchor_on]))
            joined &= ~from_anchor_on | (x == end.anchor_x)
        return BaselineDrawing((x[joined], y[joined]), tuple(held))

    @_undo_step(Action.SUBTRACT)
    def subtract_baseline(self) -> Subtraction:
        """Subtract the baseline from y_values(), always computed afresh from the raw data.

        Raises InputError, with no result, when there are fewer than two anchors.
        """
        self._require_spectrum()
        self._subtraction = self._computed_subtraction()
        self._check_fitted_data()
        return self._subtraction

    def _computed_subtraction(self) -> Subtraction:
        baseline = self.baseline_values()
        if baseline is None:
            if self._background is not None:  # say why it cannot be fitted
                self.fit_background(self._background.model, self._background.constant)
            raise InputError(InputErrorReason.BASELINE_TOO_FEW_ANCHORS)
        return Subtraction(baseline, self.y_values() - baseline)

    @property
    def subtraction(self) -> Subtraction | None:
        """The baseline and subtracted spectrum from the last subtract_baseline().

        None before it, and again once anything it was computed from has changed.
        """
        return self._subtraction

    def uncovered_baseline_ends(self) -> list[UncoveredEnd]:
        """The ends of the working range that the anchors do not come close to.

        From the outermost anchor on that side the baseline is held level. In
        ascending x; empty without a baseline, and with a fitted background, which
        is defined everywhere and so is held level nowhere. This only describes:
        where anchors belong depends on what the signal there is, which is for the
        user to judge.
        """
        if self._background is not None or len(self._anchors) < MIN_ANCHORS:
            return []
        anchors = self.anchors()
        return uncovered_ends(anchors[0].x, anchors[-1].x, *self.range_bounds())

    @property
    def baseline_hint_dismissed(self) -> bool:
        """Whether the user asked, for this project, not to be told in words where the
        baseline is held level. It changes nothing of what is computed or reported.
        """
        return self._baseline_hint_dismissed

    @_undo_step(Action.DISMISS_BASELINE_HINT)
    def dismiss_baseline_hint(self) -> None:
        """Don't show the hint again for this project."""
        self._require_spectrum()
        self._baseline_hint_dismissed = True

    def baseline_above_regions(self) -> list[tuple[float, float]]:
        """Where the subtracted baseline runs clearly above the spectrum.

        (low, high) on the fit axis, in ascending x. Only the points of
        fit_mask() are looked at; see baseline.too_high() for what counts as clearly.
        Empty while there is no subtraction. This is only a warning: nothing changes.
        """
        if self._subtraction is None:
            return []
        x = self.x_values()
        stretches = too_high(self.y_values(), self._subtraction.subtracted, self.fit_mask())
        return sorted(tuple(sorted((float(x[s.start]), float(x[s.stop - 1])))) for s in stretches)

    # Peaks
    #
    # They live on the fit axis, which is the axis chosen for x. Another axis, Y
    # formula or file removes them. Changes to the baseline, the working range or the
    # saturation threshold keep them: they are the user's placement.

    def peaks(self) -> list[Peak]:
        """The peaks in the order they were added, x on the fit axis."""
        return list(self._peaks.values())

    def template_peak_numbers(self) -> dict[int, int]:
        """{peak id: its number in the applied template}, for the peaks a template gave.

        Unlike "Peak 1, 2, …", the position in peaks(), this number stays when a peak
        before it is removed. Peaks added by hand are not in it. Empty without a
        template, and again once all peaks go with the axis, Y formula or file.
        """
        numbers = {key: number for number, key in enumerate(self._template_peak_ids, start=1)}
        return {key: numbers[key] for key in self._peaks if key in numbers}

    @property
    def template_peak_count(self) -> int:
        """How many peaks the applied template had, removed ones too. 0 without one."""
        return len(self._template_peak_ids)

    @_undo_step(Action.ADD_PEAK)
    def add_peak(self, x: float, height: float) -> int:
        """Add a Gaussian with its apex at (x, height) and return its id.

        x beyond the data is moved to its end. A height of zero or less is replaced
        by the data's height at x. The width starts as a tenth of the working range.
        Raises InputError, adding nothing, for a value that is not a number, or when
        the Y formula has no value at any point (a kept formula, on another file).
        """
        center = self._peak_center(x, height)
        if not np.isfinite(self.fit_y_values()).any():
            raise InputError(InputErrorReason.NO_Y_VALUES)
        if height <= 0:
            height = self._starting_height(center)
        low, high = self.range_bounds()
        width = max((high - low) * _NEW_PEAK_WIDTH, self._min_peak_width())
        key = next(self._peak_ids)
        self._peaks[key] = Peak(key, center, float(height), width)
        self._retire_fit()
        return key

    @_undo_step(Action.MOVE_PEAK)
    def move_peak(self, peak_id: int, x: float, height: float) -> None:
        """Put a peak's apex at (x, height), keeping its width.

        x is limited as for add_peak(), and the height to zero or more. An edge band
        may also go beyond the data, as far as its margin reaches.
        """
        peak = self._peaks[peak_id]
        center = self._peak_center(x, height, peak.edge)
        self._set_peak(replace(peak, center=center, height=max(float(height), 0.0)))

    @_undo_step(Action.RESIZE_PEAK)
    def resize_peak(self, peak_id: int, side_x: float) -> None:
        """Make a peak as wide as puts one half-maximum point at side_x.

        The center and height stay. The width is at least the widest spacing between
        neighbouring points in the working range, and that of an edge band at most
        its largest.
        """
        if not math.isfinite(side_x):
            raise InputError(InputErrorReason.NOT_A_NUMBER)
        peak = self._peaks[peak_id]
        width = max(2 * abs(float(side_x) - peak.center), self._min_peak_width())
        if peak.edge is not None:
            width = min(width, self._max_peak_width(peak.edge))
        self._set_peak(replace(peak, fwhm=width))

    @_undo_step(Action.PEAK_SHAPE)
    def set_peak_shape(self, peak_id: int, shape: PeakShape) -> None:
        """Make a peak Gaussian, Lorentzian or Voigt. Center, height and FWHM stay.

        A new Voigt starts with a Lorentzian fraction of 0.5. A peak that stops
        being a Voigt loses its fraction, and the lock on it.
        """
        shape = PeakShape(shape)
        peak = self._peaks[peak_id]
        if shape is peak.shape:
            return
        is_voigt = shape is PeakShape.VOIGT
        self._set_peak(
            replace(
                peak,
                shape=shape,
                lorentzian_fraction=DEFAULT_LORENTZIAN_FRACTION if is_voigt else None,
                locked=peak.locked - {PeakParameter.LORENTZIAN_FRACTION},
            )
        )

    @_undo_step(Action.PEAK_VALUE)
    def set_peak_value(self, peak_id: int, parameter: PeakParameter, value: float) -> None:
        """Give one parameter of a peak a typed value, exactly as typed.

        Unlike the mouse operations, nothing is moved into bounds: InputError, with
        nothing changed, for a value that is not a number, a center outside the data,
        a negative height, a FWHM below the widest point spacing in the working range,
        or a Lorentzian fraction outside 0 to 1. A lock does not prevent this: it is
        only about what Fit may change.
        """
        peak = self._peaks[peak_id]
        parameter = _parameter_of(peak, parameter)
        value = self._checked_value(peak, parameter, value)
        self._set_peak(replace(peak, **{parameter.value: value}))

    @_undo_step(Action.PEAK_LOCK)
    def set_peak_lock(self, peak_id: int, parameter: PeakParameter, locked: bool) -> None:
        """Lock a parameter so that fit() leaves it exactly as it is, or free it."""
        peak = self._peaks[peak_id]
        parameter = _parameter_of(peak, parameter)
        locks = peak.locked | {parameter} if locked else peak.locked - {parameter}
        self._set_peak(replace(peak, locked=locks))

    @_undo_step(Action.EDGE_BAND)
    def set_edge_band(self, peak_id: int, edge: EdgeBand | None) -> None:
        """Make a peak an edge band with these settings, change them, or with None make
        it an ordinary peak again.

        An edge band's center may lie beyond the high-energy end of the working range,
        by up to edge.margin_ev; its FWHM is at most edge.max_fwhm_ev (see
        edge_band.py). A center or FWHM that the new settings do not allow is moved to
        the nearest value they do, locked or not. Raises InputError, changing nothing,
        for settings that are not numbers above zero, or a largest FWHM narrower than
        the narrowest peak.
        """
        peak = self._peaks[peak_id]
        if edge is not None:
            edge = self._checked_edge_band(edge)
        first, last = self._center_span(edge)
        width = peak.fwhm
        if edge is not None:
            width = min(width, self._max_peak_width(edge))
        center = float(min(max(peak.center, first), last))
        self._set_peak(replace(peak, edge=edge, center=center, fwhm=width))

    def _checked_edge_band(self, edge: EdgeBand) -> EdgeBand:
        settings = (edge.margin_ev, edge.max_fwhm_ev)
        if not all(math.isfinite(value) for value in settings):
            raise InputError(InputErrorReason.NOT_A_NUMBER)
        if not edge.margin_ev > 0:
            raise InputError(InputErrorReason.EDGE_MARGIN_NOT_POSITIVE)
        edge = EdgeBand(float(edge.margin_ev), float(edge.max_fwhm_ev))
        if not (edge.max_fwhm_ev > 0 and self._max_peak_width(edge) > self._min_peak_width()):
            raise InputError(InputErrorReason.EDGE_FWHM_TOO_SMALL)
        return edge

    def _center_span(self, edge: EdgeBand | None) -> tuple[float, float]:
        """(lowest, highest) x where a center may be put: within the data, and for an
        edge band also beyond them, as far as its margin reaches from the working
        range.
        """
        x = self.x_values()
        places = x[[0, -1]].tolist()
        if edge is not None:
            low, high = self.range_bounds()
            scale = self.x_scale
            places.append(beyond_end(edge.margin_ev, low if scale.increasing else high, scale))
        return min(places), max(places)

    def _max_peak_width(self, edge: EdgeBand) -> float:
        """The largest FWHM of an edge band on the fit axis."""
        low, high = self.range_bounds()
        scale = self.x_scale
        return width_on_axis(edge.max_fwhm_ev, low if scale.increasing else high, scale)

    def _edge_limits(self) -> dict[int, EdgeLimits]:
        """{peak id: its limits on the fit axis} of the edge bands."""
        return {
            peak.id: edge_limits(peak.edge, self.range_bounds(), self.x_scale)
            for peak in self._peaks.values()
            if peak.edge is not None
        }

    def _checked_value(self, peak: Peak, parameter: PeakParameter, value: float) -> float:
        if not math.isfinite(value):
            raise InputError(InputErrorReason.NOT_A_NUMBER)
        value = float(value)
        match parameter:
            case PeakParameter.CENTER:
                first, last = self._center_span(peak.edge)
                limited = _within(value, first, last)
                if limited is None:
                    raise InputError(
                        InputErrorReason.CENTER_OUTSIDE_DATA
                        if peak.edge is None
                        else InputErrorReason.CENTER_BEYOND_MARGIN,
                        low=format_setting(first),
                        high=format_setting(last),
                    )
                return limited
            case PeakParameter.HEIGHT:
                if value < 0:
                    raise InputError(InputErrorReason.HEIGHT_NEGATIVE)
            case PeakParameter.FWHM:
                narrowest = self._min_peak_width()
                widest = math.inf if peak.edge is None else self._max_peak_width(peak.edge)
                limited = _within(value, narrowest, widest)
                if limited is None:
                    if value > narrowest:
                        raise InputError(
                            InputErrorReason.EDGE_FWHM_TOO_LARGE, high=format_setting(widest)
                        )
                    raise InputError(
                        InputErrorReason.FWHM_TOO_SMALL, low=format_setting(narrowest)
                    )
                return limited
            case PeakParameter.LORENTZIAN_FRACTION:
                if not 0 <= value <= 1:
                    raise InputError(InputErrorReason.FRACTION_OUT_OF_BOUNDS)
        return value

    @_undo_step(Action.DELETE_PEAK)
    def remove_peak(self, peak_id: int) -> None:
        del self._peaks[peak_id]
        self._retire_fit()

    def fit_y_values(self) -> np.ndarray:
        """The y that peaks are compared with and fitted to, in the order of x_values().

        The baseline-subtracted spectrum while there is a subtraction, otherwise
        y_values(). NaN where the Y formula is undefined.
        """
        if self._subtraction is not None:
            return self._subtraction.subtracted
        return self.y_values()

    def peak_curves(self) -> PeakCurves | None:
        """Each peak and their sum, sampled for drawing. None without peaks.

        x runs in the order of x_values().
        """
        if not self._peaks:
            return None
        curves = sample_curves(self.peaks(), self.x_values())
        return PeakCurves(
            self._in_x_order(curves.x),
            tuple((key, self._in_x_order(y)) for key, y in curves.peaks),
            self._in_x_order(curves.total),
        )

    def model_values(self) -> np.ndarray | None:
        """The sum of the peaks at each point of x_values(). None without peaks."""
        if not self._peaks:
            return None
        return sum_of_peaks(self.peaks(), self.x_values())

    def residual_values(self) -> np.ndarray | None:
        """Data minus the sum of peaks, in the order of x_values(). None without peaks.

        NaN at the points a fit would not use (see fit_mask()).
        """
        model = self.model_values()
        if model is None:
            return None
        return np.where(self.fit_mask(), self.fit_y_values() - model, np.nan)

    def _peak_center(self, x: float, height: float, edge: EdgeBand | None = None) -> float:
        self._require_spectrum()
        if not (math.isfinite(x) and math.isfinite(height)):
            raise InputError(InputErrorReason.NOT_A_NUMBER)
        first, last = self._center_span(edge)
        return float(min(max(x, first), last))

    def _starting_height(self, center: float) -> float:
        x, y = self.x_values(), self.fit_y_values()
        defined = np.isfinite(y)
        order = np.argsort(x[defined])  # np.interp needs ascending x
        there = float(np.interp(center, x[defined][order], y[defined][order]))
        if there > 0:
            return there
        return float(np.abs(y[defined]).max()) * _NEW_PEAK_FALLBACK_HEIGHT

    def _min_peak_width(self) -> float:
        """The widest spacing between neighbouring points in the working range.

        A narrower band could fit onto a single point. On the energy axis the spacing
        grows about 16 times from 800 to 200 nm, so the closest spacing would not do.
        One value for the whole range is never below the spacing around any of its
        points, and stays put while a fit moves the peaks.
        """
        inside = self.x_values()[self.range_mask()]  # neighbours: the range has no holes
        return float(np.abs(np.diff(inside)).max())

    def _set_peak(self, peak: Peak) -> None:
        if _same_peak(peak, self._peaks[peak.id]):
            return  # e.g. a handle put back where it was: a fit result stays valid
        self._peaks[peak.id] = peak
        self._retire_fit()

    def _clear_peaks(self) -> None:
        self._peaks.clear()
        self._template_peak_ids = ()
        self._retire_fit()

    # Peak suggestions: places where the second derivative says a peak may be (see
    # suggestions.py). They only propose. They are not part of the work, so they are
    # not saved and finding or dismissing them is not an undo step. They hold for the
    # data they were computed from.

    def default_suggestion_window(self) -> int:
        """The smoothing window, in points, used if none is given: see default_window()."""
        return default_window(self._require_spectrum().wavelength_nm)

    def suggest_peaks(self, window: int | None = None) -> PeakSuggestions:
        """Look for places where peaks may be, and keep them as peak_suggestions.

        In the data a fit would use now: fit_y_values() (subtracted if subtracted) at
        the points of fit_mask(), along the fit axis. window is the smoothing, an odd
        number of points, at least 5: the larger, the smoother, and the fewer
        suggestions. None takes default_suggestion_window(). No peak is added or
        changed; earlier suggestions, dismissed ones too, are replaced. A place a
        peak already covers (within half its FWHM of its center) is left out. A window
        wider than the data finds nothing. Raises InputError, keeping the earlier
        ones, for a window that is not allowed.
        """
        if window is None:
            window = self.default_suggestion_window()
        used = self.fit_mask()
        if window < SMALLEST_WINDOW or window % 2 != 1:
            raise InputError(InputErrorReason.SUGGESTION_WINDOW_NOT_ALLOWED, low=SMALLEST_WINDOW)
        found = find_candidates(self.x_values(), self.fit_y_values(), used, window)
        found = [(x, y) for x, y in found if not self._has_peak_at(x)]
        peaks = tuple(PeakSuggestion(number, x, y) for number, (x, y) in enumerate(found, 1))
        self._suggestions = PeakSuggestions(window, len(peaks), peaks)
        self._suggested_from = self._data_to_fit()
        return self._suggestions

    @property
    def peak_suggestions(self) -> PeakSuggestions | None:
        """The suggestions not yet accepted or dismissed.

        None before suggest_peaks(), and while the data are not those the suggestions
        were computed from (another baseline, axis, range, Y formula, saturation
        threshold or lamp correction).
        """
        if self._suggestions is None:
            return None
        subtracted, x, y = self._data_to_fit()
        was_subtracted, old_x, old_y = self._suggested_from
        same = subtracted == was_subtracted and np.array_equal(x, old_x)
        return self._suggestions if same and np.array_equal(y, old_y) else None

    @_undo_step(Action.ACCEPT_SUGGESTION)
    def accept_suggestion(self, number: int) -> int:
        """Add a peak where a suggestion says, and return the peak's id.

        It is a peak as from add_peak() at that center with the data's height there.
        Raises KeyError if peak_suggestions has no such suggestion.
        """
        suggestion = self._open_suggestion(number)
        key = self.add_peak(suggestion.center, suggestion.height)
        self.dismiss_suggestion(number)
        return key

    def accept_all_suggestions(self) -> list[int]:
        """Accept every open suggestion, each as an undo step of its own.

        One that a peak added since already covers stays open: accepting it would
        put a second peak on the same band.
        """
        found = self.peak_suggestions
        if found is None:
            return []
        return [
            self.accept_suggestion(suggestion.number)
            for suggestion in found.peaks
            if not self._has_peak_at(suggestion.center)
        ]

    def _has_peak_at(self, x: float) -> bool:
        """True if a peak's center is within half its FWHM of x, on the fit axis."""
        return any(abs(peak.center - x) < peak.fwhm / 2 for peak in self.peaks())

    def dismiss_suggestion(self, number: int) -> None:
        """Drop one suggestion. Raises KeyError if there is no such one."""
        gone = self._open_suggestion(number)
        left = tuple(each for each in self._suggestions.peaks if each is not gone)
        self._suggestions = replace(self._suggestions, peaks=left)

    def clear_peak_suggestions(self) -> None:
        self._suggestions, self._suggested_from = None, None

    def _open_suggestion(self, number: int) -> PeakSuggestion:
        found = self.peak_suggestions
        for suggestion in () if found is None else found.peaks:
            if suggestion.number == number:
                return suggestion
        raise KeyError(number)

    # Fit
    #
    # One rule: a fit result exists only while it describes the peaks and the data
    # as they are now. A change to a peak or to the working range's bounds retires it
    # at once. After any other change that could matter, the data is compared with
    # what was fitted.

    @_undo_step(Action.FIT)
    def fit(self, max_evaluations: int | None = None) -> FitResult:
        """Refine all peaks with lmfit, starting from where they are.

        Only the points of fit_mask() take part, from fit_y_values(). Locked
        parameters are not changed; free centers stay within the working range, that
        of an edge band also beyond it (see set_edge_band()). The
        result holds the standard errors and the warnings. On success the peaks take the fitted values and
        keep their ids. Raises FitError, changing nothing, if there is no result;
        see fit_peaks() for max_evaluations.
        """
        subtracted, x, y = self._data_to_fit()
        peaks, result = fit_peaks(
            x,
            y,
            self.peaks(),
            self.range_bounds(),
            self._min_peak_width(),
            max_evaluations,
            self._edge_limits(),
        )
        self._peaks = {peak.id: peak for peak in peaks}
        self._fit, self._fitted_data = result, (subtracted, x, y)
        self._fit_out_of_date = False
        self._fit_not_restored = False
        return result

    @property
    def fit_result(self) -> FitResult | None:
        """The result of the last fit() while it still holds, otherwise None."""
        return self._fit

    # Results

    def results(self) -> Results | None:
        """The numbers of the peaks as they are now. None without peaks.

        Those of the fit while fit_result holds. Otherwise (never fitted, or out of
        date) those of the peaks as manual ones: without uncertainties, and with
        statistics against the points a fit would use now.
        """
        if not self._peaks:
            return None
        counted = self._edge_bands_in_percent
        if self._fit is not None:
            return build_results(self.peaks(), self._fit, self._axis, self.x_scale, counted)
        _, x, y = self._data_to_fit()
        return build_manual_results(self.peaks(), self._axis, self.x_scale, x, y, counted)

    def fit_results(self) -> Results | None:
        """results() of the current fit. None whenever fit_result is None."""
        return None if self._fit is None else self.results()

    @property
    def edge_bands_in_percent(self) -> bool:
        """Whether edge bands are counted in the percentages of the area (off by
        default: their areas are extrapolated). The results and exports say which.
        """
        return self._edge_bands_in_percent

    @_undo_step(Action.EDGE_BANDS_IN_PERCENT)
    def set_edge_bands_in_percent(self, on: bool) -> None:
        """Count edge bands in the percentages of the area, or leave them out. Only
        what is reported changes: a fit stays.
        """
        self._require_spectrum()
        self._edge_bands_in_percent = bool(on)

    def formulas(self) -> PeakFormulas | None:
        """The general, per-peak and sum formulas of the peaks as they are now.

        None without peaks. A formula has no uncertainties, fitted or not.
        """
        if not self._peaks:
            return None
        return build_formulas(self.peaks(), self._axis.unit)

    # Templates
    #
    # A template is how a spectrum was decomposed, without the spectrum. It is no part
    # of the work, so saving one leaves nothing to save; all that applying one changes
    # is part of the work.

    def save_template(self, path: str | os.PathLike) -> None:
        """Save the axis, formulas, range, saturation threshold, the baseline's anchor
        places and settings, and the peaks, as a template file (template_file.py).

        Raises TemplateError, leaving any file at path as it was, without peaks or if
        it cannot be written.
        """
        work = self._as_project()
        if not work.peaks:
            raise TemplateError(TemplateErrorReason.NO_PEAKS, path)
        data = encode_template(template_of(work))
        try:
            write_file(path, lambda target: target.write_bytes(data))
        except ExportError as error:
            raise TemplateError(
                TemplateErrorReason.CANNOT_WRITE, path, **error.details
            ) from error

    @_undo_step(Action.APPLY_TEMPLATE)
    def apply_template(self, template: Template, keep_baseline: bool = False) -> AppliedTemplate:
        """Decompose this spectrum the way a template (see read_template()) says.

        Its axis, formulas, working range, saturation threshold and peaks replace the
        current ones. The peaks take the template's values exactly; they are not
        fitted. Its anchors are placed at its energies, on this spectrum's own curve,
        and the baseline is subtracted; with keep_baseline, or a template without
        anchors, the baseline there is stays untouched. A template that asks for the
        lamp-change step to be corrected corrects this spectrum's own, where it is
        clear. template_apply.py has the details.

        Raises TemplateError, changing nothing, if the spectrum does not have what the
        template needs.
        """
        current = self._as_project()
        placed = place_template(template, current, keep_baseline)
        work = placed.work
        kept = keep_baseline or not template.anchor_energies_ev
        # Tried on the side, so that nothing is lost if its numbers cannot be worked with.
        trial = AnalysisSession()
        try:
            trial._restore(work)
            trial.results()
        except (ArithmeticError, ValueError) as error:
            raise TemplateError(TemplateErrorReason.DAMAGED) from error

        # What is there already is left as it is, ids and all.
        same_y = work.y_formula == current.y_formula
        same_data = same_y and work.lamp_correction == current.lamp_correction
        anchor_ids = tuple(self._anchors)
        subtraction = self._subtraction
        # A kept baseline has the same anchors, though some may have followed the data.
        if kept or (same_y and _same_baseline(work, current)):
            if not kept:
                work = replace(work, anchors=current.anchors, background=current.background)
            if not same_data or (work.subtracted and subtraction is None):
                subtraction = trial._subtraction
        else:
            anchor_ids = tuple(next(self._anchor_ids) for _ in work.anchors)
            subtraction = trial._subtraction
        same_peaks = (
            same_y
            and (work.axis.unit, work.axis.formula) == (current.axis.unit, current.axis.formula)
            and _without_ids(work.peaks) == _without_ids(current.peaks)
        )
        peaks = current.peaks if same_peaks else self._numbered(work.peaks)
        if not same_peaks:  # peaks that were never fitted here
            self._fit, self._fitted_data = None, None
            self._fit_out_of_date = self._fit_not_restored = False
        new_range = work.working_range
        self._put_work(
            replace(
                work,
                peaks=peaks,
                # Even where the peaks stay: another template may number them otherwise.
                template_peak_ids=tuple(peak.id for peak in peaks),
                working_range=self._range,
                fit_out_of_date=self._fit_out_of_date,
            ),
            anchor_ids,
        )
        self._subtraction = subtraction
        self._dropped_x_formula = None
        # A fit of the very same peaks stays, unless the range or the data changed.
        self._change_range(new_range)
        self._check_fitted_data()
        return AppliedTemplate(placed.anchors_skipped, placed.lamp_step_left)

    def _numbered(self, peaks: tuple[Peak, ...]) -> tuple[Peak, ...]:
        """Peaks from outside, with ids this session may give them.

        Their own, so that each keeps its colour, as when a project is opened, if
        none of those has been used here; otherwise new ones: an id never comes to
        mean another peak.
        """
        first_free = next(self._peak_ids)
        if peaks[0].id < first_free:  # they are in ascending order
            peaks = tuple(
                replace(peak, id=first_free + number) for number, peak in enumerate(peaks)
            )
        self._peak_ids = itertools.count(peaks[-1].id + 1)
        return peaks

    # Export
    #
    # A file shows results(): the current fit, or else the current peaks, marked as
    # manual ones. It never shows numbers that do not belong to its curves.

    def export_excel(self, path: str | os.PathLike) -> None:
        """Save the data, peaks, statistics, formulas and settings as one .xlsx file.

        Raises ExportError, leaving any file at path as it was, when there are no
        peaks or the file cannot be written.
        """
        self._require_peaks()
        workbook = build_workbook(self)
        write_file(path, workbook.save)
        self._remember_export()

    def export_png(self, path: str | os.PathLike) -> None:
        """Save a figure of the data, each peak, their sum and the residual.

        A PNG at 300 dpi. Raises ExportError as export_excel() does.
        """
        self._require_peaks()
        try:
            write_file(path, lambda target: save_figure(self, target))
        except (OverflowError, ValueError) as error:
            # Matplotlib cannot place values near the largest float, such as a typed
            # height of 1e308. The Excel export has no such limit.
            raise ExportError(ExportErrorReason.CANNOT_DRAW) from error
        self._remember_export()

    @property
    def is_exported(self) -> bool:
        """True while a saved file, workbook or figure, shows the results as they are.

        After a fit, it must have been saved since: even a fit that ends where an
        earlier one did is a new one.
        """
        if not self._peaks or self._exported is None:
            return False
        if self._exported_in_percent != self._edge_bands_in_percent:
            return False
        if self._fit is not None:
            return self._exported is self._fit
        return self._exported == self._export_state()

    def _remember_export(self) -> None:
        self._exported = self._export_state()
        self._exported_in_percent = self._edge_bands_in_percent

    def _export_state(self) -> FitResult | tuple:
        """What an export shows now: the fit, or what manual results are made from."""
        if self._fit is not None:
            return self._fit
        subtracted, x, y = self._data_to_fit()
        return tuple(self.peaks()), self.range_bounds(), subtracted, x.tobytes(), y.tobytes()

    def _require_peaks(self) -> None:
        self._require_spectrum()
        if not self._peaks:
            raise ExportError(ExportErrorReason.NO_PEAKS)

    @property
    def fit_out_of_date(self) -> bool:
        """True when the current peaks were fitted, but they or the data changed since."""
        return self._fit_out_of_date

    def _data_to_fit(self) -> tuple[bool, np.ndarray, np.ndarray]:
        """(whether it is baseline-subtracted, x, y) of the points a fit uses."""
        used = self.fit_mask()
        return self._subtraction is not None, self.x_values()[used], self.fit_y_values()[used]

    def _check_fitted_data(self) -> None:
        if self._fit is None:
            return
        subtracted, x, y = self._data_to_fit()
        was_subtracted, old_x, old_y = self._fitted_data
        if not (
            subtracted == was_subtracted and np.array_equal(x, old_x) and np.array_equal(y, old_y)
        ):
            self._retire_fit()

    def _retire_fit(self) -> None:
        """Called for every change of the peaks, and of the data while a fit holds."""
        self._fit_not_restored = False
        if self._fit is not None:
            self._fit, self._fitted_data = None, None
            self._fit_out_of_date = True
        if not self._peaks:
            self._fit_out_of_date = False

    def _clear_baseline(self) -> None:
        self._anchors.clear()
        self._background = None
        self._subtraction = None

    def _discard_subtraction(self) -> None:
        self._subtraction = None
        self._check_fitted_data()

    def _baseline_at_ev(self, energy: np.ndarray) -> np.ndarray | None:
        if self._background is not None:
            fit = self._background.fit
            return None if fit is None else fit.at_energy(energy)
        if len(self._anchors) < MIN_ANCHORS:
            return None
        points = sorted((at.value_in(EV_SCALE), y) for at, y in self._anchors.values())
        anchor_x, anchor_y = np.array(points).T
        return interpolate(self._interpolation, anchor_x, anchor_y, energy)

    def _in_x_order(self, by_ascending_x: np.ndarray) -> np.ndarray:
        """Values given in ascending x, put in the order of x_values(): ascending wavelength."""
        return by_ascending_x if self.x_scale.increasing else by_ascending_x[::-1]

    def _require_spectrum(self) -> Spectrum:
        if self._spectrum is None:
            raise NoSpectrumError
        return self._spectrum


def _parameter_of(peak: Peak, parameter: PeakParameter) -> PeakParameter:
    parameter = PeakParameter(parameter)
    if parameter not in peak.parameters:
        raise ValueError(f"a {peak.shape} peak has no {parameter}")
    return parameter


def _within(value: float, low: float, high: float) -> float | None:
    """value, or the limit it was meant to be, or None if it is outside them."""
    if low <= value <= high:
        return value
    for limit in (low, high):
        if math.isclose(value, limit, rel_tol=_TYPED_LIMIT_TOLERANCE):
            return limit
    return None


def _same_peak(first: Peak, second: Peak) -> bool:
    """Equal, allowing for the rounding of computing a width from a handle's x."""
    return (first.shape, first.locked, first.edge) == (
        second.shape,
        second.locked,
        second.edge,
    ) and all(
        math.isclose(first.value_of(name), second.value_of(name), rel_tol=1e-9)
        for name in first.parameters
    )


def _same_baseline(first: Project, second: Project) -> bool:
    """Whether two works of one y draw the same baseline through the same anchors."""

    def anchors(work: Project) -> list[tuple[float, float]]:
        return sorted((at.value_in(EV_SCALE), y) for at, y in work.anchors)

    def background(work: Project) -> tuple | None:
        chosen = work.background
        return None if chosen is None else (chosen.model, chosen.constant)

    return (
        first.interpolation == second.interpolation
        and background(first) == background(second)
        and anchors(first) == anchors(second)
    )


def _without_ids(peaks: tuple[Peak, ...]) -> list[Peak]:
    return [replace(peak, id=0) for peak in peaks]


def _same_energy(first: AxisPosition, second: AxisPosition) -> bool:
    """The same place on the axis, allowing for the rounding of a conversion."""
    return math.isclose(first.value_in(EV_SCALE), second.value_in(EV_SCALE), rel_tol=1e-9)
