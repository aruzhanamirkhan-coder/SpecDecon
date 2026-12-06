"""Errors raised by the core. Messages here are for developers; the GUI translates them."""

import os
from enum import StrEnum
from pathlib import Path


class SpecDeconError(Exception):
    """Base class of every error the core raises on purpose."""


class NoSpectrumError(SpecDeconError):
    """An operation needs a spectrum, but none has been loaded."""

    def __init__(self) -> None:
        super().__init__("no spectrum is loaded")


class InputErrorReason(StrEnum):
    """Why a value the user entered was refused. One translated message per reason."""

    NOT_A_NUMBER = "not_a_number"
    RANGE_ORDER = "range_order"
    RANGE_TOO_FEW_POINTS = "range_too_few_points"
    ANCHOR_SAME_X = "anchor_same_x"
    ANCHOR_NO_Y = "anchor_no_y"  # snapping where the Y formula has no value
    BASELINE_TOO_FEW_ANCHORS = "baseline_too_few_anchors"
    CENTER_OUTSIDE_DATA = "center_outside_data"  # details: low, high
    HEIGHT_NEGATIVE = "height_negative"
    FWHM_TOO_SMALL = "fwhm_too_small"  # details: low
    FRACTION_OUT_OF_BOUNDS = "fraction_out_of_bounds"
    NO_Y_VALUES = "no_y_values"  # the Y formula has no value at any point
    AXIS_LABEL_TOO_LONG = "axis_label_too_long"  # details: limit
    NO_LAMP_STEP = "no_lamp_step"  # there is no clearly measured step to correct
    CENTER_BEYOND_MARGIN = "center_beyond_margin"  # of an edge band; details: low, high
    EDGE_MARGIN_NOT_POSITIVE = "edge_margin_not_positive"
    EDGE_FWHM_TOO_SMALL = "edge_fwhm_too_small"  # the largest FWHM of an edge band
    EDGE_FWHM_TOO_LARGE = "edge_fwhm_too_large"  # details: high
    # The fitted background (background.py). details: needed, found
    BACKGROUND_TOO_FEW_ANCHORS = "background_too_few_anchors"
    BACKGROUND_NO_Y = "background_no_y"  # the Y formula has no value at an anchor
    BACKGROUND_NOT_RISING = "background_not_rising"  # no such curve describes them
    BACKGROUND_NOT_DETERMINED = "background_not_determined"  # one point shows the rise
    SUGGESTION_WINDOW_NOT_ALLOWED = "suggestion_window_not_allowed"  # details: low


class InputError(SpecDeconError):
    """A value the user entered cannot be used. The session is left unchanged."""

    message_group = "input"  # its messages: error.input.<reason>

    def __init__(self, reason: InputErrorReason, **details: object) -> None:
        self.reason = reason
        self.details = details
        extra = f" {details}" if details else ""
        super().__init__(f"invalid input: {reason.value}{extra}")


class FormulaErrorReason(StrEnum):
    """Why a custom Y or X formula was refused. One translated message per reason."""

    SYNTAX = "syntax"
    TOO_LONG = "too_long"  # details: limit
    UNKNOWN_NAME = "unknown_name"  # details: name, variables
    UNKNOWN_FUNCTION = "unknown_function"  # details: name
    ARGUMENT_COUNT = "argument_count"  # details: name
    COMMA = "comma"
    NOT_ALLOWED = "not_allowed"  # details: part, variables
    NO_VALUES = "no_values"  # Y: undefined at every point of the spectrum
    # X, which must have a wavelength for every value and the other way round:
    X_NOT_FINITE = "x_not_finite"  # no finite value somewhere on the spectrum
    X_NOT_MONOTONIC = "x_not_monotonic"  # not strictly increasing or decreasing


class FormulaError(SpecDeconError):
    """A custom formula cannot be used. The previous one stays in force."""

    message_group = "formula"  # its messages: error.formula.<reason>

    def __init__(self, reason: FormulaErrorReason, **details: object) -> None:
        self.reason = reason
        self.details = details
        extra = f" {details}" if details else ""
        super().__init__(f"invalid formula: {reason.value}{extra}")


class FitErrorReason(StrEnum):
    """Why a fit gave no result. One translated message per reason."""

    NO_PEAKS = "no_peaks"
    ALL_LOCKED = "all_locked"  # nothing is left for a fit to change
    TOO_FEW_POINTS = "too_few_points"  # details: points, parameters
    PEAK_OUTSIDE_RANGE = "peak_outside_range"  # details: peaks, e.g. "2, 3"
    NOT_CONVERGED = "not_converged"
    CALCULATION = "calculation"  # no finite result, e.g. numbers too large


class FitError(SpecDeconError):
    """A fit failed. The peaks stay as they were before it."""

    message_group = "fit"  # its messages: error.fit.<reason>

    def __init__(self, reason: FitErrorReason, **details: object) -> None:
        self.reason = reason
        self.details = details
        extra = f" {details}" if details else ""
        super().__init__(f"fit failed: {reason.value}{extra}")


class ExportErrorReason(StrEnum):
    """Why nothing was exported. One translated message per reason."""

    NO_PEAKS = "no_peaks"  # there is nothing to describe
    CANNOT_WRITE = "cannot_write"  # details: system_message
    CANNOT_DRAW = "cannot_draw"  # the figure's numbers are too large to draw
    NO_PROJECTS = "no_projects"  # a summary of a folder without project files


class ExportError(SpecDeconError):
    """An export failed. No file was created or changed."""

    message_group = "export"  # its messages: error.export.<reason>

    def __init__(self, reason: ExportErrorReason, **details: object) -> None:
        self.reason = reason
        self.details = details
        extra = f" {details}" if details else ""
        super().__init__(f"export failed: {reason.value}{extra}")


class ProjectErrorReason(StrEnum):
    """Why a project was not opened or saved. One translated message per reason."""

    CANNOT_OPEN = "cannot_open"  # details: system_message
    NOT_PROJECT = "not_project"  # JSON, but not a SpecDecon project
    DAMAGED = "damaged"  # unreadable, incomplete or with impossible contents
    NEWER_VERSION = "newer_version"  # details: version, supported
    CANNOT_WRITE = "cannot_write"  # details: system_message


class ProjectError(SpecDeconError):
    """A project file could not be opened or saved.

    The session's work, and any file already at the path, are left as they were.
    """

    message_group = "project"  # its messages: error.project.<reason>

    def __init__(
        self, reason: ProjectErrorReason, path: str | os.PathLike, **details: object
    ) -> None:
        self.reason = reason
        self.path = Path(path)
        self.details = details
        extra = f" {details}" if details else ""
        super().__init__(f"project {self.path}: {reason.value}{extra}")


class TemplateErrorReason(StrEnum):
    """Why a template was not saved, read or applied. One translated message per reason."""

    CANNOT_OPEN = "cannot_open"  # details: system_message
    NOT_TEMPLATE = "not_template"  # JSON, but not a SpecDecon template
    DAMAGED = "damaged"  # unreadable, incomplete or with impossible contents
    NEWER_VERSION = "newer_version"  # details: version, supported
    CANNOT_WRITE = "cannot_write"  # details: system_message
    NO_PEAKS = "no_peaks"  # there is nothing to save
    # The spectrum does not have what the template needs. low and high: its data in nm.
    Y_FORMULA_NO_VALUES = "y_formula_no_values"  # details: formula
    X_FORMULA_UNUSABLE = "x_formula_unusable"  # details: formula
    RANGE_OUTSIDE_DATA = "range_outside_data"  # details: low, high
    RANGE_TOO_FEW_POINTS = "range_too_few_points"
    PEAK_OUTSIDE_DATA = "peak_outside_data"  # details: peaks, e.g. "2, 3"; low, high
    TOO_FEW_ANCHORS = "too_few_anchors"  # details: inside, total, low, high
    ANCHOR_NO_Y = "anchor_no_y"  # the Y formula has no value where an anchor goes
    # The template's fitted background cannot be fitted to the spectrum at its anchors.
    # details: inside, total, needed, low, high
    BACKGROUND_NOT_FITTED = "background_not_fitted"
    # Keeping a baseline drawn for another y. details: formula, current
    Y_FORMULA_DIFFERS = "y_formula_differs"


class TemplateError(SpecDeconError):
    """A template file could not be saved, read or applied.

    The session's work, and any file already at the path, are left as they were.
    """

    message_group = "template"  # its messages: error.template.<reason>

    def __init__(
        self,
        reason: TemplateErrorReason,
        path: str | os.PathLike | None = None,  # None when applying one already read
        **details: object,
    ) -> None:
        self.reason = reason
        self.path = None if path is None else Path(path)
        self.details = details
        extra = f" {details}" if details else ""
        where = "" if self.path is None else f" {self.path}"
        super().__init__(f"template{where}: {reason.value}{extra}")


class BatchErrorReason(StrEnum):
    """Why a batch left a file out, beyond what reading and fitting it can raise."""

    SAME_NAME = "same_name"  # its files would have another's names; details: other
    UNEXPECTED = "unexpected"  # something nothing foresaw; details: message


class BatchError(SpecDeconError):
    """One file of a batch could not be processed. The others go on."""

    message_group = "batch"  # its messages: error.batch.<reason>

    def __init__(self, reason: BatchErrorReason, **details: object) -> None:
        self.reason = reason
        self.details = details
        extra = f" {details}" if details else ""
        super().__init__(f"batch: {reason.value}{extra}")


class ReadErrorReason(StrEnum):
    """Why a file could not be read. The GUI has one translated message per reason."""

    CANNOT_OPEN = "cannot_open"  # details: system_message
    NOT_PERKINELMER = "not_perkinelmer"
    NO_DATA_MARKER = "no_data_marker"
    NO_DATA = "no_data"
    BAD_DATA_LINE = "bad_data_line"  # details: line
    INCOMPLETE_DATA = "incomplete_data"  # details: expected, found
    UNSUPPORTED_UNITS = "unsupported_units"  # details: x_unit, y_unit
    INVALID_WAVELENGTHS = "invalid_wavelengths"
    # Two-column text and Excel. "row" is the line of a text file or the row of a sheet.
    NO_NUMERIC_DATA = "no_numeric_data"
    ONE_COLUMN = "one_column"
    TOO_MANY_COLUMNS = "too_many_columns"  # details: row, count
    BAD_ROW = "bad_row"  # details: row
    AMBIGUOUS_COMMA = "ambiguous_comma"  # decimal marks or separators: cannot tell
    MIXED_DECIMAL_MARKS = "mixed_decimal_marks"  # details: row
    X_NOT_POSITIVE = "x_not_positive"  # details: row
    X_DUPLICATED = "x_duplicated"  # details: row, x
    X_NOT_MONOTONIC = "x_not_monotonic"  # details: row
    TOO_FEW_POINTS = "too_few_points"  # details: found, needed
    NOT_XLSX = "not_xlsx"  # not a workbook that can be read
    BAD_CELL = "bad_cell"  # details: cell, e.g. "B6"
    NUMBER_AS_TEXT = "number_as_text"  # details: cell
    FORMULA_NOT_CALCULATED = "formula_not_calculated"  # no saved value; details: cell
    # The values may be energies or wavenumbers: load() must be told the unit.
    # details: low, high, looks_like (the AxisUnit they look like, "eV" or "cm-1")
    X_UNIT_UNCLEAR = "x_unit_unclear"


class SpectrumReadError(SpecDeconError):
    """A file is missing, damaged or not a spectrum this program understands."""

    message_group = "read"  # its messages: error.read.<reason>

    def __init__(self, reason: ReadErrorReason, path: str | os.PathLike, **details: object) -> None:
        self.reason = reason
        self.path = Path(path)
        self.details = details
        extra = f" {details}" if details else ""
        super().__init__(f"cannot read {self.path}: {reason.value}{extra}")
