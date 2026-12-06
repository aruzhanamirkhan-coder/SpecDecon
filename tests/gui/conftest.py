"""GUI smoke tests: drive the real window through its actions and check what it shows."""

import pytest
from PySide6.QtCore import QEvent, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from specdecon.gui.main_window import MainWindow
from specdecon.i18n import STRINGS


def _close_without_asking(window):
    """At the end of a test, no question about unsaved changes may wait for an answer."""
    window.may_discard_work = lambda: True


@pytest.fixture
def open_window(qtbot, tmp_path):
    """Launch the app. Windows opened in one test share its own, initially empty, settings,
    so tests never read or change the preferences of whoever runs them."""

    def launch():
        settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
        window = MainWindow(settings=settings)
        qtbot.addWidget(window, before_close_func=_close_without_asking)
        window.resize(1000, 650)
        window.show()
        qtbot.waitExposed(window)
        # The zoom row comes on top of that height. The mouse works in whole pixels, so
        # where a click lands, and with it a peak's start, depends on the plot's size.
        window.resize(1000, 650 + window.zoom_toolbar.height())
        return window

    return launch


@pytest.fixture
def window(open_window):
    return open_window()


@pytest.fixture
def choose_file(monkeypatch, window):
    """Do what a user does: use the Open action and pick a file in the dialog."""

    def choose(path):
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
        window.action_open.trigger()

    return choose


@pytest.fixture
def discard_changes(monkeypatch):
    """Answer "Don't save" when the window asks about unsaved changes."""

    def press(box):
        discard = STRINGS["project.unsaved_discard"]
        next(button for button in box.buttons() if button.text() in discard).click()

    monkeypatch.setattr(QMessageBox, "exec", press)


@pytest.fixture
def warnings_shown(monkeypatch):
    """Collects (title, text) of warning boxes instead of blocking on them."""
    shown = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda parent, title, text, *a, **k: shown.append((title, text))
    )
    return shown


class PlotMouse:
    """Sends real mouse events to the plot, at places given in data coordinates."""

    def __init__(self, plot) -> None:
        self._plot = plot
        self._held = Qt.MouseButton.NoButton

    def pixel(self, x: float, y: float | None = None) -> QPointF:
        """Where (x, y) is on screen. Without y: half way up the view."""
        # After a redraw the axes may still be resizing; the pixels move until they settle.
        QTest.qWait(50)
        view = self._plot.getPlotItem().getViewBox()
        if y is None:
            y = sum(view.viewRange()[1]) / 2
        return QPointF(self._plot.mapFromScene(view.mapViewToScene(QPointF(x, y))))

    def move(self, at: QPointF) -> None:
        self._send(QEvent.Type.MouseMove, at, Qt.MouseButton.NoButton)

    def press(self, at: QPointF, button=Qt.MouseButton.LeftButton) -> None:
        self.move(at)
        self._held = button
        self._send(QEvent.Type.MouseButtonPress, at, button)

    def release(self, at: QPointF) -> None:
        button, self._held = self._held, Qt.MouseButton.NoButton
        self._send(QEvent.Type.MouseButtonRelease, at, button)

    def click(self, at: QPointF, button=Qt.MouseButton.LeftButton) -> None:
        self.press(at, button)
        self.release(at)

    def double_click(self, at: QPointF, button=Qt.MouseButton.LeftButton) -> None:
        """As Qt delivers it: a click, then a double-click event in place of a second press."""
        self.click(at, button)
        self._held = button
        self._send(QEvent.Type.MouseButtonDblClick, at, button)
        self.release(at)

    def drag(self, start: QPointF, end: QPointF) -> None:
        self.press(start)
        self.glide(start, end)
        self.release(end)

    def glide(self, start: QPointF, end: QPointF) -> None:
        for step in range(1, 11):
            self.move(start + (end - start) * (step / 10))

    def _send(self, kind, position: QPointF, button) -> None:
        viewport = self._plot.viewport()
        global_position = QPointF(viewport.mapToGlobal(position.toPoint()))
        event = QMouseEvent(
            kind, position, global_position, button, self._held, Qt.KeyboardModifier.NoModifier
        )
        QApplication.sendEvent(viewport, event)
        # pyqtgraph ignores mouse moves that arrive faster than a screen refreshes.
        QTest.qWait(20)


@pytest.fixture
def mouse(window):
    return PlotMouse(window.plot)
