"""The suggested peaks on the spectrum plot: an arrow and "S1" above each place.

For looking at only. They are accepted or dismissed in the peaks panel, so that a
click on the plot keeps meaning what it did.
"""

from collections.abc import Sequence

import pyqtgraph as pg

_COLOR = "#a8005c"  # apart from the colours of the curves and peak handles
_ARROW_PX = 12


class SuggestionLayer:
    def __init__(self, plot_item: pg.PlotItem) -> None:
        self._plot_item = plot_item
        self._markers: list[tuple[pg.ArrowItem, pg.TextItem]] = []

    def set_suggestions(self, suggestions: Sequence[tuple[str, float, float]]) -> None:
        """(name, x, y) of each; the arrow points down at (x, y)."""
        while len(self._markers) > len(suggestions):
            for item in self._markers.pop():
                self._plot_item.removeItem(item)
        while len(self._markers) < len(suggestions):
            self._markers.append(self._new_marker())
        for (arrow, label), (name, x, y) in zip(self._markers, suggestions):
            arrow.setPos(x, y)
            label.setText(name)
            label.setPos(x, y)

    def _new_marker(self) -> tuple[pg.ArrowItem, pg.TextItem]:
        arrow = pg.ArrowItem(
            angle=-90,  # pointing down
            headLen=_ARROW_PX,
            tipAngle=40,
            pen=pg.mkPen(_COLOR),
            brush=pg.mkBrush(_COLOR),
        )
        # The anchor above 1 lifts the name clear of the arrow.
        label = pg.TextItem(color=_COLOR, anchor=(0.5, 1.5), fill=pg.mkBrush(255, 255, 255, 200))
        for item in (arrow, label):
            item.setZValue(12)
            # A suggestion must not rescale the plot.
            self._plot_item.addItem(item, ignoreBounds=True)
        return arrow, label

    # What is on screen, for tests.

    def markers(self) -> list[tuple[str, float, float]]:
        return [
            (label.textItem.toPlainText(), float(arrow.pos().x()), float(arrow.pos().y()))
            for arrow, label in self._markers
        ]
