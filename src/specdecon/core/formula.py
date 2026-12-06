"""The user's formulas: a small arithmetic language over a few variables.

The Y formula is of A, E and λ; the X formula (custom_axis.py) of E and λ.

Formulas are never run as Python. Python's parser turns the text into a syntax
tree, which does not execute anything, and only the kinds of node listed here are
turned into NumPy operations. Every other kind of node is refused, so there is no
way to reach attributes, imports, built-in functions or any other object.
"""

import ast
import warnings
from collections.abc import Callable

import numpy as np

from specdecon.core.errors import FormulaError, FormulaErrorReason

DEFAULT_FORMULA = "A"
MAX_LENGTH = 200
"""Far longer than a real formula; it also bounds how deeply a formula can nest."""

VARIABLES = ("A", "E", "λ")
"""Measured absorbance, photon energy in eV, wavelength in nm."""

# "e" is left out on purpose: it is too easy to confuse with the energy E.
_CONSTANTS = {"pi": np.float64(np.pi)}

_FUNCTIONS: dict[str, np.ufunc] = {
    "abs": np.absolute,
    "sqrt": np.sqrt,
    "exp": np.exp,
    "log": np.log,  # natural, as in Origin
    "ln": np.log,
    "log10": np.log10,
    "log2": np.log2,
    "sin": np.sin,
    "cos": np.cos,
    "tan": np.tan,
    "asin": np.arcsin,
    "acos": np.arccos,
    "atan": np.arctan,
    "sinh": np.sinh,
    "cosh": np.cosh,
    "tanh": np.tanh,
}

_BINARY = {
    ast.Add: np.add,
    ast.Sub: np.subtract,
    ast.Mult: np.multiply,
    ast.Div: np.divide,
    ast.Pow: np.power,
}
_UNARY = {ast.UAdd: np.positive, ast.USub: np.negative}

_Node = Callable[[dict], object]


class Formula:
    """A checked formula. Creating one raises FormulaError for anything not allowed."""

    def __init__(self, text: str, variables: tuple[str, ...] = VARIABLES) -> None:
        self.variables = variables
        self.text = text.strip() or DEFAULT_FORMULA
        if len(self.text) > MAX_LENGTH:
            raise FormulaError(FormulaErrorReason.TOO_LONG, limit=MAX_LENGTH)
        # "^" means "to the power of" here, as in Origin and Excel.
        source = self.text.replace("^", "**")
        self._root = _build(_parse(source), source, variables)

    def evaluate(self, *values: np.ndarray) -> np.ndarray:
        """One value per point; one array for each of the variables, in their order.

        Where the formula is undefined (log of -1, 1/0) the result is NaN.
        """
        variables = dict(zip(self.variables, values, strict=True))
        shape = values[0].shape
        with np.errstate(all="ignore"):
            result = np.asarray(self._root(variables), dtype=float)
        if result.shape != shape:  # no variables in the formula
            result = np.full(shape, result)
        finite = np.isfinite(result)
        return result if finite.all() else np.where(finite, result, np.nan)


def _parse(source: str) -> ast.expr:
    # The parser would silently drop a comment, hiding part of what was typed.
    if "#" not in source:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return ast.parse(source, mode="eval").body
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            pass
    raise FormulaError(FormulaErrorReason.SYNTAX)


def _build(node: ast.expr, source: str, allowed: tuple[str, ...]) -> _Node:
    """Turn an allowed node into a function of the variables; refuse everything else."""
    match node:
        # type() rather than isinstance(): True and False are ints to Python.
        case ast.Constant(value=value) if type(value) in (int, float):
            number = np.float64(value)  # floats, so 10**10**10 overflows instead of hanging
            return lambda variables: number
        case ast.Name(id=name) if name in allowed:
            return lambda variables: variables[name]
        case ast.Name(id=name) if name in _CONSTANTS:
            constant = _CONSTANTS[name]
            return lambda variables: constant
        case ast.Name(id=name):
            raise FormulaError(
                FormulaErrorReason.UNKNOWN_NAME, name=name, variables=", ".join(allowed)
            )
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _BINARY:
            operation = _BINARY[type(op)]
            first, second = _build(left, source, allowed), _build(right, source, allowed)
            return lambda variables: operation(first(variables), second(variables))
        case ast.UnaryOp(op=op, operand=operand) if type(op) in _UNARY:
            operation = _UNARY[type(op)]
            inner = _build(operand, source, allowed)
            return lambda variables: operation(inner(variables))
        case ast.Call(func=ast.Name(id=name), args=args, keywords=[]):
            if name not in _FUNCTIONS:
                raise FormulaError(FormulaErrorReason.UNKNOWN_FUNCTION, name=name)
            if len(args) != 1:
                raise FormulaError(FormulaErrorReason.ARGUMENT_COUNT, name=name)
            function = _FUNCTIONS[name]
            argument = _build(args[0], source, allowed)
            return lambda variables: function(argument(variables))
        case ast.Tuple():
            # Usually a decimal comma: "2,303*A".
            raise FormulaError(FormulaErrorReason.COMMA)
    part = ast.get_source_segment(source, node) or source
    raise FormulaError(FormulaErrorReason.NOT_ALLOWED, part=part, variables=", ".join(allowed))
