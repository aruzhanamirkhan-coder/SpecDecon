"""GUI smoke tests for templates: the File menu, the question and the messages."""

import json

import pytest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from specdecon.core import AnalysisSession
from specdecon.i18n import STRINGS, Language

SPECTRUM = "Synthetic A 0.05 gl"
SOURCE = "Synthetic A 0.02 gl"
RU, EN = 0, 1


@pytest.fixture
def boxes(monkeypatch):
    """Every message box: a question is answered with the button of answer[0] (a
    translation key), the others are only recorded. An unexpected question fails."""

    class Boxes:
        questions = []  # (text, the button texts, the default button's text)
        warnings = []
        information = []
        answer = None

    Boxes.questions, Boxes.warnings, Boxes.information = [], [], []

    def press(box):
        assert Boxes.answer is not None, f"unexpected question: {box.text()}"
        texts = [button.text() for button in box.buttons()]
        Boxes.questions.append((box.text(), texts, box.defaultButton().text()))
        next(b for b in box.buttons() if b.text() in STRINGS[Boxes.answer]).click()

    monkeypatch.setattr(QMessageBox, "exec", press)
    for kind, found in (("warning", Boxes.warnings), ("information", Boxes.information)):
        monkeypatch.setattr(
            QMessageBox, kind,
            lambda parent, title, text, *a, found=found, **k: found.append((title, text)),
        )
    return Boxes


@pytest.fixture
def loaded(window, choose_file, perkinelmer_file):
    window.set_language(Language.EN)
    choose_file(perkinelmer_file(SPECTRUM))
    return window


@pytest.fixture
def choose_template(monkeypatch, window):
    """Use File → Apply template… and pick a file in the dialog."""

    def choose(path):
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
        window.action_apply_template.trigger()

    return choose


def template_of(perkinelmer_file, path, anchors=(2.4, 3.2, 4.4), name=SOURCE):
    """A template made without the window."""
    session = AnalysisSession()
    session.load(perkinelmer_file(name))
    for energy in anchors:
        session.add_anchor(energy, 0.0)
    if anchors:
        session.subtract_baseline()
    session.add_peak(2.9, 0.2)
    session.add_peak(3.6, 0.1)
    session.save_template(path)
    return path


def own_work(window):
    session = window.session
    for energy in (2.5, 4.2):
        session.add_anchor(energy, 0.0)
    session.subtract_baseline()
    session.add_peak(3.0, 0.4)
    window.refresh()


def test_the_file_menu_offers_templates_in_both_languages(window, choose_file, perkinelmer_file):
    actions = window.file_menu.actions()
    assert window.action_save_template in actions and window.action_apply_template in actions
    assert window.action_save_template.text() == "Сохранить шаблон…"
    assert window.action_apply_template.text() == "Применить шаблон…"
    window.set_language(Language.EN)
    assert window.action_save_template.text() == "Save template…"
    assert window.action_apply_template.text() == "Apply template…"

    assert not window.action_apply_template.isEnabled()
    assert not window.action_save_template.isEnabled()
    choose_file(perkinelmer_file(SPECTRUM))
    assert window.action_apply_template.isEnabled()
    assert not window.action_save_template.isEnabled()  # no peaks yet
    window.session.add_peak(3.0, 0.4)
    window.refresh()
    assert window.action_save_template.isEnabled()


def test_save_template_asks_for_a_name_and_says_what_was_saved(
    loaded, boxes, monkeypatch, tmp_path
):
    own_work(loaded)
    offered = []

    def dialog(parent, title, default, filter_, *args, **kwargs):
        offered.append((title, default, filter_))
        return str(tmp_path / "my way"), filter_

    monkeypatch.setattr(QFileDialog, "getSaveFileName", dialog)

    loaded.action_save_template.trigger()

    title, default, filter_ = offered[0]
    assert title == "Save template" and "*.specdecon-template" in filter_
    assert default.endswith(".specdecon-template")
    path = tmp_path / "my way.specdecon-template"  # the ending is added
    assert json.loads(path.read_text(encoding="utf-8"))["format"] == "SpecDecon template"
    assert str(path) in boxes.information[0][1]
    assert not boxes.warnings


def test_apply_template_offers_baseline_and_peaks_first(
    loaded, boxes, choose_template, perkinelmer_file, tmp_path
):
    own_work(loaded)
    boxes.answer = "template.baseline_and_peaks"

    choose_template(template_of(perkinelmer_file, tmp_path / "a.specdecon-template"))

    text, buttons, default = boxes.questions[0]
    assert "a.specdecon-template" in text
    assert set(buttons) == {"Baseline and peaks", "Peaks only, keep my baseline", "Cancel"}
    assert default == "Baseline and peaks"
    session = loaded.session
    assert [a.x for a in session.anchors()] == pytest.approx([2.4, 3.2, 4.4])
    assert [p.center for p in session.peaks()] == [2.9, 3.6]
    assert session.subtraction is not None
    # The window shows it: the curves and the table follow, and Undo names the step.
    assert len(loaded.plot.peak_curve_data()) == 2
    assert loaded.action_undo.text() == "Undo Apply template"
    assert not boxes.warnings and not boxes.information

    loaded.action_undo.trigger()
    assert [p.center for p in session.peaks()] == [3.0] and len(session.anchors()) == 2


def test_peaks_only_keeps_the_users_baseline(
    loaded, boxes, choose_template, perkinelmer_file, tmp_path
):
    own_work(loaded)
    anchors = loaded.session.anchors()
    boxes.answer = "template.peaks_only"

    choose_template(template_of(perkinelmer_file, tmp_path / "a.specdecon-template"))

    assert loaded.session.anchors() == anchors
    assert [p.center for p in loaded.session.peaks()] == [2.9, 3.6]


def test_cancel_changes_nothing(loaded, boxes, choose_template, perkinelmer_file, tmp_path):
    own_work(loaded)
    before = loaded.session.project_data()
    boxes.answer = "template.cancel"

    choose_template(template_of(perkinelmer_file, tmp_path / "a.specdecon-template"))

    assert loaded.session.project_data() == before


def test_a_template_without_a_baseline_offers_no_choice_of_one(
    loaded, boxes, choose_template, perkinelmer_file, tmp_path
):
    own_work(loaded)
    anchors = loaded.session.anchors()
    boxes.answer = "template.apply"

    choose_template(
        template_of(perkinelmer_file, tmp_path / "a.specdecon-template", anchors=())
    )

    assert set(boxes.questions[0][1]) == {"Apply", "Cancel"}
    assert loaded.session.anchors() == anchors and len(loaded.session.peaks()) == 2


@pytest.mark.parametrize("language", [RU, EN], ids=["ru", "en"])
def test_the_user_is_told_how_many_anchors_were_left_out(
    loaded, boxes, choose_template, perkinelmer_file, tmp_path, language
):
    loaded.set_language([Language.RU, Language.EN][language])
    # The spectrum from 330 to 800 nm (up to 3.76 eV), as a CSV file.
    data = perkinelmer_file(SPECTRUM).read_text(encoding="ascii").split("#DATA")[1].split()
    values = [value.replace(",", ".") for value in data]
    csv = tmp_path / "cut.csv"
    csv.write_text(
        "".join(f"{x},{a}\n" for x, a in zip(values[::2], values[1::2]) if float(x) >= 330),
        encoding="ascii",
    )
    loaded.open_file(str(csv))
    boxes.answer = "template.baseline_and_peaks"

    choose_template(template_of(perkinelmer_file, tmp_path / "a.specdecon-template"))

    assert len(loaded.session.anchors()) == 2
    title, text = boxes.information[0]
    assert title == STRINGS["template.skipped_title"][language]
    assert text == STRINGS["template.skipped_body"][language].format(count=1)


@pytest.mark.parametrize("language", [RU, EN], ids=["ru", "en"])
def test_a_broken_template_keeps_the_work_and_says_why(
    loaded, boxes, choose_template, tmp_path, language
):
    loaded.set_language([Language.RU, Language.EN][language])
    own_work(loaded)
    before = loaded.session.project_data()
    broken = tmp_path / "broken.specdecon-template"
    broken.write_text('{"format": "SpecDecon template", "version": 9}', encoding="utf-8")

    choose_template(broken)  # no question is asked about a file that cannot be used

    assert loaded.session.project_data() == before
    title, text = boxes.warnings[0]
    assert title == STRINGS["error.apply_template.title"][language]
    reason = STRINGS["error.template.newer_version"][language].format(version=9, supported=4)
    assert "broken.specdecon-template" in text and reason in text


def test_a_template_this_spectrum_cannot_take_keeps_the_work_and_says_why(
    loaded, boxes, choose_template, perkinelmer_file, tmp_path
):
    own_work(loaded)
    path = template_of(perkinelmer_file, tmp_path / "a.specdecon-template")
    document = json.loads(path.read_text(encoding="utf-8"))
    document["working_range"]["short_end"] = {"value": 100.0, "unit": "nm"}
    path.write_text(json.dumps(document), encoding="utf-8")
    before = loaded.session.project_data()
    boxes.answer = "template.baseline_and_peaks"

    choose_template(path)

    assert loaded.session.project_data() == before
    assert "working range reaches beyond" in boxes.warnings[0][1]


def test_a_template_with_another_axis_redraws_the_plot_on_it(
    loaded, boxes, choose_template, perkinelmer_file, tmp_path
):
    source = AnalysisSession()
    source.set_axis("nm")
    source.load(perkinelmer_file(SOURCE))
    source.add_peak(420.0, 0.3)
    source.save_template(tmp_path / "nm.specdecon-template")
    boxes.answer = "template.apply"

    choose_template(tmp_path / "nm.specdecon-template")

    assert loaded.action_axis["nm"].isChecked()
    low, high = loaded.plot.getPlotItem().getViewBox().viewRange()[0]
    assert low < 250 and high > 750
