"""Files the system asks the program to open: a double-click on one, or a path on the
command line.

Windows passes the path as an argument. macOS sends a QFileOpenEvent to the
application, at any time: at start-up too, before there is a window. Both end up in
OpenRequests, which keeps them until the window is there.
"""

from collections import deque
from collections.abc import Callable, Sequence

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication

# How often to look whether a dialog that a file is waiting for has been closed.
_DIALOG_CHECK_MS = 100


def command_line_files(argv: Sequence[str]) -> list[str]:
    """The files named on the command line argv, whose first entry is the program.
    What starts with "-" is an option, not a file."""
    return [argument for argument in argv[1:] if not argument.startswith("-")]


class OpenRequests(QObject):
    """The files waiting to be opened, and who opens them: one at a time, in order,
    each from the event loop. A file waits while a dialog of the program is open, and
    while the one before it asks its questions."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._paths: deque[str] = deque()
        self._open: Callable[[str], None] | None = None
        self._opening = False
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._open_next)

    @property
    def waiting(self) -> bool:
        """True while a file that was asked for is not done with."""
        return self._opening or bool(self._paths)

    def add(self, path: str) -> None:
        self._paths.append(path)
        self._schedule()

    def open_with(self, open_file: Callable[[str], None]) -> None:
        """The window is ready: open_file opens one file, also those already waiting."""
        self._open = open_file
        self._schedule()

    def _schedule(self, delay_ms: int = 0) -> None:
        if self._open is None or not self._paths or self._opening:
            return
        if not self._timer.isActive():
            self._timer.start(delay_ms)

    def _open_next(self) -> None:
        if QApplication.activeModalWidget() is not None:  # nothing opens behind it
            self._schedule(_DIALOG_CHECK_MS)
            return
        path = self._paths.popleft()
        self._opening = True
        try:
            self._open(path)
        finally:
            self._opening = False
            self._schedule()


class Application(QApplication):
    """The program's QApplication, which collects the system's requests to open files."""

    def __init__(self, argv: list[str]) -> None:
        super().__init__(argv)
        self.open_requests = OpenRequests()

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.FileOpen:
            if event.file():  # empty for an address that is no local file
                self.open_requests.add(event.file())
            return True
        return super().event(event)
