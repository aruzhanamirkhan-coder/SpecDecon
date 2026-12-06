"""Turn PyInstaller's output into the files of a release.

    python bundle/package.py label (--tag TAG | --commit SHA)
    python bundle/package.py pack LABEL [--dist dist] [--out dist/release]

"label" prints the version part of the file names. A tag must name the version in
specdecon.__version__, with an optional suffix: v0.1.0 or v0.1.0-rc1. Otherwise the
release would disagree with the About dialog.
"""

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def program_version() -> str:
    source = (ROOT / "src" / "specdecon" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'^__version__ = "([^"]+)"', source, re.MULTILINE).group(1)


def label(tag: str | None, commit: str | None) -> str:
    version = program_version()
    if tag is None:
        return f"v{version}-dev-{commit[:7]}"
    if not re.fullmatch(rf"v{re.escape(version)}(-[0-9A-Za-z.]+)?", tag):
        sys.exit(
            f"The tag {tag} does not match the program's version {version}. Use v{version} "
            f"or v{version}-rc1, or change __version__ in src/specdecon/__init__.py first."
        )
    return tag


def pack(name: str, dist: Path, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        return Path(shutil.copy(dist / "SpecDecon.exe", out / f"SpecDecon-{name}-windows.exe"))
    if sys.platform != "darwin":
        sys.exit("SpecDecon is released for Windows and macOS only.")
    asset = out / f"SpecDecon-{name}-macos-apple-silicon.zip"
    # ditto keeps the links and the signature inside the .app; other zip tools may not.
    command = ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent"]
    subprocess.run([*command, str(dist / "SpecDecon.app"), str(asset)], check=True)
    return asset


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    labelling = commands.add_parser("label")
    source = labelling.add_mutually_exclusive_group(required=True)
    source.add_argument("--tag")
    source.add_argument("--commit")
    packing = commands.add_parser("pack")
    packing.add_argument("label")
    packing.add_argument("--dist", type=Path, default=ROOT / "dist")
    packing.add_argument("--out", type=Path, default=ROOT / "dist" / "release")
    arguments = parser.parse_args()
    if arguments.command == "label":
        print(label(arguments.tag, arguments.commit))
    else:
        print(pack(arguments.label, arguments.dist, arguments.out))


if __name__ == "__main__":
    main()
