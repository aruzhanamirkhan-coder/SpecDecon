"""The fit axis beyond eV and nm: wavenumber (cm⁻¹) and the user's own X formula.

Expected values are written out here from the definitions: E = 1239.84193 / λ[nm] and
ν̃ [cm⁻¹] = 10⁷ / λ[nm].
"""

import json
from pathlib import Path

import numpy as np
import openpyxl
import pytest
from PIL import Image

from specdecon.core import (
    Action,
    AnalysisSession,
    AxisUnit,
    Basis,
    BaselineInterpolation,
    FitAxis,
    FormulaError,
    FormulaErrorReason,
    GuideStep,
    InputError,
    InputErrorReason,
    PeakParameter,
    PeakShape,
    ProjectError,
    ProjectErrorReason,
)
from specdecon.core.figure_export import build_figure
from specdecon.core.labels import axis_label, axis_symbol, result_headers, result_rows
from test_project_file import everything_visible

SPECTRUM = "Synthetic A 0.1 gl"  # 800 to 200 nm in steps of 1 nm
EV_NM = 1239.84193
BUILT_IN = (AxisUnit.EV, AxisUnit.NM, AxisUnit.CM1)
FIXTURES = Path(__file__).parents[1] / "fixtures"


@pytest.fixture
def session(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    return session


def test_on_the_wavenumber_axis_x_is_ten_million_over_the_wavelength(session):
    session.set_axis(AxisUnit.CM1)

    assert session.axis is AxisUnit.CM1
    np.testing.assert_array_equal(session.x_values(), 1e7 / session.spectrum.wavelength_nm)
    assert session.range_bounds() == (12500.0, 50000.0)  # 800 and 200 nm


def test_each_axis_has_one_companion_unit_for_the_top_of_the_plot(session):
    companions = {}
    for unit in BUILT_IN:
        session.set_axis(unit)
        companions[unit] = session.secondary_axis

    assert companions == {
        AxisUnit.EV: AxisUnit.NM,
        AxisUnit.NM: AxisUnit.EV,
        AxisUnit.CM1: AxisUnit.NM,
    }


def test_a_range_typed_in_wavenumbers_keeps_its_end_points_on_every_axis(session):
    session.set_axis(AxisUnit.CM1)
    session.set_range(1e7 / 601, 1e7 / 350)  # exactly on two measured points

    inside = session.range_mask()
    assert session.spectrum.wavelength_nm[inside].tolist() == list(np.arange(350.0, 602.0))
    for unit in BUILT_IN:
        session.set_axis(unit)
        assert session.range_mask().tolist() == inside.tolist(), unit
    session.set_axis(AxisUnit.NM)
    assert session.range_bounds() == pytest.approx((350.0, 601.0), rel=1e-14)


def with_anchors(session, unit, nm_positions=(780, 640, 505, 262)):
    """Anchors placed while this axis is shown, at the given wavelengths."""
    session.set_axis(unit)
    at = {AxisUnit.EV: lambda nm: EV_NM / nm, AxisUnit.NM: float, AxisUnit.CM1: lambda nm: 1e7 / nm}
    for nm in nm_positions:
        session.add_anchor(at[unit](nm), 0.0)  # snaps onto the spectrum
    return session


@pytest.mark.parametrize("kind", list(BaselineInterpolation))
@pytest.mark.parametrize("placed_on", BUILT_IN)
def test_switching_between_built_in_units_never_changes_the_baseline(session, placed_on, kind):
    session.set_baseline_interpolation(kind)
    with_anchors(session, placed_on)
    subtraction = session.subtract_baseline()
    baseline, subtracted = subtraction.baseline.tobytes(), subtraction.subtracted.tobytes()

    for unit in (*BUILT_IN, *reversed(BUILT_IN), placed_on):
        session.set_axis(unit)
        assert session.baseline_values().tobytes() == baseline, unit
        again = session.subtraction
        assert (again.baseline.tobytes(), again.subtracted.tobytes()) == (baseline, subtracted)
        # Subtracting afresh on this axis gives the same numbers too.
        again = session.subtract_baseline()
        assert (again.baseline.tobytes(), again.subtracted.tobytes()) == (baseline, subtracted)


@pytest.mark.parametrize("kind", list(BaselineInterpolation))
def test_a_baseline_does_not_depend_on_the_axis_its_anchors_were_placed_on(perkinelmer_file, kind):
    baselines = []
    for unit in BUILT_IN:
        session = AnalysisSession()
        session.load(perkinelmer_file(SPECTRUM))
        session.set_baseline_interpolation(kind)
        with_anchors(session, unit)
        baselines.append(session.subtract_baseline().baseline)

    for other in baselines[1:]:
        np.testing.assert_allclose(other, baselines[0], rtol=0, atol=1e-12)


def test_changing_to_or_from_wavenumbers_removes_the_peaks_and_keeps_the_rest(session):
    session.set_range(2.0, 5.0)
    session.set_saturation_threshold(3.9)
    with_anchors(session, AxisUnit.EV)
    session.subtract_baseline()

    for old, new in [(AxisUnit.EV, AxisUnit.CM1), (AxisUnit.CM1, AxisUnit.NM),
                     (AxisUnit.NM, AxisUnit.CM1), (AxisUnit.CM1, AxisUnit.EV)]:
        session.set_axis(old)
        low, high = session.range_bounds()
        session.add_peak((low + high) / 2, 0.5)
        session.fit()
        mask = session.fit_mask().tolist()

        session.set_axis(old)  # the same axis again changes nothing
        assert len(session.peaks()) == 1 and session.fit_result is not None

        session.set_axis(new)

        assert session.peaks() == [] and session.fit_result is None
        assert not session.fit_out_of_date
        assert len(session.anchors()) == 4 and session.subtraction is not None
        assert session.saturation_threshold == 3.9
        assert session.fit_mask().tolist() == mask


# Results: every center and FWHM in eV, nm and cm⁻¹

# Each built-in unit from the wavelength and back, written out by hand.
FROM_NM = {AxisUnit.EV: lambda nm: EV_NM / nm, AxisUnit.NM: lambda nm: nm,
           AxisUnit.CM1: lambda nm: 1e7 / nm}
TO_NM = {AxisUnit.EV: lambda e: EV_NM / e, AxisUnit.NM: lambda nm: nm,
         AxisUnit.CM1: lambda v: 1e7 / v}
RESULT_NAMES = {AxisUnit.EV: ("center_ev", "fwhm_ev"), AxisUnit.NM: ("center_nm", "fwhm_nm"),
                AxisUnit.CM1: ("center_cm1", "fwhm_cm1")}


def independently(center, fwhm, from_axis, to_unit):
    """(center, FWHM) in another unit: the width between the converted half-maximum points."""
    convert = FROM_NM[to_unit]
    to_nm = TO_NM[from_axis]
    left, right = (convert(to_nm(x)) for x in (center - fwhm / 2, center + fwhm / 2))
    return convert(to_nm(center)), abs(right - left)


def fitted_in_wavenumbers(session):
    """A spectrum fitted with two peaks on the cm⁻¹ axis."""
    with_anchors(session, AxisUnit.CM1, nm_positions=(800, 600))
    session.set_range(1e7 / 650, 1e7 / 300)
    session.subtract_baseline()
    session.add_peak(1e7 / 410, 1.2)
    second = session.add_peak(1e7 / 330, 0.8)
    session.set_peak_shape(second, PeakShape.VOIGT)
    session.fit()
    return session


def test_a_fit_in_wavenumbers_reports_every_unit(session):
    results = fitted_in_wavenumbers(session).results()

    assert results.unit is AxisUnit.CM1 and not results.manual
    for peak, result in zip(session.peaks(), results.peaks):
        # The fit axis: the fitted numbers themselves.
        assert (result.center_cm1.value, result.fwhm_cm1.value) == (peak.center, peak.fwhm)
        assert 15000 < peak.center < 45000
        for unit in (AxisUnit.EV, AxisUnit.NM):
            center, width = (getattr(result, name) for name in RESULT_NAMES[unit])
            expected = independently(peak.center, peak.fwhm, AxisUnit.CM1, unit)
            assert (center.value, width.value) == pytest.approx(expected, rel=1e-12), unit


def test_the_errors_in_the_other_units_follow_from_those_of_the_fit(session):
    results = fitted_in_wavenumbers(session).results()
    fit = session.fit_result

    for peak, result in zip(session.peaks(), results.peaks):
        keys = [(peak.id, PeakParameter.CENTER), (peak.id, PeakParameter.FWHM)]
        covariance = np.array([[fit.covariance(a, b) for b in keys] for a in keys])
        for unit in (AxisUnit.EV, AxisUnit.NM):
            for index, name in enumerate(RESULT_NAMES[unit]):
                slopes = []
                for step in ((1e-2, 0.0), (0.0, 1e-2)):  # cm⁻¹
                    above, below = (
                        independently(peak.center + sign * step[0], peak.fwhm + sign * step[1],
                                      AxisUnit.CM1, unit)[index]
                        for sign in (1, -1)
                    )
                    slopes.append((above - below) / 2e-2)
                expected = float(np.sqrt(np.array(slopes) @ covariance @ np.array(slopes)))
                assert getattr(result, name).error == pytest.approx(expected, rel=1e-5), name


@pytest.mark.parametrize("axis", BUILT_IN)
def test_hand_placed_peaks_are_reported_in_every_unit_from_any_axis(session, axis):
    session.set_axis(axis)
    center = FROM_NM[axis](400.0)
    session.add_peak(center, 1.0)
    session.set_peak_value(session.peaks()[0].id, PeakParameter.FWHM,
                           abs(FROM_NM[axis](390.0) - FROM_NM[axis](410.0)))
    (peak,) = session.peaks()

    (result,) = session.results().peaks

    for unit in BUILT_IN:
        center, width = (getattr(result, name) for name in RESULT_NAMES[unit])
        expected = independently(peak.center, peak.fwhm, axis, unit)
        assert (center.value, width.value) == pytest.approx(expected, rel=1e-12), unit
        assert center.basis is Basis.MANUAL and center.error is None


def test_a_width_has_no_wavelength_when_the_peak_reaches_below_zero_wavenumbers(session):
    session.set_axis(AxisUnit.CM1)
    peak = session.add_peak(30000.0, 1.0)
    session.set_peak_value(peak, PeakParameter.FWHM, 70000.0)  # the left half is below 0

    (result,) = session.results().peaks

    assert result.fwhm_nm.value is None and result.fwhm_nm.basis is Basis.UNDEFINED
    assert result.center_nm.value == pytest.approx(1e7 / 30000)
    # eV and cm⁻¹ differ by a factor only, so that width still exists.
    assert result.fwhm_ev.value == pytest.approx(70000 * EV_NM / 1e7, rel=1e-12)


def test_the_table_of_results_has_all_three_units(session):
    results = fitted_in_wavenumbers(session).results()

    headers, rows = result_headers(results), result_rows(results)

    assert headers == [
        "Peak", "Shape", "Center (eV)", "Center (nm)", "Center (cm⁻¹)", "Height",
        "FWHM (eV)", "FWHM (nm)", "FWHM (cm⁻¹)", "Lorentzian fraction",
        "Area (y·cm⁻¹)", "Area (%)",
    ]
    first = dict(zip(headers, rows[0]))
    center_cm1 = session.peaks()[0].center
    assert float(first["Center (cm⁻¹)"].split()[0]) == pytest.approx(center_cm1, rel=1e-3)
    assert float(first["Center (nm)"].split()[0]) == pytest.approx(1e7 / center_cm1, rel=1e-3)


def test_the_formulas_name_the_wavenumber_as_their_variable(session):
    formulas = fitted_in_wavenumbers(session).formulas()

    assert formulas.general[0].text.startswith("y(ν̃) = H·exp(")
    assert "(ν̃ − ν̃₀)/W" in formulas.general[0].text
    assert formulas.peaks[0].text.startswith("y₁(ν̃) = ")
    assert r"\tilde{\nu}" in formulas.peaks[0].latex


# Export


def sheet_rows(sheet):
    return [[cell.value for cell in row] for row in sheet.iter_rows()]


def first_table(sheet):
    """{header: [values below it]} of the table in the sheet's first rows."""
    rows = sheet_rows(sheet)
    end = next((i for i, row in enumerate(rows) if set(row) == {None}), len(rows))
    return {head: [row[i] for row in rows[1:end]] for i, head in enumerate(rows[0]) if head}


def named(sheet):
    return {row[0]: tuple(row[1:]) for row in sheet_rows(sheet) if row[0] is not None}


def anchor_table(sheet):
    rows = sheet_rows(sheet)
    start = next(i for i, row in enumerate(rows) if row[0] == "Baseline anchor")
    end = next(i for i in range(start, len(rows)) if set(rows[i]) == {None})
    return [[value for value in row if value is not None] for row in rows[start:end]]


def test_the_workbook_of_a_wavenumber_fit_reports_all_three_units(session, tmp_path):
    fitted_in_wavenumbers(session)
    path = tmp_path / "results.xlsx"
    session.export_excel(path)
    workbook = openpyxl.load_workbook(path)

    data = first_table(workbook["Data"])
    assert list(data)[:4] == [
        "Wavelength (nm)", "Energy (eV)", "Wavenumber (cm⁻¹)", "Absorbance (A)",
    ]
    assert data["Wavenumber (cm⁻¹)"][-1] == pytest.approx(1e7 / 800)
    assert data["Energy (eV)"][-1] == pytest.approx(EV_NM / 800)

    peaks = first_table(workbook["Peaks"])
    for row, peak in enumerate(session.peaks()):
        assert peaks["Center (cm⁻¹)"][row] == pytest.approx(peak.center, rel=1e-12)
        for unit, symbol in ((AxisUnit.EV, "eV"), (AxisUnit.NM, "nm")):
            center, width = independently(peak.center, peak.fwhm, AxisUnit.CM1, unit)
            assert peaks[f"Center ({symbol})"][row] == pytest.approx(center, rel=1e-12)
            assert peaks[f"FWHM ({symbol})"][row] == pytest.approx(width, rel=1e-12)
        assert peaks["Center (cm⁻¹) std. error"][row] > 0

    info = named(workbook["Info"])
    assert info["Fit axis"][0] == "Wavenumber (cm⁻¹)"
    assert info["Working range, low"][:2] == (pytest.approx(1e7 / 650), "cm⁻¹")
    assert "X formula" not in info
    header, *anchors = anchor_table(workbook["Info"])
    assert header == [
        "Baseline anchor", "Energy (eV)", "Wavelength (nm)", "Wavenumber (cm⁻¹)", "y",
    ]
    assert [row[2] for row in anchors] == pytest.approx([800, 600])
    assert [row[3] for row in anchors] == pytest.approx([1e7 / 800, 1e7 / 600])
    statistics = named(workbook["Fit statistics"])
    assert statistics["Lowest fitted x"][1] == "cm⁻¹"
    assert statistics["Total area of all peaks"][1] == "y·cm⁻¹"


def drawn(figure):
    figure.canvas.draw()
    return figure


def assert_laid_out_as_in_v1(figure):
    """The main panel and the residual panel, and no numbers under them: those are in
    the Results window and the workbook.
    """
    assert len(figure.axes) == 2
    assert not [table for axes in figure.axes for table in axes.tables]
    assert list(figure.get_size_inches()) == [7.5, 5.2]
    main, residual = figure.axes
    assert main.get_position().y0 > residual.get_position().y1
    assert residual.get_position().y0 < 0.15  # nothing but its labels below it
    assert [text.get_text() for text in figure.legends[0].get_texts()][-1] == "Sum"


@pytest.mark.parametrize("axis", [*BUILT_IN, "1/λ"])
def test_the_figure_is_two_panels_whatever_the_axis(session, axis):
    if axis == "1/λ":
        session.set_custom_axis(axis)
    else:
        session.set_axis(axis)
    low, high = session.range_bounds()
    for part in (0.3, 0.7):
        session.add_peak(low + (high - low) * part, 1.0)

    assert_laid_out_as_in_v1(drawn(build_figure(session)))


def test_the_figure_of_a_wavenumber_fit_has_wavelength_along_the_top(session, tmp_path):
    fitted_in_wavenumbers(session)

    figure = drawn(build_figure(session))

    assert_laid_out_as_in_v1(figure)
    main, residual = figure.axes
    assert residual.get_xlabel() == "Wavenumber (cm⁻¹)"
    (top,) = main.child_axes
    assert top.get_xlabel() == "Wavelength (nm)"
    ticks = [(t.get_position()[0], t.get_text()) for t in top.get_xticklabels() if t.get_text()]
    assert len(ticks) >= 4
    for position, text in ticks:
        assert float(text) == pytest.approx(1e7 / position, rel=1e-5)

    session.export_png(tmp_path / "figure.png")
    assert (tmp_path / "figure.png").read_bytes().startswith(b"\x89PNG")


# The custom X formula

R = FormulaErrorReason


def test_a_custom_formula_of_the_wavelength_becomes_the_fit_axis(session):
    session.set_custom_axis("1/λ")

    assert session.axis is AxisUnit.CUSTOM
    assert session.fit_axis.formula == "1/λ"
    np.testing.assert_array_equal(session.x_values(), 1 / session.spectrum.wavelength_nm)
    assert session.range_bounds() == (1 / 800, 1 / 200)
    assert session.secondary_axis is AxisUnit.NM


def test_a_custom_formula_may_use_the_energy_too(session):
    session.set_custom_axis("E^2")  # "^" is a power, as for Y

    energy = EV_NM / session.spectrum.wavelength_nm
    np.testing.assert_array_equal(session.x_values(), energy**2)


@pytest.mark.parametrize(
    ("formula", "reason"),
    [
        ("(E-3)^2", R.X_NOT_MONOTONIC),  # turns round at 413 nm
        ("(E-3)**2", R.X_NOT_MONOTONIC),
        ("5", R.X_NOT_MONOTONIC),  # constant
        ("λ - λ", R.X_NOT_MONOTONIC),
        ("1e20 + E", R.X_NOT_MONOTONIC),  # flat in double precision
        ("1/(λ - 400)", R.X_NOT_FINITE),  # infinite at a measured point
        ("1/(λ - 400.5)", R.X_NOT_FINITE),  # a pole between two points
        ("1/(λ - 400.03)", R.X_NOT_MONOTONIC),  # and one the check never hits
        ("1/(λ - 400.03125)^2", R.X_NOT_MONOTONIC),
        ("log(E - 3)", R.X_NOT_FINITE),  # no value below 3 eV
        ("sqrt(λ - 500)", R.X_NOT_FINITE),
        ("exp(λ)", R.X_NOT_FINITE),  # overflows
        ("sin(λ*7)", R.X_NOT_MONOTONIC),  # turns between two measured points
        ("A*E", R.UNKNOWN_NAME),  # A is not a variable of x
        ("x + 1", R.UNKNOWN_NAME),
        ("1/", R.SYNTAX),
        ("__import__('os')", R.UNKNOWN_FUNCTION),
        ("λ.real", R.NOT_ALLOWED),
        ("1,5*E", R.COMMA),
        ("E" + "+1" * 150, R.TOO_LONG),
    ],
)
def test_a_formula_that_cannot_be_an_axis_is_refused_and_changes_nothing(
    session, formula, reason
):
    session.set_axis(AxisUnit.CM1)
    session.add_peak(30000.0, 1.0)
    session.set_range(15000.0, 40000.0)
    before = session.project_data()
    x = session.x_values().tobytes()

    for attempt in (session.set_custom_axis, session.check_custom_axis):
        with pytest.raises(FormulaError) as refused:
            attempt(formula)
        assert refused.value.reason is reason

    assert session.axis is AxisUnit.CM1 and len(session.peaks()) == 1
    assert (session.project_data(), session.x_values().tobytes()) == (before, x)
    assert session.undo_action is Action.RANGE


def test_the_refusal_says_which_variables_a_formula_may_use(session):
    with pytest.raises(FormulaError) as refused:
        session.set_custom_axis("A*E")

    assert refused.value.details == {"name": "A", "variables": "E, λ"}


def test_the_axis_labels_are_the_users_or_say_that_the_axis_is_custom(session):
    named_as = []
    for name, unit in (("", ""), ("1/λ", "nm⁻¹"), ("  Inverse \n wavelength ", ""), ("", "nm⁻¹")):
        session.set_custom_axis("1/λ", name, unit)
        named_as.append((axis_label(session.fit_axis), axis_symbol(session.fit_axis)))

    assert named_as == [
        ("x (custom)", "x"),
        ("1/λ (nm⁻¹)", "nm⁻¹"),
        ("Inverse wavelength", "x"),
        ("x (nm⁻¹)", "nm⁻¹"),
    ]


def test_a_label_that_is_far_too_long_is_refused(session):
    with pytest.raises(InputError) as refused:
        session.set_custom_axis("1/λ", "n" * 41)

    assert refused.value.reason is InputErrorReason.AXIS_LABEL_TOO_LONG
    assert refused.value.details == {"limit": 40}
    assert session.axis is AxisUnit.EV


def test_new_labels_keep_the_peaks_and_a_new_formula_removes_them(session):
    session.set_custom_axis("1/λ")
    session.add_peak(1 / 400, 1.0)
    session.fit()

    session.set_custom_axis("1/λ", "Inverse wavelength", "nm⁻¹")

    assert len(session.peaks()) == 1 and session.fit_result is not None
    assert axis_label(session.results().axis) == "Inverse wavelength (nm⁻¹)"

    session.set_custom_axis("2/λ", "Inverse wavelength", "nm⁻¹")

    assert session.peaks() == [] and session.fit_result is None


def test_a_blank_formula_returns_to_energy(session):
    session.set_custom_axis("")  # on a built-in axis there is nothing to leave
    session.set_axis(AxisUnit.NM)
    session.set_custom_axis("  ")
    assert session.axis is AxisUnit.NM

    session.set_custom_axis("1/λ")
    session.add_peak(1 / 400, 1.0)
    session.set_custom_axis("")

    assert session.axis is AxisUnit.EV and session.peaks() == []
    assert session.fit_axis == FitAxis()


def test_the_custom_axis_is_not_chosen_by_its_unit_alone(session):
    with pytest.raises(ValueError):
        session.set_axis(AxisUnit.CUSTOM)


# Two formulas whose inverses are known: (x from nm, nm from x, a band's place and width)
ANALYTIC = {
    "1/λ": (lambda nm: 1 / nm, lambda x: 1 / x),
    "E^2": (lambda nm: (EV_NM / nm) ** 2, lambda x: EV_NM / np.sqrt(x)),
}


def custom_result(center, fwhm, formula, to_unit):
    """(center, FWHM) in a built-in unit, through the formula's inverse written by hand."""
    to_nm = ANALYTIC[formula][1]
    convert = FROM_NM[to_unit]
    left, right = (convert(to_nm(x)) for x in (center - fwhm / 2, center + fwhm / 2))
    return convert(to_nm(center)), abs(right - left)


def worked_on_a_custom_axis(session, formula):
    """Range, baseline, two peaks and a fit, all on the custom axis."""
    from_nm = ANALYTIC[formula][0]
    session.set_custom_axis(formula)
    session.set_range(*sorted((from_nm(650.0), from_nm(300.0))))
    for nm in (780.0, 610.0):
        session.add_anchor(from_nm(nm), 0.0)
    session.subtract_baseline()
    session.add_peak(from_nm(410.0), 1.2)
    second = session.add_peak(from_nm(330.0), 0.8)
    session.set_peak_shape(second, PeakShape.LORENTZIAN)
    session.fit()
    return session


@pytest.mark.parametrize("formula", ANALYTIC)
def test_a_custom_axis_works_end_to_end(session, formula):
    from_nm = ANALYTIC[formula][0]

    worked_on_a_custom_axis(session, formula)

    assert [anchor.x for anchor in session.anchors()] == pytest.approx(
        sorted((from_nm(780.0), from_nm(610.0)))
    )
    inside = session.spectrum.wavelength_nm[session.range_mask()]
    assert (inside[0], inside[-1]) == (300.0, 650.0)
    fit = session.fit_result
    assert fit is not None and fit.r_squared > 0.9
    results = session.results()
    assert results.unit is AxisUnit.CUSTOM and not results.manual
    for peak, result in zip(session.peaks(), results.peaks):
        assert (result.center_custom.value, result.fwhm_custom.value) == (peak.center, peak.fwhm)
        assert result.center_custom.error > 0
        for unit in BUILT_IN:
            center, width = (getattr(result, name) for name in RESULT_NAMES[unit])
            expected = custom_result(peak.center, peak.fwhm, formula, unit)
            assert (center.value, width.value) == pytest.approx(expected, rel=1e-11), unit


@pytest.mark.parametrize("formula", ANALYTIC)
def test_the_errors_of_converted_values_use_the_slope_of_the_inverse(session, formula):
    worked_on_a_custom_axis(session, formula)
    fit = session.fit_result

    for peak, result in zip(session.peaks(), session.results().peaks):
        keys = [(peak.id, PeakParameter.CENTER), (peak.id, PeakParameter.FWHM)]
        covariance = np.array([[fit.covariance(a, b) for b in keys] for a in keys])
        step = peak.fwhm * 1e-5
        for unit in BUILT_IN:
            for index, name in enumerate(RESULT_NAMES[unit]):
                slopes = []
                for d_center, d_width in ((step, 0.0), (0.0, step)):
                    above, below = (
                        custom_result(peak.center + sign * d_center,
                                      peak.fwhm + sign * d_width, formula, unit)[index]
                        for sign in (1, -1)
                    )
                    slopes.append((above - below) / (2 * step))
                expected = float(np.sqrt(np.array(slopes) @ covariance @ np.array(slopes)))
                assert getattr(result, name).error == pytest.approx(expected, rel=1e-5), name


def test_a_formula_with_negative_values_works_too(session):
    """x need not be positive: -E grows with the wavelength."""
    session.set_custom_axis("-E")
    session.set_range(-4.5, -2.0)
    session.add_anchor(-4.5, 0.0)
    session.add_anchor(-2.0, 0.0)
    session.subtract_baseline()
    session.add_peak(-3.0, 1.0)

    session.fit()

    (result,) = session.results().peaks
    assert result.center_custom.value < 0
    assert result.center_ev.value == pytest.approx(-result.center_custom.value, rel=1e-11)
    assert result.fwhm_ev.value == pytest.approx(result.fwhm_custom.value, rel=1e-9)
    assert (np.diff(session.x_values()) > 0).all()


def test_conversions_stop_where_the_formula_can_no_longer_be_inverted(session):
    # (λ - 100)² rises over the data, and turns round at 100 nm, below them.
    session.set_custom_axis("(λ - 100)^2")
    peak = session.add_peak(40000.0, 1.0)  # λ = 300 nm
    session.set_peak_value(peak, PeakParameter.FWHM, 60000.0)  # 10000 to 70000

    (result,) = session.results().peaks
    # 10000 is 200 nm, 70000 is 100 + sqrt(70000) nm: both on the same branch.
    assert result.fwhm_nm.value == pytest.approx(np.sqrt(70000) - 100, rel=1e-11)

    session.set_peak_value(peak, PeakParameter.FWHM, 90000.0)  # reaches -5000
    (result,) = session.results().peaks

    assert result.center_nm.value == pytest.approx(300.0, rel=1e-11)
    for name in ("fwhm_ev", "fwhm_nm", "fwhm_cm1"):
        quantity = getattr(result, name)
        assert quantity.value is None and quantity.basis is Basis.UNDEFINED, name
    assert result.fwhm_custom.value == 90000.0


@pytest.mark.parametrize("kind", list(BaselineInterpolation))
@pytest.mark.parametrize("formula", ANALYTIC)
def test_the_baseline_is_interpolated_in_ev_on_a_custom_axis_too(session, formula, kind):
    session.set_baseline_interpolation(kind)
    with_anchors(session, AxisUnit.EV)
    subtraction = session.subtract_baseline()
    baseline = subtraction.baseline.tobytes()

    session.set_custom_axis(formula)

    # Anchors placed on another axis: the very same numbers.
    assert session.subtraction is subtraction
    assert session.baseline_values().tobytes() == baseline

    # Anchors placed on the custom axis give the same baseline, to rounding.
    for anchor in session.anchors():
        session.delete_anchor(anchor.id)
    for nm in (780, 640, 505, 262):
        session.add_anchor(ANALYTIC[formula][0](nm), 0.0)
    np.testing.assert_allclose(
        session.subtract_baseline().baseline, subtraction.baseline, rtol=0, atol=1e-10
    )
    # And they stay put when the axis is left again.
    again = session.subtraction.baseline.tobytes()
    for unit in BUILT_IN:
        session.set_axis(unit)
        assert session.baseline_values().tobytes() == again


def test_the_drawn_curves_keep_the_order_of_the_data(session):
    session.set_custom_axis("E^2")
    with_x = lambda nm: (EV_NM / nm) ** 2
    for nm in (780, 505, 262):
        session.add_anchor(with_x(nm), 0.0)
    session.add_peak(with_x(400), 1.0)

    for curve_x in (session.x_values(), session.baseline_curve()[0], session.peak_curves().x):
        assert (np.diff(curve_x) < 0).all()  # ascending wavelength, as on eV
    for anchor in session.anchors():
        assert session.baseline_at(anchor.x) == pytest.approx(anchor.y, abs=1e-9)


def test_a_range_and_an_anchor_given_on_a_custom_axis_stay_exact_on_it(session):
    session.set_custom_axis("1/λ")
    session.set_range(1 / 601, 1 / 350)  # exactly on two measured points
    inside = session.range_mask().tolist()
    session.add_anchor(1 / 500, 0.0)
    anchor = session.anchors()[0]

    for unit in BUILT_IN:
        session.set_axis(unit)
        assert session.range_mask().tolist() == inside, unit
    session.set_custom_axis("1/λ")

    assert session.range_bounds() == (1 / 601, 1 / 350)
    assert session.anchors() == [anchor]


def test_a_custom_axis_survives_another_file_it_suits(session, perkinelmer_file):
    session.set_custom_axis("1/λ", "1/λ", "nm⁻¹")

    session.load(perkinelmer_file("Synthetic A 0.05 gl"))

    assert session.fit_axis == FitAxis(AxisUnit.CUSTOM, "1/λ", "1/λ", "nm⁻¹")
    assert session.dropped_x_formula is None
    np.testing.assert_array_equal(session.x_values(), 1 / session.spectrum.wavelength_nm)


def test_a_file_the_kept_formula_does_not_suit_opens_on_the_energy_axis(
    session, perkinelmer_file, tmp_path
):
    # (E - 6.5)² falls over 200–800 nm (E up to 6.2 eV) but turns round below 190.7 nm.
    session.set_custom_axis("(E - 6.5)^2")
    far_uv = tmp_path / "far-uv.csv"
    far_uv.write_text("".join(f"{nm},0.5\n" for nm in range(150, 400, 5)), encoding="utf-8")

    session.load(far_uv)

    assert session.axis is AxisUnit.EV and session.fit_axis == FitAxis()
    assert session.dropped_x_formula == "(E - 6.5)^2"
    assert len(session.x_values()) == 50
    assert not session.has_unsaved_changes

    session.set_axis(AxisUnit.NM)  # choosing an axis ends the notice
    assert session.dropped_x_formula is None


def test_the_axis_can_be_chosen_before_a_spectrum_is_opened(perkinelmer_file):
    session = AnalysisSession()
    session.set_custom_axis("1/λ")
    # What the window asks for at every redraw, spectrum or none.
    assert session.anchors() == [] and session.peaks() == []
    assert session.guide.step is GuideStep.OPEN
    assert session.results() is None and session.baseline_values() is None
    assert session.baseline_above_regions() == [] and not session.has_unsaved_changes

    session.load(perkinelmer_file(SPECTRUM))

    assert session.axis is AxisUnit.CUSTOM


def test_the_formulas_of_the_peaks_use_x_on_a_custom_axis(session):
    formulas = worked_on_a_custom_axis(session, "1/λ").formulas()

    assert formulas.general[0].text.startswith("y(x) = H·exp(")
    assert "(x − x₀)/W" in formulas.general[0].text
    assert formulas.total.text.startswith("y(x) = ")


# Project files and undo


def saved_and_reopened(session, path):
    session.save_project(path)
    fresh = AnalysisSession()
    fresh.open_project(path)
    return fresh


def version_of(session):
    return json.loads(session.project_data())["version"]


def fitted_on_a_named_custom_axis(session):
    worked_on_a_custom_axis(session, "1/λ")
    session.set_custom_axis("1/λ", "Inverse wavelength", "nm⁻¹")
    return session


@pytest.mark.parametrize("work", [fitted_in_wavenumbers, fitted_on_a_named_custom_axis])
def test_a_project_on_a_new_axis_comes_back_exactly_with_its_fit(session, tmp_path, work):
    work(session)

    fresh = saved_and_reopened(session, tmp_path / "work.specdecon")

    assert everything_visible(fresh) == everything_visible(session)
    assert fresh.fit_result is not None and not fresh.fit_not_restored
    assert not fresh.has_unsaved_changes
    assert fresh.project_data() == session.project_data()


def test_places_given_on_a_custom_axis_come_back_exactly_after_leaving_it(session, tmp_path):
    fitted_on_a_named_custom_axis(session)
    session.set_axis(AxisUnit.EV)  # anchors and range stay as given, on 1/λ

    fresh = saved_and_reopened(session, tmp_path / "work.specdecon")

    assert everything_visible(fresh) == everything_visible(session)
    for each in (session, fresh):
        each.set_custom_axis("1/λ")
    assert everything_visible(fresh) == everything_visible(session)


def test_only_a_project_that_needs_it_uses_the_new_format(session):
    """SpecDecon 0.1.0 can go on opening what holds nothing but eV and nm."""
    session.set_range(2.0, 5.0)
    session.add_anchor(2.5, 0)
    assert version_of(session) == 1
    session.set_axis(AxisUnit.NM)
    assert version_of(session) == 1
    assert "custom_axis" not in json.loads(session.project_data())

    session.set_axis(AxisUnit.CM1)
    assert version_of(session) == 2
    session.add_anchor(30000.0, 0)  # a place in cm⁻¹ stays, whatever the axis
    session.set_axis(AxisUnit.EV)
    assert version_of(session) == 2
    session.delete_anchor(max(anchor.id for anchor in session.anchors()))
    assert version_of(session) == 1

    session.set_custom_axis("E^2")
    document = json.loads(session.project_data())
    assert document["version"] == 2 and document["axis"] == "custom"
    assert document["custom_axis"] == {"formula": "E^2", "name": "", "unit": ""}


V2_POINTS = 351
V2_R_SQUARED = 0.9840173089355709
V2_CENTERS_NM = [406.2420812193094, 345.26592320614503]


def test_a_version_2_project_saved_on_a_mac_opens_with_its_fit_on_every_system():
    """A committed file with a custom axis: later versions must keep opening it.
    The numbers expected here are those the session showed when it was saved.
    """
    session = AnalysisSession()

    session.open_project(FIXTURES / "projects" / "version-2.specdecon")

    assert session.fit_axis == FitAxis(AxisUnit.CUSTOM, "1/λ", "Inverse wavelength", "nm⁻¹")
    assert session.fit_result is not None and not session.fit_not_restored
    assert session.subtraction is not None
    results = session.results()
    assert results.statistics.point_count == V2_POINTS
    assert results.statistics.r_squared == pytest.approx(V2_R_SQUARED, rel=1e-9)
    assert [peak.center_nm.value for peak in results.peaks] == pytest.approx(
        V2_CENTERS_NM, rel=1e-9
    )
    # The range was given on the cm⁻¹ axis, one anchor in nm.
    inside = session.spectrum.wavelength_nm[session.range_mask()]
    assert (inside[0], inside[-1]) == (300.0, 650.0)


def damaged(session, tmp_path, change):
    path = tmp_path / "work.specdecon"
    session.save_project(path)
    document = json.loads(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ProjectError) as caught:
        AnalysisSession().open_project(path)
    return caught.value.reason


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(version=1),  # format 1 knows no such axis
        lambda d: d.pop("custom_axis"),
        lambda d: d["custom_axis"].update(formula="(E - 3)^2"),
        lambda d: d["custom_axis"].update(formula="__import__('os')"),
        lambda d: d["custom_axis"].update(formula=""),
        lambda d: d["custom_axis"].update(name="n" * 41),
        lambda d: d["custom_axis"].update(unit=5),
        lambda d: d["baseline"]["anchors"][0]["x"].pop("formula"),
        lambda d: d["baseline"]["anchors"][0]["x"].update(formula="(λ - 400)^2"),
        lambda d: d["baseline"]["anchors"][0]["x"].update(value=7.0),  # outside the data
        lambda d: d["working_range"]["short_end"].update(value=7.0),
        lambda d: d["peaks"][0].update(center=7.0),
    ],
)
def test_a_damaged_custom_axis_is_refused(session, tmp_path, change):
    fitted_on_a_named_custom_axis(session)

    assert damaged(session, tmp_path, change) is ProjectErrorReason.DAMAGED


def test_undo_takes_back_a_change_of_axis_with_what_it_removed(session):
    fitted_in_wavenumbers(session)
    before = everything_visible(session)

    session.set_custom_axis("1/λ", "n", "u")
    on_custom = everything_visible(session)
    assert session.undo_action is Action.CUSTOM_AXIS and session.peaks() == []
    session.set_axis(AxisUnit.NM)
    assert session.undo_action is Action.AXIS

    session.undo()
    assert everything_visible(session) == on_custom
    session.undo()
    assert everything_visible(session) == before
    session.redo()
    assert everything_visible(session) == on_custom


def test_the_same_custom_axis_again_is_no_step(session):
    session.set_custom_axis("1/λ", "n")
    session.undo()

    session.set_custom_axis("")

    assert session.redo_action is Action.CUSTOM_AXIS


# The custom axis in the exported files


def test_the_workbook_states_the_formula_and_reports_the_custom_axis_too(session, tmp_path):
    fitted_on_a_named_custom_axis(session)
    path = tmp_path / "results.xlsx"
    session.export_excel(path)
    workbook = openpyxl.load_workbook(path)
    label = "Inverse wavelength (nm⁻¹)"

    data = first_table(workbook["Data"])
    assert list(data)[:5] == [
        "Wavelength (nm)", "Energy (eV)", "Wavenumber (cm⁻¹)", label, "Absorbance (A)",
    ]
    assert data[label][-1] == 1 / 800

    peaks = first_table(workbook["Peaks"])
    assert list(peaks)[2:5] == [
        f"Center, {label}", f"Center, {label} std. error", f"Center, {label} mark",
    ]
    for row, peak in enumerate(session.peaks()):
        assert peaks[f"Center, {label}"][row] == pytest.approx(peak.center)
        assert peaks[f"FWHM, {label}"][row] == pytest.approx(peak.fwhm)
        assert peaks["Center (nm)"][row] == pytest.approx(1 / peak.center, rel=1e-11)
    assert "Area (y·nm⁻¹)" in peaks

    info = named(workbook["Info"])
    assert info["Fit axis"][0] == label
    assert info["X formula"][0] == "x = 1/λ"
    assert info["Working range, low"][1] == "nm⁻¹"
    header, *anchors = anchor_table(workbook["Info"])
    assert header == [
        "Baseline anchor", "Energy (eV)", "Wavelength (nm)", "Wavenumber (cm⁻¹)", label, "y",
    ]
    assert [row[4] for row in anchors] == pytest.approx([1 / 780, 1 / 610])
    for name in ("Peaks", "Formulas", "Info"):
        text = "\n".join(str(v) for row in sheet_rows(workbook[name]) for v in row if v)
        assert "x = 1/λ, with λ the wavelength in nm" in text, name


def test_the_figure_states_the_formula_of_a_custom_axis(session, tmp_path):
    fitted_on_a_named_custom_axis(session)

    figure = drawn(build_figure(session))

    assert_laid_out_as_in_v1(figure)
    main, residual = figure.axes
    assert residual.get_xlabel() == "Inverse wavelength (nm⁻¹)\nx = 1/λ  (λ in nm, E in eV)"
    (top,) = main.child_axes
    assert top.get_xlabel() == "Wavelength (nm)"
    ticks = [(t.get_position()[0], t.get_text()) for t in top.get_xticklabels() if t.get_text()]
    assert len(ticks) >= 4
    for position, text in ticks:
        assert float(text) == pytest.approx(1 / position, rel=1e-5)

    session.export_png(tmp_path / "figure.png")
    with Image.open(tmp_path / "figure.png") as image:  # the file's own text says it too
        assert "x = 1/λ, with λ the wavelength in nm" in image.text["Description"]


def test_a_users_words_are_never_read_as_mathematics_or_as_an_excel_formula(
    session, tmp_path
):
    session.set_custom_axis("1/λ", "=2+2 $\\broken{", "$_$")
    session.add_peak(1 / 400, 1.0)

    session.export_png(tmp_path / "figure.png")
    session.export_excel(tmp_path / "results.xlsx")

    workbook = openpyxl.load_workbook(tmp_path / "results.xlsx")
    cells = [cell for sheet in workbook for row in sheet.iter_rows() for cell in row]
    assert not [cell for cell in cells if cell.data_type == "f"]
