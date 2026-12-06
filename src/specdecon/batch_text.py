"""What a row of a batch summary says: its status and its notes.

The window uses the interface language, the summary workbook English. Like i18n and
error_text, this imports nothing of the core, so that the core can use it.
"""

from typing import TYPE_CHECKING

from specdecon.error_text import error_text
from specdecon.i18n import Translator

if TYPE_CHECKING:
    from specdecon.core.errors import SpecDeconError
    from specdecon.core.summary import Note, SummaryRow

# The errors whose own messages do not say which part of a batch's work failed.
_FAILED_STEPS = ("read", "template", "fit")


def status_text(tr: Translator, row: "SummaryRow") -> str:
    """"fitted", "manual", or "failed: …" with the reason."""
    if row.error is None:
        return tr(f"batch.status.{row.status.value}")
    return tr("batch.status.failed", reason=failure_text(tr, row.error))


def failure_text(tr: Translator, error: "SpecDeconError") -> str:
    reason = error_text(tr, error)
    if error.message_group in _FAILED_STEPS:
        return tr(f"batch.failure.{error.message_group}", reason=reason)
    return reason


def note_text(tr: Translator, note: "Note") -> str:
    details = dict(note.details)
    if note.error is not None:
        details["reason"] = error_text(tr, note.error)
    return tr(f"batch.note.{note.kind.value}", **details)


def notes_text(tr: Translator, row: "SummaryRow") -> str:
    """All the row's notes, one after another. "" without any."""
    return " ".join(note_text(tr, note) for note in row.notes)
