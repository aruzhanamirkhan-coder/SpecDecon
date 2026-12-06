"""The guide's pictures are made by scripts/guide_screenshots.py, from the real window."""

import importlib.util
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "scripts" / "guide_screenshots.py"
HELP = ROOT / "src" / "specdecon" / "help"


def pictures_named_in(language):
    page = (HELP / f"guide_{language}.html").read_text(encoding="utf-8")
    return sorted(re.findall(rf'src="images/{language}/([\w-]+)\.png"', page))


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """Run the script into a folder of its own, as a user would from a terminal."""
    out = tmp_path_factory.mktemp("pictures")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--out", str(out)],
        capture_output=True,
        text=True,
        timeout=300,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    assert result.returncode == 0, result.stderr
    return out, result.stdout


def size_of(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", data[16:24])


@pytest.mark.parametrize("language", ["ru", "en"])
def test_the_script_makes_every_picture_that_the_guide_shows(made, language):
    out, listed = made
    names = pictures_named_in(language)

    assert len(names) == len(set(names)) >= 8
    assert sorted(path.stem for path in (out / language).glob("*.png")) == names
    for name in names:
        width, height = size_of(out / language / f"{name}.png")
        assert width >= 300 and height >= 50, name
        assert str(out / language / f"{name}.png") in listed


def test_the_pictures_of_the_two_languages_differ_and_are_not_blank(made):
    out, _ = made

    for name in pictures_named_in("en"):
        russian, english = (out / language / f"{name}.png" for language in ("ru", "en"))
        assert russian.read_bytes() != english.read_bytes(), name  # in each language
        assert english.stat().st_size > 5_000, name  # a blank picture compresses to nothing


def test_the_script_reads_only_the_repository_spectra():
    spec = importlib.util.spec_from_file_location("guide_screenshots", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    files = [module.SPECTRUM, *module.SERIES]

    assert len(files) >= 4
    for file in files:
        assert file.is_file() and (ROOT / "tests" / "fixtures" / "perkinelmer") in file.parents
    assert "Desktop" not in SCRIPT.read_text(encoding="utf-8")


def test_the_pictures_in_the_repository_are_the_ones_the_script_names():
    for language in ("ru", "en"):
        kept = sorted(path.stem for path in (HELP / "images" / language).glob("*.png"))
        assert kept == pictures_named_in(language)
