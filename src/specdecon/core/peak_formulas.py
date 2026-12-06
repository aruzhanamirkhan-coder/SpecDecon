"""The formulas of a fit, to be copied into a thesis.

There are general formulas for the shapes in use, one formula per peak with its fitted
numbers, and the sum of the peaks written out in full. Each is one equation, so that
it pastes as one equation, and exists in three formats (FormulaFormat). The variable
is the fit axis: E (eV), λ (nm), ν̃ (cm⁻¹) or, on a custom axis, x. Like all exports
they do not depend on the interface language.

Plain text is ordinary mathematics in Unicode characters, to be read as written: ·
for every product, brackets around every power of ten, so that it stays one number.

UnicodeMath is the "linear format" of Word's equation editor. In it, (a)/(b) becomes
a fraction without those brackets, U+2061 after a name makes it a function, and
〖 〗 group without being shown.

These are not the custom Y formula, which is in formula.py.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from specdecon.core.peaks import Peak, PeakShape, voigt_sigma_gamma, voigt_without_gaussian
from specdecon.core.units import AxisUnit

_DIGITS = 6  # significant digits: enough to draw the fitted curve again from a formula


class FormulaFormat(StrEnum):
    TEXT = "text"  # plain Unicode text
    LATEX = "latex"
    UNICODEMATH = "unicodemath"  # for Word's equation editor


class EquationKind(StrEnum):
    """What an equation says. The GUI names each kind in the interface language."""

    SHAPE = "shape"  # the general formula of a shape
    # What the symbols of the general Voigt formula mean:
    VOIGT_FADDEEVA = "voigt_faddeeva"
    VOIGT_SIGMA = "voigt_sigma"
    VOIGT_GAMMA = "voigt_gamma"
    VOIGT_FRACTION = "voigt_fraction"
    VOIGT_HALF_MAXIMUM = "voigt_half_maximum"  # what fixes the size of f_G and f_L
    GENERAL_SUM = "general_sum"
    PEAK = "peak"  # one peak with its numbers
    SUM = "sum"  # all of them added, with their numbers


@dataclass(frozen=True)
class Equation:
    kind: EquationKind
    text: str
    latex: str
    unicodemath: str
    shape: PeakShape | None = None  # of a SHAPE, a VOIGT_... or a PEAK
    peak_number: int | None = None  # of a PEAK
    edge_band: bool = False  # of a PEAK that is one

    def render(self, format_: FormulaFormat) -> str:
        return getattr(self, FormulaFormat(format_).value)


@dataclass(frozen=True)
class PeakFormulas:
    general: tuple[Equation, ...]  # only for the shapes in use, then the general sum
    peaks: tuple[Equation, ...]  # in the order of the peaks
    total: Equation


@dataclass(frozen=True)
class _Same:
    """One piece of an equation written in each format."""

    text: str
    latex: str
    unicodemath: str


_SUPERSCRIPTS = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
_SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def _number(value: float) -> _Same:
    written = f"{value:.{_DIGITS}g}"
    mantissa, e, exponent = written.partition("e")
    if not e:
        return _Same(written.replace("-", "−"), written, written)
    power = int(exponent)
    return _Same(
        f"({mantissa.replace('-', '−')}·10{str(power).translate(_SUPERSCRIPTS)})",
        rf"{mantissa} \times 10^{{{power}}}",
        f"({mantissa}×10^({power}))",
    )


@dataclass(frozen=True)
class _Symbols:
    """What stands for each number: the numbers themselves, or letters."""

    center: _Same
    height: _Same
    width: _Same
    sigma: _Same
    gamma: _Same


_VARIABLES = {
    AxisUnit.EV: _Same("E", "E", "E"),
    AxisUnit.NM: _Same("λ", r"\lambda", "λ"),
    AxisUnit.CM1: _Same("ν̃", r"\tilde{\nu}", "ν̃"),
    AxisUnit.CUSTOM: _Same("x", "x", "x"),  # the user's X formula
}
_GENERAL_CENTERS = {
    AxisUnit.EV: _Same("E₀", "E_{0}", "E_0 "),
    AxisUnit.NM: _Same("λ₀", r"\lambda_{0}", "λ_0 "),
    AxisUnit.CM1: _Same("ν̃₀", r"\tilde{\nu}_{0}", "ν̃_0 "),
    AxisUnit.CUSTOM: _Same("x₀", "x_{0}", "x_0 "),
}


def _gaussian(x: _Same, p: _Symbols) -> _Same:
    c, h, w = p.center, p.height, p.width
    return _Same(
        f"{h.text}·exp(−4·ln(2)·(({x.text} − {c.text})/{w.text})²)",
        rf"{h.latex} \exp\left(-4 \ln 2 \left(\frac{{{x.latex} - {c.latex}}}"
        rf"{{{w.latex}}}\right)^{{2}}\right)",
        f"{h.unicodemath} exp⁡〖(-4 ln⁡〖2〗 (({x.unicodemath}-{c.unicodemath.rstrip()})"
        f"/{w.unicodemath})^2 )〗",
    )


def _lorentzian(x: _Same, p: _Symbols) -> _Same:
    c, h, w = p.center, p.height, p.width
    return _Same(
        f"{h.text}/(1 + (2·({x.text} − {c.text})/{w.text})²)",
        rf"\frac{{{h.latex}}}{{1 + \left(\frac{{2 \left({x.latex} - {c.latex}\right)}}"
        rf"{{{w.latex}}}\right)^{{2}}}}",
        f"{h.unicodemath}/(1+((2({x.unicodemath}-{c.unicodemath.rstrip()}))"
        f"/{w.unicodemath})^2 )",
    )


def _voigt(x: _Same, p: _Symbols) -> _Same:
    """The Voigt profile through the Faddeeva function w, scaled to have height H."""
    c, h, s, g = p.center, p.height, p.sigma, p.gamma
    return _Same(
        f"{h.text}·Re(w(({x.text} − {c.text} + i·{g.text})/({s.text}·√2)))"
        f"/Re(w(i·{g.text}/({s.text}·√2)))",
        rf"{h.latex} \, \frac{{\mathrm{{Re}}\, w\left(\frac{{{x.latex} - {c.latex}"
        rf" + {g.latex} i}}{{{s.latex} \sqrt{{2}}}}\right)}}"
        rf"{{\mathrm{{Re}}\, w\left(\frac{{{g.latex} i}}{{{s.latex} \sqrt{{2}}}}\right)}}",
        f"{h.unicodemath} (Re⁡〖w(({x.unicodemath}-{c.unicodemath.rstrip()}"
        f"+{g.unicodemath}i)/({s.unicodemath}√2))〗)"
        f"/(Re⁡〖w(({g.unicodemath}i)/({s.unicodemath}√2))〗)",
    )


_RIGHT_SIDES = {
    PeakShape.GAUSSIAN: _gaussian,
    PeakShape.LORENTZIAN: _lorentzian,
    PeakShape.VOIGT: _voigt,
}


def _equation(kind: EquationKind, left: _Same, right: _Same, **about) -> Equation:
    return Equation(
        kind,
        f"{left.text} = {right.text}",
        f"{left.latex} = {right.latex}",
        f"{left.unicodemath}={right.unicodemath}",
        **about,
    )


def _function(x: _Same, number: object = None) -> _Same:
    """y(x), or y1(x) for a numbered peak."""
    if number is None:
        return _Same(f"y({x.text})", f"y({x.latex})", f"y({x.unicodemath})")
    # Unicode has subscript digits, and of the letters needed here a k.
    below = "ₖ" if number == "k" else str(number).translate(_SUBSCRIPTS)
    return _Same(
        f"y{below}({x.text})", f"y_{{{number}}}({x.latex})", f"y_{number} ({x.unicodemath})"
    )


def _voigt_definitions(x: _Same, center: _Same) -> list[Equation]:
    c = center.unicodemath.rstrip()
    definitions = [
        (
            EquationKind.VOIGT_FADDEEVA,
            _Same("w(z)", "w(z)", "w(z)"),
            _Same(
                "exp(−z²)·erfc(−i·z)",
                r"e^{-z^{2}} \, \mathrm{erfc}(-i z)",
                "e^(-z^2 ) erfc⁡〖(-iz)〗",
            ),
        ),
        (
            EquationKind.VOIGT_SIGMA,
            _Same("σ", r"\sigma", "σ"),
            _Same(
                "f_G/(2·√(2·ln(2)))",
                r"\frac{f_{G}}{2 \sqrt{2 \ln 2}}",
                "f_G/(2√(2 ln⁡〖2〗 ))",
            ),
        ),
        (
            EquationKind.VOIGT_GAMMA,
            _Same("γ", r"\gamma", "γ"),
            _Same("f_L/2", r"\frac{f_{L}}{2}", "f_L/2"),
        ),
        (
            EquationKind.VOIGT_FRACTION,
            _Same("η", r"\eta", "η"),
            _Same("f_L/(f_L + f_G)", r"\frac{f_{L}}{f_{L} + f_{G}}", "f_L/(f_L+f_G )"),
        ),
        (
            EquationKind.VOIGT_HALF_MAXIMUM,
            _Same(
                f"y({center.text} + W/2)",
                rf"y\left({center.latex} + \frac{{W}}{{2}}\right)",
                f"y({c}+W/2)",
            ),
            _Same("H/2", r"\frac{H}{2}", "H/2"),
        ),
    ]
    return [
        _equation(kind, left, right, shape=PeakShape.VOIGT) for kind, left, right in definitions
    ]


def _general(shapes: set[PeakShape], unit: AxisUnit) -> tuple[Equation, ...]:
    x, center = _VARIABLES[unit], _GENERAL_CENTERS[unit]
    letters = _Symbols(
        center=center,
        height=_Same("H", "H", "H"),
        width=_Same("W", "W", "W"),
        sigma=_Same("σ", r"\sigma", "σ"),
        gamma=_Same("γ", r"\gamma", "γ"),
    )
    equations = [
        _equation(EquationKind.SHAPE, _function(x), _RIGHT_SIDES[shape](x, letters), shape=shape)
        for shape in PeakShape
        if shape in shapes
    ]
    if PeakShape.VOIGT in shapes:
        equations += _voigt_definitions(x, center)
    each = _function(x, "k")
    total = _Same(
        f"∑ {each.text}, k = 1 … N",
        rf"\sum_{{k=1}}^{{N}} {each.latex}",
        f"∑_(k=1)^N▒〖{each.unicodemath}〗",
    )
    equations.append(_equation(EquationKind.GENERAL_SUM, _function(x), total))
    return tuple(equations)


def _peak_right_side(peak: Peak, x: _Same) -> _Same:
    shape = peak.shape
    sigma = gamma = 0.0
    if shape is PeakShape.VOIGT:
        sigma, gamma = voigt_sigma_gamma(peak.fwhm, peak.lorentzian_fraction)
        # With sigma = 0 the Faddeeva form divides by zero; the curve is a Lorentzian.
        if voigt_without_gaussian(peak.fwhm, peak.lorentzian_fraction):
            shape = PeakShape.LORENTZIAN
    numbers = _Symbols(
        *(_number(value) for value in (peak.center, peak.height, peak.fwhm, sigma, gamma))
    )
    return _RIGHT_SIDES[shape](x, numbers)


def build_formulas(peaks: Sequence[Peak], unit: AxisUnit) -> PeakFormulas:
    """unit is the fit axis, on which the peaks' centers and widths are."""
    x = _VARIABLES[unit]
    right_sides = [_peak_right_side(peak, x) for peak in peaks]
    each = tuple(
        _equation(
            EquationKind.PEAK,
            _function(x, number),
            right,
            shape=peak.shape,
            peak_number=number,
            edge_band=peak.edge is not None,
        )
        for number, (peak, right) in enumerate(zip(peaks, right_sides), start=1)
    )
    total = _Same(
        " + ".join(right.text for right in right_sides),
        " + ".join(right.latex for right in right_sides),
        "+".join(right.unicodemath for right in right_sides),
    )
    return PeakFormulas(
        _general({peak.shape for peak in peaks}, unit),
        each,
        _equation(EquationKind.SUM, _function(x), total),
    )
