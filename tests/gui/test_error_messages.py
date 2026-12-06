"""GUI smoke tests: wherever a refused value is explained, its details are filled in."""

import pytest

from specdecon.core import InputError, InputErrorReason
from specdecon.i18n import STRINGS


def refuse(*args, **kwargs):
    """A refusal whose message has a placeholder."""
    raise InputError(InputErrorReason.FWHM_TOO_SMALL, low="0.125")


EXPECTED = STRINGS["error.input.fwhm_too_small"][0].format(low="0.125")


@pytest.fixture
def opened(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    return window


def test_the_range_panel_fills_in_an_errors_details(opened, monkeypatch):
    monkeypatch.setattr(opened.session, "set_range", refuse)

    opened.range_panel.set_range(2.0, 3.0)

    assert opened.range_panel.error_text("range") == EXPECTED


def test_the_baseline_panel_fills_in_an_errors_details(opened, monkeypatch):
    monkeypatch.setattr(opened.session, "subtract_baseline", refuse)

    opened.baseline_panel.subtract.click()

    assert opened.baseline_panel.error_text() == EXPECTED


def test_a_peak_refused_on_the_plot_is_explained_under_the_peak_table(opened, monkeypatch):
    monkeypatch.setattr(opened.session, "add_peak", refuse)
    opened.action_peak_mode.trigger()

    opened.plot.peak_added.emit(3.0, 0.2)

    assert opened.peak_table.error_text() == EXPECTED
