"""GUI smoke tests for project files: the File menu, the title and the unsaved-changes question."""

import json
from pathlib import Path

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from specdecon import AUTHOR_CYRILLIC, AUTHOR_LATIN
from specdecon.core import AnalysisSession, PeakParameter
from specdecon.i18n import STRINGS, Language

SPECTRUM = "Synthetic A 0.1 gl"
OTHER_SPECTRUM = "Synthetic A 0.05 gl"
RU, EN = 0, 1


@pytest.fixture(autouse=True)
def no_unexpected_boxes(monkeypatch):
    """A message box that a test does not expect fails it, instead of waiting for a click.

    Tests that expect one patch it again, with warnings_shown, question and the like.
    """
    unexpected = []
    for kind in ("warning", "information"):
        monkeypatch.setattr(
            QMessageBox, kind, lambda parent, title, text, *a, **k: unexpected.append(text)
        )
    monkeypatch.setattr(QMessageBox, "exec", lambda box: unexpected.append(box.text()))
    yield
    assert unexpected == []


@pytest.fixture
def loaded(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file(SPECTRUM))
    return window


@pytest.fixture
def changed(loaded):
    """Work that is not saved: a fit of one peak."""
    session = loaded.session
    session.set_range(2.5, 4.2)
    session.add_peak(3.0, 1.2)
    loaded.refresh()
    loaded.action_fit.trigger()
    assert session.fit_result is not None
    return loaded


@pytest.fixture
def save_dialog(monkeypatch):
    """Answer the save dialog: save_dialog(path, ...); no more paths means Cancel.

    Returns what each dialog was offered.
    """
    offered = []
    answers = []

    def dialog(parent, title, default, filter_, *args, **kwargs):
        offered.append((title, default, filter_))
        return str(answers.pop(0)) if answers else "", filter_

    monkeypatch.setattr(QFileDialog, "getSaveFileName", dialog)

    def answer(*paths):
        answers.extend(paths)
        return offered

    return answer


@pytest.fixture
def open_project_dialog(monkeypatch, window):
    """Use File → Open project… and pick a file in the dialog."""

    def choose(path):
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
        window.action_open_project.trigger()

    return choose


@pytest.fixture
def question(monkeypatch):
    """Answer question boxes by pressing the button with the given translation key."""

    class Question:
        asked: list = []
        key = None  # with none chosen, a question fails the test instead of blocking it

    Question.asked = []

    def press(box):
        # Only the text: on macOS, Qt gives a message box no title.
        Question.asked.append(box.text())
        wanted = STRINGS[Question.key]
        next(button for button in box.buttons() if button.text() in wanted).click()

    monkeypatch.setattr(QMessageBox, "exec", press)

    def answer(key=None):
        Question.key = key
        return Question.asked

    answer()
    return answer


@pytest.fixture
def information_shown(monkeypatch):
    shown = []
    monkeypatch.setattr(
        QMessageBox, "information", lambda parent, title, text, *a, **k: shown.append((title, text))
    )
    return shown


def project_of(perkinelmer_file, path, name=OTHER_SPECTRUM):
    """A project file made without the window: another spectrum with two fitted peaks."""
    session = AnalysisSession()
    session.load(perkinelmer_file(name))
    session.set_range(2.3, 4.0)
    session.add_peak(2.9, 0.5)
    session.add_peak(3.6, 0.9)
    session.fit()
    session.save_project(path)
    return session


def type_without_submitting(window, text="0,5"):
    first = window.session.peaks()[0]
    field = window.peak_table.value_field(first.id, PeakParameter.HEIGHT)
    field.setFocus()
    field.selectAll()
    QTest.keyClicks(field, text)


# The File menu


def test_the_file_menu_offers_the_project_actions_in_both_languages(window):
    actions = (window.action_open_project, window.action_save_project,
               window.action_save_project_as)
    assert all(action in window.file_menu.actions() for action in actions)
    for language, column in [(Language.RU, RU), (Language.EN, EN)]:
        window.set_language(language)
        assert [action.text() for action in actions] == [
            STRINGS[f"action.{name}"][column]
            for name in ("open_project", "save_project", "save_project_as")
        ]
    assert window.action_save_project.shortcut().toString() == "Ctrl+S"


def test_saving_is_offered_once_a_spectrum_is_open(window, choose_file, perkinelmer_file):
    saving = (window.action_save_project, window.action_save_project_as)
    assert window.action_open_project.isEnabled()
    assert not any(action.isEnabled() for action in saving)

    choose_file(perkinelmer_file(SPECTRUM))

    assert all(action.isEnabled() for action in saving)


def test_save_asks_for_a_name_once_and_save_as_every_time(changed, save_dialog, tmp_path):
    offered = save_dialog(tmp_path / "work.specdecon")

    changed.action_save_project.trigger()
    changed.session.add_peak(3.7, 0.2)
    changed.refresh()
    changed.action_save_project.trigger()

    assert len(offered) == 1
    title, default, filter_ = offered[0]
    assert title == STRINGS["dialog.save_project.title"][RU]
    assert Path(default).name == f"{SPECTRUM}.specdecon"
    assert "*.specdecon" in filter_
    reopened = AnalysisSession()
    reopened.open_project(tmp_path / "work.specdecon")
    assert reopened.peaks() == changed.session.peaks()

    save_dialog(tmp_path / "copy.specdecon")
    changed.action_save_project_as.trigger()

    assert Path(offered[1][1]) == tmp_path / "work.specdecon"
    assert (tmp_path / "copy.specdecon").is_file()
    assert changed.session.project_path == tmp_path / "copy.specdecon"


def test_a_missing_file_ending_is_added(changed, save_dialog, tmp_path):
    save_dialog(tmp_path / "sample 2")

    changed.action_save_project.trigger()

    assert changed.session.project_path == tmp_path / "sample 2.specdecon"


def test_a_value_still_being_typed_is_saved(changed, save_dialog, tmp_path):
    save_dialog(tmp_path / "work.specdecon")
    type_without_submitting(changed)

    changed.action_save_project.trigger()

    reopened = AnalysisSession()
    reopened.open_project(tmp_path / "work.specdecon")
    assert reopened.peaks()[0].height == 0.5
    assert not changed.isWindowModified()


def test_a_project_that_cannot_be_saved_is_reported(
    changed, save_dialog, warnings_shown, tmp_path
):
    save_dialog(tmp_path / "no such folder" / "work.specdecon")

    changed.action_save_project.trigger()

    ((title, text),) = warnings_shown
    assert title == STRINGS["error.save_project.title"][RU]
    assert STRINGS["error.project.cannot_write"][RU].split("{")[0] in text
    assert changed.isWindowModified()


# The window title


def test_the_title_names_the_project_and_marks_unsaved_changes(
    window, choose_file, perkinelmer_file, save_dialog, tmp_path
):
    assert window.windowTitle() == "SpecDecon" and not window.isWindowModified()

    choose_file(perkinelmer_file(SPECTRUM))
    # Qt's placeholder: an asterisk on Windows, a dot in the close button on macOS.
    assert window.windowTitle() == f"{SPECTRUM}[*] — SpecDecon"
    assert not window.isWindowModified()

    window.action_peak_mode.trigger()
    window.session.add_peak(3.0, 1.0)
    window.refresh()
    assert window.isWindowModified()

    save_dialog(tmp_path / "Образец 3.specdecon")
    window.action_save_project.trigger()

    assert window.windowTitle() == "Образец 3[*] — SpecDecon"
    assert not window.isWindowModified()
    for author in (AUTHOR_LATIN, AUTHOR_CYRILLIC):
        assert author not in window.windowTitle()


def test_a_name_that_looks_like_qts_placeholder_is_shown_as_it_is(
    window, choose_file, perkinelmer_file, tmp_path
):
    lines = perkinelmer_file(SPECTRUM).read_bytes().split(b"\r\n")
    lines[2] = b"sample [*] 1"  # the sample name; a file name cannot hold "*" on Windows
    path = tmp_path / "spectrum"
    path.write_bytes(b"\r\n".join(lines))

    choose_file(path)

    # Doubled, Qt shows it as itself; the single one after it is the marker.
    assert window.windowTitle() == "sample [*][*] 1[*] — SpecDecon"


# Opening a project


def test_opening_a_project_shows_all_of_it(
    window, open_project_dialog, perkinelmer_file, tmp_path
):
    saved = project_of(perkinelmer_file, tmp_path / "other.specdecon")

    open_project_dialog(tmp_path / "other.specdecon")

    session = window.session
    assert session.peaks() == saved.peaks()
    assert session.results() == saved.results()
    assert window.peak_table.peak_ids() == [peak.id for peak in saved.peaks()]
    assert len(window.plot.peak_curve_data()) == 2
    assert window.windowTitle() == "other[*] — SpecDecon"
    assert not window.isWindowModified()
    assert window.range_panel.range_low.text() == "2.3"
    assert window.residual_plot.r_squared_text()


def test_the_peak_table_is_rebuilt_for_the_opened_peaks(
    loaded, open_project_dialog, question, perkinelmer_file, tmp_path
):
    saved = project_of(perkinelmer_file, tmp_path / "other.specdecon")
    # A row for peak 2 only: the opened project has peaks 1 and 2.
    first = loaded.session.add_peak(3.0, 1.0)
    loaded.session.add_peak(3.5, 1.0)
    loaded.session.remove_peak(first)
    loaded.refresh()
    question("project.unsaved_discard")

    open_project_dialog(tmp_path / "other.specdecon")

    assert loaded.peak_table.peak_ids() == [1, 2]
    for peak in saved.peaks():
        field = loaded.peak_table.value_field(peak.id, PeakParameter.CENTER)
        assert float(field.text()) == pytest.approx(peak.center, abs=1e-3)


@pytest.mark.parametrize("language, column", [(Language.RU, RU), (Language.EN, EN)])
@pytest.mark.parametrize(
    "content, reason, details",
    [
        (b"not a project", "damaged", {}),
        (b'{"some": 1}', "not_project", {}),
        (
            b'{"format": "SpecDecon project", "version": 7}',
            "newer_version",
            {"version": 7, "supported": 5},
        ),
    ],
)
def test_a_project_that_cannot_be_opened_is_explained_and_the_work_stays(
    changed, open_project_dialog, question, warnings_shown, tmp_path,
    language, column, content, reason, details,
):
    changed.set_language(language)
    path = tmp_path / "bad.specdecon"
    path.write_bytes(content)
    before = changed.session.peaks()
    question("project.unsaved_discard")  # even after giving up the changes

    open_project_dialog(path)

    ((title, text),) = warnings_shown
    assert title == STRINGS["error.open.title"][column]
    assert "bad.specdecon" in text
    assert STRINGS[f"error.project.{reason}"][column].format(**details) in text
    assert changed.session.peaks() == before and changed.session.fit_result is not None
    assert changed.isWindowModified()


def test_a_fit_that_cannot_be_restored_is_said_with_a_hint_to_fit(
    window, open_project_dialog, information_shown, perkinelmer_file, tmp_path
):
    path = tmp_path / "other.specdecon"
    project_of(perkinelmer_file, path)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["fit"]["r_squared"] -= 0.01
    path.write_text(json.dumps(document), encoding="utf-8")

    open_project_dialog(path)

    ((title, text),) = information_shown
    assert title == STRINGS["project.fit_not_restored_title"][RU]
    assert text == STRINGS["project.fit_not_restored"][RU]
    assert window.action_fit.text() in text
    assert window.peaks_panel.status_text() == STRINGS["peaks.fit_not_restored"][RU]
    window.set_language(Language.EN)
    assert window.peaks_panel.status_text() == STRINGS["peaks.fit_not_restored"][EN]

    window.action_fit.trigger()

    assert window.session.fit_result is not None
    assert window.peaks_panel.status_text() != STRINGS["peaks.fit_not_restored"][EN]


def test_a_restored_fit_needs_no_message(
    window, open_project_dialog, information_shown, perkinelmer_file, tmp_path
):
    project_of(perkinelmer_file, tmp_path / "other.specdecon")

    open_project_dialog(tmp_path / "other.specdecon")

    assert information_shown == []


def test_the_open_dialog_starts_in_the_folder_of_the_last_project(
    changed, save_dialog, monkeypatch, tmp_path
):
    save_dialog(tmp_path / "work.specdecon")
    changed.action_save_project.trigger()
    offered = []

    def cancelled(parent, title, folder, filter_, *args, **kwargs):
        offered.append((folder, filter_))
        return "", ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", cancelled)

    changed.action_open_project.trigger()

    ((folder, filter_),) = offered
    assert Path(folder) == tmp_path and "*.specdecon" in filter_


# The question about unsaved changes: on closing, opening a file, opening a project


def close_window(window, tmp_path, perkinelmer_file, choose_file, open_project_dialog):
    window.action_quit.trigger()


def open_another_file(window, tmp_path, perkinelmer_file, choose_file, open_project_dialog):
    choose_file(perkinelmer_file(OTHER_SPECTRUM))


def open_another_project(window, tmp_path, perkinelmer_file, choose_file, open_project_dialog):
    project_of(perkinelmer_file, tmp_path / "other.specdecon")
    open_project_dialog(tmp_path / "other.specdecon")


LEAVING = [close_window, open_another_file, open_another_project]


@pytest.fixture
def leave(changed, tmp_path, perkinelmer_file, choose_file, open_project_dialog):
    """Do what gives up the current work. Returns whether it was given up."""

    def do(how):
        work = changed.session.spectrum
        how(changed, tmp_path, perkinelmer_file, choose_file, open_project_dialog)
        if how is close_window:
            return not changed.isVisible()
        return changed.session.spectrum is not work

    return do


@pytest.mark.parametrize("how", LEAVING)
def test_cancel_keeps_everything(changed, leave, question, save_dialog, how):
    offered = save_dialog()
    peaks, result = changed.session.peaks(), changed.session.fit_result
    asked = question("project.unsaved_cancel")

    assert not leave(how)

    assert asked == [STRINGS["project.unsaved_question"][RU].format(name=SPECTRUM)]
    assert changed.isVisible()
    assert changed.session.peaks() == peaks and changed.session.fit_result is result
    assert changed.isWindowModified()
    assert offered == []


@pytest.mark.parametrize("how", LEAVING)
def test_dont_save_goes_on_without_saving(changed, leave, question, save_dialog, how):
    offered = save_dialog()
    asked = question("project.unsaved_discard")

    assert leave(how)

    assert len(asked) == 1 and offered == []


@pytest.mark.parametrize("how", LEAVING)
def test_save_saves_and_then_goes_on(changed, leave, question, save_dialog, tmp_path, how):
    peaks = changed.session.peaks()
    save_dialog(tmp_path / "kept.specdecon")
    question("project.unsaved_save")

    assert leave(how)

    kept = AnalysisSession()
    kept.open_project(tmp_path / "kept.specdecon")
    assert kept.peaks() == peaks and kept.fit_result is not None


@pytest.mark.parametrize("how", LEAVING)
def test_cancelling_the_save_dialog_keeps_everything(changed, leave, question, save_dialog, how):
    offered = save_dialog()  # cancelled
    peaks = changed.session.peaks()
    question("project.unsaved_save")

    assert not leave(how)

    assert len(offered) == 1
    assert changed.session.peaks() == peaks and changed.isWindowModified()


@pytest.mark.parametrize("how", LEAVING)
def test_a_save_that_fails_keeps_everything(
    changed, leave, question, save_dialog, warnings_shown, tmp_path, how
):
    save_dialog(tmp_path / "no such folder" / "kept.specdecon")
    question("project.unsaved_save")

    assert not leave(how)

    assert len(warnings_shown) == 1 and changed.isWindowModified()


@pytest.mark.parametrize("how", LEAVING)
def test_without_unsaved_changes_nothing_is_asked(
    changed, leave, question, save_dialog, tmp_path, how
):
    save_dialog(tmp_path / "work.specdecon")
    changed.action_save_project.trigger()
    asked = question()

    assert leave(how)

    assert asked == []


def test_a_value_still_being_typed_counts_as_a_change(
    changed, save_dialog, question, tmp_path
):
    save_dialog(tmp_path / "work.specdecon")
    changed.action_save_project.trigger()
    type_without_submitting(changed)
    asked = question("project.unsaved_cancel")

    changed.close()

    assert len(asked) == 1 and changed.isVisible()
    assert changed.session.peaks()[0].height == 0.5


def test_the_question_is_in_the_interface_language(changed, question):
    changed.set_language(Language.EN)
    asked = question("project.unsaved_cancel")

    changed.close()

    assert asked == [STRINGS["project.unsaved_question"][EN].format(name=SPECTRUM)]


def test_cancelling_the_open_dialog_asks_nothing(changed, question, choose_file):
    asked = question()

    choose_file("")

    assert asked == []
