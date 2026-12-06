"""Small plot pieces shared by the plot's layers."""

import pyqtgraph as pg

LEFT_AXIS_WIDTH = 70  # the same on both plots, so that their x axes line up


class PassiveScatter(pg.ScatterPlotItem):
    """Points for looking at: they never keep a click from the plot underneath."""

    def mouseClickEvent(self, event) -> None:
        event.ignore()
