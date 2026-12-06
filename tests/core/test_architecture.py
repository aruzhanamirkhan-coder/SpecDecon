"""The science stays GUI-free, so tests and later tools can use it without Qt."""

import subprocess
import sys
from pathlib import Path

SOURCES = Path(__file__).parents[2] / "src"


def test_the_core_and_translations_do_not_import_qt():
    # A fresh interpreter: other tests in this process may already have loaded Qt.
    program = (
        f"import sys; sys.path.insert(0, {str(SOURCES)!r})\n"
        "import specdecon.core, specdecon.i18n\n"
        "bad = [m for m in sys.modules if m.split('.')[0] in ('PySide6', 'pyqtgraph')]\n"
        "assert not bad, bad\n"
    )
    result = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
