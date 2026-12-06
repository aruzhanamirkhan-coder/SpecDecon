"""The custom Y formula: arithmetic and math functions of A, E and λ, and nothing else."""

import builtins
import math

import numpy as np
import pytest

from specdecon.core import (
    AnalysisSession,
    AxisUnit,
    FormulaError,
    FormulaErrorReason,
    InputError,
    InputErrorReason,
)
from specdecon.core.labels import y_axis_label

# The 800 nm line of "Synthetic A 0.01 gl", and that photon's energy.
A_800 = 0.049811
E_800 = 1239.84193 / 800


@pytest.fixture
def session(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.01 gl"))
    return session


def y_at_800_nm(session):
    return session.y_values()[session.spectrum.wavelength_nm == 800.0].item()


def test_y_is_the_absorbance_by_default(session):
    assert session.y_formula == "A"
    np.testing.assert_array_equal(session.y_values(), session.spectrum.absorbance)


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("A", A_800),
        ("E", E_800),
        ("λ", 800.0),
        ("2*A + 1", 1.099622),
        ("A - 2*A", -A_800),
        ("-A", -A_800),
        ("+A", A_800),
        ("A / E", A_800 / E_800),
        ("(A*E)**2", (A_800 * E_800) ** 2),
        ("(A*E)^0.5", math.sqrt(A_800 * E_800)),
        ("-A^2", -(A_800**2)),
        ("2.303e1 * A", 23.03 * A_800),
        ("sqrt(A)", math.sqrt(A_800)),
        ("abs(-A)", A_800),
        ("exp(-A)", math.exp(-A_800)),
        ("log(A)", math.log(A_800)),
        ("ln(A)", math.log(A_800)),
        ("log10(A)", math.log10(A_800)),
        ("log2(λ)", math.log2(800)),
        ("sin(pi/2) + cos(0) + tan(0)", 2.0),
        ("asin(1) + acos(1) + atan(1)", 3 * math.pi / 4),
        ("sinh(A) + cosh(A) - tanh(A)", math.exp(A_800) - math.tanh(A_800)),
        ("10^(-A) * 100", 10 ** (-A_800) * 100),  # absorbance -> %T
        ("  A * λ / 1239.84193  ", A_800 * 800 / 1239.84193),
    ],
)
def test_arithmetic_and_math_functions_of_a_e_and_wavelength(session, formula, expected):
    session.set_y_formula(formula)

    assert y_at_800_nm(session) == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize(
    "deepest", ["-" * 198 + "A", "(" * 99 + "A" + ")" * 99, "A" + "^1" * 99]
)
def test_the_most_deeply_nested_formula_that_fits_does_not_crash(session, deepest):
    session.set_y_formula(deepest)

    assert y_at_800_nm(session) == pytest.approx(A_800)


def test_the_plot_label_says_what_y_is(session):
    assert y_axis_label(session.y_formula) == "Absorbance (A)"

    session.set_y_formula("log10(A)*E")

    assert y_axis_label(session.y_formula) == "Y = log10(A)*E"


def test_every_point_uses_its_own_values_and_the_raw_data_stays(session):
    raw = session.spectrum.absorbance.copy()
    wavelength = session.spectrum.wavelength_nm

    session.set_y_formula("A*E + λ")

    np.testing.assert_allclose(session.y_values(), raw * (1239.84193 / wavelength) + wavelength)
    np.testing.assert_array_equal(session.spectrum.absorbance, raw)


def test_e_and_wavelength_do_not_depend_on_the_chosen_axis(session):
    session.set_y_formula("E*1000 + λ")
    on_energy_axis = session.y_values()

    session.set_axis(AxisUnit.NM)

    np.testing.assert_array_equal(session.y_values(), on_energy_axis)


def test_a_formula_without_variables_gives_one_value_per_point(session):
    session.set_y_formula("2")

    np.testing.assert_array_equal(session.y_values(), np.full(601, 2.0))


@pytest.mark.parametrize("blank", ["", "   "])
def test_clearing_the_field_goes_back_to_the_absorbance(session, blank):
    session.set_y_formula("A^2")

    session.set_y_formula(blank)

    assert session.y_formula == "A"
    np.testing.assert_array_equal(session.y_values(), session.spectrum.absorbance)


def test_the_saturation_threshold_still_refers_to_the_measured_absorbance(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.5 gl"))
    session.set_saturation_threshold(9.9)

    session.set_y_formula("A/100")

    assert session.saturated_mask().sum() == 12


def test_undefined_values_become_gaps_that_a_fit_does_not_use(session):
    # A is above 0.1 only in part of the spectrum, so the logarithm exists only there.
    session.set_y_formula("log(A - 0.1)")

    defined = session.spectrum.absorbance > 0.1
    assert 0 < defined.sum() < 601
    np.testing.assert_array_equal(np.isfinite(session.y_values()), defined)
    assert np.isnan(session.y_values()[~defined]).all()
    np.testing.assert_array_equal(session.fit_mask(), defined)


def test_the_formula_is_kept_like_the_axis_when_another_file_is_opened(session, perkinelmer_file):
    session.set_y_formula("2*A")

    session.load(perkinelmer_file("Synthetic A 0.05 gl"))

    assert session.y_formula == "2*A"
    np.testing.assert_array_equal(session.y_values(), 2 * session.spectrum.absorbance)


def test_a_formula_can_be_typed_before_a_spectrum_is_open(perkinelmer_file):
    session = AnalysisSession()

    session.set_y_formula("2*A")
    session.load(perkinelmer_file("Synthetic A 0.01 gl"))

    assert y_at_800_nm(session) == pytest.approx(2 * A_800)


R = FormulaErrorReason


@pytest.mark.parametrize(
    ("formula", "reason"),
    [
        # Code, not mathematics
        ("A.real", R.NOT_ALLOWED),
        ("A.__class__.__bases__", R.NOT_ALLOWED),
        ("().__class__", R.NOT_ALLOWED),
        ("sqrt.__globals__", R.NOT_ALLOWED),
        ("sqrt(A).sum()", R.NOT_ALLOWED),
        ("np.log(A)", R.NOT_ALLOWED),
        ("import os", R.SYNTAX),
        ("from os import system", R.SYNTAX),
        ("__import__('os')", R.UNKNOWN_FUNCTION),
        ("__import__('os').system('echo hacked')", R.NOT_ALLOWED),
        ("open('/etc/passwd')", R.UNKNOWN_FUNCTION),
        ("eval('1')", R.UNKNOWN_FUNCTION),
        ("exec('x=1')", R.UNKNOWN_FUNCTION),
        ("__builtins__", R.UNKNOWN_NAME),
        ("A[0]", R.NOT_ALLOWED),
        ("[A for A in (1,)]", R.NOT_ALLOWED),
        ("(lambda: 1)()", R.NOT_ALLOWED),
        ("lambda", R.SYNTAX),
        ("x = A", R.SYNTAX),
        ("(x := A)", R.NOT_ALLOWED),
        ("A; A", R.SYNTAX),
        ("A\nA", R.SYNTAX),
        ("A # comment", R.SYNTAX),
        ("'A'", R.NOT_ALLOWED),
        ("True", R.NOT_ALLOWED),
        ("None", R.NOT_ALLOWED),
        ("2j", R.NOT_ALLOWED),
        ("A > 1", R.NOT_ALLOWED),
        ("A if A else E", R.NOT_ALLOWED),
        ("A and E", R.NOT_ALLOWED),
        ("not A", R.NOT_ALLOWED),
        ("~A", R.NOT_ALLOWED),
        ("A % 2", R.NOT_ALLOWED),
        ("A // 2", R.NOT_ALLOWED),
        ("A @ E", R.NOT_ALLOWED),
        ("A | E", R.NOT_ALLOWED),
        ("A << 2", R.NOT_ALLOWED),
        ("{A}", R.NOT_ALLOWED),
        # Mathematics written wrongly
        ("B + 1", R.UNKNOWN_NAME),
        ("a", R.UNKNOWN_NAME),
        ("e", R.UNKNOWN_NAME),
        ("sqrt", R.UNKNOWN_NAME),
        ("sqr(A)", R.UNKNOWN_FUNCTION),
        ("A(2)", R.UNKNOWN_FUNCTION),
        ("2*(A)(E)", R.UNKNOWN_FUNCTION),
        ("sqrt()", R.ARGUMENT_COUNT),
        ("log(A, 10)", R.ARGUMENT_COUNT),
        ("sqrt(x=A)", R.NOT_ALLOWED),
        ("sqrt(*A)", R.NOT_ALLOWED),
        ("2A", R.SYNTAX),
        ("A +", R.SYNTAX),
        ("(A", R.SYNTAX),
        ("2,303*A", R.COMMA),
        ("(A, E)", R.COMMA),
        ("A" + "+A" * 150, R.TOO_LONG),
        ("A\x00", R.SYNTAX),
        # Nothing to plot
        ("log(-A)", R.NO_VALUES),
        ("A/0", R.NO_VALUES),
        ("10**10**10", R.NO_VALUES),
        ("1e999", R.NO_VALUES),
        ("-" * 199 + "A.x", R.TOO_LONG),
        ("(" * 100 + "A", R.SYNTAX),
    ],
)
def test_anything_else_is_refused_and_the_previous_formula_stays(session, formula, reason):
    session.set_y_formula("2*A")

    with pytest.raises(FormulaError) as caught:
        session.set_y_formula(formula)

    assert caught.value.reason is reason
    assert session.y_formula == "2*A"
    assert y_at_800_nm(session) == pytest.approx(2 * A_800)


@pytest.mark.parametrize(
    ("formula", "details"),
    [
        ("B + 1", {"name": "B", "variables": "A, E, λ"}),
        ("sqr(A)", {"name": "sqr"}),
        ("log(A, 10)", {"name": "log"}),
        ("A + A.real", {"part": "A.real", "variables": "A, E, λ"}),
    ],
)
def test_the_error_names_the_offending_part(session, formula, details):
    with pytest.raises(FormulaError) as caught:
        session.set_y_formula(formula)

    assert caught.value.details == details


def test_python_eval_and_exec_are_never_used(session, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("the formula was executed as Python")

    monkeypatch.setattr(builtins, "eval", forbidden)
    monkeypatch.setattr(builtins, "exec", forbidden)

    session.set_y_formula("log10(A) * E^2")

    assert y_at_800_nm(session) == pytest.approx(math.log10(A_800) * E_800**2)


def test_a_peak_cannot_be_added_when_the_kept_formula_has_no_values(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.5 gl"))
    session.set_y_formula("log(A-1)")
    session.load(perkinelmer_file("Synthetic A 0.01 gl"))  # A stays below 1
    assert np.isnan(session.y_values()).all()

    for height in (-0.5, 0.0, 0.5):
        with pytest.raises(InputError) as caught:
            session.add_peak(3.0, height)
        assert caught.value.reason is InputErrorReason.NO_Y_VALUES

    assert session.peaks() == []
