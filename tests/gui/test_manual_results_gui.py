"""GUI smoke tests for peaks placed by hand: results and export without a fit."""

import openpyxl
import pytest
from PIL import Image
from PySide6.QtWidgets import QFileDialog, QMessageBox

from specdecon.core import GuideStep, PeakParameter
from specdecon.core.labels import (
    MANUAL_LABEL,
    format_r_squared,
    result_headers,
    result_rows,
)
from specdecon.i18n import STRINGS, Language

SPECTRUM = "Synthetic A 0.1 gl"


@pytest.fixture
def loaded(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file(SPECTRUM))
    return window


@pytest.fixture
def by_hand(loaded):
    """Two peaks placed, Fit never pressed."""
    session = loaded.session
    session.set_range(2.5, 4.5)
    session.add_peak(3.0, 1.2)
    session.add_peak(3.8, 0.8)
    loaded.refresh()
    return loaded


@pytest.fixture
def export_to(monkeypatch):
    """Answer the save dialog with a path; returns the texts of the "saved" messages."""
    said = []
    monkeypatch.setattr(
        QMessageBox, "information", lambda parent, title, text, *a, **k: said.append(text)
    )

    def choose(path):
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(path), ""))
        return said

    return choose


def results_actions(window):
    return (window.action_results, window.action_export_excel, window.action_export_png)


def test_results_and_export_need_at_least_one_peak(loaded):
    assert not any(action.isEnabled() for action in results_actions(loaded))

    key = loaded.session.add_peak(3.0, 1.2)
    loaded.refresh()
    assert all(action.isEnabled() for action in results_actions(loaded))

    loaded.session.remove_peak(key)
    loaded.refresh()
    assert not any(action.isEnabled() for action in results_actions(loaded))


@pytest.mark.parametrize("language, column", [(Language.RU, 0), (Language.EN, 1)])
def test_the_results_window_shows_manual_peaks_and_says_so(by_hand, language, column):
    by_hand.set_language(language)

    by_hand.action_results.trigger()

    shown = by_hand.results_window
    assert shown.isVisible()
    assert shown.windowTitle() == STRINGS["results.title_manual"][column]
    assert shown.message_text() == STRINGS["results.manual"][column]
    results = by_hand.session.results()
    assert shown.column_titles() == result_headers(results)
    assert shown.table_rows() == result_rows(results)
    assert all(row[2].endswith(" §") and "±" not in "".join(row) for row in shown.table_rows())
    assert format_r_squared(results.statistics.r_squared) in shown.statistics_text()
    assert f"§ {STRINGS['results.basis.manual'][column]}" in shown.notes_text()
    assert shown.formula_count() > 0


def test_the_english_banner_is_the_label_of_the_exports():
    assert STRINGS["results.manual"][1].splitlines()[0] == MANUAL_LABEL


def test_the_open_window_goes_from_fitted_to_manual_and_back(by_hand):
    by_hand.set_language(Language.EN)
    by_hand.action_fit.trigger()
    by_hand.action_results.trigger()
    shown = by_hand.results_window
    assert shown.message_text() == ""
    assert shown.windowTitle() == STRINGS["results.title"][1]
    assert " ± " in shown.table_rows()[0][2]

    first = by_hand.session.peaks()[0].id
    by_hand.peak_table.apply(
        lambda: by_hand.session.set_peak_value(first, PeakParameter.CENTER, 3.2)
    )

    assert shown.message_text() == STRINGS["results.manual_out_of_date"][1]
    assert shown.message_text().splitlines()[0] == MANUAL_LABEL
    assert shown.table_rows()[0][2] == "3.2 §"
    assert "manual peaks" in shown.statistics_text()

    by_hand.action_fit.trigger()

    assert shown.message_text() == ""
    assert " ± " in shown.table_rows()[0][2]
    assert "manual" not in shown.statistics_text()


def test_the_window_says_when_the_last_peak_is_gone(by_hand):
    by_hand.action_results.trigger()

    for peak in by_hand.session.peaks():
        by_hand.session.remove_peak(peak.id)
    by_hand.refresh()

    shown = by_hand.results_window
    assert shown.message_text() == STRINGS["results.no_peaks"][0]
    assert shown.table_rows() == [] and shown.formula_count() == 0


def test_a_window_without_points_for_statistics_still_opens(by_hand):
    by_hand.session.set_saturation_threshold(-100.0)
    by_hand.refresh()

    by_hand.action_results.trigger()

    assert "R² ручных пиков = —" in by_hand.results_window.statistics_text()
    assert len(by_hand.results_window.table_rows()) == 2


@pytest.mark.parametrize("action", ["action_export_excel", "action_export_png"])
def test_manual_peaks_are_exported_and_the_message_says_what_was_saved(
    by_hand, export_to, tmp_path, action
):
    path = tmp_path / f"manual.{'xlsx' if action.endswith('excel') else 'png'}"
    said = export_to(path)

    getattr(by_hand, action).trigger()

    assert said == [STRINGS["export.done_body_manual"][0].format(path=str(path))]
    if path.suffix == ".png":
        with Image.open(path) as image:
            assert image.info["Description"].startswith(MANUAL_LABEL)
    else:
        assert openpyxl.load_workbook(path)["Info"]["B2"].value == MANUAL_LABEL
    assert by_hand.session.is_exported
    # The guide has followed to its last step and ticked it.
    assert by_hand.step_panel.highlighted_steps() == [GuideStep.EXPORT]
    assert by_hand.step_panel.step_texts()[-1].endswith("✓")


@pytest.mark.parametrize("language, column", [(Language.RU, 0), (Language.EN, 1)])
def test_the_guide_goes_past_fit_and_says_that_fit_adds_uncertainties(
    by_hand, language, column
):
    by_hand.set_language(language)
    panel = by_hand.step_panel
    fit = by_hand.action_fit.text()

    for step in (GuideStep.FIT, GuideStep.CHECK, GuideStep.EXPORT):
        panel.next.click()
        assert panel.highlighted_steps() == [step]
        assert panel.instruction_text() == STRINGS[f"guide.instruction.{step.value}"][column]
        assert fit in panel.instruction_text()
        assert ("погрешности" if column == 0 else "uncertainties") in panel.instruction_text()
