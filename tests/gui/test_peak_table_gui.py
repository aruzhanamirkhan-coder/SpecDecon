"""GUI smoke tests for the peak table under the plot: it and the plot stay in step."""

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit

from specdecon.core import AxisUnit, PeakParameter, PeakShape
from specdecon.core.labels import format_error
from specdecon.i18n import STRINGS, Language

CENTER, HEIGHT, FWHM = PeakParameter.CENTER, PeakParameter.HEIGHT, PeakParameter.FWHM
FRACTION = PeakParameter.LORENTZIAN_FRACTION
LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def editing(window, choose_file, perkinelmer_file):
    window.action_axis[AxisUnit.NM].trigger()  # round numbers make the checks readable
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    window.action_peak_mode.trigger()
    return window


@pytest.fixture
def two_peaks(editing, mouse):
    mouse.double_click(mouse.pixel(450.0, 0.4))
    mouse.double_click(mouse.pixel(650.0, 0.15))
    return editing


@pytest.fixture
def fitted(window, choose_file, perkinelmer_file, mouse):
    """A made-up spectrum in eV, baseline subtracted, three peaks placed and fitted."""
    choose_file(perkinelmer_file("Synthetic A 0.1 gl"))
    for nm in (800.0, 600.0):
        window.session.add_anchor(1239.84193 / nm, 0.0)
    window.session.set_range(1.9, 5.6)
    window.baseline_panel.subtract.click()
    window.action_peak_mode.trigger()
    for energy, height in ((3.0, 1.2), (3.75, 0.8), (5.0, 2.4)):
        mouse.double_click(mouse.pixel(energy, height))
    window.action_fit.trigger()
    assert window.session.fit_result is not None
    return window


def ids(window):
    return [peak.id for peak in window.session.peaks()]


def field(window, row, parameter) -> QLineEdit:
    return window.peak_table.value_field(ids(window)[row], parameter)


def lock(window, row, parameter):
    return window.peak_table.lock_box(ids(window)[row], parameter)


def note(window, row, parameter) -> str:
    return window.peak_table.note_text(ids(window)[row], parameter)


def type_into(edit: QLineEdit, text: str, finish=True) -> None:
    edit.setFocus()
    edit.selectAll()
    QTest.keyClicks(edit, text)
    if finish:
        QTest.keyClick(edit, Qt.Key.Key_Return)


def curve(window, row):
    return window.plot.peak_curve_data()[row][1].copy()


def assert_table_matches_the_session(window):
    peaks = window.session.peaks()
    assert window.peak_table.peak_ids() == [peak.id for peak in peaks]
    for peak in peaks:
        for parameter in peak.parameters:
            shown = float(window.peak_table.value_field(peak.id, parameter).text())
            assert shown == pytest.approx(peak.value_of(parameter), rel=1e-4, abs=1e-3)


def test_the_table_appears_with_peak_mode_so_that_adding_a_peak_moves_nothing(
    window, choose_file, perkinelmer_file, mouse
):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    assert not window.peak_table.isVisible()

    window.action_peak_mode.trigger()

    assert window.peak_table.isVisible()
    QTest.qWait(100)  # let the newly shown widgets take their places
    size = window.plot.size()
    for energy in (2.5, 3.5, 4.5):
        mouse.double_click(mouse.pixel(energy, 0.3))
    window.action_fit.trigger()
    assert window.plot.size() == size
    assert_table_matches_the_session(window)


def test_dragging_a_peak_updates_its_row_while_the_button_is_held(two_peaks, mouse):
    before = field(two_peaks, 0, CENTER).text()
    start = mouse.pixel(*two_peaks.session.peaks()[0].apex)
    end = mouse.pixel(520.0, 0.6)

    mouse.press(start)
    mouse.glide(start, end)

    assert field(two_peaks, 0, CENTER).text() != before
    assert_table_matches_the_session(two_peaks)
    mouse.release(end)


@pytest.mark.parametrize(
    ("parameter", "text", "value"),
    [(CENTER, "512,5", 512.5), (HEIGHT, "0.25", 0.25), (FWHM, "88", 88.0)],
)
def test_a_typed_value_redraws_the_peak(two_peaks, parameter, text, value):
    before = curve(two_peaks, 0)

    type_into(field(two_peaks, 0, parameter), text)

    peak = two_peaks.session.peaks()[0]
    assert peak.value_of(parameter) == value
    assert not np.array_equal(curve(two_peaks, 0), before)
    drawn = two_peaks.session.peak_curves()
    np.testing.assert_array_equal(curve(two_peaks, 0), drawn.peaks[0][1])
    assert peak.apex in two_peaks.plot.peak_handle_positions()
    assert_table_matches_the_session(two_peaks)


def test_leaving_a_field_alone_does_not_round_the_peak(two_peaks):
    before = two_peaks.session.peaks()

    for parameter in (CENTER, HEIGHT, FWHM):
        edit = field(two_peaks, 0, parameter)
        edit.setFocus()
        QTest.keyClick(edit, Qt.Key.Key_Return)

    assert two_peaks.session.peaks() == before


def test_a_refused_value_is_explained_and_the_field_goes_back(two_peaks):
    shown = field(two_peaks, 0, HEIGHT).text()
    before = two_peaks.session.peaks()

    type_into(field(two_peaks, 0, HEIGHT), "-1")

    assert two_peaks.session.peaks() == before
    assert field(two_peaks, 0, HEIGHT).text() == shown
    assert two_peaks.peak_table.error_text() == STRINGS["error.input.height_negative"][0]

    type_into(field(two_peaks, 0, CENTER), "9000")
    assert "200" in two_peaks.peak_table.error_text()
    assert "800" in two_peaks.peak_table.error_text()

    type_into(field(two_peaks, 0, HEIGHT), "abc")
    assert two_peaks.peak_table.error_text() == STRINGS["error.input.not_a_number"][0]

    type_into(field(two_peaks, 0, HEIGHT), "0.2")
    assert two_peaks.peak_table.error_text() == ""


def test_choosing_a_shape_redraws_the_peak_and_offers_the_voigt_fraction(two_peaks):
    combo = two_peaks.peak_table.shape_box(ids(two_peaks)[0])
    gaussian = curve(two_peaks, 0)
    assert not field(two_peaks, 0, FRACTION).isEnabled()
    assert field(two_peaks, 0, FRACTION).text() == ""

    for shape in (PeakShape.LORENTZIAN, PeakShape.VOIGT):
        index = combo.findData(shape)
        combo.setCurrentIndex(index)
        combo.activated.emit(index)  # what choosing from the list does

        assert two_peaks.session.peaks()[0].shape is shape
        assert two_peaks.session.peaks()[1].shape is PeakShape.GAUSSIAN
        assert not np.array_equal(curve(two_peaks, 0), gaussian)
        np.testing.assert_array_equal(
            curve(two_peaks, 0), two_peaks.session.peak_curves().peaks[0][1]
        )
    assert field(two_peaks, 0, FRACTION).isEnabled()
    assert field(two_peaks, 0, FRACTION).text() == "0.500"

    type_into(field(two_peaks, 0, FRACTION), "0,25")

    assert two_peaks.session.peaks()[0].lorentzian_fraction == 0.25


def test_the_lock_box_locks_and_frees_a_parameter(two_peaks):
    box = lock(two_peaks, 1, CENTER)

    QTest.mouseClick(box, LEFT)
    assert two_peaks.session.peaks()[1].locked == {CENTER}
    assert lock(two_peaks, 1, CENTER).isChecked()

    QTest.mouseClick(box, LEFT)
    assert two_peaks.session.peaks()[1].locked == set()


def test_delete_removes_the_peak_from_the_plot_the_table_and_the_model(two_peaks):
    first, second = ids(two_peaks)

    QTest.mouseClick(two_peaks.peak_table.delete_button(first), LEFT)

    assert ids(two_peaks) == [second]
    assert two_peaks.peak_table.peak_ids() == [second]
    assert len(two_peaks.plot.peak_curve_data()) == 1
    assert len(two_peaks.plot.peak_handle_positions()) == 3
    assert two_peaks.plot.legend_texts() == ["Spectrum", "Peak 1", "Sum"]
    np.testing.assert_array_equal(
        two_peaks.plot.sum_data()[1], two_peaks.session.peak_curves().total
    )
    assert_table_matches_the_session(two_peaks)


def test_a_peak_deleted_or_added_on_the_plot_leaves_or_joins_the_table(two_peaks, mouse):
    mouse.click(mouse.pixel(*two_peaks.session.peaks()[0].apex), Qt.MouseButton.RightButton)
    assert_table_matches_the_session(two_peaks)

    mouse.double_click(mouse.pixel(350.0, 0.3))

    assert len(two_peaks.peak_table.peak_ids()) == 2
    assert_table_matches_the_session(two_peaks)


def test_a_row_removed_while_its_field_is_being_edited_is_simply_gone(two_peaks, qtbot):
    two_peaks.activateWindow()
    type_into(field(two_peaks, 0, HEIGHT), "0.9", finish=False)
    assert field(two_peaks, 0, HEIGHT).hasFocus()
    first, second = ids(two_peaks)

    with qtbot.capture_exceptions() as exceptions:
        two_peaks._delete_peak(first)  # without moving the focus first
        QTest.qWait(50)

    assert exceptions == []
    assert two_peaks.peak_table.peak_ids() == [second]


def test_another_file_empties_the_table(
    two_peaks, choose_file, perkinelmer_file, discard_changes
):
    choose_file(perkinelmer_file("Synthetic A 0.05 gl"))

    assert two_peaks.peak_table.peak_ids() == []


# After a fit


def test_standard_errors_appear_after_a_fit_and_go_when_it_goes_out_of_date(fitted):
    errors = fitted.session.fit_result.standard_errors
    for row, key in enumerate(ids(fitted)):
        for parameter in (CENTER, HEIGHT, FWHM):
            # Rounded as the Results window and the exports round an error.
            assert note(fitted, row, parameter) == f"± {format_error(errors[key, parameter])}"
    assert_table_matches_the_session(fitted)

    type_into(field(fitted, 0, HEIGHT), "1.0")

    assert fitted.session.fit_out_of_date
    assert all(note(fitted, row, p) == "" for row in range(3) for p in (CENTER, HEIGHT, FWHM))


def test_a_locked_value_is_shown_as_left_alone_by_the_fit(fitted):
    QTest.mouseClick(lock(fitted, 1, CENTER), LEFT)
    assert fitted.session.fit_out_of_date
    held = fitted.session.peaks()[1].center

    fitted.action_fit.trigger()

    assert fitted.session.peaks()[1].center == held
    assert note(fitted, 1, CENTER) == STRINGS["table.note_locked"][0]
    assert note(fitted, 1, HEIGHT).startswith("± ")


def test_fit_uses_a_value_still_being_typed(fitted):
    """The toolbar does not take the focus, so the field has not been left yet."""
    QTest.mouseClick(lock(fitted, 0, CENTER), LEFT)
    type_into(field(fitted, 0, CENTER), "3.05", finish=False)

    fitted.action_fit.trigger()

    assert fitted.session.peaks()[0].center == 3.05
    assert fitted.session.fit_result is not None


def test_fit_does_not_run_over_a_value_that_cannot_be_used(fitted):
    type_into(field(fitted, 0, CENTER), "abc", finish=False)
    before = fitted.session.fit_result

    fitted.action_fit.trigger()

    assert fitted.session.fit_result is before
    assert fitted.peak_table.error_text() == STRINGS["error.input.not_a_number"][0]


def test_a_value_that_ended_at_a_limit_is_marked_in_the_table_and_explained(fitted):
    type_into(field(fitted, 2, CENTER), "4.4")
    type_into(field(fitted, 2, HEIGHT), "2.0")
    fitted.range_panel.set_range(1.9, 4.5)  # the last band's top is now outside

    fitted.action_fit.trigger()

    warnings = fitted.session.fit_result.warnings
    assert warnings
    numbers = {key: number for number, key in enumerate(ids(fitted), start=1)}
    for warning in warnings:
        row = numbers[warning.peak_id] - 1
        assert note(fitted, row, warning.parameter) == STRINGS[
            f"table.warning.{warning.reason.value}"
        ][0]
        explained = STRINGS[f"warning.fit.{warning.reason.value}"][0]
        assert explained.format(number=numbers[warning.peak_id]) in (
            fitted.peaks_panel.warnings_text()
        )

    fitted.range_panel.set_range(1.9, 5.6)

    assert fitted.peaks_panel.warnings_text() == ""


@pytest.mark.parametrize(("language", "column"), [(Language.RU, 0), (Language.EN, 1)])
def test_the_table_follows_the_language_switch(fitted, language, column):
    combo = fitted.peak_table.shape_box(ids(fitted)[0])
    index = combo.findData(PeakShape.VOIGT)
    combo.setCurrentIndex(index)
    combo.activated.emit(index)
    QTest.mouseClick(lock(fitted, 1, CENTER), LEFT)
    fitted.action_fit.trigger()

    fitted.action_language[language].trigger()

    table = fitted.peak_table
    shown = [w.text() for w in table.findChildren(QAbstractButton) if w.text()]
    shown += [
        w.text()
        for w in table.findChildren(QLabel)
        # Numbers: the errors, and the values in other units ("number unit").
        if w.text() and not w.text().startswith("± ") and w.objectName() != "other_units"
    ]
    converted = table.other_units_text(ids(fitted)[0], CENTER)
    assert converted.split()[1:] == [STRINGS["unit.nm"][column]]
    hint = table.other_units_hint(ids(fitted)[0], CENTER).splitlines()
    assert hint[0] == STRINGS["table.other_units_hint"][column]
    assert [line.split()[1] for line in hint[1:]] == [
        STRINGS["unit.nm"][column], STRINGS["unit.cm-1"][column],
    ]
    for box in table.findChildren(QComboBox):
        shown += [box.itemText(i) for i in range(box.count())]
    shown += [text for text in table.column_titles() if text]
    allowed = set()
    for entry in STRINGS.values():
        text = entry[column]
        for placeholder, values in {"{unit}": ("эВ", "eV")}.items():
            allowed.add(text.replace(placeholder, values[column]))
        allowed.add(text)
    assert len(shown) >= 15
    assert set(shown) <= allowed
