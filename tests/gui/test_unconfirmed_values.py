"""A value typed into the side panel counts even without Enter.

Toolbar actions and menus do not take the focus, so such a value has not been submitted
yet when Fit, Results, an export, Subtract or a change of axis starts.
"""

import numpy as np
import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QLineEdit, QMessageBox

from specdecon.core import AxisUnit
from specdecon.i18n import STRINGS

SATURATED = "Synthetic A 0.5 gl"  # 12 points at the instrument's limit, A = 10


def type_without_enter(field: QLineEdit, text: str) -> None:
    # The keys go straight to the field. Nothing moves the focus, so it is not submitted.
    field.selectAll()
    QTest.keyClicks(field, text)


@pytest.fixture(autouse=True)
def no_dialog_blocks(warnings_shown):
    """A warning box nobody expects would otherwise wait for a click for ever."""


@pytest.fixture
def with_peaks(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file(SATURATED))
    for energy in (3.0, 3.6, 4.3):
        window.session.add_peak(energy, 0.0)
    window.refresh()
    return window


@pytest.fixture
def fitted(with_peaks):
    with_peaks.action_fit.trigger()
    assert with_peaks.session.fit_result is not None
    return with_peaks


def test_fit_uses_a_threshold_and_a_bound_that_were_typed_without_enter(with_peaks):
    panel, session = with_peaks.range_panel, with_peaks.session
    type_without_enter(panel.threshold, "9.9")
    type_without_enter(panel.range_low, "2.2")

    with_peaks.action_fit.trigger()

    assert session.saturation_threshold == 9.9
    assert session.range_bounds()[0] == 2.2
    assert (panel.threshold.text(), panel.range_low.text()) == ("9.9", "2.2")
    assert session.fit_result is not None
    used = session.spectrum.absorbance[session.fit_mask()]
    assert session.fit_result.point_count == len(used)
    assert not np.any(used >= 10)


def test_both_bounds_typed_without_enter_are_taken_together(with_peaks):
    # Taken one at a time, the new lower bound would lie above the old upper one.
    with_peaks.session.set_range(1.6, 2.0)
    with_peaks.refresh()
    type_without_enter(with_peaks.range_panel.range_low, "2.2")
    type_without_enter(with_peaks.range_panel.range_high, "5")

    with_peaks.action_fit.trigger()

    assert with_peaks.session.range_bounds() == (2.2, 5.0)
    assert with_peaks.session.fit_result is not None


@pytest.mark.parametrize(
    ("which", "text", "section", "message"),
    [
        ("range_low", "abc", "range", "error.input.not_a_number"),
        ("threshold", "abc", "saturation", "error.input.not_a_number"),
        ("formula", "A +", "formula", "error.formula.syntax"),
    ],
)
def test_fit_does_not_run_over_a_panel_value_that_cannot_be_used(
    fitted, which, text, section, message
):
    before, peaks = fitted.session.fit_result, fitted.session.peaks()
    type_without_enter(getattr(fitted.range_panel, which), text)

    fitted.action_fit.trigger()

    assert fitted.session.fit_result is before
    assert fitted.session.peaks() == peaks
    assert fitted.range_panel.error_text(section) == STRINGS[message][0]


def test_a_refused_panel_value_does_not_throw_away_another_typed_one(with_peaks):
    type_without_enter(with_peaks.range_panel.range_low, "abc")
    type_without_enter(with_peaks.range_panel.threshold, "9.9")

    with_peaks.action_fit.trigger()

    assert with_peaks.session.saturation_threshold == 9.9
    assert with_peaks.session.fit_result is None


def test_a_formula_typed_without_enter_is_in_force_before_fit(with_peaks, warnings_shown):
    type_without_enter(with_peaks.range_panel.formula, "A*E")

    with_peaks.action_fit.trigger()

    # A new formula removes the peaks, so there is nothing left to fit: never the old y.
    assert with_peaks.session.y_formula == "A*E"
    assert with_peaks.session.fit_result is None
    assert [text for _, text in warnings_shown] == [
        STRINGS["error.fit.body"][0].format(reason=STRINGS["error.fit.no_peaks"][0])
    ]


def test_results_are_those_of_the_values_just_typed(fitted):
    type_without_enter(fitted.range_panel.threshold, "9.9")

    fitted.action_results.trigger()

    assert fitted.session.saturation_threshold == 9.9
    assert fitted.session.fit_result is None  # it was fitted with the saturated points


def test_results_are_not_shown_over_a_panel_value_that_cannot_be_used(fitted):
    type_without_enter(fitted.range_panel.threshold, "abc")

    fitted.action_results.trigger()

    assert not fitted.results_window.isVisible()


@pytest.mark.parametrize("action", ["action_export_excel", "action_export_png"])
def test_export_takes_a_typed_value_before_asking_for_a_name(fitted, action, monkeypatch):
    seen = []
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *a, **k: seen.append(fitted.session.saturation_threshold) or ("", ""),
    )
    type_without_enter(fitted.range_panel.threshold, "9.9")

    getattr(fitted, action).trigger()

    assert seen == [9.9]  # in force already when the name is asked for
    assert fitted.session.fit_result is None  # so what would be saved is manual


@pytest.mark.parametrize("action", ["action_export_excel", "action_export_png"])
def test_a_typed_formula_that_removes_the_peaks_leaves_nothing_to_export(
    fitted, action, monkeypatch, warnings_shown
):
    asked = []
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **k: asked.append(a) or ("", "")
    )
    type_without_enter(fitted.range_panel.formula, "A*E")

    getattr(fitted, action).trigger()

    assert not asked
    assert [text for _, text in warnings_shown] == [STRINGS["error.export.no_peaks"][0]]


@pytest.mark.parametrize("action", ["action_export_excel", "action_export_png"])
def test_nothing_is_exported_over_a_panel_value_that_cannot_be_used(fitted, action, monkeypatch):
    asked = []
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **k: asked.append(a) or ("", "")
    )
    type_without_enter(fitted.range_panel.threshold, "abc")

    getattr(fitted, action).trigger()

    assert not asked


# Subtract


@pytest.fixture
def with_anchors(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file(SATURATED))
    for energy in (1.6, 2.0):
        window.session.add_anchor(energy, 0.0)
    window.refresh()
    return window


def test_subtract_takes_the_values_just_typed(with_anchors):
    panel, session = with_anchors.range_panel, with_anchors.session
    type_without_enter(panel.threshold, "9.9")
    type_without_enter(panel.range_low, "1.7")
    type_without_enter(panel.range_high, "5")

    with_anchors.baseline_panel.subtract.click()

    assert session.saturation_threshold == 9.9
    assert session.range_bounds() == (1.7, 5.0)
    assert session.subtraction is not None


def test_subtract_never_uses_the_y_that_a_typed_formula_replaces(with_anchors):
    type_without_enter(with_anchors.range_panel.formula, "A*E")

    with_anchors.baseline_panel.subtract.click()

    # The new formula removes the anchors, which were in the old y's units.
    assert with_anchors.session.y_formula == "A*E"
    assert with_anchors.session.subtraction is None
    assert with_anchors.baseline_panel.error_text() == (
        STRINGS["error.input.baseline_too_few_anchors"][0]
    )


@pytest.mark.parametrize(
    ("which", "text", "section"),
    [
        ("range_low", "abc", "range"),
        ("threshold", "abc", "saturation"),
        ("formula", "A +", "formula"),
    ],
)
def test_nothing_is_subtracted_over_a_panel_value_that_cannot_be_used(
    with_anchors, which, text, section
):
    type_without_enter(getattr(with_anchors.range_panel, which), text)

    with_anchors.baseline_panel.subtract.click()

    assert with_anchors.session.subtraction is None
    assert with_anchors.range_panel.error_text(section)


def test_subtract_takes_a_peak_value_typed_without_enter(with_anchors):
    session = with_anchors.session
    key = session.add_peak(3.0, 1.0)
    with_anchors.refresh()
    field = with_anchors.peak_table.value_field(key, "height")
    type_without_enter(field, "0,5")

    with_anchors.baseline_panel.subtract.click()

    assert session.peaks()[0].height == 0.5
    assert session.subtraction is not None


# The axis switch


@pytest.fixture
def answered(monkeypatch):
    """Press this button of the next question; collects the questions asked."""
    asked = []

    def answer(key="peaks.axis_confirm"):
        def press(box):
            asked.append(box.text())
            next(b for b in box.buttons() if b.text() == STRINGS[key][0]).click()

        monkeypatch.setattr(QMessageBox, "exec", press)
        return asked

    return answer


def test_bounds_typed_without_enter_are_read_in_the_axis_they_were_typed_in(
    with_anchors, answered
):
    answered()
    panel = with_anchors.range_panel
    type_without_enter(panel.range_low, "2.2")  # eV
    type_without_enter(panel.threshold, "9.9")

    with_anchors.action_axis[AxisUnit.NM].trigger()

    session = with_anchors.session
    assert session.axis is AxisUnit.NM
    assert session.saturation_threshold == 9.9
    assert session.range_bounds()[1] == pytest.approx(1239.84193 / 2.2)
    assert float(panel.range_high.text()) == pytest.approx(1239.84193 / 2.2, abs=0.01)


def test_the_axis_stays_over_a_panel_value_that_cannot_be_used(with_peaks, answered):
    asked = answered()
    type_without_enter(with_peaks.range_panel.threshold, "abc")

    with_peaks.action_axis[AxisUnit.NM].trigger()

    assert asked == []  # no question about peaks for a switch that will not happen
    assert with_peaks.session.axis is AxisUnit.EV
    assert with_peaks.action_axis[AxisUnit.EV].isChecked()
    assert len(with_peaks.session.peaks()) == 3
    assert with_peaks.range_panel.error_text("saturation")


def test_a_formula_typed_without_enter_is_applied_before_the_axis_changes(
    with_peaks, answered
):
    asked = answered()
    type_without_enter(with_peaks.range_panel.formula, "A*E")

    with_peaks.action_axis[AxisUnit.NM].trigger()

    # The formula removed the peaks, so there is nothing to ask about.
    assert asked == []
    assert (with_peaks.session.y_formula, with_peaks.session.axis) == ("A*E", AxisUnit.NM)


def test_a_typed_peak_value_is_kept_when_the_axis_change_is_cancelled(with_peaks, answered):
    asked = answered("peaks.axis_cancel")
    key = with_peaks.session.peaks()[0].id
    type_without_enter(with_peaks.peak_table.value_field(key, "height"), "0,5")

    with_peaks.action_axis[AxisUnit.NM].trigger()

    assert len(asked) == 1
    assert with_peaks.session.axis is AxisUnit.EV
    assert with_peaks.session.peaks()[0].height == 0.5


def test_nothing_typed_is_taken_for_a_click_on_the_axis_already_shown(with_peaks):
    type_without_enter(with_peaks.range_panel.threshold, "9.9")

    with_peaks.action_axis[AxisUnit.EV].trigger()

    assert with_peaks.session.saturation_threshold is None
