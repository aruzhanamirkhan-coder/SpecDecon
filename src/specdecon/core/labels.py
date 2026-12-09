"""Labels for plots and exported files: always English, whatever the interface language."""

import math

from specdecon.core.background import BackgroundModel, BackgroundParameter
from specdecon.core.formula import DEFAULT_FORMULA
from specdecon.core.peak_formulas import Equation, EquationKind
from specdecon.core.peaks import PeakParameter, PeakShape
from specdecon.core.results import Basis, HeldBy, HeldValue, PeakResult, Quantity, Results
from specdecon.core.units import BUILT_IN_UNITS, AxisUnit, FitAxis

X_AXIS_LABELS = {
    AxisUnit.EV: "Energy (eV)",
    AxisUnit.NM: "Wavelength (nm)",
    AxisUnit.CM1: "Wavenumber (cm⁻¹)",
}
UNIT_SYMBOLS = {AxisUnit.EV: "eV", AxisUnit.NM: "nm", AxisUnit.CM1: "cm⁻¹"}
# A custom axis the user gave no name (or no unit): the name, and what stands for the unit.
CUSTOM_AXIS_NAME = "x"
CUSTOM_AXIS_LABEL = "x (custom)"
# What the formula of a custom axis means, wherever an export states it.
CUSTOM_AXIS_DEFINITION = "x = {formula}, with λ the wavelength in nm and E the photon energy in eV"
FIT_AXIS_NOTE = "The fit axis is {definition}."
ABSORBANCE_LABEL = "Absorbance (A)"  # as measured; the Excel reader finds it by this title
CORRECTED_ABSORBANCE_LABEL = "Absorbance, lamp-step corrected (A)"
PROGRAM_NAME = "SpecDecon"
SPECTRUM_LABEL = "Spectrum"
BASELINE_LABEL = "Baseline"
BACKGROUND_PREVIEW_LABEL = "Background fit"  # compared with the baseline, on the plot
SUBTRACTED_LABEL = "Subtracted"
PEAK_LABEL = "Peak {number}"
# An edge band (peaks.EdgeBand) is marked as one wherever a peak is named or described.
EDGE_BAND_MARK = "{name} (edge band)"
SUM_LABEL = "Sum"
RESIDUAL_LABEL = "Residual"
R_SQUARED_LABEL = "R² = {value}"
# Said wherever results or an export show peaks that were not fitted.
MANUAL_LABEL = "Manual peaks — not fitted, no uncertainties"
MANUAL_R_SQUARED_LABEL = "R² (manual peaks) = {value}"
USED_IN_FIT_LABEL = "Used in fit"
USED_FOR_STATISTICS_LABEL = "Used for statistics"  # in place of it for manual peaks
DATA_SHEET = "Data"
CHART_SHEET = "Chart"
FIGURE_SHEET = "Figure"
FIGURE_NOT_DRAWN = "The figure could not be drawn: the peak values are too large."
NO_VALUE = "—"  # where there is no number to show


# How numbers are rounded for reading. Every table, window and export uses these, so
# that they show the same numbers. (The 6 digits in formulas: see peak_formulas.py.)


def format_r_squared(value: float) -> str:
    """Five decimals: good fits differ in the third and later ones."""
    return f"{value:.5f}" if math.isfinite(value) else NO_VALUE


def format_reduced_chi_squared(value: float) -> str:
    """Four significant digits: it is in units of y², so it can have any size."""
    return f"{value:.4g}" if math.isfinite(value) else NO_VALUE


def format_value(value: float) -> str:
    """A fitted or derived number without an error: five significant digits."""
    return f"{value:.5g}"


def format_peak_value(parameter: PeakParameter, value: float) -> str:
    """A peak's parameter in the peak table. The fraction lies between 0 and 1."""
    if parameter is PeakParameter.LORENTZIAN_FRACTION:
        return f"{value:.3f}"
    return format_value(value)


def format_setting(value: float) -> str:
    """What the user chose, and the limits for it: six significant digits."""
    return f"{value:.6g}"


def format_background_error(error: float) -> str:
    """A standard error of a background's value: two significant digits, with a power
    of ten where needed, as a power law's a can be 10⁹ or more.
    """
    return f"{error:.2g}"


def format_lamp_step(size: float) -> str:
    """A lamp-change step or its correction, in A, with its sign: four decimals."""
    return f"{size:+.4f}"


def format_error(error: float) -> str:
    """A standard error: two significant digits."""
    if error > 0:
        decimals = _error_decimals(error)
        return f"{round(error, decimals):.{max(decimals, 0)}f}"
    return "0"


def _error_decimals(error: float) -> int:
    """The decimal place of an error's second digit. Negative: left of the point."""
    # The exponent after rounding to two digits: 0.0996 becomes 0.10.
    return 1 - int(f"{error:.1e}".partition("e")[2])


def number_format_like(text: str) -> str:
    """The Excel number format that shows a number as rounded in text: "0.00", "0.0E+00"."""
    mantissa, exponent, _ = text.partition("e")
    decimals = len(mantissa.partition(".")[2])
    number = f"0.{'0' * decimals}" if decimals else "0"
    return f"{number}E+00" if exponent else number


def quantity_number_formats(quantity: Quantity) -> tuple[str | None, str | None]:
    """Excel number formats showing a value and its error as quantity_texts() rounds them.

    None where there is no number.
    """
    texts = quantity_texts(quantity)
    numbers = (quantity.value, quantity.error)
    error = quantity.error
    if quantity.value is not None and error is not None and error > 0:
        last_place = _error_decimals(error)
        if last_place < 0:
            return tuple(_format_rounded_left_of_point(n, last_place) for n in numbers)
    return tuple(
        None if number is None else number_format_like(text)
        for number, text in zip(numbers, texts)
    )


def _format_rounded_left_of_point(number: float, last_place: int) -> str:
    """For a number rounded to tens or more, such as 12350.

    An Excel number format cannot round left of the point, except by writing powers of
    ten: 1.235E+04.
    """
    rounded = abs(round(number, last_place))
    if rounded == 0:
        return '"0"'  # a literal: nothing is left of the number
    digits = math.floor(math.log10(rounded)) + last_place
    return f"0.{'0' * digits}E+00" if digits else "0E+00"


# How an axis is named.


def axis_label(axis: FitAxis) -> str:
    """The title of an x axis, such as "Energy (eV)" or the user's name and unit."""
    if not axis.is_custom:
        return X_AXIS_LABELS[axis.unit]
    if not (axis.name or axis.unit_name):
        return CUSTOM_AXIS_LABEL
    name = axis.name or CUSTOM_AXIS_NAME
    return f"{name} ({axis.unit_name})" if axis.unit_name else name


def axis_symbol(axis: FitAxis) -> str:
    """The unit of x, as in "Area (y·eV)". A custom axis without one: "x"."""
    if not axis.is_custom:
        return UNIT_SYMBOLS[axis.unit]
    return axis.unit_name or CUSTOM_AXIS_NAME


# Decimals of the places in a message; a custom axis can have any size.
_PLACE_FORMATS = {AxisUnit.EV: ".2f", AxisUnit.NM: ".0f", AxisUnit.CM1: ".0f"}


def format_place(x: float, unit: AxisUnit) -> str:
    """One place on the x axis, such as "540" nm or "2.30" eV."""
    return f"{x:{_PLACE_FORMATS.get(unit, '.4g')}}"


def format_places(regions: list[tuple[float, float]], unit: AxisUnit, most: int) -> str:
    """Stretches of the x axis, such as "540–560, 700–720"; "…" for those beyond most."""
    places = [
        f"{format_place(low, unit)}–{format_place(high, unit)}" for low, high in regions[:most]
    ]
    if len(regions) > most:
        places.append("…")
    return ", ".join(places)


# The table of results

SHAPE_LABELS = {
    PeakShape.GAUSSIAN: "Gaussian",
    PeakShape.LORENTZIAN: "Lorentzian",
    PeakShape.VOIGT: "Voigt",
}


def peak_label(number: int, edge_band: bool) -> str:
    name = PEAK_LABEL.format(number=number)
    return EDGE_BAND_MARK.format(name=name) if edge_band else name


def shape_label(shape: PeakShape, edge_band: bool) -> str:
    name = SHAPE_LABELS[shape]
    return EDGE_BAND_MARK.format(name=name) if edge_band else name


# Written after a number; what each means is explained under the table.
BASIS_MARKS = {
    Basis.HELD_EXACT: "†",
    Basis.AT_LIMIT: "‡",
    Basis.LOCKED: "*",
    Basis.NOT_ESTIMATED: "?",
    Basis.MANUAL: "§",
}
_FRACTION_HEADER = "Lorentzian fraction"


def quantity_texts(quantity: Quantity) -> tuple[str, str | None]:
    """The value and the error as they are rounded for reading; no error: None.

    The error has two significant digits, and the value as many decimals as it.
    """
    value, error = quantity.value, quantity.error
    if value is None:
        return NO_VALUE, None
    if error is not None and error > 0:
        decimals = _error_decimals(error)
        return f"{round(value, decimals):.{max(decimals, 0)}f}", format_error(error)
    return format_value(value), None if error is None else format_error(error)


def quantity_mark(quantity: Quantity) -> str | None:
    """The mark written after the number, or "—" where there is no number at all."""
    return NO_VALUE if quantity.value is None else BASIS_MARKS.get(quantity.basis)


def format_quantity(quantity: Quantity) -> str:
    """"value ± error mark", rounded as quantity_texts() does."""
    if quantity.value is None:
        return NO_VALUE
    text, error = quantity_texts(quantity)
    if error is not None:
        text += f" ± {error}"
    elif quantity.basis in (Basis.AT_LIMIT, Basis.NOT_ESTIMATED):
        text += f" ± {NO_VALUE}"
    mark = quantity_mark(quantity)
    return text if mark is None else f"{text} {mark}"


def result_quantities(results: Results, peak: PeakResult) -> list[Quantity | None]:
    """A peak's quantities, in the order of the columns after "Peak" and "Shape".

    None stands for a column that does not apply to this peak.
    """
    units = _result_units(results)
    fraction = [peak.lorentzian_fraction] if _has_voigt(results) else []
    return [
        *(peak.center_in(unit) for unit in units),
        peak.height,
        *(peak.fwhm_in(unit) for unit in units),
        *fraction,
        peak.area,
        peak.area_percent,
    ]


def result_headers(results: Results) -> list[str]:
    """The column headers. The fraction has a column only when there is a Voigt.

    Centers and FWHMs are given in every built-in unit, after those on a custom fit
    axis if that is what the peaks were fitted on.
    """
    units = _result_units(results)
    fraction = [_FRACTION_HEADER] if _has_voigt(results) else []
    return [
        "Peak",
        "Shape",
        *(unit_header("Center", unit, results.axis) for unit in units),
        "Height",
        *(unit_header("FWHM", unit, results.axis) for unit in units),
        *fraction,
        f"Area (y·{axis_symbol(results.axis)})",
        "Area (%)",
    ]


def unit_header(quantity: str, unit: AxisUnit, fit_axis: FitAxis) -> str:
    """The header of a column that holds a quantity in one unit."""
    if unit is AxisUnit.CUSTOM:
        return f"{quantity}, {axis_label(fit_axis)}"
    return f"{quantity} ({UNIT_SYMBOLS[unit]})"


def _result_units(results: Results) -> list[AxisUnit]:
    custom = [AxisUnit.CUSTOM] if results.axis.is_custom else []
    return [*custom, *BUILT_IN_UNITS]


def result_rows(results: Results) -> list[list[str]]:
    """One row of text per peak, under result_headers()."""
    return [
        [
            str(peak.number),
            shape_label(peak.shape, peak.edge_band),
            *(
                "" if quantity is None else format_quantity(quantity)
                for quantity in result_quantities(results, peak)
            ),
        ]
        for peak in results.peaks
    ]


# What the exported workbook says about its numbers

PEAKS_SHEET = "Peaks"
STATISTICS_SHEET = "Fit statistics"
FORMULAS_SHEET = "Formulas"
INFO_SHEET = "Info"

ERROR_COLUMN = "{header} std. error"
MARK_COLUMN = "{header} mark"

_ROUNDING_NOTE = (
    "The cells hold full precision; they are displayed rounded, as in SpecDecon's "
    "Results window."
)
_TABLE_NOTE = (
    "Each quantity has three columns: the value, one standard error (covariances "
    "included) and a mark saying how the error was obtained. " + _ROUNDING_NOTE
)
_MANUAL_TABLE_NOTE = (
    "Each quantity has three columns: the value, the standard error, which is empty "
    "because nothing was fitted, and a mark saying why. " + _ROUNDING_NOTE
)
_AREA_NOTE = (
    "The area is the analytic integral over the whole fit axis ({unit}) from −∞ to +∞, "
    "not only over the working range; “Area (%)” is the share of the sum of {areas}."
)
_ALL_AREAS = "all peak areas"
_AREAS_WITHOUT_EDGE_BANDS = "the areas of the peaks that are not edge bands"
_EDGE_BAND_NOTE = (
    "Edge band ({peaks}): a peak that may be centred beyond the data, so its area is "
    "largely extrapolated; it is not reported as a resolved transition."
)
_EDGE_BAND_LEFT_OUT_NOTE = (
    "It is left out of “Area (%)” ({no_value} there): the percentages are shares "
    "without it."
)
_EDGE_BAND_COUNTED_NOTE = (
    "It is counted in “Area (%)”, as chosen in SpecDecon, so every percentage there "
    "depends on that extrapolated area."
)
_SHARE_ERROR_NOTE = (
    "It depends on all of them, so for its error the locked values and the values "
    "at a limit of any peak are taken as exact (†); a peak whose own area has no error "
    "has none for its “Area (%)” either."
)
_OTHER_UNIT_NOTE = (
    "Centers in units other than that of the fit axis are converted; each FWHM there is "
    "the distance between the converted half-maximum points."
)
_CUSTOM_UNIT_NOTE = (
    "The fit axis is {definition}. Values in eV, nm and cm⁻¹ come from inverting this "
    "formula numerically."
)
_BASIS_NOTES = {
    Basis.HELD_EXACT: "The error is computed as if these values were exactly known:",
    Basis.AT_LIMIT: "No error: the quantity depends on a value that ended at a limit of the fit:",
    Basis.LOCKED: "Not fitted (the value is locked), so it has no error.",
    Basis.NOT_ESTIMATED: "The error could not be estimated.",
    Basis.MANUAL: (
        "Manual peaks, not fitted: there is no uncertainty. SpecDecon's Fit adds them."
    ),
}
_UNDEFINED_NOTE = (
    "There is no value: a half-maximum point has no counterpart in this unit (it lies at "
    "or below zero energy, wavelength or wavenumber, or beyond where the custom X formula "
    "can be inverted), or all areas are zero."
)
_HELD_NOTES = {HeldBy.LOCK: "locked", HeldBy.LIMIT: "at a limit"}
_PARAMETER_NAMES = {
    PeakParameter.CENTER: "center",
    PeakParameter.HEIGHT: "height",
    PeakParameter.FWHM: "FWHM",
    PeakParameter.LORENTZIAN_FRACTION: "Lorentzian fraction",
}


def _held_value(held: HeldValue) -> str:
    return f"Peak {held.peak_number} {_PARAMETER_NAMES[held.parameter]} ({_HELD_NOTES[held.by]})"


def result_notes(results: Results) -> list[str]:
    """General notes about the table of results, then what each mark in it means."""
    quantities = [
        quantity
        for peak in results.peaks
        for quantity in result_quantities(results, peak)
        if quantity is not None
    ]
    edge_bands = results.edge_band_numbers
    left_out = bool(edge_bands) and not results.edge_bands_in_percent
    areas = _AREAS_WITHOUT_EDGE_BANDS if left_out else _ALL_AREAS
    area = [_AREA_NOTE.format(unit=axis_symbol(results.axis), areas=areas)]
    if not results.manual:
        area.append(_SHARE_ERROR_NOTE)
    area.append(_OTHER_UNIT_NOTE)
    notes = [_MANUAL_TABLE_NOTE if results.manual else _TABLE_NOTE, " ".join(area)]
    if edge_bands:
        names = ", ".join(PEAK_LABEL.format(number=number) for number in edge_bands)
        share = _EDGE_BAND_LEFT_OUT_NOTE if left_out else _EDGE_BAND_COUNTED_NOTE
        share = share.format(no_value=NO_VALUE)
        notes.append(f"{_EDGE_BAND_NOTE.format(peaks=names)} {share}")
    if results.axis.is_custom:
        definition = CUSTOM_AXIS_DEFINITION.format(formula=results.axis.formula)
        notes.append(_CUSTOM_UNIT_NOTE.format(definition=definition))
    for basis, mark in BASIS_MARKS.items():
        marked = [quantity for quantity in quantities if quantity.basis is basis]
        if not marked:
            continue
        text = f"{mark} {_BASIS_NOTES[basis]}"
        # Every value held for any cell with this mark.
        held = sorted(
            {value for quantity in marked for value in quantity.held},
            key=lambda value: (value.peak_number, list(PeakParameter).index(value.parameter)),
        )
        if held and basis is not Basis.LOCKED:
            text = f"{text} {'; '.join(map(_held_value, held))}"
        notes.append(text)
    if any(quantity.basis is Basis.UNDEFINED for quantity in quantities):
        notes.append(f"{NO_VALUE} {_UNDEFINED_NOTE}")
    return notes


STATISTIC_HEADERS = ["Statistic", "Value", "Unit"]
R_SQUARED_NAME = "R²"
ADJUSTED_R_SQUARED_NAME = "Adjusted R²"
REDUCED_CHI_SQUARED_NAME = "Reduced χ² (unweighted)"
POINT_COUNT_NAME = "Points used"
PARAMETER_COUNT_NAME = "Fitted parameters"
LOWEST_X_NAME = "Lowest fitted x"
HIGHEST_X_NAME = "Highest fitted x"
TOTAL_AREA_NAME = "Total area of all peaks"
# In its place while there are edge bands. It is the sum the percentages are shares of.
TOTAL_AREA_WITHOUT_EDGE_BANDS_NAME = "Total area, edge bands left out"
TOTAL_AREA_WITH_EDGE_BANDS_NAME = "Total area of all peaks, edge bands included"
# The same rows for manual peaks. Nothing was fitted, and the statistics say whose they are.
MANUAL_R_SQUARED_NAME = "R² (manual peaks)"
MANUAL_ADJUSTED_R_SQUARED_NAME = "Adjusted R² (manual peaks)"
MANUAL_REDUCED_CHI_SQUARED_NAME = "Reduced χ² (unweighted, manual peaks)"
MANUAL_POINT_COUNT_NAME = "Points compared"
MANUAL_PARAMETER_COUNT_NAME = "Unlocked parameters (none fitted)"
MANUAL_LOWEST_X_NAME = "Lowest compared x"
MANUAL_HIGHEST_X_NAME = "Highest compared x"
STATISTICS_NOTES = [
    "n is the number of points used and p the number of fitted parameters. RSS is the "
    "sum of squared residuals and TSS that of the data's deviations from their mean.",
    "R² = 1 − RSS/TSS. Adjusted R² = 1 − (RSS/(n − p)) / (TSS/(n − 1)).",
    "Reduced χ² = RSS/(n − p), in units of y². The points have no known measurement "
    "errors, so they are not weighted.",
]
MANUAL_STATISTICS_NOTES = [
    "These statistics describe the manual peaks: their sum is compared with the points "
    "a fit would use (in the working range, not saturated, where y is defined).",
    "n is the number of those points. p is the number of unlocked parameters of the "
    "peaks, which Fit would change; none of them was fitted. So the same peaks have the "
    "same statistics before and after a fit. RSS is the sum of squared residuals and TSS "
    "that of the data's deviations from their mean.",
    *STATISTICS_NOTES[1:],
    "A statistic with an empty cell cannot be computed from these points.",
]

FORMULA_HEADERS = ["Formula", "Plain text", "LaTeX", "Word (UnicodeMath)"]
FORMULA_NOTES = [
    "Numbers in the formulas have 6 significant digits.",
    "Word: press Alt+= (on a Mac: Control+=), paste the UnicodeMath text, then choose "
    "“Convert → Professional”.",
]
_EQUATION_TITLES = {
    EquationKind.SHAPE: "General formula: {shape}",
    EquationKind.VOIGT_FADDEEVA: "Voigt: w is the Faddeeva function",
    EquationKind.VOIGT_SIGMA: "Voigt: σ of the Gaussian part (f_G is its FWHM)",
    EquationKind.VOIGT_GAMMA: "Voigt: γ of the Lorentzian part (f_L is its FWHM)",
    EquationKind.VOIGT_FRACTION: "Voigt: η is the Lorentzian fraction",
    EquationKind.VOIGT_HALF_MAXIMUM: (
        "Voigt: f_G and f_L are such that W is the full width at half maximum "
        "(solved numerically)"
    ),
    EquationKind.GENERAL_SUM: "General formula of the sum",
    EquationKind.PEAK: "Peak {number}: {shape}",
    EquationKind.SUM: "Sum of all peaks",
}


def total_area_name(results: Results) -> str:
    if not results.edge_band_numbers:
        return TOTAL_AREA_NAME
    if results.edge_bands_in_percent:
        return TOTAL_AREA_WITH_EDGE_BANDS_NAME
    return TOTAL_AREA_WITHOUT_EDGE_BANDS_NAME


def equation_title(equation: Equation) -> str:
    shape = None if equation.shape is None else shape_label(equation.shape, equation.edge_band)
    return _EQUATION_TITLES[equation.kind].format(shape=shape, number=equation.peak_number)


INFO_HEADERS = ["Setting", "Value", "Unit"]
STATUS_INFO = "Status"  # only for manual peaks, with MANUAL_LABEL
PROGRAM_INFO = "Program"
# A link to the README's section on citing: an export names no person (see __init__.py).
CITE_INFO = "How to cite"
# The last note of the batch summary, which has no Info sheet.
MADE_WITH_NOTE = "Made with SpecDecon {version}. How to cite it: {url}"
SOURCE_FILE_INFO = "Source file"
SAMPLE_INFO = "Sample"
MEASURED_INFO = "Measured"
INSTRUMENT_INFO = "Instrument"
INSTRUMENT_SOFTWARE_INFO = "Instrument software"
FIT_AXIS_INFO = "Fit axis"
RANGE_LOW_INFO = "Working range, low"
RANGE_HIGH_INFO = "Working range, high"
SATURATION_INFO = "Saturation threshold (A)"
SATURATED_COUNT_INFO = "Points left out as saturated"
NOT_SET = "not set"
Y_FORMULA_INFO = "Y formula"
SUBTRACTED_INFO = "Baseline subtracted"
INTERPOLATION_INFO = "Baseline interpolation"
SNAP_INFO = "Snap to spectrum"
YES, NO = "yes", "no"
ANCHOR_HEADER = "Baseline anchor"
# Only with edge bands: one row for each, and whether they count in the percentages.
EDGE_BAND_INFO = "Edge band, Peak {number}"
EDGE_BAND_SETTINGS = (
    "center up to {margin} eV beyond the high-energy end of the working range, "
    "FWHM at most {width} eV"
)
EDGE_BANDS_IN_PERCENT_INFO = "Edge bands in Area (%)"
EDGE_BANDS_COUNTED = "included"
EDGE_BANDS_LEFT_OUT = "left out"
X_FORMULA_INFO = "X formula"
LAMP_CORRECTION_INFO = "Lamp-step correction (A)"  # only once applied
LAMP_CORRECTION_PLACE = "added to the measured A at {wavelength} nm and below"
LAMP_CORRECTION_NUMBER_FORMAT = "+0.0000;-0.0000"
SUMMARY_LAMP_CORRECTION_NOTE = (
    "Lamp-step correction (A): what was added to each spectrum's measured absorbance at "
    "the lamp change its file names and below, before everything else. Empty: not "
    "corrected."
)
_CONVERSIONS = "E (eV) = 1239.84193 / λ (nm); wavenumber (cm⁻¹) = 10⁷ / λ (nm)."
INFO_NOTES = [
    "The baseline is interpolated against photon energy (eV) and stays level beyond the "
    f"outermost anchors, whichever the fit axis is. {_CONVERSIONS}",
]


# A fitted background as the baseline (background.py): in INFO_NOTES' place, and in
# that of the interpolation, snap and anchor entries.
BASELINE_KIND_INFO = "Baseline"
BACKGROUND_FORMULAS = {
    # (name, formula, what λ or E is in)
    BackgroundModel.POWER_LAW: ("power law", "y = a·λ^(−n)", "λ in nm"),
    BackgroundModel.EXPONENTIAL: ("exponential", "y = a·exp(E/E0)", "E in eV"),
}
BACKGROUND_KIND = "fitted background, {name}: {formula}, {unit}"
BACKGROUND_PARAMETER_NAMES = {
    BackgroundParameter.A: "a",
    BackgroundParameter.N: "n",
    BackgroundParameter.E0: "E0",
    BackgroundParameter.C: "c",
}
BACKGROUND_PARAMETER_INFO = "Background {name}"
BACKGROUND_ERROR_INFO = "Background {name}, standard error"
NOT_DETERMINED = "not determined"
BACKGROUND_POINTS_INFO = "Background fitted to"
BACKGROUND_POINTS = "the spectrum at the x of {count} anchors (unweighted least squares)"
BACKGROUND_POINT_HEADER = "Background point"
BACKGROUND_POINT_Y_HEADER = "y of the spectrum"
BACKGROUND_NOTES = [
    "The baseline is a smooth background fitted to the spectrum itself at the x positions "
    "listed as background points; the anchors' own heights are not used. It follows its "
    f"formula over the whole spectrum, whichever the fit axis is. {_CONVERSIONS}",
]


def background_formula(model: BackgroundModel, constant: bool) -> str:
    name, formula, unit = BACKGROUND_FORMULAS[model]
    if constant:
        formula += " + c"
    return BACKGROUND_KIND.format(name=name, formula=formula, unit=unit)


def background_unit(model: BackgroundModel, parameter: BackgroundParameter) -> str | None:
    """The unit of one of a background's values; y is that of the spectrum."""
    match parameter:
        case BackgroundParameter.A:
            return "y·nm^n" if model is BackgroundModel.POWER_LAW else "y"
        case BackgroundParameter.N:
            return None
        case BackgroundParameter.E0:
            return "eV"
        case BackgroundParameter.C:
            return "y"


# The summary workbook of a batch

SUMMARY_SHEET = "Summary"
PEAK_COLUMN = "Peak {number} {header}"
ADDED_PEAK_COLUMN = "Added peak {number} {header}"
ADDED_PEAK_NAME = "Added peak {number}"
NOTES_COLUMN = "Notes"
CANCELLED_BATCH_NOTE = "The batch was cancelled: {done} of {total} spectra were processed."
_SUMMARY_NOTES = [
    "One row for each spectrum. “Peak 1, 2, …” are the numbers of the template's peaks, "
    "also where one was deleted; peaks added by hand have columns of their own. A number "
    "says which starting peak the values grew from, not that the band is the same: see "
    "the Notes column.",
    "Each quantity has three columns: the value, one standard error (covariances "
    "included) and a mark saying how the error was obtained. " + _ROUNDING_NOTE,
    "The area is the analytic integral over the whole fit axis from −∞ to +∞; “Area (%)” "
    "is the share of the sum of all peak areas of that spectrum. " + _OTHER_UNIT_NOTE,
]
SUMMARY_EDGE_BAND_NOTE = (
    "Edge bands (named in the Notes column) may be centred beyond the data: their areas "
    "are largely extrapolated and are not reported as resolved transitions. Where one is "
    "left out, it has no “Area (%)” and the others are shares without it; the Notes say "
    "where it is counted."
)
_SUMMARY_BASIS_NOTES = {
    Basis.HELD_EXACT: (
        "The error is computed as if some values were exactly known: locked ones, or ones "
        "that ended at a limit of the fit."
    ),
    Basis.AT_LIMIT: "No error: the quantity depends on a value that ended at a limit of the fit.",
    Basis.LOCKED: _BASIS_NOTES[Basis.LOCKED],
    Basis.NOT_ESTIMATED: _BASIS_NOTES[Basis.NOT_ESTIMATED],
    Basis.MANUAL: _BASIS_NOTES[Basis.MANUAL],
}
_SUMMARY_MARKS_NOTE = "Which values these are: see the spectrum's own Results window or export."


def summary_notes(bases: set[Basis]) -> list[str]:
    """What is said under the summary's table. bases: those of the numbers in it."""
    marks = [f"{mark} {_SUMMARY_BASIS_NOTES[b]}" for b, mark in BASIS_MARKS.items() if b in bases]
    if bases & {Basis.HELD_EXACT, Basis.AT_LIMIT}:
        marks.append(_SUMMARY_MARKS_NOTE)
    if Basis.UNDEFINED in bases:
        marks.append(f"{NO_VALUE} {_UNDEFINED_NOTE}")
    return [*_SUMMARY_NOTES, *marks]


# The exported figure

FIGURE_DATA_LABEL = {True: "Spectrum − baseline", False: SPECTRUM_LABEL}  # subtracted?
FIGURE_SATURATED_LABEL = "Saturated (not fitted)"
# An edge band in the legend, by whether it counts in the percentages of the area. On
# two lines, so that the legend stays narrow.
FIGURE_EDGE_BAND_LABEL = {
    True: "Peak {number}: edge band,\nin area %",
    False: "Peak {number}: edge band,\nnot in area %",
}
# Under the label of a custom x axis.
FIGURE_X_FORMULA_LABEL = "x = {formula}  (λ in nm, E in eV)"


def _has_voigt(results: Results) -> bool:
    return any(peak.shape is PeakShape.VOIGT for peak in results.peaks)


def y_axis_label(formula: str) -> str:
    return ABSORBANCE_LABEL if formula == DEFAULT_FORMULA else f"Y = {formula}"
