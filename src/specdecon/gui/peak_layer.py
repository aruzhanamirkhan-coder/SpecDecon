"""The peaks on the spectrum plot: one curve each, their sum, and the mouse handles.

Each peak has a round handle on its apex (center and height) and a square one on
each side at half height (width). The layer draws what it is given; what the mouse
does with a handle is decided by the plot.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt

from specdecon.core import Peak, PeakCurves
from specdecon.core.labels import SUM_LABEL, peak_label
from specdecon.gui.plot_items import PassiveScatter

# Apart from the colours of the spectrum, baseline, subtracted curve and sum.
_PEAK_COLORS = ("#7b2fbf", "#0086d6", "#8d5524", "#00a0a0", "#7c8a00", "#5c5ccf")
_SUM_COLOR = "#e0115f"


class HandleKind(StrEnum):
    APEX = "apex"
    SIDE = "side"


@dataclass(frozen=True)
class Handle:
    peak_id: int
    kind: HandleKind
    x: float
    y: float


class PeakLayer:
    def __init__(self, plot_item: pg.PlotItem) -> None:
        self._plot_item = plot_item
        self._curves: list[pg.PlotDataItem] = []
        self._sum = pg.PlotDataItem(
            pen=pg.mkPen(_SUM_COLOR, width=2, style=Qt.PenStyle.DashLine), antialias=True
        )
        # ignoreBounds throughout: a peak being dragged must not rescale the plot.
        plot_item.addItem(self._sum, ignoreBounds=True)
        self._points = PassiveScatter(pen=pg.mkPen("k"))
        self._points.setZValue(11)
        plot_item.addItem(self._points, ignoreBounds=True)
        self._handles: list[Handle] = []
        self._handles_visible = False
        self._edge_bands: list[bool] = []  # for each curve, for the legend

    def set_peaks(self, peaks: Sequence[Peak], curves: PeakCurves | None) -> None:
        self._set_curve_count(len(peaks))
        self._edge_bands = [peak.edge is not None for peak in peaks]
        self._handles = []
        for item, peak, (_, y) in zip(self._curves, peaks, curves.peaks if curves else ()):
            item.setPen(pg.mkPen(peak_color(peak.id), width=1.5))
            item.setData(curves.x, y)
            left, right = peak.half_maximum_points()
            self._handles += [
                Handle(peak.id, kind, x, y_at)
                for kind, (x, y_at) in (
                    (HandleKind.APEX, peak.apex),
                    (HandleKind.SIDE, left),
                    (HandleKind.SIDE, right),
                )
            ]
        self._sum.setData(*((curves.x, curves.total) if curves else ([], [])))
        self._draw_handles()

    def set_handles_visible(self, visible: bool) -> None:
        self._handles_visible = visible
        self._draw_handles()

    def handles(self) -> list[Handle]:
        """The handles that are on screen, those of the newest peak last."""
        return list(self._handles) if self._handles_visible else []

    def legend_entries(self) -> list[tuple[pg.PlotDataItem, str]]:
        if not self._curves:
            return []
        named = zip(self._curves, self._edge_bands)
        entries = [
            (curve, peak_label(number, edge_band))
            for number, (curve, edge_band) in enumerate(named, start=1)
        ]
        return [*entries, (self._sum, SUM_LABEL)]

    def _set_curve_count(self, count: int) -> None:
        while len(self._curves) < count:
            curve = pg.PlotDataItem(antialias=True)
            self._plot_item.addItem(curve, ignoreBounds=True)
            self._curves.append(curve)
        while len(self._curves) > count:
            self._plot_item.removeItem(self._curves.pop())

    def _draw_handles(self) -> None:
        self._points.setData(
            [
                {
                    "pos": (handle.x, handle.y),
                    "symbol": "o" if handle.kind is HandleKind.APEX else "s",
                    "size": 12 if handle.kind is HandleKind.APEX else 9,
                    "brush": pg.mkBrush(peak_color(handle.peak_id)),
                }
                for handle in self.handles()
            ]
        )

    # What is on screen, for tests.

    def curve_data(self) -> list[tuple[np.ndarray, np.ndarray]]:
        return [curve.getData() for curve in self._curves]

    def sum_data(self) -> tuple[np.ndarray, np.ndarray]:
        x, y = self._sum.getData()
        return (np.empty(0), np.empty(0)) if x is None else (x, y)

    def handle_positions(self) -> list[tuple[float, float]]:
        x, y = self._points.getData()
        return list(zip(x.tolist(), y.tolist()))


def peak_color(peak_id: int) -> str:
    """A peak keeps its colour while others are added or removed."""
    return _PEAK_COLORS[(peak_id - 1) % len(_PEAK_COLORS)]
