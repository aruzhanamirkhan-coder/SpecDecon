"""The guided tour: on first launch, again from Help → Tour, and what it highlights."""

import pytest
from PySide6.QtCore import QPoint, QRect, QSettings, Qt
from PySide6.QtWidgets import QLabel

from specdecon.core import AxisUnit
from specdecon.gui.app import open_main_window
from specdecon.gui.open_requests import OpenRequests
from specdecon.i18n import STRINGS, Language


@pytest.fixture
def start(qapp, qtbot, tmp_path, monkeypatch):
    """Start the program as main() does, with preferences of its own that last from one
    start to the next within a test."""
    monkeypatch.setattr(qapp, "open_requests", OpenRequests())

    def launch():
        settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
        window = open_main_window(qapp, ["SpecDecon"], settings=settings)
        qtbot.addWidget(window, before_close_func=_close_without_asking)
        qtbot.waitExposed(window)
        return window

    return launch


def _close_without_asking(window):
    window.may_discard_work = lambda: True


def test_the_tour_runs_on_the_first_launch_only(start):
    first = start()

    assert first.tour.isVisible()
    assert first.tour.step_key() == "open"
    first.close()

    second = start()

    assert not second.tour.isVisible()


def buttons(window, *actions):
    return [window.toolbar.widgetForAction(action) for action in actions]


# The steps in the order of the ticket, and for each the parts of the window it must show.
STEPS = (
    ("open", lambda w: buttons(w, w.action_open)),
    ("range", lambda w: [w.range_dock, *buttons(w, *w.action_axis.values())]),
    ("baseline", lambda w: [w.baseline_dock, *buttons(w, w.action_baseline_mode)]),
    ("subtract", lambda w: [w.baseline_panel.subtract]),
    ("add_peaks", lambda w: [w.peaks_dock, *buttons(w, w.action_peak_mode)]),
    ("fit", lambda w: [w.peaks_panel.fit, *buttons(w, w.action_fit)]),
    ("check", lambda w: [w.plots]),
    (
        "export",
        lambda w: [*w.peaks_panel.export_buttons, *buttons(w, w.action_results)],
    ),
    ("project", lambda w: [w.menuBar()]),
    ("template", lambda w: [w.menuBar()]),
)


def area_in_window(widget):
    return QRect(widget.mapTo(widget.window(), QPoint()), widget.size())


def in_full_view(widget):
    """Shown, and no parent (a scroll area, say) or window edge cuts any of it off."""
    area, parent = area_in_window(widget), widget.parentWidget()
    while parent is not None and widget is not widget.window():
        if parent is widget.window():
            return widget.isVisible() and parent.rect().contains(area)
        if not area_in_window(parent).contains(area):
            return False
        parent = parent.parentWidget()
    return widget.isVisible()


@pytest.mark.parametrize("language, column", [(Language.RU, 0), (Language.EN, 1)], ids=["ru", "en"])
def test_the_tour_walks_every_part_of_the_window(window, qtbot, language, column):
    window.action_language[language].trigger()
    window.action_tour.trigger()
    tour = window.tour

    for number, (key, parts) in enumerate(STEPS, start=1):
        qtbot.wait(20)  # a tab that has just come forward is laid out

        assert tour.step_key() == key
        assert tour.progress_text() == STRINGS["tour.progress"][column].format(
            number=number, total=len(STEPS)
        )
        assert tour.title_text() == STRINGS[f"tour.{key}.title"][column]
        assert tour.body_text() == STRINGS[f"tour.{key}.text"][column]
        shown = tour.highlighted_widgets()
        for part in parts(window):
            assert part is not None and part in shown, (key, part)
        for widget in shown:
            assert in_full_view(widget), (key, widget)
        rects = tour.highlight_rects()
        assert len(rects) == len(shown)
        for rect in rects:
            assert not rect.isEmpty() and tour.rect().contains(rect), (key, rect)
        # The explanation is on screen and covers nothing of what it explains.
        card = tour.card.geometry()
        assert tour.card.isVisible() and tour.rect().contains(card), (key, card)
        assert not any(card.intersects(rect) for rect in rects), (key, card, rects)
        assert in_full_view_of_card(tour), key

        last = number == len(STEPS)
        assert tour.next_button.text() == STRINGS["tour.done" if last else "tour.next"][column]
        tour.next_button.click()

    assert not tour.isVisible()


def in_full_view_of_card(tour):
    """No text of the card is cut off."""
    labels = tour.card.findChildren(QLabel)
    return labels and all(
        label.height() >= label.heightForWidth(label.width()) for label in labels
    )


def test_skip_back_and_escape(window, qtbot):
    window.action_tour.trigger()
    tour = window.tour
    assert not tour.back_button.isEnabled()
    tour.next_button.click()
    tour.next_button.click()

    tour.back_button.click()

    assert tour.step_key() == "range"

    tour.skip_button.click()

    assert not tour.isVisible()

    window.action_tour.trigger()
    qtbot.keyClick(tour.next_button, Qt.Key.Key_Return)
    assert tour.step_key() == "range"

    qtbot.keyClick(tour.next_button, Qt.Key.Key_Escape)

    assert not tour.isVisible()


def test_help_replays_the_tour_from_the_start(start):
    window = start()
    window.tour.next_button.click()
    window.tour.skip_button.click()
    assert window.action_tour in window.help_menu.actions()
    assert window.action_tour.text() == STRINGS["action.tour"][0]

    window.action_tour.trigger()

    assert window.tour.isVisible() and window.tour.step_key() == "open"


def test_quitting_in_the_middle_does_not_bring_the_tour_back(start):
    first = start()
    first.tour.next_button.click()
    first.close()

    assert not start().tour.isVisible()


def test_the_language_can_be_switched_from_the_tour_itself(window):
    # At the first launch the menu with the languages is behind the tour.
    window.action_tour.trigger()
    tour = window.tour
    assert tour.language_button.text() == "English"

    tour.language_button.click()

    assert window.translator.language is Language.EN
    assert window.action_language[Language.EN].isChecked()
    assert tour.title_text() == STRINGS["tour.open.title"][1]
    assert tour.language_button.text() == "Русский"

    window.action_language[Language.RU].trigger()  # from the menu, too

    assert tour.title_text() == STRINGS["tour.open.title"][0]


def test_the_tour_covers_the_whole_window_also_after_a_resize(window, qtbot):
    window.action_tour.trigger()
    tour = window.tour
    for _ in range(2):  # to the baseline, whose panel is at the right edge
        tour.next_button.click()
    qtbot.wait(20)
    before = tour.highlight_rects()[0]

    window.resize(1366, 760)
    qtbot.waitUntil(lambda: tour.highlight_rects()[0] != before)

    assert tour.geometry() == window.rect()
    assert tour.highlight_rects()[0] == area_in_window(window.baseline_dock)
    # What is behind the tour cannot be clicked: not the plot, not a toolbar button.
    for part in (window.plot, window.toolbar.widgetForAction(window.action_open)):
        at = area_in_window(part).center()
        found = window.childAt(at)
        assert found is tour or tour.isAncestorOf(found)


def test_the_tab_that_was_in_front_is_in_front_again_after_the_tour(window, qtbot):
    window.peaks_dock.raise_()
    qtbot.wait(20)
    window.action_tour.trigger()
    for _ in range(2):
        window.tour.next_button.click()  # on the way the baseline comes forward
    qtbot.wait(20)
    assert in_full_view(window.baseline_dock)

    window.tour.skip_button.click()
    qtbot.wait(20)

    assert in_full_view(window.peaks_dock)
    assert not in_full_view(window.baseline_dock)


def test_where_the_menu_bar_is_not_in_the_window_the_tour_only_names_it(window, monkeypatch):
    # On a real Mac the menus are at the top of the screen, outside the window.
    monkeypatch.setattr(type(window.menuBar()), "isNativeMenuBar", lambda self: True)
    window.action_tour.trigger()
    for _ in range(len(STEPS) - 2):
        window.tour.next_button.click()

    assert window.tour.step_key() == "project"
    assert window.tour.highlighted_widgets() == []
    assert window.tour.rect().contains(window.tour.card.geometry())


def go_to(tour, key):
    while tour.step_key() != key:
        tour.next_button.click()


def test_the_tour_leaves_the_hint_and_the_suggestions_in_view_and_then_usable(
    window, choose_file, perkinelmer_file, qtbot
):
    window.resize(1200, 800)
    window.action_language[Language.EN].trigger()
    window.action_axis[AxisUnit.NM].trigger()
    choose_file(perkinelmer_file("Synthetic A 0.05 gl"))
    for nm in (540.0, 800.0):  # anchors that stop short of 200 nm: the hint is shown
        window._add_anchor(nm, 0.0)
    suggestions = window.peaks_panel.suggestions
    suggestions.suggest.click()
    hint = window.baseline_panel.hide_hint  # the button under the hint's text
    accept = suggestions.accept_button(1)
    steps_before, work = window.session.undo_action, window.session.peaks()

    window.action_tour.trigger()
    tour = window.tour
    for key, inside in (("baseline", hint), ("add_peaks", accept)):
        go_to(tour, key)
        panel_scroll = window.baseline_scroll if inside is hint else window.peaks_scroll
        panel_scroll.ensureWidgetVisible(inside)  # as far as the panel can show it
        qtbot.wait(20)
        area = area_in_window(inside)
        assert in_full_view(inside), key
        assert any(rect.contains(area) for rect in tour.highlight_rects()), key
        assert not tour.card.geometry().intersects(area), key

    tour.skip_button.click()
    qtbot.wait(20)

    # The tour changed nothing of the work, and nothing of it stays in the way.
    assert (window.session.undo_action, window.session.peaks()) == (steps_before, work)
    assert window.session.peak_suggestions is not None
    assert window.baseline_panel.held_hint_text()
    window.peaks_dock.raise_()  # the tour put the baseline's tab back in front
    window.peaks_scroll.ensureWidgetVisible(accept)
    qtbot.wait(20)
    assert window.childAt(area_in_window(accept).center()) is accept
