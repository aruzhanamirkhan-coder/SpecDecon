"""Guards what the other GUI tests rely on, so that its absence is reported as itself."""

from PySide6.QtGui import QFontDatabase


def test_the_test_window_has_fonts_and_a_plot_wide_enough_for_the_mouse(window):
    # Without fonts the side panels swell and squeeze the plot (see tests/conftest.py).
    assert QFontDatabase.families(), "Qt found no fonts"
    assert window.plot.plot_width() >= 300
