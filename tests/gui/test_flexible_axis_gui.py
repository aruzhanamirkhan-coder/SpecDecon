"""GUI smoke tests for the wavenumber axis and the custom X formula."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from specdecon.core import AxisUnit, PeakParameter, PeakShape
from specdecon.i18n import STRINGS, Language

SPECTRUM = "Synthetic A 0.1 gl"


def type_into(qtbot, field, text):
    """Replace a field's text and press Enter. λ, which the test keyboard cannot type,
    goes in as the "λ" button puts it in.
    """
    field.setFocus()
    field.selectAll()
    qtbot.keyClick(field, Qt.Key.Key_Delete)
    for index, part in enumerate(text.split("λ")):
        if index:
            field.insert("λ")
        if part:
            qtbot.keyClicks(field, part)
    qtbot.keyClick(field, Qt.Key.Key_Return)


def enter(qtbot, field, text):
    """As pasting a text over the field's and pressing Enter."""
    field.setFocus()
    field.selectAll()
    field.insert(text)
    qtbot.keyClick(field, Qt.Key.Key_Return)


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file(SPECTRUM))
    return window


@pytest.fixture
def answered(monkeypatch):
    """Answer a question box by the key of the button to press. Returns what was asked."""
    asked = []

    def answer(key):
        def press(box):
            asked.append(box.text())
            next(b for b in box.buttons() if b.text() in STRINGS[key]).click()

        monkeypatch.setattr(QMessageBox, "exec", press)
        return asked

    return answer


@pytest.fixture
def information_shown(monkeypatch):
    shown = []
    monkeypatch.setattr(
        QMessageBox, "information", lambda parent, title, text, *a, **k: shown.append(text)
    )
    return shown


def checked_axes(window):
    return [unit for unit, action in window.action_axis.items() if action.isChecked()]


def test_the_wavenumber_axis_from_the_toolbar(opened):
    opened.action_axis[AxisUnit.CM1].trigger()

    plot = opened.plot
    assert opened.session.axis is AxisUnit.CM1 and checked_axes(opened) == [AxisUnit.CM1]
    assert plot.axis_title("bottom") == "Wavenumber (cm⁻¹)"
    assert plot.axis_title("top") == "Wavelength (nm)"
    assert plot.x_view_range()[0] < 12600 and plot.x_view_range()[1] > 49900
    ticks = plot.secondary_ticks()
    assert len(ticks) >= 4
    for position, label in ticks:
        assert float(label) == pytest.approx(1e7 / position, rel=1e-5)
    assert "см⁻¹" in opened.range_panel._range_title.text()
    assert float(opened.range_panel.range_high.text()) == 50000


def test_under_a_center_and_a_width_the_peak_table_shows_one_other_unit(opened):
    opened.action_axis[AxisUnit.CM1].trigger()
    peak = opened.session.add_peak(25000.0, 1.0)
    opened.session.set_peak_value(peak, PeakParameter.FWHM, 5000.0)
    opened.refresh()
    table = opened.peak_table

    assert "Центр, см⁻¹" in table.column_titles()
    # 25000 cm⁻¹ is 400 nm and 25000 / 8065.54 eV; the half-maximum points are at
    # 22500 and 27500 cm⁻¹, which are 444.444 and 363.636 nm.
    assert table.other_units_text(peak, PeakParameter.CENTER) == "3.0996 эВ"
    assert table.other_units_text(peak, PeakParameter.FWHM) == "0.61992 эВ"
    assert table.other_units_hint(peak, PeakParameter.CENTER) == (
        "В других единицах:\n3.0996 эВ\n400 нм"
    )
    assert table.other_units_hint(peak, PeakParameter.FWHM) == (
        "В других единицах:\n0.61992 эВ\n80.808 нм"
    )
    for parameter in (PeakParameter.HEIGHT, PeakParameter.LORENTZIAN_FRACTION):
        assert table.other_units_text(peak, parameter) == ""
        assert table.other_units_hint(peak, parameter) == ""

    opened.action_language[Language.EN].trigger()

    assert table.other_units_text(peak, PeakParameter.CENTER) == "3.0996 eV"
    assert table.other_units_hint(peak, PeakParameter.CENTER) == (
        "In other units:\n3.0996 eV\n400 nm"
    )


@pytest.mark.parametrize(
    ("axis", "center", "shown", "all_units"),
    [
        # 400 nm is 1239.84193 / 400 = 3.0996 eV and 25000 cm⁻¹.
        (AxisUnit.EV, 3.0996048, "400 nm", "400 nm\n25000 cm⁻¹"),
        (AxisUnit.NM, 400.0, "3.0996 eV", "3.0996 eV\n25000 cm⁻¹"),
    ],
)
def test_the_unit_under_a_value_depends_on_the_fit_axis(opened, axis, center, shown, all_units):
    opened.action_language[Language.EN].trigger()
    opened.action_axis[axis].trigger()
    peak = opened.session.add_peak(center, 1.0)
    opened.refresh()
    table = opened.peak_table

    assert table.other_units_text(peak, PeakParameter.CENTER) == shown
    assert table.other_units_hint(peak, PeakParameter.CENTER) == f"In other units:\n{all_units}"


@pytest.mark.parametrize("axis", [AxisUnit.EV, AxisUnit.NM, AxisUnit.CM1, "1/λ"])
def test_four_peaks_fit_in_the_table_with_rows_no_taller_than_in_v1(
    window, choose_file, perkinelmer_file, axis
):
    window.resize(1280, 800)
    choose_file(perkinelmer_file(SPECTRUM))
    if axis == "1/λ":
        window.session.set_custom_axis(axis)
    else:
        window.session.set_axis(axis)
    low, high = window.session.range_bounds()
    places = [low + (high - low) * part for part in (0.2, 0.4, 0.6, 0.8)]
    peaks = [window.session.add_peak(place, 1.0) for place in places]
    window.refresh()
    window.action_fit.trigger()  # the standard errors are notes under the values
    QTest.qWait(100)
    table = window.peak_table

    assert (window.width(), window.height()) == (1280, 800)
    for peak, height in zip(peaks, table.row_heights(), strict=True):
        # In v1 a row was as tall as the shape with the delete button under it. The
        # notes under a value may need a pixel or two more in some styles (Windows).
        v1_height = table.shape_box(peak).parentWidget().sizeHint().height()
        assert v1_height <= height <= v1_height + 2
    sizes = (
        f"splitter {window.plots.sizes()}, table hint {table.sizeHint().height()}, "
        f"table {table.height()}, rows {table.row_heights()}, "
        f"scroll bar shown {table._table.horizontalScrollBar().isVisible()}"
    )
    assert table.fully_visible_rows() >= 4, sizes


def test_typing_an_x_formula_makes_it_the_axis(qtbot, opened):
    panel = opened.range_panel
    assert not panel.x_name.isEnabled() and not panel.x_unit.isEnabled()

    type_into(qtbot, panel.x_formula, "1/λ")

    plot = opened.plot
    assert opened.session.axis is AxisUnit.CUSTOM and checked_axes(opened) == []
    assert plot.axis_title("bottom") == "x (custom)"
    assert plot.axis_title("top") == "Wavelength (nm)"
    assert plot.x_view_range()[1] < 0.0055
    for position, label in plot.secondary_ticks():
        assert float(label) == pytest.approx(1 / position, rel=1e-5)
    assert len(plot.secondary_ticks()) >= 4
    assert panel.x_name.isEnabled() and panel.x_unit.isEnabled()

    enter(qtbot, panel.x_name, "<b>1/λ")  # shown as typed, never read as markup
    enter(qtbot, panel.x_unit, "nm⁻¹")

    assert plot.axis_title("bottom") == "<b>1/λ (nm⁻¹)"
    assert "&lt;b&gt;" in plot.getAxis("bottom").labelText
    assert "nm⁻¹" in panel._range_title.text()

    opened.action_axis[AxisUnit.EV].trigger()

    assert opened.session.axis is AxisUnit.EV and checked_axes(opened) == [AxisUnit.EV]
    assert (panel.x_formula.text(), panel.x_name.text(), panel.x_unit.text()) == ("", "", "")
    assert plot.x_view_range()[1] > 6

    opened.action_undo.trigger()

    assert opened.session.fit_axis.name == "<b>1/λ" and checked_axes(opened) == []
    assert panel.x_formula.text() == "1/λ"
    assert plot.x_view_range()[1] < 0.0055


@pytest.mark.parametrize(("language", "column"), [(Language.RU, 0), (Language.EN, 1)])
def test_a_formula_that_cannot_be_an_axis_is_explained(qtbot, opened, language, column):
    opened.action_language[language].trigger()

    type_into(qtbot, opened.range_panel.x_formula, "(E-3)^2")

    panel = opened.range_panel
    assert panel.error_text("x_formula") == STRINGS["error.formula.x_not_monotonic"][column]
    assert panel.x_formula.text() == "(E-3)^2"  # left there to be corrected
    assert opened.session.axis is AxisUnit.EV and checked_axes(opened) == [AxisUnit.EV]

    opened.action_axis[AxisUnit.NM].trigger()  # choosing an axis clears it

    assert panel.error_text("x_formula") == "" and panel.x_formula.text() == ""


def test_an_x_formula_asks_before_it_removes_peaks(qtbot, opened, answered):
    opened.session.add_peak(3.0, 1.0)
    opened.refresh()
    asked = answered("peaks.axis_cancel")

    type_into(qtbot, opened.range_panel.x_formula, "1/λ")

    assert len(asked) == 1 and len(opened.session.peaks()) == 1
    assert opened.session.axis is AxisUnit.EV
    assert opened.range_panel.x_formula.text() == ""

    # A formula that would be refused anyway is not worth a question.
    type_into(qtbot, opened.range_panel.x_formula, "(E-3)^2")
    assert len(asked) == 1 and opened.range_panel.error_text("x_formula")

    answered("peaks.axis_confirm")
    type_into(qtbot, opened.range_panel.x_formula, "1/λ")

    assert len(asked) == 2 and opened.session.peaks() == []
    assert opened.session.axis is AxisUnit.CUSTOM

    # New labels keep the peaks, so there is nothing to ask.
    opened.session.add_peak(0.0025, 1.0)
    opened.refresh()
    enter(qtbot, opened.range_panel.x_name, "1/λ")
    assert len(asked) == 2 and len(opened.session.peaks()) == 1


def test_a_formula_still_being_typed_counts_before_a_fit(qtbot, opened):
    panel = opened.range_panel
    panel.x_formula.setFocus()
    qtbot.keyClicks(panel.x_formula, "E^2")  # Enter is not pressed

    opened.show_results()  # as a toolbar button: the field keeps the focus

    assert opened.session.fit_axis.formula == "E^2"


def test_results_on_a_custom_axis_say_what_x_is(qtbot, opened):
    type_into(qtbot, opened.range_panel.x_formula, "1/λ")
    key = opened.session.add_peak(1 / 400, 1.0)
    opened.session.set_peak_shape(key, PeakShape.LORENTZIAN)
    opened.refresh()
    opened.action_language[Language.EN].trigger()

    opened.action_results.trigger()

    shown = opened.results_window
    assert shown.column_titles()[2:6] == [
        "Center, x (custom)", "Center (eV)", "Center (nm)", "Center (cm⁻¹)",
    ]
    assert "Area (y·x)" in shown.column_titles()
    assert "x = 1/λ" in shown.notes_text()
    assert "x = 1/λ" in shown._formula_hint.text()
    assert opened.peak_table.other_units_text(key, PeakParameter.CENTER) == "400 nm"
    assert opened.peak_table.other_units_hint(key, PeakParameter.CENTER) == (
        "In other units:\n3.0996 eV\n400 nm\n25000 cm⁻¹"
    )


def test_opening_a_file_the_formula_does_not_suit_says_so(
    qtbot, opened, choose_file, tmp_path, information_shown
):
    type_into(qtbot, opened.range_panel.x_formula, "(E - 6.5)^2")
    far_uv = tmp_path / "far-uv.csv"
    far_uv.write_text("".join(f"{nm},0.5\n" for nm in range(150, 400, 5)), encoding="utf-8")
    opened.may_discard_work = lambda: True

    choose_file(far_uv)

    (message,) = information_shown
    assert "(E - 6.5)^2" in message
    assert opened.range_panel.x_note_text() == message
    assert opened.session.axis is AxisUnit.EV and checked_axes(opened) == [AxisUnit.EV]

    opened.action_axis[AxisUnit.NM].trigger()

    assert opened.range_panel.x_note_text() == ""


@pytest.mark.parametrize(
    ("button", "first_nm"),
    [("dialog.x_unit.cm1", 1e7 / 17500), ("dialog.x_unit.nm", 12500.0)],
)
def test_values_like_wavenumbers_bring_up_a_question(
    window, choose_file, tmp_path, answered, button, first_nm
):
    asked = answered(button)
    path = tmp_path / "wavenumbers.csv"
    path.write_text(
        "".join(f"{12500 + 250 * i},0.{i + 10}\n" for i in range(21)), encoding="utf-8"
    )

    choose_file(path)

    assert asked == [
        STRINGS["dialog.x_unit.question_cm1"][0].format(
            file="wavenumbers.csv", low="12500", high="17500"
        )
    ]
    assert window.session.spectrum.wavelength_nm[0] == pytest.approx(first_nm)


def test_a_formula_typed_before_a_spectrum_is_open_is_its_axis(
    qtbot, window, choose_file, perkinelmer_file
):
    type_into(qtbot, window.range_panel.x_formula, "E^2")

    assert window.session.axis is AxisUnit.CUSTOM
    assert window.plot.axis_title("bottom") == "x (custom)"

    choose_file(perkinelmer_file(SPECTRUM))

    assert window.session.axis is AxisUnit.CUSTOM
    assert window.plot.x_view_range()[1] > 38  # (1239.84193 / 200)² eV²
    assert len(window.plot.secondary_ticks()) >= 4
