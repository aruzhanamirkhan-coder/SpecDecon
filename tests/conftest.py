"""Shared test setup. Conventions are described in the README (developer section)."""

import os
import sys
from pathlib import Path

import pytest

# GUI tests must not need a display. Set before anything imports Qt.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Offscreen on Windows, Qt does not use the system's fonts: it looks in a folder PySide6
# does not ship, finds none, and draws every character as a wide box. The side panels
# then grow until the plot is some 60 px wide, one mouse pixel is about 11 nm, and
# dragging tests miss. A real desktop session has fonts, so give the tests them too.
if sys.platform == "win32":
    os.environ.setdefault(
        "QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts")
    )

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def qapp_cls():
    """GUI tests run the program's own application class (see pytest-qt), which receives
    the system's requests to open files."""
    from specdecon.gui.open_requests import Application

    return Application


@pytest.fixture
def perkinelmer_file():
    """Return the path of a real PerkinElmer spectrum, e.g. perkinelmer_file("Synthetic A 0.01 gl")."""

    def path_of(name: str) -> Path:
        path = FIXTURES / "perkinelmer" / name
        assert path.is_file(), f"missing fixture: {path}"
        return path

    return path_of
