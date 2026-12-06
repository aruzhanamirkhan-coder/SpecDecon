"""GUI smoke tests for the edge band: its tick box and settings in the peak table, the
plot's legend, and the percentage switch in the Results window.
"""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from specdecon.core import AxisUnit, EdgeBand, PeakParameter
from specdecon.i18n import STRINGS, Language


@pytest.fixture
def two_peaks(window, choose_file, perkinelmer_file, mouse):
    window.action_axis[AxisUnit.NM].trigger()  # round numbers make the checks readable
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    window.action_peak_mode.trigger()
    mouse.double_click(mouse.pixel(402.0, 0.2))
    mouse.double_click(mouse.pixel(215.0, 0.6))
    return window


def last(window):
    return window.session.peaks()[-1]


def tick(window):
    """The last peak's tick box, with the edge column asked for if it is not shown."""
    if not window.peak_table.edge_column_shown():
        window.peak_table.edge_toggle.click()
        QTest.qWait(50)  # the table places a shown column's widgets a moment later
    return window.peak_table.edge_box(last(window).id)


def type_into(edit, text):
    edit.setFocus()
    edit.selectAll()
    QTest.keyClicks(edit, text)
    QTest.keyClick(edit, Qt.Key.Key_Return)


def test_the_edge_column_is_shown_when_asked_for_and_while_there_is_an_edge_band(two_peaks):
    window = two_peaks
    table = window.peak_table
    assert not table.edge_column_shown() and table.edge_toggle.isEnabled()

    table.edge_toggle.click()
    assert table.edge_column_shown()
    table.edge_toggle.click()
    assert not table.edge_column_shown()

    window.session.set_edge_band(last(window).id, EdgeBand())  # as an opened project has
    window.refresh()

    assert table.edge_column_shown()
    assert table.edge_toggle.isChecked() and not table.edge_toggle.isEnabled()


def test_the_tick_box_makes_an_edge_band_and_shows_its_settings(two_peaks):
    window = two_peaks
    table = window.peak_table
    key = last(window).id
    margin, widest = table.edge_margin_field(key), table.edge_width_field(key)
    assert not tick(window).isChecked() and not margin.isVisibleTo(table)

    tick(window).click()

    assert last(window).edge == EdgeBand()
    assert margin.isVisibleTo(table) and (margin.text(), widest.text()) == ("1.5", "3")
    assert window.plot.legend_texts()[-3:] == ["Peak 1", "Peak 2 (edge band)", "Sum"]

    type_into(margin, "2,5")  # a decimal comma
    assert last(window).edge == EdgeBand(margin_ev=2.5)
    type_into(widest, "2")
    assert last(window).edge == EdgeBand(margin_ev=2.5, max_fwhm_ev=2.0)

    window.action_undo.trigger()
    assert widest.text() == "3"

    tick(window).click()
    assert last(window).edge is None
    assert not margin.isVisibleTo(table)
    assert window.plot.legend_texts()[-2] == "Peak 2"


def test_a_refused_setting_is_explained_under_the_table(two_peaks):
    window = two_peaks
    tick(window).click()
    margin = window.peak_table.edge_margin_field(last(window).id)

    type_into(margin, "0")

    assert window.peak_table.error_text() == STRINGS["error.input.edge_margin_not_positive"][0]
    assert margin.text() == "1.5" and last(window).edge == EdgeBand()


def test_the_column_follows_the_language(two_peaks):
    window = two_peaks
    tick(window).click()
    for language, column in ((Language.RU, 0), (Language.EN, 1)):
        window.set_language(language)
        assert window.peak_table.column_titles()[-1] == STRINGS["table.edge_band"][column]
        assert tick(window).text() == STRINGS["table.edge_check"][column]
        assert window.peak_table.edge_toggle.text() == STRINGS["table.edge_toggle"][column]


def test_the_results_window_switches_the_edge_band_into_the_percentages(two_peaks):
    window = two_peaks
    window.set_language(Language.EN)
    window.action_results.trigger()
    results = window.results_window
    assert not results.edge_switch.isVisibleTo(results)

    tick(window).click()

    assert results.edge_switch.isVisibleTo(results) and not results.edge_switch.isChecked()
    assert results.table_rows()[1][1] == "Gaussian (edge band)"
    assert results.table_rows()[1][-1] == "—"
    assert "left out of “%”" in results.notes_text()

    results.edge_switch.click()

    assert window.session.edge_bands_in_percent
    assert results.table_rows()[1][-1] != "—"
    assert "You chose to count it in “%”" in results.notes_text()

    window.action_undo.trigger()
    assert not results.edge_switch.isChecked()


def test_the_fit_names_a_limit_of_the_edge_band(two_peaks):
    window = two_peaks
    window.set_language(Language.EN)
    tick(window).click()
    # So narrow that the real band cannot be described within it.
    type_into(window.peak_table.edge_width_field(last(window).id), "0.2")

    window.action_fit.trigger()

    note = window.peak_table.note_text(last(window).id, PeakParameter.FWHM)
    assert note == STRINGS["table.warning.fwhm_at_maximum"][1]
    assert "Peak 2 (edge band)" in window.peaks_panel.warnings_text()
