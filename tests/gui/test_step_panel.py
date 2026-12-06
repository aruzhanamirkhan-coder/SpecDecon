"""GUI smoke tests for the step-by-step guide panel."""

from PySide6.QtWidgets import QAbstractButton, QLabel

from specdecon.core import GuideStep
from specdecon.i18n import STRINGS, Language


def test_loading_a_spectrum_advances_the_highlighted_step(window, choose_file, perkinelmer_file):
    panel = window.step_panel
    assert panel.highlighted_steps() == [GuideStep.OPEN]
    assert panel.instruction_text() == STRINGS["guide.instruction.open"][0]
    assert not panel.next.isEnabled() and not panel.back.isEnabled()

    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))

    assert panel.highlighted_steps() == [GuideStep.RANGE]
    assert panel.instruction_text() == STRINGS["guide.instruction.range"][0]
    assert panel.next.isEnabled() and panel.back.isEnabled()


def test_the_panel_follows_the_baseline_work_and_the_back_and_next_buttons(
    window, choose_file, perkinelmer_file
):
    panel = window.step_panel
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))

    panel.next.click()

    assert panel.highlighted_steps() == [GuideStep.BASELINE]
    assert not panel.next.isEnabled()  # no anchors yet

    window.baseline_panel.apply(lambda: window.session.add_anchor(2.0, 0.0))
    window.baseline_panel.apply(lambda: window.session.add_anchor(4.0, 0.0))
    assert panel.next.isEnabled()
    panel.next.click()

    assert panel.highlighted_steps() == [GuideStep.SUBTRACT]
    assert not panel.next.isEnabled()

    window.baseline_panel.subtract.click()

    assert panel.highlighted_steps() == [GuideStep.ADD_PEAKS]
    assert panel.instruction_text() == STRINGS["guide.instruction.add_peaks"][0]

    panel.back.click()

    assert panel.highlighted_steps() == [GuideStep.SUBTRACT]


def test_the_panel_lists_the_eight_steps_in_the_chosen_language(window):
    panel = window.step_panel

    for language, column in [(Language.RU, 0), (Language.EN, 1)]:
        window.action_language[language].trigger()

        assert panel.step_texts() == [
            f"{number}. {STRINGS[f'guide.step.{step.value}'][column]}"
            for number, step in enumerate(GuideStep, start=1)
        ]
        shown = [w.text() for w in panel.findChildren(QAbstractButton)]
        shown += [panel.instruction_text(), window.step_dock.windowTitle()]
        assert set(shown) <= {entry[column] for entry in STRINGS.values()}


def test_a_collapsed_panel_stays_collapsed_at_the_next_launch(open_window):
    first = open_window()
    assert first.step_panel.is_expanded()

    first.step_panel.toggle.click()

    assert not first.step_panel.is_expanded()
    assert not first.step_panel.next.isVisible()
    assert first.step_panel.toggle.isVisible()  # the way back
    first.close()

    second = open_window()

    assert not second.step_panel.is_expanded()
    second.step_panel.toggle.click()
    assert second.step_panel.next.isVisible()
    second.close()

    assert open_window().step_panel.is_expanded()


def test_collapsing_gives_the_room_to_the_settings_below(qtbot, window):
    before = window.range_dock.height()

    window.step_panel.toggle.click()

    qtbot.waitUntil(lambda: window.range_dock.height() > before + 100)
    for label in window.step_panel.findChildren(QLabel):
        assert not label.isVisible()
