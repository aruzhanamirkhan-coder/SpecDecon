"""Smoke mode: how CI checks that a built program can really open and analyse a spectrum.

The app runs in its own process, as the built binary does, and is judged from outside:
by its exit code and by the log it writes (a windowed Windows .exe has no console).
"""

import subprocess
import sys
from pathlib import Path

SOURCES = Path(__file__).parents[2] / "src"


PROJECT = Path(__file__).parents[1] / "fixtures" / "projects" / "version-3.specdecon"


def run_smoke_mode(tmp_path, spectrum, *given):
    log = tmp_path / "smoke.log"
    program = (
        f"import sys; sys.path.insert(0, {str(SOURCES)!r})\n"
        "from specdecon.gui.app import main\n"
        "sys.exit(main(sys.argv))\n"
    )
    result = subprocess.run(
        [
            sys.executable, "-c", program, *(str(path) for path in given),
            "--smoke-test", str(spectrum), "--smoke-log", str(log),
        ],
        capture_output=True,
        timeout=120,
    )
    return result.returncode, log.read_text(encoding="utf-8")


def test_smoke_mode_opens_the_spectrum_and_exits_with_success(tmp_path, perkinelmer_file):
    code, log = run_smoke_mode(tmp_path, perkinelmer_file("Synthetic A 0.01 gl"))

    assert code == 0, log
    assert "open: ok" in log
    assert log.splitlines()[-1] == "smoke test passed"


def test_smoke_mode_covers_the_whole_path_through_exports_and_a_project(tmp_path, perkinelmer_file):
    code, log = run_smoke_mode(tmp_path, perkinelmer_file("Synthetic A 0.1 gl"))

    assert code == 0, log
    steps = [line.removesuffix(": ok") for line in log.splitlines() if line.endswith(": ok")]
    assert steps == [
        "tour", "open", "suggest", "baseline", "fit", "export", "undo", "project", "template",
        "batch", "wavenumbers", "csv", "licenses", "guide",
    ]


def test_smoke_mode_fails_without_waiting_for_a_click_when_the_file_cannot_be_read(tmp_path):
    unreadable = tmp_path / "not a spectrum"
    unreadable.write_text("hello", encoding="ascii")

    code, log = run_smoke_mode(tmp_path, unreadable)

    assert code != 0
    assert "open: FAILED" in log
    assert "smoke test passed" not in log


def test_smoke_mode_started_with_a_project_checks_that_it_opened(tmp_path, perkinelmer_file):
    folder = tmp_path / "мои работы"
    folder.mkdir()
    project = folder / "образец 1.specdecon"
    project.write_bytes(PROJECT.read_bytes())

    code, log = run_smoke_mode(tmp_path, perkinelmer_file("Synthetic A 0.1 gl"), project)

    assert code == 0, log
    assert log.index("given file: ok") < log.index("open: ok")
    assert log.splitlines()[-1] == "smoke test passed"


def test_smoke_mode_fails_without_waiting_if_the_given_project_cannot_be_opened(
    tmp_path, perkinelmer_file
):
    broken = tmp_path / "broken.specdecon"
    broken.write_text("{}", encoding="utf-8")

    code, log = run_smoke_mode(tmp_path, perkinelmer_file("Synthetic A 0.1 gl"), broken)

    assert code != 0
    assert "given file: FAILED" in log
    assert "smoke test passed" not in log
