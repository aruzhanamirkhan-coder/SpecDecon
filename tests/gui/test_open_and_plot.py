import numpy as np
import pytest

from specdecon.core import EV_NM, AxisUnit


def test_opening_a_file_plots_it_against_energy_and_shows_its_metadata(
    window, choose_file, perkinelmer_file
):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))

    x, y = window.plot.curve_data()
    assert len(x) == len(y) == 601
    np.testing.assert_array_equal(x, EV_NM / np.arange(200.0, 801.0))
    assert y[-1] == 0.049811
    assert window.plot.axis_title("bottom") == "Energy (eV)"
    assert window.plot.axis_title("top") == "Wavelength (nm)"
    assert window.action_axis[AxisUnit.EV].isChecked()

    info = window.info_panel
    assert info.value_text("sample_name") == "Synthetic A 0.01 gl"
    assert info.value_text("measured_at") == "2026-01-15 10:02"
    assert info.value_text("instrument") == "Lambda 35"
    assert info.value_text("points") == "601"
    assert info.value_text("range") == "200–800 нм"
    assert info.value_text("lamp_change") == "326 нм"
    assert "Synthetic A 0.01 gl" in window.windowTitle()


def test_the_toggle_switches_to_nm_and_back(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))

    window.action_axis[AxisUnit.NM].trigger()

    assert window.session.axis is AxisUnit.NM
    np.testing.assert_array_equal(window.plot.curve_data()[0], np.arange(200.0, 801.0))
    assert window.plot.axis_title("bottom") == "Wavelength (nm)"
    assert window.plot.axis_title("top") == "Energy (eV)"
    low, high = window.plot.x_view_range()
    assert low <= 200 and high >= 800 and high - low < 700

    window.action_axis[AxisUnit.EV].trigger()

    assert window.plot.axis_title("bottom") == "Energy (eV)"
    low, high = window.plot.x_view_range()
    assert 1.2 < low < 1.55 and 6.19 < high < 6.6


def test_the_secondary_axis_labels_the_same_positions_in_the_other_unit(
    window, choose_file, perkinelmer_file
):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))

    for unit in (AxisUnit.EV, AxisUnit.NM):
        window.action_axis[unit].trigger()
        ticks = window.plot.secondary_ticks()

        assert len(ticks) >= 4
        for position, label in ticks:
            # position is in the main unit; the label is the same photon in the other unit.
            assert float(label) * position == pytest.approx(EV_NM, rel=1e-9)
        # Round numbers a person would put on an axis, not 235 nm or 2.72 eV.
        round_to = 10 if unit is AxisUnit.EV else 0.1  # top axis is then nm, or eV
        for _, label in ticks:
            assert float(label) / round_to == pytest.approx(round(float(label) / round_to))
        # Readable: neighbouring labels do not sit on top of each other.
        low, high = window.plot.x_view_range()
        positions = sorted(position for position, _ in ticks)
        gaps = np.diff(positions) / (high - low) * window.plot.plot_width()
        assert gaps.min() >= 40


def test_zooming_past_zero_does_not_break_the_secondary_axis(
    window, choose_file, perkinelmer_file
):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))

    window.plot.setXRange(-3.0, 8.0, padding=0)

    assert all(position > 0 for position, _ in window.plot.secondary_ticks())


def test_cancelling_the_open_dialog_changes_nothing(window, choose_file):
    choose_file("")

    assert window.session.spectrum is None
    assert window.plot.curve_data()[0].size == 0


def test_an_unreadable_file_shows_a_message_and_the_app_stays_usable(
    window, choose_file, warnings_shown, perkinelmer_file, tmp_path
):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    unrelated = tmp_path / "notes.txt"
    unrelated.write_text("not a spectrum")

    choose_file(unrelated)

    ((title, text),) = warnings_shown
    assert title == "Не удалось открыть файл"
    assert "notes.txt" in text and "PerkinElmer" in text
    # The spectrum opened earlier is still there, and another one can be opened.
    assert window.info_panel.value_text("sample_name") == "Synthetic A 0.01 gl"
    assert len(window.plot.curve_data()[0]) == 601
    choose_file(perkinelmer_file("Synthetic A 0.05 gl"))
    assert window.info_panel.value_text("sample_name") == "Synthetic A 0.05 gl"
    assert len(warnings_shown) == 1
