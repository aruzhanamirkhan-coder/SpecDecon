"""The formulas of a fit: general, per peak and for the sum, in three formats."""

import re

import numpy as np
import pytest
from matplotlib.mathtext import MathTextParser
from scipy.special import erfc, wofz

from specdecon.core import AxisUnit, EquationKind, FormulaFormat, PeakParameter, PeakShape

ENERGY = 1239.84193 / np.arange(800.0, 199.0, -1.0)
CENTER, HEIGHT, FWHM = PeakParameter.CENTER, PeakParameter.HEIGHT, PeakParameter.FWHM
FRACTION = PeakParameter.LORENTZIAN_FRACTION
G, L, V = PeakShape.GAUSSIAN, PeakShape.LORENTZIAN, PeakShape.VOIGT
TEXT, LATEX, WORD = FormulaFormat.TEXT, FormulaFormat.LATEX, FormulaFormat.UNICODEMATH


def data():
    return (
        0.6 * np.exp(-4 * np.log(2) * ((ENERGY - 3.0) / 0.5) ** 2)
        + 0.9 * np.exp(-4 * np.log(2) * ((ENERGY - 5.0) / 0.8) ** 2)
        + np.random.default_rng(5).normal(0.0, 0.002, len(ENERGY))
    )


@pytest.fixture
def fitted(synthetic):
    """fitted(specs): peaks given as (shape, center, height, fwhm[, fraction]), all locked
    at those numbers, plus one free Gaussian so that there is something to fit."""

    def make(specs, axis=AxisUnit.EV, free=(5.0, 0.8, 0.8)):
        session = synthetic(data(), axis=axis)
        for shape, center, height, width, *fraction in specs:
            key = session.add_peak(center, 0.5)
            session.set_peak_shape(key, shape)
            values = {CENTER: center, HEIGHT: height, FWHM: width}
            if fraction:
                values[FRACTION] = fraction[0]
            for parameter, value in values.items():
                session.set_peak_value(key, parameter, value)
                session.set_peak_lock(key, parameter, True)
        session.add_peak(free[0], free[1])
        session.fit()
        return session

    return make


def as_python(text):
    """A plain-text formula's Unicode mathematics, rewritten as Python.

    Only symbols are replaced, one by one, so that brackets and the order of the
    operations are exactly those a reader sees.
    """
    # A power of ten, such as 10⁻⁵.
    text = re.sub(
        "10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)",
        lambda m: f"10**({m[1].translate(str.maketrans('⁻⁰¹²³⁴⁵⁶⁷⁸⁹', '-0123456789'))})",
        text,
    )
    text = text.replace("√(", "sqrt(").replace("√2", "sqrt(2)")
    for symbol, python in (("−", "-"), ("·", "*"), ("²", "**2"), ("₀", "0")):
        text = text.replace(symbol, python)
    return text


def right_side(equation):
    return as_python(equation.render(TEXT).partition(" = ")[2])


def evaluate(equation, x):
    """Compute the right-hand side of a plain-text formula as ordinary mathematics."""
    expression = right_side(equation).replace("λ", "x").replace("E ", "x ")
    names = {
        "x": x,
        "exp": np.exp,
        "ln": np.log,
        "sqrt": np.sqrt,
        "Re": np.real,
        "w": wofz,
        "i": 1j,
    }
    return eval(expression, {"__builtins__": {}}, names)


def kinds(equations):
    return [(equation.kind, equation.shape) for equation in equations]


def test_there_are_no_formulas_without_peaks(synthetic):
    session = synthetic(data())
    assert session.formulas() is None


@pytest.mark.parametrize(
    ("axis", "specs", "free"),
    [
        (
            AxisUnit.EV,
            [(G, 3.0, 0.6, 0.5), (L, 3.7123456, 0.35, 0.4), (V, 2.4, 0.2, 0.6, 0.37)],
            (5.0, 0.8, 0.8),
        ),
        (AxisUnit.EV, [(V, 3.0, 0.6, 0.5, 0.0), (V, 3.9, 0.3, 0.7, 1.0)], (5.0, 0.8, 0.8)),
        (
            AxisUnit.NM,
            [(G, 301.25, 0.5, 40.0), (L, 420.5, 0.8, 70.0), (V, 512.125, 0.00001234, 55.5, 0.6)],
            (250.0, 0.8, 30.0),
        ),
    ],
)
def test_each_formula_with_numbers_draws_the_fitted_curve(fitted, axis, specs, free):
    session = fitted(specs, axis, free)
    x = session.x_values()

    formulas = session.formulas()

    peaks = session.peaks()
    assert [equation.peak_number for equation in formulas.peaks] == list(range(1, len(peaks) + 1))
    for equation, peak in zip(formulas.peaks, peaks):
        # Six significant digits in the formula: the curve agrees to a few in 10^4.
        np.testing.assert_allclose(evaluate(equation, x), peak.values(x), atol=3e-4 * peak.height)
    np.testing.assert_allclose(evaluate(formulas.total, x), session.model_values(), atol=3e-4)


def test_the_general_formulas_are_those_of_the_shapes_in_use(fitted):
    gaussians_only = fitted([(G, 3.0, 0.6, 0.5)]).formulas()
    assert kinds(gaussians_only.general) == [
        (EquationKind.SHAPE, G),
        (EquationKind.GENERAL_SUM, None),
    ]

    mixed = fitted([(L, 3.0, 0.6, 0.5), (V, 3.8, 0.3, 0.5, 0.4)]).formulas()
    assert kinds(mixed.general) == [
        (EquationKind.SHAPE, G),  # the free peak
        (EquationKind.SHAPE, L),
        (EquationKind.SHAPE, V),
        (EquationKind.VOIGT_FADDEEVA, V),
        (EquationKind.VOIGT_SIGMA, V),
        (EquationKind.VOIGT_GAMMA, V),
        (EquationKind.VOIGT_FRACTION, V),
        (EquationKind.VOIGT_HALF_MAXIMUM, V),
        (EquationKind.GENERAL_SUM, None),
    ]


def test_the_general_voigt_with_its_definitions_is_the_voigt_the_program_draws(fitted):
    """Follow the stated definitions from f_G and f_L alone, and compare with a convolution."""
    session = fitted([(V, 3.0, 0.6, 0.5, 0.4)])
    general = {e.kind: e for e in session.formulas().general if e.shape is V}
    f_g, f_l = 0.6, 0.4
    sigma = eval(
        right_side(general[EquationKind.VOIGT_SIGMA]),
        {"f_G": f_g, "sqrt": np.sqrt, "ln": np.log},
    )
    gamma = eval(right_side(general[EquationKind.VOIGT_GAMMA]), {"f_L": f_l})

    def faddeeva(z):
        expression = right_side(general[EquationKind.VOIGT_FADDEEVA])
        return eval(expression, {"z": z, "i": 1j, "exp": np.exp, "erfc": erfc})

    # A real convolution of a unit-area Gaussian and Lorentzian, summed on a fine grid.
    step = 2e-4
    t = np.arange(-8, 8, step)
    gauss = np.exp(-(t**2) / (2 * sigma**2)) / (sigma * np.sqrt(2 * np.pi))

    def convolution(offset):
        return np.sum(gauss * gamma / np.pi / ((offset - t) ** 2 + gamma**2)) * step

    offsets = np.array([0.0, 0.2, 0.5, 1.3])
    profile = eval(
        right_side(general[EquationKind.SHAPE]),
        {
            "H": 2.0,
            "E": offsets,
            "E0": 0.0,
            "σ": sigma,
            "γ": gamma,
            "i": 1j,
            "sqrt": np.sqrt,
            "Re": np.real,
            "w": faddeeva,
        },
    )
    expected = [2.0 * convolution(o) / convolution(0.0) for o in offsets]
    np.testing.assert_allclose(profile, expected, rtol=1e-5)


# The three formats, written out by hand for known peaks


def test_a_gaussian_and_a_lorentzian_in_all_three_formats(fitted):
    formulas = fitted([(G, 3.0, 0.6, 0.5), (L, 3.7123456, 0.35, 0.4)]).formulas()
    gaussian, lorentzian = formulas.peaks[:2]

    assert gaussian.render(TEXT) == "y₁(E) = 0.6·exp(−4·ln(2)·((E − 3)/0.5)²)"
    assert gaussian.render(LATEX) == (
        r"y_{1}(E) = 0.6 \exp\left(-4 \ln 2 \left(\frac{E - 3}{0.5}\right)^{2}\right)"
    )
    assert gaussian.render(WORD) == "y_1 (E)=0.6 exp⁡〖(-4 ln⁡〖2〗 ((E-3)/0.5)^2 )〗"
    assert lorentzian.render(TEXT) == "y₂(E) = 0.35/(1 + (2·(E − 3.71235)/0.4)²)"
    assert lorentzian.render(LATEX) == (
        r"y_{2}(E) = \frac{0.35}{1 + \left(\frac{2 \left(E - 3.71235\right)}{0.4}\right)^{2}}"
    )
    assert lorentzian.render(WORD) == "y_2 (E)=0.35/(1+((2(E-3.71235))/0.4)^2 )"


def test_the_general_formulas_are_plain_unicode_text(fitted):
    general = fitted([(V, 3.0, 0.6, 0.5, 0.4)]).formulas().general

    assert [equation.render(TEXT) for equation in general if equation.shape is not G] == [
        "y(E) = H·Re(w((E − E₀ + i·γ)/(σ·√2)))/Re(w(i·γ/(σ·√2)))",
        "w(z) = exp(−z²)·erfc(−i·z)",
        "σ = f_G/(2·√(2·ln(2)))",
        "γ = f_L/2",
        "η = f_L/(f_L + f_G)",
        "y(E₀ + W/2) = H/2",
        "y(E) = ∑ yₖ(E), k = 1 … N",
    ]


def test_a_voigt_is_written_with_the_faddeeva_function_and_its_sigma_and_gamma(fitted):
    session = fitted([(V, 3.0, 0.6, 0.5, 0.0)])
    voigt = session.formulas().peaks[0]
    # A pure Gaussian: gamma = 0 and sigma = 0.5 / (2 sqrt(2 ln 2)) = 0.212330...

    assert voigt.render(TEXT) == (
        "y₁(E) = 0.6·Re(w((E − 3 + i·0)/(0.21233·√2)))/Re(w(i·0/(0.21233·√2)))"
    )
    assert voigt.render(LATEX) == (
        r"y_{1}(E) = 0.6 \, \frac{\mathrm{Re}\, w\left(\frac{E - 3 + 0 i}{0.21233 \sqrt{2}}"
        r"\right)}{\mathrm{Re}\, w\left(\frac{0 i}{0.21233 \sqrt{2}}\right)}"
    )
    assert voigt.render(WORD) == (
        "y_1 (E)=0.6 (Re⁡〖w((E-3+0i)/(0.21233√2))〗)/(Re⁡〖w((0i)/(0.21233√2))〗)"
    )


def test_a_voigt_without_a_gaussian_part_is_written_as_the_lorentzian_it_is(fitted):
    voigt = fitted([(V, 3.0, 0.6, 0.5, 1.0)]).formulas().peaks[0]

    assert voigt.shape is V
    assert voigt.render(TEXT) == "y₁(E) = 0.6/(1 + (2·(E − 3)/0.5)²)"


def test_the_sum_writes_out_every_peak_with_its_numbers(fitted):
    formulas = fitted([(G, 3.0, 0.6, 0.5), (L, 3.7, 0.35, 0.4)]).formulas()

    for format_ in (TEXT, LATEX, WORD):
        right_sides = [e.render(format_).partition("=")[2].strip() for e in formulas.peaks]
        total = formulas.total.render(format_)
        assert total.partition("=")[2].strip() == (" + " if format_ is not WORD else "+").join(
            right_sides
        )
    assert formulas.total.render(TEXT).startswith("y(E) = ")


def test_a_two_digit_peak_number_is_written_entirely_below_the_line(fitted):
    formulas = fitted([(G, 2.0 + 0.25 * i, 0.1, 0.2) for i in range(9)]).formulas()

    assert formulas.peaks[9].render(TEXT).startswith("y₁₀(E) = ")


def test_very_small_numbers_are_written_as_powers_of_ten(fitted):
    peak = fitted([(G, 3.0, 0.0000123, 0.5)]).formulas().peaks[0]

    # In brackets, so that it stays one number wherever it stands, a divisor included.
    assert "(1.23·10⁻⁵)·exp" in peak.render(TEXT)
    assert r"1.23 \times 10^{-5} \exp" in peak.render(LATEX)
    assert "(1.23×10^(-5)) exp" in peak.render(WORD)


def test_on_the_wavelength_axis_the_variable_is_lambda(fitted):
    formulas = fitted([(G, 300.0, 0.5, 40.0)], AxisUnit.NM, (420.0, 0.8, 70.0)).formulas()
    peak = formulas.peaks[0]

    assert peak.render(TEXT) == "y₁(λ) = 0.5·exp(−4·ln(2)·((λ − 300)/40)²)"
    assert peak.render(LATEX).startswith(r"y_{1}(\lambda) = ")
    assert r"\lambda - 300" in peak.render(LATEX)
    assert peak.render(WORD).startswith("y_1 (λ)=")
    assert formulas.general[0].render(TEXT) == "y(λ) = H·exp(−4·ln(2)·((λ − λ₀)/W)²)"


def every_equation(formulas):
    return [*formulas.general, *formulas.peaks, formulas.total]


@pytest.mark.parametrize("axis", [AxisUnit.EV, AxisUnit.NM])
def test_every_latex_formula_is_accepted_by_a_latex_maths_parser(fitted, axis):
    specs = {
        AxisUnit.EV: [(L, 3.0, 0.6, 0.5), (V, 3.7, 0.0000123, 0.4, 0.4)],
        AxisUnit.NM: [(L, 300.0, 0.5, 40.0), (V, 420.0, 0.8, 70.0, 0.4)],
    }[axis]
    free = {AxisUnit.EV: (5.0, 0.8, 0.8), AxisUnit.NM: (250.0, 0.8, 30.0)}[axis]
    parser = MathTextParser("path")  # matplotlib's own, independent of this program

    for equation in every_equation(fitted(specs, axis, free).formulas()):
        latex = equation.render(LATEX)
        parser.parse(f"${latex}$")  # raises ValueError on anything it cannot read


def test_the_brackets_of_every_word_formula_are_balanced(fitted):
    """Not a check of how Word draws them: that needs Word itself."""
    session = fitted([(L, 3.0, 0.6, 0.5), (V, 3.7, 0.0000123, 0.4, 0.4)])

    for equation in every_equation(session.formulas()):
        text = equation.render(WORD)
        assert "\n" not in text and "\\" not in text
        brackets = re.sub(r"[^()〖〗]", "", text)
        while "()" in brackets or "〖〗" in brackets:
            brackets = brackets.replace("()", "").replace("〖〗", "")
        assert brackets == "", text
