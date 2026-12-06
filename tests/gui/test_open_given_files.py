"""GUI smoke tests for files the system hands to the program: a double-click on a file
(on macOS a QFileOpenEvent to the application) or a path on the command line (Windows)."""

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QFileOpenEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from specdecon.core import AnalysisSession
from specdecon.gui.app import open_main_window
from specdecon.gui.open_requests import OpenRequests
from specdecon.i18n import STRINGS

SPECTRUM = "Synthetic A 0.1 gl"
OTHER_SPECTRUM = "Synthetic A 0.05 gl"


@pytest.fixture(autouse=True)
def fresh_requests(qapp, monkeypatch):
    """Each test starts the program anew: nothing asked for, and no window yet."""
    monkeypatch.setattr(qapp, "open_requests", OpenRequests())


@pytest.fixture(autouse=True)
def boxes(monkeypatch):
    """Every message box. Questions are answered in turn with the buttons of answers
    (translation keys), the rest are only recorded; a box that a test does not expect
    fails it, instead of waiting for a click."""

    class Boxes:
        questions = []
        warnings = []
        information = []
        unanswered = []
        answers = []
        while_asking = None  # called while a question is on screen

    for name in ("questions", "warnings", "information", "unanswered", "answers"):
        setattr(Boxes, name, [])

    def press(box):
        Boxes.questions.append(box.text())
        if Boxes.while_asking is not None:
            Boxes.while_asking(box)
        if not Boxes.answers:
            Boxes.unanswered.append(box.text())
            return
        wanted = STRINGS[Boxes.answers.pop(0)]
        next(button for button in box.buttons() if button.text() in wanted).click()

    monkeypatch.setattr(QMessageBox, "exec", press)
    for kind, found in (("warning", Boxes.warnings), ("information", Boxes.information)):
        monkeypatch.setattr(
            QMessageBox, kind,
            lambda parent, title, text, *a, found=found, **k: found.append(text),
        )
    expected = set()
    Boxes.expect = expected.update
    yield Boxes
    assert Boxes.unanswered == []
    for kind in ("warnings", "information"):
        assert kind in expected or getattr(Boxes, kind) == []


@pytest.fixture
def start(qapp, qtbot, tmp_path):
    """Start the program with arguments, as main() does, but with settings of its own."""

    def launch(*arguments):
        settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
        argv = ["SpecDecon", *(str(argument) for argument in arguments)]
        window = open_main_window(qapp, argv, settings=settings)
        qtbot.addWidget(window, before_close_func=_close_without_asking)
        qtbot.waitExposed(window)
        return window

    return launch


def _close_without_asking(window):
    window.may_discard_work = lambda: True


def settled(qapp, qtbot):
    """Wait until everything that was asked for has been opened."""
    qtbot.waitUntil(lambda: not qapp.open_requests.waiting)


@pytest.fixture
def project_file(perkinelmer_file, tmp_path):
    """A project made without the window, in a folder with a name as users' may be."""
    session = AnalysisSession()
    session.load(perkinelmer_file(OTHER_SPECTRUM))
    session.set_range(2.3, 4.0)
    session.add_peak(2.9, 0.5)
    session.fit()
    folder = tmp_path / "мои работы"
    folder.mkdir()
    session.save_project(folder / "образец 1.specdecon")
    return folder / "образец 1.specdecon"


def test_a_project_given_at_start_up_is_opened(start, qapp, qtbot, project_file):
    window = start(project_file)
    settled(qapp, qtbot)

    assert window.session.project_path == project_file
    assert len(window.session.peaks()) == 1
    assert window.windowTitle().startswith("образец 1")


def double_click(path):
    """What macOS does for a double-click on a file: it sends an event to the application."""
    QApplication.sendEvent(QApplication.instance(), QFileOpenEvent(str(path)))


def test_a_file_double_clicked_before_there_is_a_window_is_opened_in_it(
    start, qapp, qtbot, project_file
):
    double_click(project_file)  # as when the double-click is what starts the program

    window = start()
    settled(qapp, qtbot)

    assert window.session.project_path == project_file


def test_a_file_double_clicked_while_the_program_runs_is_opened_in_its_window(
    start, qapp, qtbot, project_file
):
    window = start()
    settled(qapp, qtbot)
    assert window.session.spectrum is None

    double_click(project_file)
    settled(qapp, qtbot)

    assert window.session.project_path == project_file


# A real PerkinElmer export has no extension: whatever is not a project or a template
# is opened as a spectrum.
@pytest.mark.parametrize("name", [SPECTRUM, "run 3.csv", "SPECTRUM.TXT"])
@pytest.mark.parametrize("how", ["argument", "event"])
def test_a_spectrum_file_is_opened_as_by_open_spectrum(
    start, qapp, qtbot, perkinelmer_file, tmp_path, name, how
):
    path = tmp_path / name
    if name == SPECTRUM:
        path.write_bytes(perkinelmer_file(SPECTRUM).read_bytes())
    else:
        path.write_text("".join(f"{x},{x / 1000}\n" for x in range(300, 500)), encoding="ascii")

    window = start(path) if how == "argument" else start()
    if how == "event":
        double_click(path)
    settled(qapp, qtbot)

    assert window.session.spectrum.metadata.file_name == name
    assert window.session.project_path is None
    assert window.plot.curve_data()[0].size == window.session.spectrum.wavelength_nm.size


# Templates


@pytest.fixture
def template_file(perkinelmer_file, tmp_path):
    session = AnalysisSession()
    session.load(perkinelmer_file(OTHER_SPECTRUM))
    session.add_peak(2.9, 0.2)
    session.add_peak(3.6, 0.1)
    session.save_template(tmp_path / "мой метод.specdecon-template")
    return tmp_path / "мой метод.specdecon-template"


@pytest.fixture
def chosen_spectrum(monkeypatch):
    """What the user picks in the Open spectrum dialog; nothing means Cancel."""
    picks = []
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *a, **k: (str(picks.pop(0)) if picks else "", "")
    )
    return picks


def centers(window):
    return [peak.center for peak in window.session.peaks()]


@pytest.mark.parametrize("how", ["argument", "event before", "event after"])
def test_a_template_goes_through_apply_template_on_the_open_spectrum(
    start, qapp, qtbot, boxes, perkinelmer_file, template_file, how
):
    spectrum = perkinelmer_file(SPECTRUM)
    boxes.answers.append("template.apply")  # it has no baseline: Apply or Cancel
    if how == "event before":
        double_click(spectrum)
        double_click(template_file)
    window = start(spectrum, template_file) if how == "argument" else start()
    if how == "event after":
        double_click(spectrum)
        settled(qapp, qtbot)
        double_click(template_file)
    settled(qapp, qtbot)

    assert [template_file.name in question for question in boxes.questions] == [True]
    assert centers(window) == [2.9, 3.6]
    assert window.session.spectrum.metadata.file_name == SPECTRUM
    assert window.action_undo.isEnabled()


@pytest.mark.parametrize("how", ["argument", "event before", "event after"])
def test_a_template_opened_without_a_spectrum_asks_for_one_first(
    start, qapp, qtbot, boxes, chosen_spectrum, perkinelmer_file, template_file, how
):
    chosen_spectrum.append(perkinelmer_file(SPECTRUM))
    boxes.answers += ["template.choose_spectrum", "template.apply"]
    if how == "event before":
        double_click(template_file)
    window = start(template_file) if how == "argument" else start()
    if how == "event after":
        double_click(template_file)
    settled(qapp, qtbot)

    assert len(boxes.questions) == 2
    assert all(template_file.name in question for question in boxes.questions)
    assert window.session.spectrum.metadata.file_name == SPECTRUM
    assert centers(window) == [2.9, 3.6]


@pytest.mark.parametrize("gives_up_at", ["the question", "the file dialog"])
def test_without_a_spectrum_nothing_happens_if_the_user_cancels(
    start, qapp, qtbot, boxes, chosen_spectrum, template_file, gives_up_at
):
    boxes.answers.append(
        "template.cancel" if gives_up_at == "the question" else "template.choose_spectrum"
    )

    window = start(template_file)
    settled(qapp, qtbot)

    assert len(boxes.questions) == 1
    assert window.session.spectrum is None


def test_a_broken_template_is_refused_before_a_spectrum_is_asked_for(
    start, qapp, qtbot, boxes, tmp_path
):
    boxes.expect(["warnings"])
    broken = tmp_path / "broken.SpecDecon-Template"  # Windows and macOS ignore the case
    broken.write_text("{}", encoding="utf-8")

    start(broken)
    settled(qapp, qtbot)

    assert boxes.questions == []
    assert len(boxes.warnings) == 1 and broken.name in boxes.warnings[0]


# The unsaved-changes question, and files that come while a dialog waits for an answer


@pytest.fixture
def working(start, qapp, qtbot, perkinelmer_file):
    """The program with work that is not saved."""
    window = start(perkinelmer_file(SPECTRUM))
    settled(qapp, qtbot)
    window.session.add_peak(3.0, 0.4)
    window.refresh()
    assert window.session.has_unsaved_changes
    return window


@pytest.mark.parametrize("kind", ["project", "spectrum"])
def test_unsaved_changes_are_asked_about_before_another_file_is_opened(
    working, qapp, qtbot, boxes, perkinelmer_file, project_file, kind
):
    path = project_file if kind == "project" else perkinelmer_file(OTHER_SPECTRUM)
    before = working.session.project_data()
    boxes.answers.append("project.unsaved_cancel")

    double_click(path)
    settled(qapp, qtbot)

    assert SPECTRUM in boxes.questions[0]  # the question names the work at stake
    assert working.session.project_data() == before

    boxes.answers.append("project.unsaved_discard")
    double_click(path)
    settled(qapp, qtbot)

    assert len(boxes.questions) == 2
    assert working.session.spectrum.metadata.file_name == OTHER_SPECTRUM


def test_a_file_that_comes_while_the_program_asks_something_waits_for_the_answer(
    working, qapp, qtbot, boxes, perkinelmer_file, project_file
):
    asked_meanwhile = []

    def double_click_another(box):
        boxes.while_asking = None
        double_click(project_file)
        qtbot.wait(300)  # the dialog's own event loop goes on
        asked_meanwhile.append(len(boxes.questions))

    boxes.while_asking = double_click_another
    boxes.answers += ["project.unsaved_discard"]

    double_click(perkinelmer_file(OTHER_SPECTRUM))
    settled(qapp, qtbot)

    assert asked_meanwhile == [1]  # no second question on top of the first
    # Then it is opened too: the spectrum just opened has nothing unsaved.
    assert working.session.project_path == project_file


def test_a_file_waits_while_a_dialog_of_the_program_is_open(start, qapp, qtbot, project_file):
    window = start()
    window.show_about()
    qtbot.waitUntil(lambda: qapp.activeModalWidget() is window.about_dialog)

    double_click(project_file)
    qtbot.wait(300)
    assert window.session.spectrum is None

    window.about_dialog.close()
    settled(qapp, qtbot)

    assert window.session.project_path == project_file


def test_a_minimised_window_comes_back_for_a_double_clicked_file(
    start, qapp, qtbot, project_file
):
    window = start()
    window.showMaximized()
    window.showMinimized()

    double_click(project_file)
    settled(qapp, qtbot)

    assert not window.isMinimized()
    assert window.isMaximized()  # as it was before it was minimised
    assert window.session.project_path == project_file
