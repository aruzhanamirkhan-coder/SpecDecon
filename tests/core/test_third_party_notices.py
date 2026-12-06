"""The notices about the libraries that the builds are made of."""

import importlib.metadata
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement

from specdecon.notices import third_party_notices

ROOT = Path(__file__).parents[2]


def normalised(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def runtime_libraries():
    """Every library SpecDecon needs to run, on Windows or macOS, however indirectly."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    waiting = [Requirement(line) for line in project["project"]["dependencies"]]
    found = set()
    while waiting:
        name = normalised(waiting.pop().name)
        if name in found:
            continue
        found.add(name)
        try:
            requirements = importlib.metadata.requires(name) or []
        except importlib.metadata.PackageNotFoundError:
            continue  # needed on the other system only; it is still in the list
        for line in requirements:
            requirement = Requirement(line)
            if requirement.marker is None or any(
                requirement.marker.evaluate(
                    {"extra": "", "sys_platform": system, "platform_system": platform}
                )
                for system, platform in (("win32", "Windows"), ("darwin", "Darwin"))
            ):
                waiting.append(requirement)
    return found


def listed():
    """{name in lower case: (license, URL)} of the notices' list."""
    entries = re.findall(
        r"^\* (.+?)\n +License: (.+?)\n +(https://\S+)$", third_party_notices(), re.MULTILINE
    )
    return {normalised(name.split(" (")[0]): (license_, url) for name, license_, url in entries}


def test_every_library_the_program_needs_is_listed_with_license_and_address():
    # PySide6 is installed as several packages; they are one library.
    needed = {re.sub(r"^pyside6-.*", "pyside6", name) for name in runtime_libraries()}

    missing = needed - set(listed())

    assert not missing


@pytest.mark.parametrize("name", ["python", "qt", "pyside6", "shiboken6", "pyinstaller", "openssl"])
def test_what_a_build_adds_to_the_libraries_is_listed_too(name):
    assert name in listed()


def test_the_lgpl_and_the_gpl_come_with_the_notices():
    text = third_party_notices()

    assert "GNU LESSER GENERAL PUBLIC LICENSE\n                       Version 3" in text
    assert "GNU GENERAL PUBLIC LICENSE\n                       Version 3" in text
    # The end of each text, so that neither is cut short.
    assert "END OF TERMS AND CONDITIONS" in text
    assert "apply, that proxy's public statement of acceptance of any version" in text


def test_the_notices_do_not_credit_the_author():
    text = third_party_notices().lower()

    for name in ("amirkhanova", "aruzhan", "амирханова"):
        assert name not in text


def collected_for_a_build(tmp_path):
    target = tmp_path / "license-texts.txt"
    program = (
        f"import sys; sys.path.insert(0, {str(ROOT / 'bundle')!r}); import license_texts\n"
        "license_texts.write(sys.argv[1])\n"
    )
    subprocess.run([sys.executable, "-c", program, str(target)], check=True)
    return target.read_text(encoding="utf-8")


def test_a_build_collects_the_license_texts_of_what_is_installed(tmp_path):
    text = collected_for_a_build(tmp_path)

    for name in ("numpy", "scipy", "lmfit", "matplotlib", "openpyxl", "pyqtgraph", "pillow"):
        version = importlib.metadata.version(name)
        assert f"{name} {version}" in text, name
    assert "PYTHON SOFTWARE FOUNDATION LICENSE" in text
    assert "Bootloader Exception" in text  # PyInstaller's, which allows closed programs
    # Real texts, not just headings: a clause of the BSD license that numpy uses.
    assert "Redistributions in binary form must reproduce" in text
