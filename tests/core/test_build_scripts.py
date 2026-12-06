"""The scripts CI uses around PyInstaller: judging a smoke run, and naming a release."""

import subprocess
import sys
from pathlib import Path

import pytest

from specdecon import __version__

BUNDLE = Path(__file__).parents[2] / "bundle"


def judge(tmp_path, program, timeout=60, project=False):
    """Let run_smoke.py judge a made-up program that is started the way a build is."""
    fake = tmp_path / "fake_program.py"
    fake.write_text(
        "import sys, time\n"
        "log = open(sys.argv[sys.argv.index('--smoke-log') + 1], 'w', encoding='utf-8')\n"
        + program,
        encoding="utf-8",
    )
    spectrum = tmp_path / "spectrum"
    spectrum.write_text("unused", encoding="ascii")
    script = (
        f"import sys; sys.path.insert(0, {str(BUNDLE)!r}); import run_smoke\n"
        "sys.exit(run_smoke.smoke_run([sys.executable, sys.argv[1]], sys.argv[2], "
        "timeout=float(sys.argv[3]), project=sys.argv[4] or None))\n"
    )
    given = ""
    if project:
        given = str(tmp_path / "work.specdecon")
        Path(given).write_text("unused", encoding="ascii")
    result = subprocess.run(
        [sys.executable, "-c", script, str(fake), str(spectrum), str(timeout), given],
        capture_output=True,
        timeout=120,
    )
    return result.returncode


def test_a_run_that_logs_success_and_exits_with_0_passes(tmp_path):
    assert judge(tmp_path, "print('smoke test passed', file=log)\n") == 0


@pytest.mark.parametrize(
    "program",
    [
        "print('fit: FAILED', file=log); sys.exit(1)\n",
        "print('smoke test passed', file=log); log.close(); sys.exit(3)\n",  # crash on exit
        "print('open: ok', file=log)\n",  # stopped early, claiming success
        "",  # ignored the flag
    ],
    ids=["a-step-failed", "bad-exit-code", "never-finished", "nothing-logged"],
)
def test_anything_else_fails(tmp_path, program):
    assert judge(tmp_path, program) != 0


def test_a_program_given_a_project_gets_its_path_first_and_must_say_it_opened_it(tmp_path):
    # As Windows starts the program for a double-click: the path is the first argument.
    opened = (
        "if sys.argv[1].endswith('work.specdecon'):\n"
        "    print('given file: ok', file=log)\n"
        "print('smoke test passed', file=log)\n"
    )
    assert judge(tmp_path, opened, project=True) == 0


def test_a_program_that_ignores_the_project_it_was_given_fails(tmp_path):
    assert judge(tmp_path, "print('smoke test passed', file=log)\n", project=True) != 0


def test_a_program_that_hangs_fails_after_the_timeout(tmp_path):
    assert judge(tmp_path, "time.sleep(100)\n", timeout=2) != 0


def release_label(*args):
    return subprocess.run(
        [sys.executable, str(BUNDLE / "package.py"), "label", *args],
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("suffix", ["", "-rc1"])
def test_a_tag_of_the_programs_version_names_the_release(suffix):
    result = release_label("--tag", f"v{__version__}{suffix}")

    assert (result.returncode, result.stdout.strip()) == (0, f"v{__version__}{suffix}")


@pytest.mark.parametrize("tag", ["v9.9.9", "v0.1", f"v{__version__}1", f"{__version__}"])
def test_a_tag_that_disagrees_with_the_programs_version_is_refused(tag):
    result = release_label("--tag", tag)

    assert result.returncode != 0
    assert __version__ in result.stderr


def test_a_build_without_a_tag_is_named_after_the_commit():
    result = release_label("--commit", "0123456789abcdef")

    assert result.stdout.strip() == f"v{__version__}-dev-0123456"


def test_the_citation_names_the_programs_version():
    citation = (BUNDLE.parent / "CITATION.cff").read_text(encoding="utf-8")

    assert f'\nversion: "{__version__}"\n' in citation


def test_the_build_carries_the_user_guide_its_pictures_and_the_origin_comparison():
    # Smoke mode checks the built program itself; this is the cheap guard against a
    # file type that the recipe forgets.
    spec = (BUNDLE / "specdecon.spec").read_text(encoding="utf-8")
    help_folder = BUNDLE.parent / "src" / "specdecon" / "help"

    for pattern, folder in (
        ('HELP / "*.html"', '"specdecon/help"'),
        ('HELP / "images" / "ru" / "*.png"', '"specdecon/help/images/ru"'),
        ('HELP / "images" / "en" / "*.png"', '"specdecon/help/images/en"'),
        ('"origin-comparison*.md"', '"specdecon/help"'),
    ):
        assert pattern in spec and folder in spec, pattern
    assert list(help_folder.glob("*.html")) and list(help_folder.glob("images/ru/*.png"))
    assert (BUNDLE.parent / "docs" / "origin-comparison.md").is_file()
    assert (BUNDLE.parent / "docs" / "origin-comparison.en.md").is_file()
