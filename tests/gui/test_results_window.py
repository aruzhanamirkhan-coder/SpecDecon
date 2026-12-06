"""GUI smoke tests for the results window: table, statistics and copy buttons."""

import pytest
from PySide6.QtWidgets import QApplication

from specdecon.core import (
    Basis,
    EquationKind,
    FormulaFormat,
    HeldBy,
    PeakParameter,
    PeakShape,
)
from specdecon.i18n import STRINGS, Language


@pytest.fixture
def fitted(window, choose_file, perkinelmer_file):
    """A made-up spectrum in eV, baseline subtracted, three peaks (one a Voigt) fitted."""
    choose_file(perkinelmer_file("Synthetic A 0.1 gl"))
    session = window.session
    for nm in (800.0, 600.0):
        session.add_anchor(1239.84193 / nm, 0.0)
    session.set_range(1.9, 5.6)
    session.subtract_baseline()
    keys = [session.add_peak(*apex) for apex in ((3.0, 1.2), (3.75, 0.8), (5.0, 2.4))]
    session.set_peak_shape(keys[1], PeakShape.VOIGT)
    window.refresh()
    window.action_fit.trigger()
    assert session.fit_result is not None
    return window


def test_the_window_shows_the_table_and_the_statistics_of_the_session(fitted):
    fitted.action_results.trigger()

    shown = fitted.results_window
    assert shown.isVisible()
    results = fitted.session.fit_results()
    assert shown.column_titles()[:4] == ["Peak", "Shape", "Center (eV)", "Center (nm)"]
    assert shown.column_titles()[-2:] == ["Area (y·eV)", "Area (%)"]
    assert len(shown.table_rows()) == 3
    assert shown.table_rows()[1][1] == "Voigt"
    for row, peak in zip(shown.table_rows(), results.peaks):
        assert float(row[2].split()[0]) == pytest.approx(peak.center_ev.value, abs=0.05)
    statistics = results.statistics
    for expected in (
        f"{statistics.r_squared:.5f}",
        f"{statistics.adjusted_r_squared:.5f}",
        f"{statistics.reduced_chi_squared:.4g}",
        str(statistics.point_count),
        f"{statistics.x_range[0]:.5g}–{statistics.x_range[1]:.5g}",
    ):
        assert expected in shown.statistics_text()


@pytest.mark.parametrize("format_", list(FormulaFormat))
def test_every_copy_button_puts_its_formula_on_the_clipboard(fitted, format_):
    fitted.action_results.trigger()
    formulas = fitted.session.formulas()
    equations = [*formulas.general, *formulas.peaks, formulas.total]
    assert fitted.results_window.formula_count() == len(equations)

    for index, equation in enumerate(equations):
        QApplication.clipboard().clear()
        fitted.results_window.copy_button(index, format_).click()
        assert QApplication.clipboard().text() == equation.render(format_)


def test_the_open_window_follows_the_session_and_the_language(fitted):
    fitted.action_results.trigger()
    shown = fitted.results_window
    russian = shown.statistics_text()
    headers = shown.column_titles()

    fitted.set_language(Language.EN)

    assert shown.statistics_text() != russian
    assert "Adjusted R²" in shown.statistics_text()
    assert shown.column_titles() == headers  # English in both interfaces

    fitted.session.remove_peak(fitted.session.peaks()[0].id)  # the result goes out of date
    fitted.refresh()

    assert len(shown.table_rows()) == 2  # the current peaks, as manual ones
    assert all(row[2].endswith(" §") for row in shown.table_rows())
    assert "Fit" in shown.message_text()


def test_the_marks_in_the_table_are_explained(fitted):
    first = fitted.session.peaks()[0]
    fitted.session.set_peak_lock(first.id, "fwhm", True)
    fitted.session.fit()
    fitted.set_language(Language.EN)
    fitted.refresh()
    fitted.action_results.trigger()

    shown = fitted.results_window
    assert shown.column_titles()[6] == "FWHM (eV)"
    assert shown.table_rows()[0][6].endswith(" *")  # not fitted
    assert "†" in shown.table_rows()[0][-2]  # its area takes that width as exact
    assert "†" in shown.notes_text() and "*" in shown.notes_text()
    assert "Peak 1 FWHM (locked)" in shown.notes_text()


def test_every_basis_equation_and_format_has_its_strings():
    keys = [f"results.basis.{basis.value}" for basis in Basis]
    keys += [f"results.held.{held.value}" for held in HeldBy]
    keys += [f"results.parameter.{parameter.value}" for parameter in PeakParameter]
    keys += [f"results.equation.{kind.value}" for kind in EquationKind]
    keys += [f"results.copy.{format_.value}" for format_ in FormulaFormat]

    assert [key for key in keys if key not in STRINGS] == []
