"""GUI smoke tests: "Suggest peaks" in the peaks panel, the markers and accepting."""

import pytest

from specdecon.core import Action, AxisUnit
from specdecon.i18n import STRINGS, Language


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    window.action_axis[AxisUnit.NM].trigger()  # round numbers make the checks readable
    window.action_language[Language.EN].trigger()
    choose_file(perkinelmer_file("Synthetic A 0.05 gl"))
    window.peaks_dock.raise_()
    return window


def section(window):
    return window.peaks_panel.suggestions


def numbers_on_plot(window):
    return [text.split()[0] for text, _, _ in window.plot.suggestion_markers()]


def test_suggest_shows_markers_and_a_list_and_adds_nothing(opened):
    part = section(opened)
    assert part.suggest.isEnabled() and part.smoothing.value() == 15
    assert part.row_texts() == [] and not part.accept_all.isVisibleTo(part)
    plot_width, view = opened.plot.plot_width(), opened.plot.x_view_range()

    part.suggest.click()

    found = opened.session.peak_suggestions.peaks
    assert len(found) == 4
    assert numbers_on_plot(opened) == ["S1", "S2", "S3", "S4"]
    assert [(x, y) for _, x, y in opened.plot.suggestion_markers()] == [
        (each.center, each.height) for each in found
    ]
    assert len(part.row_texts()) == 4
    assert part.row_texts()[0].startswith(f"S1: {found[0].center:.0f} nm")
    assert part.accept_all.isVisibleTo(part)
    assert opened.session.peaks() == [] and opened.session.undo_action is None
    assert (opened.plot.plot_width(), opened.plot.x_view_range()) == (plot_width, view)


def test_accepting_one_adds_that_peak_and_undo_takes_it_back(opened):
    part = section(opened)
    part.suggest.click()
    second = opened.session.peak_suggestions.peaks[1]

    part.accept_button(2).click()

    (peak,) = opened.session.peaks()
    assert (peak.center, peak.height) == (second.center, second.height)
    assert numbers_on_plot(opened) == ["S1", "S3", "S4"] and len(part.row_texts()) == 3
    assert opened.peak_table.isVisible()
    assert opened.session.undo_action is Action.ACCEPT_SUGGESTION
    assert opened.action_undo.text() == "Undo Accept suggested peak"

    opened.action_undo.trigger()

    assert opened.session.peaks() == []


def test_dismiss_and_accept_all(opened):
    part = section(opened)
    part.suggest.click()

    part.dismiss_button(1).click()

    assert numbers_on_plot(opened) == ["S2", "S3", "S4"]
    assert opened.session.peaks() == []

    part.accept_all.click()

    assert len(opened.session.peaks()) == 3
    assert numbers_on_plot(opened) == [] and part.row_texts() == []
    assert part.status_text() == STRINGS["suggest.none_left"][1]
    for left in (2, 1, 0):  # each peak a step of its own
        opened.action_undo.trigger()
        assert len(opened.session.peaks()) == left


def test_a_larger_smoothing_window_looks_again_at_once(opened):
    part = section(opened)
    part.smoothing.setValue(21)
    assert part.row_texts() == []  # nothing is looked for before the button

    part.suggest.click()
    part.smoothing.setValue(301)

    assert opened.session.peak_suggestions.window == 301
    assert len(numbers_on_plot(opened)) < 4

    part.smoothing.setValue(300)  # an even number typed becomes the next odd one

    assert part.smoothing.value() == 301


def test_the_texts_follow_the_language(opened):
    part = section(opened)
    part.suggest.click()

    for language in (Language.RU, Language.EN):
        opened.action_language[language].trigger()
        index = list(Language).index(language)

        assert part.suggest.text() == STRINGS["suggest.button"][index]
        assert part.smoothing.toolTip() == STRINGS["suggest.smoothing_tip"][index]
        assert part.accept_all.text() == STRINGS["suggest.accept_all"][index]
        assert part.accept_button(1).toolTip() == STRINGS["suggest.accept_tip"][index]


def test_a_change_of_the_data_takes_the_markers_away(opened):
    part = section(opened)
    part.suggest.click()

    opened.action_axis[AxisUnit.EV].trigger()

    assert numbers_on_plot(opened) == [] and part.row_texts() == []
    assert part.status_text() == ""


def test_nothing_found_is_said(opened):
    part = section(opened)
    opened.session.set_range(600, 640)  # nothing but the quiet tail
    opened.refresh()

    part.suggest.click()

    assert part.status_text() == STRINGS["suggest.nothing_found"][1]
    assert not part.accept_all.isVisibleTo(part)


def test_another_spectrum_starts_with_its_own_default_smoothing(
    opened, choose_file, tmp_path, discard_changes
):
    part = section(opened)
    part.smoothing.setValue(31)
    path = tmp_path / "coarse.txt"
    path.write_text("".join(f"{x}\t0.5\n" for x in range(200, 801, 2)), encoding="ascii")

    choose_file(path)

    assert part.smoothing.value() == 7


def test_without_a_spectrum_there_is_nothing_to_press(window):
    part = section(window)
    assert not part.suggest.isEnabled() and not part.smoothing.isEnabled()
    assert part.row_texts() == []
