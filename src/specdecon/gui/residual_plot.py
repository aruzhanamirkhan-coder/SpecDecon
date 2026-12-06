"""The residual (data minus the sum of peaks) under the spectrum, with R² after a fit."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt

from specdecon.core.labels import RESIDUAL_LABEL
from specdecon.gui.plot_items import LEFT_AXIS_WIDTH


class ResidualPlot(pg.PlotWidget):
    """Shows the same x as the plot it follows. Its y always fits the residual."""

    def __init__(self, followed: pg.PlotWidget, parent=None) -> None:
        super().__init__(parent, background="w")
        plot_item = self.getPlotItem()
        plot_item.setMenuEnabled(False)  # English only
        plot_item.hideButtons()
        plot_item.setMouseEnabled(x=False, y=False)  # zoom and pan on the spectrum
        for side in ("left", "bottom"):
            axis = self.getAxis(side)
            axis.setPen("k")
            axis.setTextPen("k")
            axis.enableAutoSIPrefix(False)
        self.getAxis("left").setWidth(LEFT_AXIS_WIDTH)
        self.setLabel("left", RESIDUAL_LABEL)
        zero = pg.InfiniteLine(angle=0, pos=0.0, pen=pg.mkPen("#888888", style=Qt.PenStyle.DashLine))
        plot_item.addItem(zero, ignoreBounds=True)
        self._curve = self.plot(pen=pg.mkPen("k", width=1), antialias=True)
        self._r_squared = pg.LabelItem(color="k", size="11pt")
        self._r_squared.setParentItem(plot_item.getViewBox())
        self._r_squared.anchor((1, 0), (1, 0), (-8, 0))
        self._r_squared_text = ""
        self.setMinimumHeight(90)
        view = plot_item.getViewBox()
        view.enableAutoRange(x=False, y=True)
        followed_view = followed.getPlotItem().getViewBox()
        followed_view.sigXRangeChanged.connect(self._follow)
        self._follow(followed_view, followed_view.viewRange()[0])

    def _follow(self, _view, x_range) -> None:
        self.setXRange(*x_range, padding=0)

    def set_residual(self, curve: tuple[np.ndarray, np.ndarray] | None) -> None:
        """Gaps (NaN) are the points that take no part in a fit."""
        if curve is None:
            self._curve.setData([], [])
        else:
            self._curve.setData(*curve, connect="finite")

    def set_r_squared(self, text: str) -> None:
        self._r_squared_text = text
        self._r_squared.setText(text)
        self._r_squared.setVisible(bool(text))

    # What is on screen, for tests.

    def curve_data(self) -> tuple[np.ndarray, np.ndarray]:
        x, y = self._curve.getData()
        return (np.empty(0), np.empty(0)) if x is None else (x, y)

    def r_squared_text(self) -> str:
        return self._r_squared_text

    def x_view_range(self) -> tuple[float, float]:
        low, high = self.getPlotItem().viewRange()[0]
        return low, high

    def axis_title(self, side: str) -> str:
        return self.getAxis(side).labelText
