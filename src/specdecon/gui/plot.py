"""The spectrum plot: the fit axis below, a companion unit (nm, or eV over nm) on top.

At most one editing mode is on (see EditMode). In baseline mode a click adds an
anchor; in peak mode a double-click adds a peak. In both, the left button drags
what it takes hold of (an anchor or a peak's handle) and the right button deletes
it. The plot only reports what the mouse did; the window passes it to the session
and gives the plot the result to draw.

With the magnifier on (see set_zoom_box), the left button instead draws a box to
zoom into, and an editing mode that is on is set aside until it is off again.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

import html

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtWidgets import QGraphicsRectItem

from specdecon.core import BaselineDrawing, FitAxis, Peak, PeakCurves
from specdecon.core.labels import (
    ABSORBANCE_LABEL,
    BACKGROUND_PREVIEW_LABEL,
    BASELINE_LABEL,
    SPECTRUM_LABEL,
    SUBTRACTED_LABEL,
    X_AXIS_LABELS,
    axis_label,
)
from specdecon.core.units import (
    BUILT_IN_SCALES,
    Scale,
    companion_labels,
    companion_ticks,
)
from specdecon.gui.peak_layer import Handle, HandleKind, PeakLayer
from specdecon.gui.plot_items import LEFT_AXIS_WIDTH, PassiveScatter
from specdecon.gui.suggestion_layer import SuggestionLayer

_MIN_TICK_SPACING_PX = 55
_MARKER_COLOR = "#1f5fbf"
_SATURATED_COLOR = "#d0021b"
_TRIMMED_SHADE = (128, 128, 128, 55)
_BASELINE_COLOR = "#e07b00"
_PREVIEW_COLOR = "#8b0000"  # of the fitted background compared with the baseline
_SUBTRACTED_COLOR = "#12805c"
_GRAB_RADIUS_PX = 9  # how close to an anchor or handle the mouse takes hold of it
_ZOOM_BOX_COLOR = "#1f5fbf"
_ZOOM_BOX_FILL = (31, 95, 191, 40)
_MIN_ZOOM_BOX_PX = 5  # a box thinner than this is a slip of the hand


class EditMode(StrEnum):
    BASELINE = "baseline"
    PEAKS = "peaks"


@dataclass(frozen=True)
class _Grip:
    """Something the mouse can take hold of in the current editing mode."""

    key: tuple  # what it is, the same while it is dragged
    x: float
    y: float
    cursor: Qt.CursorShape  # shows which way it can be dragged
    move: Callable[[float, float], None]
    delete: Callable[[], None]


class CompanionAxis(pg.AxisItem):
    """A secondary axis showing another unit over the fit axis, such as nm over eV."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._scales: tuple[Scale, Scale] | None = None  # the fit axis, the one shown

    def set_scales(self, scales: tuple[Scale, Scale] | None) -> None:
        if scales != self._scales:
            self._scales = scales
            self.picture = None  # draw the ticks afresh
            self.update()

    def tickValues(self, minVal, maxVal, size):
        low, high = sorted((minVal, maxVal))
        if self._scales is None or size <= 0 or not high > low:
            return []
        min_gap = _MIN_TICK_SPACING_PX * (high - low) / size
        return [(high - low, companion_ticks(low, high, min_gap, *self._scales))]

    def tickStrings(self, values, scale, spacing):
        return [] if self._scales is None else companion_labels(values, *self._scales)


class _PassiveSample(pg.ItemSample):
    def mouseClickEvent(self, event) -> None:  # pyqtgraph would hide the curve
        event.ignore()


class _PassiveLegend(pg.LegendItem):
    """A fixed legend. pyqtgraph's own can be dragged, which would block anchors."""

    def hoverEvent(self, event) -> None:
        pass

    def mouseDragEvent(self, event) -> None:
        event.ignore()


class _ViewBox(pg.ViewBox):
    """Offers the mouse to the editing mode first; anything it declines zooms and pans."""

    def __init__(self) -> None:
        super().__init__()
        self.editor: "SpectrumPlot | None" = None

    @property
    def draws_zoom_box(self) -> bool:
        return self.state["mouseMode"] == pg.ViewBox.RectMode

    def set_draws_zoom_box(self, on: bool) -> None:
        """Whether a drag with the left button draws a box to zoom into, or pans."""
        if on == self.draws_zoom_box:
            return
        if on:
            self.setMouseMode(pg.ViewBox.RectMode)
            # pyqtgraph's own box is pale yellow: hardly to be seen on white.
            box = QGraphicsRectItem(0, 0, 1, 1)
            box.setPen(pg.mkPen(_ZOOM_BOX_COLOR, width=1.5, style=Qt.PenStyle.DashLine))
            box.setBrush(pg.mkBrush(_ZOOM_BOX_FILL))
            box.setZValue(1e9)
            box.hide()
            self.rbScaleBox = box
            self.addItem(box, ignoreBounds=True)
        else:
            self.rbScaleBox = None  # removes it; setMouseMode would only forget it
            self.setMouseMode(pg.ViewBox.PanMode)

    def showAxRect(self, ax, **kwargs) -> None:
        # Exactly the box that was drawn: pyqtgraph would add a margin around it.
        super().showAxRect(ax, padding=0, **kwargs)

    def mouseClickEvent(self, event) -> None:
        if self.editor is not None and self.editor.edit_click(event):
            event.accept()
        else:
            super().mouseClickEvent(event)

    def mouseDragEvent(self, event, axis=None) -> None:
        # axis is set when the drag is on an axis rather than on the plot itself.
        if axis is None and self.editor is not None and self.editor.edit_drag(event):
            event.accept()
        elif axis is None and self.draws_zoom_box and _ends_a_tiny_box(event):
            self.rbScaleBox.hide()
            event.accept()
        else:
            super().mouseDragEvent(event, axis)


def _ends_a_tiny_box(event) -> bool:
    """True at the end of a box too thin to be meant. It would blow one axis up."""
    if event.button() == Qt.MouseButton.RightButton or not event.isFinish():
        return False
    size = event.scenePos() - event.buttonDownScenePos()
    return min(abs(size.x()), abs(size.y())) < _MIN_ZOOM_BOX_PX


class SpectrumPlot(pg.PlotWidget):
    """Draws what it is given. The view changes when reset_view() or the user says so.

    The one exception: after Subtract it may be widened to show the result, but never
    once the user has zoomed or panned (see include_subtracted).
    """

    # A drag that changes things begins and ends: of a range marker, an anchor or a
    # peak's handle. All that is signalled in between belongs to that one drag.
    drag_started = Signal()
    drag_finished = Signal()
    # The user is moving a range marker: the two marker positions, lower one first.
    range_dragged = Signal(float, float)
    # Anchor editing, in data coordinates. The ints are the ids given to set_anchors().
    anchor_added = Signal(float, float)
    anchor_moved = Signal(int, float, float)
    anchor_deleted = Signal(int)
    # Peak editing, in data coordinates. The ints are the ids of the peaks.
    peak_added = Signal(float, float)
    peak_moved = Signal(int, float, float)  # the apex was dragged here
    peak_side_moved = Signal(int, float)  # a side handle was dragged to this x
    peak_deleted = Signal(int)

    def __init__(self, parent=None) -> None:
        view_box = _ViewBox()
        super().__init__(
            parent,
            background="w",
            viewBox=view_box,
            axisItems={"top": CompanionAxis(orientation="top")},
        )
        view_box.editor = self
        self._view_box = view_box
        self._user_chose_view = False  # zoomed or panned since the last reset_view()
        # Mouse zooming and panning, on the plot or an axis, and the magnifier's box.
        view_box.sigRangeChangedManually.connect(self._keep_view)
        self._edit_mode: EditMode | None = None
        self._anchors: list[tuple[int, float, float]] = []  # (id, x, y) as drawn
        self._grabbed: tuple[_Grip, pg.Point] | None = None  # as grabbed, offset from mouse
        self._dragging = False  # between drag_started and drag_finished
        plot_item = self.getPlotItem()
        plot_item.showAxis("top")
        # pyqtgraph's own menu and button are English only; the window offers "reset view".
        plot_item.setMenuEnabled(False)
        plot_item.hideButtons()
        for side in ("left", "bottom", "top"):
            axis = self.getAxis(side)
            axis.setPen("k")
            axis.setTextPen("k")
            axis.enableAutoSIPrefix(False)
        self.getAxis("left").setWidth(LEFT_AXIS_WIDTH)
        self.setLabel("left", ABSORBANCE_LABEL)
        self._spectrum_curve = self.plot(pen=pg.mkPen("k", width=1.5), antialias=True)
        self._saturated = PassiveScatter(
            size=8, pen=pg.mkPen(None), brush=pg.mkBrush(_SATURATED_COLOR)
        )
        # ignoreBounds: only the spectrum decides what "show whole spectrum" shows.
        plot_item.addItem(self._saturated, ignoreBounds=True)
        # Part of "show whole spectrum": it lies near zero, below the measured data.
        self._subtracted_curve = self.plot(
            pen=pg.mkPen(_SUBTRACTED_COLOR, width=1.5), antialias=True
        )
        self._baseline_curve = pg.PlotDataItem(
            pen=pg.mkPen(_BASELINE_COLOR, width=2), antialias=True
        )
        # ignoreBounds: an anchor dragged far away must not rescale the plot.
        plot_item.addItem(self._baseline_curve, ignoreBounds=True)
        # Dashed where it is only held level, short of an end the anchors do not reach.
        self._held_baseline = pg.PlotDataItem(
            pen=pg.mkPen(_BASELINE_COLOR, width=2, style=Qt.PenStyle.DashLine), antialias=True
        )
        plot_item.addItem(self._held_baseline, ignoreBounds=True)
        self._background_preview = pg.PlotDataItem(
            pen=pg.mkPen(_PREVIEW_COLOR, width=2, style=Qt.PenStyle.DashLine), antialias=True
        )
        # ignoreBounds: a steep rise must not rescale the plot.
        plot_item.addItem(self._background_preview, ignoreBounds=True)
        self._anchor_points = PassiveScatter(
            size=11, pen=pg.mkPen("k"), brush=pg.mkBrush(_BASELINE_COLOR)
        )
        self._anchor_points.setZValue(10)
        plot_item.addItem(self._anchor_points, ignoreBounds=True)
        self._peaks = PeakLayer(plot_item)
        self._suggestions = SuggestionLayer(plot_item)
        self._legend_entries: list[tuple[pg.PlotDataItem, str]] = []
        self._legend = _PassiveLegend(
            labelTextColor="k", brush=pg.mkBrush(255, 255, 255, 220), sampleType=_PassiveSample
        )
        self._legend.setParentItem(view_box)
        self._legend.setVisible(False)
        self._trimmed = [self._shade(), self._shade()]  # below and above the range
        self._markers = [self._range_marker(), self._range_marker()]
        self._data_span = (0.0, 0.0)
        self.set_axis(FitAxis(), BUILT_IN_SCALES[FitAxis().unit])
        self.scene().sigMouseMoved.connect(self._show_cursor)

    def _shade(self) -> pg.LinearRegionItem:
        shade = pg.LinearRegionItem(
            movable=False, brush=pg.mkBrush(_TRIMMED_SHADE), pen=pg.mkPen(None)
        )
        shade.setZValue(-10)
        shade.setVisible(False)
        self.getPlotItem().addItem(shade, ignoreBounds=True)
        return shade

    def _range_marker(self) -> pg.InfiniteLine:
        marker = pg.InfiniteLine(
            angle=90,
            movable=True,
            pen=pg.mkPen(_MARKER_COLOR, width=2, style=Qt.PenStyle.DashLine),
            hoverPen=pg.mkPen(_MARKER_COLOR, width=4),
        )
        marker.setVisible(False)
        marker.sigDragged.connect(self._marker_dragged)
        marker.sigPositionChangeFinished.connect(lambda _line: self._end_drag())
        self.getPlotItem().addItem(marker, ignoreBounds=True)
        return marker

    def _marker_dragged(self, _line) -> None:
        if not self._dragging:  # the marker reports each step, not the start
            self._begin_drag()
        low, high = sorted(marker.value() for marker in self._markers)
        self.range_dragged.emit(low, high)

    @property
    def is_dragging(self) -> bool:
        return self._dragging

    def _begin_drag(self) -> None:
        self._end_drag()
        self._dragging = True
        self.drag_started.emit()

    def _end_drag(self) -> None:
        if self._dragging:
            self._dragging = False
            self.drag_finished.emit()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._end_drag()  # in case the release of the last one never arrived
        super().mousePressEvent(event)

    # Editing with the mouse

    def set_edit_mode(self, mode: EditMode | None) -> None:
        """While a mode is on, the mouse works on its objects and the range markers stay put."""
        self._edit_mode = mode
        self._release_mouse()
        self._draw_anchors()
        self._peaks.set_handles_visible(mode is EditMode.PEAKS)

    def _release_mouse(self) -> None:
        """Forget what the mouse held, after a change of what it works on."""
        self._grabbed = None
        self._end_drag()
        if self._view_box.draws_zoom_box:
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.viewport().unsetCursor()
        for marker in self._markers:
            marker.setMovable(self._edit_mode is None and not self._view_box.draws_zoom_box)
            marker.setMouseHover(False)

    def _editing(self) -> EditMode | None:
        """The mode the mouse edits in now: none while the magnifier is on."""
        return None if self._view_box.draws_zoom_box else self._edit_mode

    def edit_click(self, event) -> bool:
        """Handle a click in an editing mode. False leaves it to the plot."""
        left, right = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton
        if self._editing() is None or event.button() not in (left, right):
            return False
        grip = self._grip_at(event.scenePos())
        if event.button() == right:
            if grip is not None:
                grip.delete()
        elif grip is None:
            place = self._data_position(event.scenePos())
            if self._edit_mode is EditMode.BASELINE:
                self.anchor_added.emit(place.x(), place.y())
            elif event.double():  # a single click is too easy to make by accident
                self.peak_added.emit(place.x(), place.y())
        return True

    def edit_drag(self, event) -> bool:
        """Move what a drag started on. False leaves the drag to the plot."""
        if self._editing() is None or event.button() != Qt.MouseButton.LeftButton:
            return False
        if event.isStart():
            self._grabbed = None
            if (grip := self._grip_at(event.buttonDownScenePos())) is not None:
                # Keep it where it was relative to the mouse, so it does not jump.
                offset = pg.Point(grip.x, grip.y) - self._data_position(event.buttonDownScenePos())
                self._grabbed = (grip, offset)
                self._begin_drag()
        if self._grabbed is None:
            return False
        grip, offset = self._grabbed
        place = self._data_position(event.scenePos()) + offset
        if event.isFinish():
            self._grabbed = None
        # What was grabbed may have gone during the drag; the drag then does nothing more.
        if any(other.key == grip.key for other in self._grips()):
            grip.move(place.x(), place.y())
        if event.isFinish():
            self._end_drag()
        return True

    def _grips(self) -> list[_Grip]:
        match self._editing():
            case EditMode.BASELINE:
                return [self._anchor_grip(*anchor) for anchor in self._anchors]
            case EditMode.PEAKS:
                return [self._handle_grip(handle) for handle in self._peaks.handles()]
            case None:
                return []

    def _anchor_grip(self, key: int, x: float, y: float) -> _Grip:
        return _Grip(
            key=("anchor", key),
            x=x,
            y=y,
            cursor=Qt.CursorShape.SizeAllCursor,
            move=lambda new_x, new_y: self.anchor_moved.emit(key, new_x, new_y),
            delete=lambda: self.anchor_deleted.emit(key),
        )

    def _handle_grip(self, handle: Handle) -> _Grip:
        key = handle.peak_id
        # The two sides are equivalent: the width is measured from the center.
        sideways = handle.kind is HandleKind.SIDE

        def move(x: float, y: float) -> None:
            if sideways:
                self.peak_side_moved.emit(key, x)
            else:
                self.peak_moved.emit(key, x, y)

        return _Grip(
            key=("peak", key, handle.kind),
            x=handle.x,
            y=handle.y,
            cursor=Qt.CursorShape.SizeHorCursor if sideways else Qt.CursorShape.SizeAllCursor,
            move=move,
            delete=lambda: self.peak_deleted.emit(key),
        )

    def _grip_at(self, scene_position) -> _Grip | None:
        """The grip nearest to a screen position, if one is within reach.

        Of two equally near, the later one wins: it is drawn on top.
        """
        view = self.getPlotItem().getViewBox()
        nearest, reach = None, _GRAB_RADIUS_PX
        for grip in self._grips():
            gap = view.mapViewToScene(pg.Point(grip.x, grip.y)) - scene_position
            distance = float(np.hypot(gap.x(), gap.y()))
            if distance <= reach:
                nearest, reach = grip, distance
        return nearest

    def _show_cursor(self, scene_position) -> None:
        """Over something that can be dragged, the cursor says so."""
        if self._view_box.draws_zoom_box:
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            return
        grip = self._grabbed[0] if self._grabbed else self._grip_at(scene_position)
        if grip is None:
            self.viewport().unsetCursor()
        else:
            self.viewport().setCursor(grip.cursor)

    def _data_position(self, scene_position) -> pg.Point:
        return pg.Point(self.getPlotItem().getViewBox().mapSceneToView(scene_position))

    # Zooming. The mouse wheel, a drag on an axis and a right-button drag are pyqtgraph's.

    def set_zoom_box(self, on: bool) -> None:
        """The magnifier: while on, a left drag zooms into the box and nothing is edited."""
        self._view_box.set_draws_zoom_box(on)
        self._release_mouse()

    def zoom_by(self, factor: float, about: pg.Point | None = None) -> None:
        """Show ``factor`` times less of both axes (less than 1 shows more).

        ``about``, in data coordinates, stays where it is; by default the middle does.
        """
        self._view_box.scaleBy((1 / factor, 1 / factor), center=about)
        self._keep_view()  # pyqtgraph does not report this as the user's doing

    def _keep_view(self, *_) -> None:
        self._user_chose_view = True

    def viewportEvent(self, event) -> bool:
        # A trackpad pinch (macOS), which pyqtgraph does not handle.
        if (
            event.type() == QEvent.Type.NativeGesture
            and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture
        ):
            self._pinch(self.mapToScene(event.position().toPoint()), event.value())
            return True
        return super().viewportEvent(event)

    def _pinch(self, scene_position, value: float) -> None:
        """One step of a pinch: value is how much further apart the fingers got."""
        if self._view_box.sceneBoundingRect().contains(scene_position) and value > -1:
            self.zoom_by(1 + value, about=self._data_position(scene_position))

    # Content

    def set_anchors(self, anchors: list[tuple[int, float, float]]) -> None:
        """(id, x, y) of each baseline anchor. They are drawn only in baseline mode."""
        self._anchors = list(anchors)
        self._draw_anchors()

    def _draw_anchors(self) -> None:
        shown = self._anchors if self._edit_mode is EditMode.BASELINE else []
        self._anchor_points.setData(x=[a[1] for a in shown], y=[a[2] for a in shown])

    def set_baseline(self, drawing: BaselineDrawing | None) -> None:
        joined, held = (([], []), ()) if drawing is None else (drawing.joined, drawing.held)
        self._baseline_curve.setData(*joined)
        if held:
            # One item for all of them, with a gap (NaN) after each.
            x, y = (np.concatenate([np.append(part[i], np.nan) for part in held]) for i in (0, 1))
            self._held_baseline.setData(x, y, connect="finite")
        else:
            self._held_baseline.setData([], [])

    def set_background_preview(self, curve: tuple[np.ndarray, np.ndarray] | None) -> None:
        """A fitted background to compare with the baseline; None to show none."""
        if curve is None:
            self._background_preview.setData([], [])
        else:
            self._background_preview.setData(*curve, connect="finite")

    def set_subtracted(self, curve: tuple[np.ndarray, np.ndarray] | None) -> None:
        if curve is None:
            self._subtracted_curve.setData([], [])
        else:
            self._subtracted_curve.setData(*curve, connect="finite")

    def set_peaks(self, peaks: list[Peak], curves: PeakCurves | None) -> None:
        """The peaks and their sum. Their handles are drawn only in peak mode."""
        self._peaks.set_peaks(peaks, curves)

    def set_suggestions(self, suggestions: list[tuple[str, float, float]]) -> None:
        """(name, x, y) of each suggested peak; see SuggestionLayer."""
        self._suggestions.set_suggestions(suggestions)

    def update_legend(self) -> None:
        """Name the curves on screen; no legend while there is only the spectrum."""
        extra = [
            (curve, label)
            for curve, label in (
                (self._baseline_curve, BASELINE_LABEL),
                (self._background_preview, BACKGROUND_PREVIEW_LABEL),
                (self._subtracted_curve, SUBTRACTED_LABEL),
            )
            if _has_data(curve)
        ]
        extra += self._peaks.legend_entries()
        entries = [(self._spectrum_curve, SPECTRUM_LABEL), *extra] if extra else []
        if entries != self._legend_entries:  # not rebuilt at every step of a drag
            self._legend_entries = entries
            self._legend.clear()
            for curve, label in entries:
                self._legend.addItem(curve, label)
        self._legend.setVisible(bool(extra))
        self._legend.update()  # a curve may have changed colour

    def include_subtracted(self) -> None:
        """Widen the y view, if needed, to show the whole subtracted curve. x stays.

        A view the user has zoomed or panned stays as it is.
        """
        if self._user_chose_view:
            return
        _, y = self._subtracted_curve.getData()
        if y is None or not np.isfinite(y).any():
            return
        low, high = self.getPlotItem().viewRange()[1]
        new_low, new_high = float(np.nanmin(y)), float(np.nanmax(y))
        if new_low < low or new_high > high:
            self.setYRange(min(low, new_low), max(high, new_high), padding=0.02)

    def set_axis(self, axis: FitAxis, scale: Scale | None) -> None:
        """scale: the axis as a function of the wavelength; None while there is none,
        as for a custom axis before a spectrum is open.
        """
        # The legend goes to the long-wavelength side, where absorbance is usually low.
        right = scale is not None and scale.increasing
        side = (1, 0) if right else (0, 0)
        offset = (-10, 10) if right else (10, 10)
        self._legend.anchor(side, side, offset)
        companion = BUILT_IN_SCALES[axis.companion]
        # pyqtgraph reads labels as HTML, and the user chooses a custom axis's name.
        title = html.escape(axis_label(axis), quote=False)
        if self.getAxis("bottom").labelText != title:
            self.setLabel("bottom", title)
        top_title = X_AXIS_LABELS[axis.companion]
        if self.getAxis("top").labelText != top_title:
            self.setLabel("top", top_title)
        self.getAxis("top").set_scales(None if scale is None else (scale, companion))

    def set_y_label(self, text: str) -> None:
        self.setLabel("left", text)

    def set_spectrum(self, x: np.ndarray, y: np.ndarray) -> None:
        # connect="finite" leaves a gap where y is NaN instead of drawing across it.
        self._spectrum_curve.setData(x, y, connect="finite")
        self._data_span = (float(x.min()), float(x.max()))

    def set_range(self, low: float, high: float) -> None:
        """Put the range markers here and shade the parts of the spectrum outside."""
        # The marker that is lower now gets the lower bound, so that a marker being
        # dragged past the other one does not make the two jump.
        for marker, value in zip(sorted(self._markers, key=lambda m: m.value()), (low, high)):
            marker.setValue(value)
            marker.setVisible(True)
        first, last = self._data_span
        for shade, region in zip(self._trimmed, ((first, low), (high, last))):
            shade.setRegion(region)
            shade.setVisible(region[1] > region[0])

    def set_highlighted(self, x: np.ndarray, y: np.ndarray) -> None:
        """The saturated points."""
        drawable = np.isfinite(y)
        self._saturated.setData(x=x[drawable], y=y[drawable])

    def reset_view(self) -> None:
        self.getPlotItem().getViewBox().autoRange()
        self._user_chose_view = False

    # What is on screen, for tests.

    def curve_data(self) -> tuple[np.ndarray, np.ndarray]:
        return _data(self._spectrum_curve)

    def range_marker_positions(self) -> tuple[float, float] | None:
        if not all(marker.isVisible() for marker in self._markers):
            return None
        low, high = sorted(float(marker.value()) for marker in self._markers)
        return low, high

    def baseline_data(self) -> tuple[np.ndarray, np.ndarray]:
        """The whole baseline on screen, solid and dashed, in ascending x."""
        solid, dashed = _data(self._baseline_curve), self.held_baseline_data()
        x, y = (np.concatenate([solid[i], dashed[i]]) for i in (0, 1))
        x, first = np.unique(x[np.isfinite(x)], return_index=True)  # they share anchors
        return x, y[np.isfinite(y)][first]

    def solid_baseline_span(self) -> tuple[float, float] | None:
        x, _ = _data(self._baseline_curve)
        return (float(x.min()), float(x.max())) if x.size else None

    def held_baseline_data(self) -> tuple[np.ndarray, np.ndarray]:
        """The dashed parts, each followed by a NaN."""
        return _data(self._held_baseline)

    def held_baseline_style(self) -> Qt.PenStyle:
        return self._held_baseline.opts["pen"].style()

    def background_preview_data(self) -> tuple[np.ndarray, np.ndarray]:
        return _data(self._background_preview)

    def background_preview_style(self) -> Qt.PenStyle:
        return self._background_preview.opts["pen"].style()

    def subtracted_data(self) -> tuple[np.ndarray, np.ndarray]:
        return _data(self._subtracted_curve)

    def anchor_positions(self) -> list[tuple[float, float]]:
        x, y = self._anchor_points.getData()
        return sorted(zip(x.tolist(), y.tolist()))

    def peak_curve_data(self) -> list[tuple[np.ndarray, np.ndarray]]:
        return self._peaks.curve_data()

    def sum_data(self) -> tuple[np.ndarray, np.ndarray]:
        return self._peaks.sum_data()

    def peak_handle_positions(self) -> list[tuple[float, float]]:
        """For each peak: its apex, then the lower and the higher half-maximum point."""
        return self._peaks.handle_positions()

    def suggestion_markers(self) -> list[tuple[str, float, float]]:
        return self._suggestions.markers()

    def legend_texts(self) -> list[str]:
        if not self._legend.isVisible():
            return []
        return [label.text for _, label in self._legend.items]

    def legend_rect(self) -> QRectF:
        """Where the legend is, in the widget's pixels."""
        return QRectF(self.mapFromScene(self._legend.sceneBoundingRect()).boundingRect())

    def highlighted_points(self) -> tuple[np.ndarray, np.ndarray]:
        x, y = self._saturated.getData()
        return x, y

    def axis_title(self, side: str) -> str:
        return html.unescape(self.getAxis(side).labelText)

    def x_view_range(self) -> tuple[float, float]:
        low, high = self.getPlotItem().viewRange()[0]
        return low, high

    def plot_width(self) -> float:
        return self.getPlotItem().getViewBox().width()

    def secondary_ticks(self) -> list[tuple[float, str]]:
        """(position on the main axis, label) for each tick of the top axis."""
        axis = self.getAxis("top")
        ticks = []
        for spacing, positions in axis.tickValues(*self.x_view_range(), self.plot_width()):
            ticks += zip(positions, axis.tickStrings(positions, 1.0, spacing))
        return ticks


def _data(curve: pg.PlotDataItem) -> tuple[np.ndarray, np.ndarray]:
    x, y = curve.getData()
    if x is None:
        return np.empty(0), np.empty(0)
    return x, y


def _has_data(curve: pg.PlotDataItem) -> bool:
    return len(_data(curve)[0]) > 0
