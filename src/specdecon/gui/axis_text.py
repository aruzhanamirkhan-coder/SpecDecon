"""How the window names the unit of an axis, in the interface language."""

from specdecon.core import AxisUnit, FitAxis
from specdecon.core.labels import axis_symbol
from specdecon.i18n import Translator


def unit_text(tr: Translator, unit: AxisUnit | FitAxis) -> str:
    """ "эВ" or "eV" and so on; for a custom axis the unit the user gave it, or "x"."""
    if isinstance(unit, FitAxis):
        if unit.is_custom:
            return axis_symbol(unit)
        unit = unit.unit
    return tr(f"unit.{unit.value}")
