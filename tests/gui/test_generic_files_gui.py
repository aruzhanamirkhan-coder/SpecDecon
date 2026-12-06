"""GUI smoke tests for two-column text and Excel files: opening them from the window."""

import re
from pathlib import Path

import openpyxl
import pytest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from specdecon.core import AxisUnit, ReadErrorReason
from specdecon.core.spectrum import EXCEL_SUFFIX, TEXT_SUFFIXES
from specdecon.i18n import STRINGS, Language

SPECTRUM = "Synthetic A 0.1 gl"


def write(tmp_path, content: str, name="spectrum.csv"):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def points(count=11, start=350, row="{x},0.{x}"):
    return "".join(row.format(x=x) + "\n" for x in range(start, start + count))


def energies():
    return "".join(f"{1.5 + index * 0.2:.2f},0.{index + 10}\n" for index in range(21))


def workbook(tmp_path, rows, name="spectrum.xlsx", sheets=1):
    book = openpyxl.Workbook()
    book.active.title = "Data"
    for row in rows:
        book.active.append(row)
    for number in range(2, sheets + 1):
        book.create_sheet(f"extra {number}")
    path = tmp_path / name
    book.save(path)
    return path


@pytest.fixture
def unit_question(monkeypatch):
    """Answer the question about the unit of x by the key of the button to press.

    Returns the texts of the questions asked.
    """
    asked = []

    def answer(key):
        def press(box):
            asked.append(box.text())
            labels = STRINGS[key]
            next(button for button in box.buttons() if button.text() in labels).click()

        monkeypatch.setattr(QMessageBox, "exec", press)
        return asked

    return answer


@pytest.fixture
def no_question(unit_question, monkeypatch):
    asked = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: asked.append(box.text()))
    yield
    assert asked == []


def test_opening_a_csv_file_plots_it_and_shows_only_its_names(
    window, choose_file, tmp_path, no_question
):
    choose_file(write(tmp_path, points(), "образец 1.csv"))

    x, y = window.plot.curve_data()
    assert len(x) == len(y) == 11
    info = window.info_panel
    assert info.value_text("sample_name") == "образец 1"
    assert info.value_text("file_name") == "образец 1.csv"
    assert info.value_text("points") == "11"
    for row in ("measured_at", "analyst", "instrument", "instrument_serial", "software"):
        assert info.value_text(row) == "—", row
    assert info.value_text("lamp_change") == "—"
    assert not info.is_row_shown("sheet")
    assert "образец 1" in window.windowTitle()


def test_a_workbook_with_several_sheets_says_which_was_read(
    window, choose_file, perkinelmer_file, tmp_path
):
    rows = [[350 + number, number / 100] for number in range(20)]
    choose_file(workbook(tmp_path, rows, sheets=3))

    assert window.info_panel.is_row_shown("sheet")
    assert window.info_panel.value_text("sheet") == "«Data» — первый из 3; остальные не читаются"
    window.set_language(Language.EN)
    assert window.info_panel.value_text("sheet") == "“Data”: the first of 3; the others are not read"
    # The row goes again with a file it says nothing about.
    window.may_discard_work = lambda: True
    choose_file(perkinelmer_file(SPECTRUM))
    assert not window.info_panel.is_row_shown("sheet")


@pytest.mark.parametrize(
    ("button", "first_energy"), [("dialog.x_unit.ev", 5.5), ("dialog.x_unit.nm", None)]
)
def test_values_like_energies_bring_up_one_question(
    window, choose_file, tmp_path, unit_question, button, first_energy
):
    asked = unit_question(button)

    choose_file(write(tmp_path, energies()))

    assert len(asked) == 1
    assert "1.5" in asked[0] and "5.5" in asked[0] and "spectrum.csv" in asked[0]
    wavelength = window.session.spectrum.wavelength_nm
    if first_energy is None:
        assert wavelength[0] == 1.5
    else:
        assert wavelength[0] == pytest.approx(1239.84193 / first_energy)
    assert window.session.axis is AxisUnit.EV
    assert len(window.plot.curve_data()[0]) == 21


def test_cancelling_the_question_keeps_the_work(
    window, choose_file, perkinelmer_file, tmp_path, unit_question, warnings_shown
):
    choose_file(perkinelmer_file(SPECTRUM))
    unit_question("dialog.x_unit.cancel")

    choose_file(write(tmp_path, energies()))

    assert window.info_panel.value_text("sample_name") == SPECTRUM
    assert len(window.plot.curve_data()[0]) == 601
    assert warnings_shown == []


def test_the_question_has_no_answer_by_default(window, choose_file, tmp_path, monkeypatch):
    """Pressing Enter or Escape must not choose a unit."""
    seen = []

    def look(box):
        seen.append((box.defaultButton().text(), box.escapeButton().text()))
        box.escapeButton().click()

    monkeypatch.setattr(QMessageBox, "exec", look)

    choose_file(write(tmp_path, energies()))

    cancel = STRINGS["dialog.x_unit.cancel"][0]
    assert seen == [(cancel, cancel)]
    assert window.session.spectrum is None


# One file for every way in which a text or Excel file can be refused.
BROKEN = {
    ReadErrorReason.NO_NUMERIC_DATA: ("a.txt", "nothing here"),
    ReadErrorReason.ONE_COLUMN: ("a.txt", points(row="{x}")),
    ReadErrorReason.TOO_MANY_COLUMNS: ("a.txt", points(row="{x} 0.1 0.2")),
    ReadErrorReason.BAD_ROW: ("a.csv", points() + "400,abc\n"),
    ReadErrorReason.AMBIGUOUS_COMMA: ("a.csv", points(row="{x},5")),
    ReadErrorReason.MIXED_DECIMAL_MARKS: ("a.txt", points(row="{x}.0 0.5") + "400,5 0.5\n"),
    ReadErrorReason.X_NOT_POSITIVE: ("a.csv", points(start=0, row="{x}.0,0.5")),
    ReadErrorReason.X_DUPLICATED: ("a.csv", points() + "360,0.5\n"),
    ReadErrorReason.X_NOT_MONOTONIC: ("a.csv", points() + "100,0.5\n"),
    ReadErrorReason.TOO_FEW_POINTS: ("a.csv", points(3)),
    ReadErrorReason.NOT_XLSX: ("a.xlsx", "not a workbook"),
    ReadErrorReason.BAD_CELL: [[350 + n, 0.5] for n in range(11)] + [[400, "x"]],
    ReadErrorReason.NUMBER_AS_TEXT: [["350", "0.5"]],
    ReadErrorReason.FORMULA_NOT_CALCULATED: [[350, "=1/2"]],
}


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("reason", list(BROKEN), ids=str)
def test_every_refusal_is_explained_and_the_work_stays(
    window, choose_file, perkinelmer_file, tmp_path, warnings_shown, no_question, reason, language
):
    choose_file(perkinelmer_file(SPECTRUM))
    window.set_language(language)
    session = window.session
    session.add_peak(3.0, 0.5)
    window.refresh()
    window.may_discard_work = lambda: True  # the question about the peak is not the point
    before = session.project_data()
    if isinstance(BROKEN[reason], list):
        path = workbook(tmp_path, BROKEN[reason], "broken.xlsx")
    else:
        path = write(tmp_path, BROKEN[reason][1], BROKEN[reason][0])

    choose_file(path)

    ((_, text),) = warnings_shown
    message = STRINGS[f"error.read.{reason.value}"][0 if language is Language.RU else 1]
    assert path.name in text
    # The message of this reason, with its details filled in.
    assert not re.search(r"\{\w+\}", text), text
    assert re.search(
        ".*?".join(map(re.escape, re.split(r"\{\w+\}", message))), text, re.DOTALL
    ), text
    assert session.project_data() == before and session.undo_action is not None
    assert len(window.plot.curve_data()[0]) == 601


@pytest.mark.parametrize("language", [0, 1], ids=["ru", "en"])
def test_the_open_dialog_offers_all_supported_perkinelmer_text_and_excel(
    window, monkeypatch, language
):
    offered = []
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda parent, title, folder, filters: offered.append(filters) or ("", ""),
    )
    window.set_language(list(Language)[language])

    window.action_open.trigger()

    everything, perkinelmer, text, excel = offered[0].split(";;")
    # Real PerkinElmer exports often have no extension, so nothing may be left out here.
    assert everything.endswith("(*)")
    assert "PerkinElmer" in perkinelmer
    assert re.findall(r"\*(\.\w+)", text) == list(TEXT_SUFFIXES)
    assert re.findall(r"\*(\.\w+)", excel) == [EXCEL_SUFFIX]


def test_a_csv_file_is_saved_as_a_project_and_exported_under_its_name(
    window, choose_file, tmp_path, monkeypatch, no_question
):
    choose_file(write(tmp_path, points(), "run 2.csv"))
    offered = []
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda parent, title, default, *a: offered.append(default) or ("", ""),
    )

    window.action_save_project.trigger()
    window.session.add_peak(float(window.session.x_values()[5]), 0.5)
    window.refresh()
    window.action_export_excel.trigger()

    assert [Path(path).name for path in offered] == [
        "run 2.specdecon",
        "run 2.xlsx",
    ]
    window.may_discard_work = lambda: True


def test_the_export_of_a_workbooks_results_is_not_offered_over_the_workbook(
    window, choose_file, tmp_path, monkeypatch, no_question
):
    source = workbook(tmp_path, [[350 + n, n / 100] for n in range(1, 21)], "run 3.xlsx")
    choose_file(source)
    offered = []
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda parent, title, default, *a: offered.append(default) or ("", ""),
    )
    window.session.add_peak(float(window.session.x_values()[5]), 0.1)
    window.refresh()

    window.action_export_excel.trigger()
    window.action_export_png.trigger()

    assert [Path(path).name for path in offered] == ["run 3 SpecDecon.xlsx", "run 3.png"]
    window.may_discard_work = lambda: True
