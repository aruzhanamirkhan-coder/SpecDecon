"""The buttons of the editing modes stand out while their mode is on."""

import pytest
from PySide6.QtGui import QColor


def mean_color(widget) -> QColor:
    image = widget.grab().toImage()
    red = green = blue = count = 0
    for y in range(2, image.height() - 2, 2):
        for x in range(2, image.width() - 2, 2):
            pixel = image.pixelColor(x, y)
            red, green, blue, count = (
                red + pixel.red(), green + pixel.green(), blue + pixel.blue(), count + 1
            )
    return QColor(red // count, green // count, blue // count)


def is_bright_blue(color: QColor) -> bool:
    return color.blue() > 150 and color.blue() > color.red() + 60


@pytest.mark.parametrize("mode", ["baseline", "peaks", "magnifier"])
def test_every_button_of_a_mode_is_bright_blue_only_while_it_is_on(window, mode):
    action = {
        "baseline": window.action_baseline_mode,
        "peaks": window.action_peak_mode,
        "magnifier": window.action_zoom_box,
    }[mode]
    buttons = window.mode_buttons(action)
    assert buttons  # the toolbar's, and the side panel's where there is one
    window.show()

    assert not any(is_bright_blue(mean_color(button)) for button in buttons)
    action.setChecked(True)
    assert all(is_bright_blue(mean_color(button)) for button in buttons)
    action.setChecked(False)
    assert not any(is_bright_blue(mean_color(button)) for button in buttons)
