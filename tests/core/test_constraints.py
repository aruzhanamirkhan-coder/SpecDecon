"""constraints.txt pins what CI tests, so that a release bundles exactly that."""

import tomllib
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"


def pins():
    """{package: version} from constraints.txt; every line must pin one exact version."""
    found = {}
    for line in (ROOT / "constraints.txt").read_text(encoding="utf-8").splitlines():
        if not (line := line.partition("#")[0].strip()):
            continue
        requirement = Requirement(line)
        (only,) = requirement.specifier
        assert only.operator == "==" and "*" not in only.version, line
        name = canonicalize_name(requirement.name)
        assert name not in found, line
        found[name] = only.version
    return found


def declared():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    lines = project["dependencies"] + project["optional-dependencies"]["dev"]
    return [Requirement(line) for line in lines]


def test_every_dependency_is_pinned_to_a_version_that_pyproject_allows():
    pinned = pins()
    for requirement in declared():
        version = pinned.get(canonicalize_name(requirement.name))
        assert version is not None, f"{requirement.name} is not pinned"
        assert requirement.specifier.contains(version), f"{requirement} excludes {version}"


def test_what_the_dependencies_bring_along_is_pinned_too():
    # As installed here: so on each CI system, its own packages are checked.
    pinned = pins()
    waiting, seen = [canonicalize_name(r.name) for r in declared()], set()
    while waiting:
        name = waiting.pop()
        if name in seen:
            continue
        seen.add(name)
        assert name in pinned, f"{name} is not pinned"
        for line in metadata.distribution(name).requires or []:
            requirement = Requirement(line)
            if requirement.marker is None or requirement.marker.evaluate({"extra": ""}):
                waiting.append(canonicalize_name(requirement.name))


def test_the_tests_and_the_builds_install_the_pinned_versions():
    installs = [
        (path.name, line.strip())
        for path in sorted(WORKFLOWS.glob("*.yml"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if "pip install" in line
    ]
    assert {name for name, _ in installs} == {"tests.yml", "build-app.yml"}
    for name, line in installs:
        assert "-c constraints.txt" in line, f"{name}: {line}"
