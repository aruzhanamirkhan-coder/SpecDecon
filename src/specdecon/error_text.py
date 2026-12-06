"""What to say about an error of the core, from the translation table.

The window uses the interface language; the batch summary workbook uses English. Like
i18n, this imports nothing else of SpecDecon, so that the core can use it too.
"""

from typing import TYPE_CHECKING

from specdecon.i18n import Translator

if TYPE_CHECKING:
    from specdecon.core.errors import SpecDeconError


def error_text(tr: Translator, error: "SpecDeconError") -> str:
    """The message for the error's reason, with the error's details filled in.

    For every error of the core that carries a reason: error.<group>.<reason> in the
    translation table.
    """
    return tr(f"error.{error.message_group}.{error.reason.value}", **error.details)
