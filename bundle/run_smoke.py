"""Run smoke mode on a built program and decide whether the build is good.

    python bundle/run_smoke.py ASSET SPECTRUM [PROJECT]

With a PROJECT, the program is also started the way Windows starts it for a
double-clicked file, with its path as the first argument, and must open it.

ASSET is a release file made by package.py: the Windows .exe, or the macOS .zip. It is
tried the way a user gets it: unpacked into a folder that has nothing to do with the build
(its name has spaces and Cyrillic letters, as folders on users' computers may), and
without the developer's Python and Qt in the environment.

Exits with 0 only if the program exits with 0 and its log ends with the success line
(and, with a PROJECT, says that it opened it).
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PASSED = "smoke test passed"  # the last line specdecon.gui.smoke writes after success
OPENED = "given file: ok"  # its line for the project it was started with
TIMEOUT_S = 300  # the one-file .exe first unpacks itself, under the eye of the antivirus


def _clean_environment() -> dict[str, str]:
    """The environment without what could make up for something missing from a build."""
    environment = {
        name: value
        for name, value in os.environ.items()
        if not name.upper().startswith(("QT_", "PYTHON"))
    }
    if sys.platform == "win32":
        system = os.environ.get("SYSTEMROOT", r"C:\Windows")
        for name in [name for name in environment if name.upper() == "PATH"]:
            del environment[name]
        environment["PATH"] = os.pathsep.join([rf"{system}\System32", system])
    return environment


def _stop(process: subprocess.Popen) -> None:
    if sys.platform == "win32":
        # The one-file .exe is two processes; killing the first would leave the program.
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], check=False)
    process.kill()
    process.wait()


def smoke_run(
    command: list[str], spectrum: str, timeout: float = TIMEOUT_S, project: str | None = None
) -> int:
    """Start command in smoke mode on spectrum, if given with project as its first
    argument. Returns 0 for a pass, 1 otherwise."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        log = Path(folder, "smoke.log")
        given = [] if project is None else [str(project)]
        full = [*command, *given, "--smoke-test", str(spectrum), "--smoke-log", str(log)]
        # The program also prints its log; it is shown once, from the file, below.
        process = subprocess.Popen(
            full, cwd=folder, env=_clean_environment(), stdout=subprocess.DEVNULL
        )
        try:
            code = process.wait(timeout)
        except subprocess.TimeoutExpired:
            _stop(process)
            code = None
        text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""

    # The runner's own console may not be able to print Cyrillic.
    print(text.encode("ascii", "backslashreplace").decode() or "(the program wrote no log)")
    if code is None:
        print(f"FAILED: still running after {timeout:g} s", flush=True)
    elif code != 0:
        print(f"FAILED: exit code {code}", flush=True)
    elif text.splitlines()[-1:] != [PASSED]:
        print(f"FAILED: exit code 0, but the log does not end with '{PASSED}'", flush=True)
    elif project is not None and OPENED not in text.splitlines():
        print(f"FAILED: the log does not say '{OPENED}'", flush=True)
    else:
        print("Smoke run passed.", flush=True)
        return 0
    return 1


def _unpack(asset: Path, folder: Path) -> list[str]:
    """Put the asset into folder as a user would, and return the command that starts it."""
    if asset.suffix == ".exe":
        return [str(shutil.copy(asset, folder / asset.name))]
    subprocess.run(["ditto", "-x", "-k", str(asset), str(folder)], check=True)
    app = folder / "SpecDecon.app"
    # With a broken signature a downloaded app is reported as damaged and cannot be opened.
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    return [str(app / "Contents" / "MacOS" / "SpecDecon")]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("asset", type=Path)
    parser.add_argument("spectrum", type=Path)
    parser.add_argument("project", type=Path, nargs="?")
    arguments = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        folder = Path(temporary, "Загрузки и файлы")
        folder.mkdir()
        command = _unpack(arguments.asset.resolve(), folder)
        spectrum = shutil.copy(arguments.spectrum, folder / arguments.spectrum.name)
        project = None
        if arguments.project is not None:
            # A name with spaces and Cyrillic letters, as users' projects may have.
            project = shutil.copy(arguments.project, folder / "мой образец.specdecon")
        return smoke_run(command, str(spectrum), project=project)


if __name__ == "__main__":
    sys.exit(main())
