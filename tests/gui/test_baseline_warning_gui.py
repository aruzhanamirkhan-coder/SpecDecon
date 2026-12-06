"""GUI smoke test: the warning in the baseline panel after Subtract."""

import pytest
from PySide6.QtGui import QFont

from specdecon.core import AxisUnit
from specdecon.i18n import Language


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    window.action_axis[AxisUnit.NM].trigger()
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    return window


def place_tail_anchors(window):
    return {nm: window.session.add_anchor(float(nm), 0.0) for nm in (550, 650, 710, 800)}


def test_subtract_warns_only_while_the_baseline_runs_above_the_spectrum(opened):
    panel = opened.baseline_panel
    ids = place_tail_anchors(opened)
    opened.refresh()

    panel.subtract.click()

    assert panel.warning_text() == ""

    opened.session.set_snap_to_spectrum(False)
    opened.session.move_anchor(ids[650], 650.0, 0.09)  # well above A = 0.056 there
    opened.refresh()
    assert panel.warning_text() == ""  # nothing is subtracted yet
    anchors = opened.session.anchors()

    panel.subtract.click()

    ((low, high),) = opened.session.baseline_above_regions()
    where = f"{low:.0f}–{high:.0f}"
    assert "выше спектра" in panel.warning_text()
    assert f"{where} нм" in panel.warning_text()
    assert opened.session.anchors() == anchors  # a warning only

    opened.action_language[Language.EN].trigger()

    assert "above the spectrum" in panel.warning_text()
    assert "under the spectrum" in panel.warning_text()
    assert f"{where} nm" in panel.warning_text()

    opened.action_axis[AxisUnit.EV].trigger()

    ((low, high),) = opened.session.baseline_above_regions()
    assert f"{low:.2f}–{high:.2f} eV" in panel.warning_text()


def test_many_places_are_not_all_listed(opened):
    opened.session.set_baseline_interpolation("Line")
    opened.session.set_snap_to_spectrum(False)
    spectrum = opened.session.spectrum
    # A zigzag about the tail: above it at every other anchor.
    for index, nm in enumerate(range(520, 801, 20)):
        a = float(spectrum.absorbance[spectrum.wavelength_nm == nm][0])
        opened.session.add_anchor(float(nm), a + (0.03 if index % 2 else -0.03))
    opened.refresh()

    opened.baseline_panel.subtract.click()

    assert len(opened.session.baseline_above_regions()) > 3
    text = opened.baseline_panel.warning_text()
    assert text.count("–") == 3 and "…" in text


def test_the_warning_is_scrolled_into_view(opened, qtbot):
    """On a small screen, Subtract and what appears under it can be below the fold."""
    panel = opened.baseline_panel
    ids = place_tail_anchors(opened)
    opened.session.set_snap_to_spectrum(False)
    opened.session.move_anchor(ids[650], 650.0, 0.09)
    opened.refresh()
    qtbot.wait(50)

    panel.subtract.click()
    qtbot.wait(50)

    assert panel.warning_text()
    assert panel.warning_is_in_full_view()


@pytest.fixture
def small_font(qapp):
    """9 pt, the size of the Windows interface font. Request it before the window."""
    usual = qapp.font()
    small = QFont(usual)
    small.setPointSize(9)
    qapp.setFont(small)
    yield
    qapp.setFont(usual)


def test_the_warning_is_scrolled_into_view_when_it_wraps_late(small_font, opened, qtbot):
    """The warning gets its final height only once the panel has its final width."""
    opened.resize(1000, 800)
    test_the_warning_is_scrolled_into_view(opened, qtbot)
