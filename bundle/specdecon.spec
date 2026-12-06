# PyInstaller recipe: one SpecDecon.exe on Windows, SpecDecon.app on macOS.
#     pyinstaller --noconfirm bundle/specdecon.spec      (from the repository folder)
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
HELP = ROOT / "src" / "specdecon" / "help"
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "bundle")]

import document_types
import license_texts
from specdecon import __version__, notices

# The third-party notices, with the license texts of the versions that go into this build.
LICENSE_TEXTS = Path(workpath) / notices.BUILD_TEXTS
LICENSE_TEXTS.parent.mkdir(parents=True, exist_ok=True)
license_texts.write(LICENSE_TEXTS)

# Installed for development, or optional imports of libraries that SpecDecon does not use.
UNUSED = [
    "tkinter",
    "IPython",
    "pandas",
    "pytest",
    "_pytest",
    "pytestqt",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "OpenGL",
    "pyqtgraph.opengl",
    "pyqtgraph.examples",
    "PySide6.QtNetwork",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtMultimedia",
    "PySide6.QtPdf",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtSql",
    "PySide6.QtDesigner",
]

# Qt files that come in through optional plugins or by default, and that a program made of
# widgets and 2D plots does not need: the on-screen keyboard and touch input over a network
# (which bring Qt Quick, QML and Network), PDF as an image format, Qt's software OpenGL for
# Windows (20 MB) and Qt's own translations (SpecDecon has its own table and loads none).
UNUSED_QT_FILES = re.compile(
    r"virtualkeyboard|qtuiotouch|qpdf|Qt6?(Pdf|Quick|Qml|Network)|networkinformation"
    r"|plugins/tls/|opengl32sw|PySide6/(Qt/)?translations/",
    re.IGNORECASE,
)


def needed(entries):
    return [e for e in entries if not UNUSED_QT_FILES.search(e[0].replace("\\", "/"))]


analysis = Analysis(
    [str(ROOT / "bundle" / "launch.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(notices.DIRECTORY / "*.txt"), "specdecon/licenses"),
        (str(LICENSE_TEXTS), "specdecon/licenses"),
        # The user guide (Help → User guide), its pictures, and the Origin comparison
        # that it links to, which is one of the project's documents.
        (str(HELP / "*.html"), "specdecon/help"),
        (str(HELP / "images" / "ru" / "*.png"), "specdecon/help/images/ru"),
        (str(HELP / "images" / "en" / "*.png"), "specdecon/help/images/en"),
        (str(ROOT / "docs" / "origin-comparison*.md"), "specdecon/help"),
    ],
    excludes=UNUSED,
    # Figures are exported with Agg, which needs no display. Left to itself, PyInstaller
    # picks Matplotlib's backends by what the machine that builds would use.
    hooksconfig={"matplotlib": {"backends": "Agg"}},
)
analysis.binaries = needed(analysis.binaries)
analysis.datas = needed(analysis.datas)
python_archive = PYZ(analysis.pure)

# UPX stays off: compressed binaries make antivirus programs more suspicious.
if sys.platform == "darwin":
    # An .app is a folder already, so nothing has to be unpacked at each start.
    program = EXE(
        python_archive,
        analysis.scripts,
        exclude_binaries=True,
        name="SpecDecon",
        console=False,
        upx=False,
    )
    folder = COLLECT(program, analysis.binaries, analysis.datas, name="SpecDecon", upx=False)
    BUNDLE(
        folder,
        name="SpecDecon.app",
        bundle_identifier="org.specdecon.SpecDecon",
        version=__version__,
        info_plist={
            "CFBundleDisplayName": "SpecDecon",
            "NSHighResolutionCapable": True,
            # What Qt 6.12 needs; an older macOS then says so instead of just failing.
            "LSMinimumSystemVersion": "14.4",
            # A double-click on a project or template file opens it with SpecDecon.
            **document_types.info_plist_entries(),
        },
    )
else:
    # A single file: nothing to unzip, and nothing that can be separated from the .exe.
    EXE(
        python_archive,
        analysis.scripts,
        analysis.binaries,
        analysis.datas,
        name="SpecDecon",
        console=False,
        upx=False,
    )
