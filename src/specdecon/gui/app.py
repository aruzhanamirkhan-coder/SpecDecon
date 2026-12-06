"""Start the desktop application."""

import sys
from collections.abc import Sequence

import pyqtgraph as pg
from PySide6.QtCore import QSettings

from specdecon import __version__
from specdecon.gui import smoke
from specdecon.gui.main_window import MainWindow
from specdecon.gui.open_requests import Application, command_line_files


def open_main_window(
    app: Application, argv: Sequence[str], settings: QSettings | None = None
) -> MainWindow:
    """Show the main window. It opens the files named in argv, and from then on those
    the system asks for, also any it asked for before there was a window."""
    window = MainWindow(settings=settings)
    window.show()
    window.tour.start_if_first_launch()
    for path in command_line_files(argv):
        app.open_requests.add(path)
    app.open_requests.open_with(window.open_given_file)
    return window


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    app = Application(argv)
    app.setApplicationName("SpecDecon")
    app.setOrganizationName("SpecDecon")  # where QSettings stores preferences
    app.setApplicationVersion(__version__)
    pg.setConfigOptions(antialias=True)
    check = smoke.requested(argv)
    if check is not None:
        return smoke.run(
            check, app, lambda settings: open_main_window(app, check.arguments, settings)
        )
    window = open_main_window(app, argv)  # the name keeps it alive while the program runs
    return app.exec()
