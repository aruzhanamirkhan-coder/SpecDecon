"""The guided tour through the window: an overlay that explains one part at a time.

The overlay covers the whole window, dims it except for the parts being explained and
puts a card with the explanation beside them. While it is up, the mouse reaches only
the card; Skip, Done or Esc take the whole overlay away. It reads and changes nothing
of the work. The one thing it does to the window is to bring the step's panel forward
(and to scroll to its buttons).

The steps follow the step-by-step guide (core/guide.py), then go on to project files
and to templates and batches. A step's texts are "tour.<key>.title" and
"tour.<key>.text" in i18n.py.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRegion
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from specdecon.i18n import Language

if TYPE_CHECKING:
    from specdecon.gui.main_window import MainWindow

# Set once the tour has been shown, so that it opens by itself only on the first launch.
SEEN_KEY = "tour/seen"

_CARD_WIDTH = 280  # fits beside the plot in a window 1000 wide
_GAP = 8  # between the card and what it explains
_MARGIN = 4  # between the card and the window's edge
_FRAME = 3  # the width of the line around a highlighted part
_DIM = QColor(0, 0, 0, 115)
_ACCENT = QColor("#1a73e8")
_CARD_STYLE = """
QFrame#tourCard {
    background-color: palette(window);
    border: 2px solid #1a73e8;
    border-radius: 6px;
}
"""
_MOVES = (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide)


@dataclass(frozen=True)
class _Part:
    """Something to highlight: a widget, or the rectangle of it that matters."""

    widget: QWidget
    rect: QRect | None = None  # in the widget's coordinates; None: all of it


@dataclass(frozen=True)
class _Step:
    key: str
    # The most important first: the card goes beside it if it can.
    parts: Callable[["MainWindow"], list[_Part]]
    prepare: Callable[["MainWindow"], None] = lambda window: None


def _buttons(window: "MainWindow", *actions) -> list[_Part]:
    """The toolbar's buttons of the actions."""
    return [_Part(window.toolbar.widgetForAction(action)) for action in actions]


def _file_menu(window: "MainWindow") -> list[_Part]:
    menu_bar = window.menuBar()
    if menu_bar.isNativeMenuBar():  # on macOS it is at the top of the screen instead
        return []
    return [_Part(menu_bar, menu_bar.actionGeometry(window.file_menu.menuAction()))]


def _front(dock: Callable[["MainWindow"], QDockWidget], scroll=None, to=None):
    """Bring a tabbed panel forward, and scroll it to its top, or to a widget in it."""

    def prepare(window: "MainWindow") -> None:
        dock(window).raise_()
        if scroll is None:
            return
        area = scroll(window)
        _lay_out()
        if to is None:
            area.verticalScrollBar().setValue(0)
        else:
            area.ensureWidgetVisible(to(window), 0, _GAP)

    return prepare


def _baseline(to=None):
    return _front(lambda w: w.baseline_dock, lambda w: w.baseline_scroll, to)


def _peaks(to=None):
    return _front(lambda w: w.peaks_dock, lambda w: w.peaks_scroll, to)


STEPS = (
    _Step("open", lambda w: _buttons(w, w.action_open)),
    _Step("range", lambda w: [_Part(w.range_dock), *_buttons(w, *w.action_axis.values())]),
    _Step(
        "baseline",
        lambda w: [_Part(w.baseline_dock), *_buttons(w, w.action_baseline_mode)],
        _baseline(),
    ),
    _Step(
        "subtract",
        lambda w: [_Part(w.baseline_panel.subtract)],
        _baseline(to=lambda w: w.baseline_panel.subtract),
    ),
    _Step(
        "add_peaks",
        lambda w: [_Part(w.peaks_dock), *_buttons(w, w.action_peak_mode)],
        _peaks(),
    ),
    _Step(
        "fit",
        lambda w: [_Part(w.peaks_panel.fit), *_buttons(w, w.action_fit)],
        _peaks(to=lambda w: w.peaks_panel.fit),
    ),
    # The residual and the peak table appear here, under the spectrum, with the peaks.
    _Step("check", lambda w: [_Part(w.plots)]),
    _Step(
        "export",
        lambda w: [
            *(_Part(button) for button in w.peaks_panel.export_buttons),
            _Part(w.peaks_panel.results),
            *_buttons(w, w.action_results),
        ],
        _peaks(to=lambda w: w.peaks_panel.export_buttons[-1]),
    ),
    _Step("project", _file_menu),
    _Step("template", _file_menu),
)


class Tour(QWidget):
    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self._window = window
        self._translator = window.translator
        self._settings = window.settings
        self._index = 0
        self._watched: list[QWidget] = []
        self._shown: list[tuple[QWidget, QRect]] = []  # what is highlighted, and where
        self._panel_before: QDockWidget | None = None  # the tab that was in front
        self._placing = QTimer(self, singleShot=True)  # once the layout has settled
        self._placing.timeout.connect(self._place)
        self._create_card()
        self.hide()

    # Operations

    def start(self) -> None:
        """Show the first step."""
        if not self.isVisible():
            peaks_in_front = not self._window.peaks_panel.visibleRegion().isEmpty()
            self._panel_before = (
                self._window.peaks_dock if peaks_in_front else self._window.baseline_dock
            )
        self._index = 0
        # Now, not at the end: quitting in the middle must not bring it back.
        self._settings.setValue(SEEN_KEY, True)
        self.show()
        self._window.installEventFilter(self)
        self._show_step()
        self.next_button.setFocus()

    def start_if_first_launch(self) -> None:
        if not self._settings.value(SEEN_KEY, False, type=bool):
            self.start()

    def next(self) -> None:
        """Go on to the next step; after the last one the tour ends."""
        if self._index == len(STEPS) - 1:
            self.finish()
            return
        self._index += 1
        self._show_step()

    def back(self) -> None:
        if self._index:
            self._index -= 1
            self._show_step()

    def finish(self) -> None:
        """Take the tour away: also what Skip does."""
        if not self.isVisible():
            return
        self._window.removeEventFilter(self)
        self._watch([])
        self._placing.stop()
        self.hide()
        self._panel_before.raise_()

    def step_key(self) -> str:
        return STEPS[self._index].key

    def _switch_language(self) -> None:
        other = Language.EN if self._translator.language is Language.RU else Language.RU
        self._window.action_language[other].trigger()

    def _show_step(self) -> None:
        STEPS[self._index].prepare(self._window)
        _lay_out()
        self._watch([part.widget for part in STEPS[self._index].parts(self._window)])
        self.retranslate()
        self._placing.start()

    def _watch(self, widgets: list[QWidget]) -> None:
        """Follow the highlighted widgets as the window's layout moves them."""
        for widget in self._watched:
            if widget is not self._window:
                widget.removeEventFilter(self)
        self._watched = widgets
        for widget in widgets:
            widget.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() in _MOVES or (
            watched is self._window and event.type() == QEvent.Type.LayoutRequest
        ):
            self._placing.start()
        return False

    def keyPressEvent(self, event) -> None:
        operation = {
            Qt.Key.Key_Escape: self.finish,
            Qt.Key.Key_Return: self.next,
            Qt.Key.Key_Enter: self.next,
            Qt.Key.Key_Right: self.next,
            Qt.Key.Key_Left: self.back,
        }.get(event.key())
        if operation is None:
            super().keyPressEvent(event)
        else:
            operation()

    # Drawing

    def retranslate(self) -> None:
        tr = self._translator
        key = self.step_key()
        self._progress.setText(tr("tour.progress", number=self._index + 1, total=len(STEPS)))
        self._title.setText(tr(f"tour.{key}.title"))
        self._body.setText(tr(f"tour.{key}.text"))
        self.back_button.setText(tr("tour.back"))
        self.back_button.setEnabled(self._index > 0)
        last = self._index == len(STEPS) - 1
        self.next_button.setText(tr("tour.done" if last else "tour.next"))
        self.skip_button.setText(tr("tour.skip"))
        # The way to the other language, under its own name: at the first launch the
        # menu with the languages is behind the tour.
        other = "language.en" if tr.language is Language.RU else "language.ru"
        self.language_button.setText(tr(other))
        if self.isVisible():
            self._place()

    def _place(self) -> None:
        """Cover the window, find the highlighted parts and put the card beside them."""
        if not self.isVisible():
            return
        self.setGeometry(self._window.rect())
        self.raise_()
        self._shown = []
        for part in STEPS[self._index].parts(self._window):
            rect = _shown_rect(part, self._window)
            if not rect.isEmpty():
                self._shown.append((part.widget, rect))
        layout = self.card.layout()
        layout.activate()
        size = QSize(_CARD_WIDTH, layout.totalHeightForWidth(_CARD_WIDTH))
        corner = _card_corner(self.rect(), size, [rect for _, rect in self._shown])
        self.card.setGeometry(QRect(corner, size))
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._placing.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        dimmed = QRegion(self.rect())
        for _, rect in self._shown:
            dimmed -= QRegion(rect)
        painter.setClipRegion(dimmed)
        painter.fillRect(self.rect(), _DIM)
        painter.setClipping(False)
        painter.setPen(QPen(_ACCENT, _FRAME))
        for _, rect in self._shown:
            painter.drawRect(rect.adjusted(1, 1, -2, -2))  # the line stays inside

    # What is on screen, for tests.

    def progress_text(self) -> str:
        return self._progress.text()

    def title_text(self) -> str:
        return self._title.text()

    def body_text(self) -> str:
        return self._body.text()

    def highlighted_widgets(self) -> list[QWidget]:
        return [widget for widget, _ in self._shown]

    def highlight_rects(self) -> list[QRect]:
        """Where each of them is, in the window."""
        return [rect for _, rect in self._shown]

    # Construction

    def _create_card(self) -> None:
        self.card = QFrame(self, objectName="tourCard")
        self.card.setStyleSheet(_CARD_STYLE)
        self._progress, self._title, self._body = (QLabel(wordWrap=True) for _ in range(3))
        self._title.setStyleSheet("font-weight: bold;")
        layout = QVBoxLayout(self.card)
        for label in (self._progress, self._title, self._body):
            label.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(label)
        self.back_button, self.next_button, self.language_button, self.skip_button = (
            QPushButton(autoDefault=False) for _ in range(4)
        )
        for first, second, operations in (
            (self.back_button, self.next_button, (self.back, self.next)),
            (self.language_button, self.skip_button, (self._switch_language, self.finish)),
        ):
            row = QHBoxLayout()
            for button, operation in zip((first, second), operations, strict=True):
                button.clicked.connect(lambda _checked=False, op=operation: op())
                row.addWidget(button)
            layout.addLayout(row)


def _lay_out() -> None:
    """Let a panel that has just come forward be laid out before it is measured."""
    QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)


def _shown_rect(part: _Part, window: QWidget) -> QRect:
    """What of the part is on screen, in the window's coordinates. Empty if nothing."""
    widget = part.widget
    if not widget.isVisible():
        return QRect()
    shown = QRect(part.rect or widget.rect()).translated(widget.mapTo(window, QPoint()))
    parent = widget.parentWidget()
    while parent is not None and widget is not window:  # a scroll area may cut it off
        origin = QPoint() if parent is window else parent.mapTo(window, QPoint())
        shown &= parent.rect().translated(origin)
        if parent is window:
            break
        parent = parent.parentWidget()
    return shown


def _card_corner(area: QRect, size: QSize, parts: list[QRect]) -> QPoint:
    """Where the card's top left corner goes: beside the parts, covering as little of
    them as it can, and as near to the first as that allows. In the middle without any.
    """
    middle = area.center() - QPoint(size.width() // 2, size.height() // 2)
    if not parts:
        return QPoint(middle.x(), area.top() + area.height() // 6)
    candidates = [middle]
    for part in parts:
        left, top = part.left(), part.top()
        right, bottom = part.right() + 1, part.bottom() + 1
        candidates += [
            QPoint(right + _GAP, top),
            QPoint(left - _GAP - size.width(), top),
            QPoint(left, bottom + _GAP),
            QPoint(left, top - _GAP - size.height()),
        ]
    # The window's edges: beside a large part there may be room only there.
    low = area.bottom() + 1 - size.height() - _MARGIN
    far = area.right() + 1 - size.width() - _MARGIN
    candidates += [QPoint(x, y) for x in (_MARGIN, far) for y in (middle.y(), low)]

    def clamped(corner: QPoint) -> QPoint:
        return QPoint(
            max(_MARGIN, min(corner.x(), far)), max(_MARGIN, min(corner.y(), low))
        )

    def cost(corner: QPoint) -> tuple[int, int]:
        card = QRect(corner, size)
        covered = sum(_surface(card & part) for part in parts)
        return covered, (card.center() - parts[0].center()).manhattanLength()

    return min(map(clamped, candidates), key=cost)


def _surface(rect: QRect) -> int:
    return 0 if rect.isEmpty() else rect.width() * rect.height()
