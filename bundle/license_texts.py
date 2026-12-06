"""Collect the license texts of everything that goes into a build, into one file.

specdecon.spec runs this, so that the texts and copyright notices are those of the very
versions in the build, as the MIT, BSD and other licenses ask. The list of what a
build holds, with each license's name, is src/specdecon/licenses/THIRD_PARTY_NOTICES.txt.
"""

import importlib.metadata
import re
import sys
import sysconfig
from pathlib import Path

from packaging.requirements import Requirement

# In a build without being among SpecDecon's dependencies.
_ALSO_BUNDLED = ("pyinstaller", "typing_extensions")
# Installed along with PySide6, but left out of the build (see UNUSED in specdecon.spec).
_NOT_BUNDLED = ("pyside6-pdf", "pyside6-webengine")
_LICENSE_FILE = re.compile(r"(licen[sc]e|copying|notice)[^/]*$|/licenses/", re.IGNORECASE)


def _libraries() -> list[importlib.metadata.Distribution]:
    """SpecDecon's dependencies and theirs, as installed here, and _ALSO_BUNDLED."""
    waiting = [Requirement(line) for line in importlib.metadata.requires("specdecon")]
    waiting = [r for r in waiting if r.marker is None]  # without the developer's extras
    found: dict[str, importlib.metadata.Distribution] = {}
    while waiting:
        requirement = waiting.pop()
        key = re.sub(r"[-_.]+", "-", requirement.name).lower()
        if key in found:
            continue
        # Fails if it is missing: a build must not silently go out without its text.
        found[key] = importlib.metadata.distribution(key)
        waiting += [
            needed
            for needed in map(Requirement, found[key].requires or [])
            if needed.marker is None or needed.marker.evaluate({"extra": ""})
        ]
    for name in _ALSO_BUNDLED:
        try:
            found[name] = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            if name == "pyinstaller":
                raise
    return [found[key] for key in sorted(found) if key not in _NOT_BUNDLED]


def _python_license() -> str:
    # Where python.org's installers put it: in the standard library on macOS and
    # Linux, beside the program on Windows.
    for folder in (Path(sysconfig.get_path("stdlib")), Path(sys.base_prefix)):
        for name in ("LICENSE.txt", "LICENSE"):
            if (folder / name).is_file():
                return (folder / name).read_text(encoding="utf-8", errors="replace")
    sys.exit("Python's license file was not found, so the build's notices would be incomplete.")


def _texts_of(distribution: importlib.metadata.Distribution) -> list[str]:
    texts = []
    for file in sorted(distribution.files or [], key=str):
        path = str(file).replace("\\", "/")
        # Only the package's own metadata folder: not code that merely has "license"
        # in its name.
        if ".dist-info/" in path and _LICENSE_FILE.search(path.split(".dist-info", 1)[1]):
            text = Path(distribution.locate_file(file)).read_text("utf-8", errors="replace")
            texts.append(f"--- {path.split('.dist-info/', 1)[1]} ---\n\n{text.strip()}")
    return texts


def write(target: str | Path) -> None:
    python = ".".join(map(str, sys.version_info[:3]))
    parts = ["LICENSE TEXTS", f"##### Python {python} #####\n\n{_python_license().strip()}"]
    for distribution in _libraries():
        name = distribution.metadata["Name"].lower()
        texts = _texts_of(distribution) or [
            "No separate license file is in the package; see the list above"
            " and the license texts below."
        ]
        parts.append(f"##### {name} {distribution.version} #####\n\n" + "\n\n".join(texts))
    Path(target).write_text("\n\n\n".join(parts) + "\n", encoding="utf-8")
