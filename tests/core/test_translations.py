"""The RU/EN table that every user-interface string comes from."""

from string import Formatter

import pytest

from specdecon.core import (
    Action,
    BatchErrorReason,
    ExportErrorReason,
    FitErrorReason,
    FitWarningReason,
    FormulaErrorReason,
    InputErrorReason,
    NoteKind,
    PeakParameter,
    PeakShape,
    ProjectErrorReason,
    ReadErrorReason,
    RowStatus,
    TemplateErrorReason,
)
from specdecon.i18n import STRINGS, Language, Translator


def test_russian_is_the_default_and_english_can_be_chosen_at_runtime():
    tr = Translator()
    assert tr.language is Language.RU
    assert tr("menu.file") == "Файл"

    tr.set_language(Language.EN)

    assert tr("menu.file") == "File"


def test_placeholders_are_filled_in():
    tr = Translator(Language.EN)

    assert "92" in tr("error.read.bad_data_line", line=92)


def test_an_unknown_key_is_an_error_not_a_blank_label():
    with pytest.raises(KeyError):
        Translator()("no.such.key")


@pytest.mark.parametrize("key", sorted(STRINGS))
def test_every_string_has_both_languages_with_the_same_placeholders(key):
    russian, english = STRINGS[key]
    assert russian.strip() and english.strip()

    def placeholders(text):
        return {name for _, name, _, _ in Formatter().parse(text) if name}

    assert placeholders(russian) == placeholders(english)


@pytest.mark.parametrize("action", list(Action))
def test_every_undo_step_has_a_name_for_the_menu(action):
    assert f"history.{action.value}" in STRINGS


@pytest.mark.parametrize("reason", list(ReadErrorReason))
def test_every_read_error_has_a_message(reason):
    assert f"error.read.{reason.value}" in STRINGS


@pytest.mark.parametrize("reason", list(InputErrorReason))
def test_every_refused_input_has_a_message(reason):
    assert f"error.input.{reason.value}" in STRINGS


@pytest.mark.parametrize("reason", list(FitErrorReason))
def test_every_failed_fit_has_a_message(reason):
    assert f"error.fit.{reason.value}" in STRINGS


@pytest.mark.parametrize("reason", list(ExportErrorReason))
def test_every_failed_export_has_a_message(reason):
    assert f"error.export.{reason.value}" in STRINGS


@pytest.mark.parametrize("reason", list(ProjectErrorReason))
def test_every_project_error_has_a_message(reason):
    assert f"error.project.{reason.value}" in STRINGS


@pytest.mark.parametrize("reason", list(TemplateErrorReason))
def test_every_template_error_has_a_message(reason):
    assert f"error.template.{reason.value}" in STRINGS


@pytest.mark.parametrize(
    "key",
    [f"error.batch.{reason.value}" for reason in BatchErrorReason]
    + [f"batch.note.{kind.value}" for kind in NoteKind]
    + [f"batch.status.{status.value}" for status in RowStatus],
)
def test_everything_a_batch_row_can_say_has_a_message(key):
    assert key in STRINGS


@pytest.mark.parametrize("reason", list(FitWarningReason))
def test_every_fit_warning_has_a_short_and_a_full_message(reason):
    assert f"table.warning.{reason.value}" in STRINGS
    assert f"warning.fit.{reason.value}" in STRINGS


@pytest.mark.parametrize(
    "key",
    [f"table.shape.{shape.value}" for shape in PeakShape]
    + [f"table.{parameter.value}" for parameter in PeakParameter],
)
def test_every_shape_and_parameter_has_a_name_in_the_table(key):
    assert key in STRINGS


@pytest.mark.parametrize("reason", list(FormulaErrorReason))
def test_every_formula_error_has_a_message(reason):
    assert f"error.formula.{reason.value}" in STRINGS
