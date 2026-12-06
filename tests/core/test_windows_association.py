"""Windows: opening SpecDecon's files by double-click, set up for the current user.

On every platform against a fake registry (tests/fake_winreg.py); on the Windows CI
runner also in its real registry, under file types made up for the test."""

import os
import sys
import uuid

import pytest

from fake_winreg import FakeRegistry
from specdecon import windows_association
from specdecon.windows_association import Association, FileType

EXE = r"C:\Users\Аружан\Мои программы\SpecDecon-v2-windows.exe"
CLASSES = r"Software\Classes"

# What has to be under HKCU\Software\Classes for Explorer to start the .exe with the
# path of a double-clicked file.
REGISTERED = {
    r".specdecon": {"": "SpecDecon.Project"},
    r".specdecon\OpenWithProgids": {"SpecDecon.Project": ""},
    r"SpecDecon.Project": {"": "SpecDecon project"},
    r"SpecDecon.Project\DefaultIcon": {"": f'"{EXE}",0'},
    r"SpecDecon.Project\shell": {},
    r"SpecDecon.Project\shell\open": {},
    r"SpecDecon.Project\shell\open\command": {"": f'"{EXE}" "%1"'},
    r".specdecon-template": {"": "SpecDecon.Template"},
    r".specdecon-template\OpenWithProgids": {"SpecDecon.Template": ""},
    r"SpecDecon.Template": {"": "SpecDecon template"},
    r"SpecDecon.Template\DefaultIcon": {"": f'"{EXE}",0'},
    r"SpecDecon.Template\shell": {},
    r"SpecDecon.Template\shell\open": {},
    r"SpecDecon.Template\shell\open\command": {"": f'"{EXE}" "%1"'},
}


def classes_of(registry):
    """The keys below HKCU\\Software\\Classes."""
    return {
        key.removeprefix(CLASSES + "\\"): values
        for key, values in registry.contents().items()
        if key.startswith(CLASSES + "\\")
    }


def test_registering_writes_the_keys_for_both_kinds_of_file_and_tells_explorer():
    registry = FakeRegistry(CLASSES)
    told = []

    Association(EXE, registry, notify=lambda: told.append(classes_of(registry))).register()

    assert classes_of(registry) == REGISTERED
    assert told == [REGISTERED]  # once, when all of it is there


def test_removing_leaves_the_registry_as_it_was_before():
    registry = FakeRegistry(CLASSES)
    before = registry.contents()
    told = []
    association = Association(EXE, registry, notify=lambda: told.append(True))
    association.register()

    association.remove()

    assert registry.contents() == before
    assert len(told) == 2


def test_removing_what_was_never_registered_is_not_an_error():
    registry = FakeRegistry(CLASSES)
    before = registry.contents()

    Association(EXE, registry).remove()

    assert registry.contents() == before


def test_registering_again_after_the_exe_was_moved_points_to_its_new_place():
    registry = FakeRegistry(CLASSES)
    Association(r"C:\old\SpecDecon.exe", registry).register()

    Association(EXE, registry).register()

    assert classes_of(registry) == REGISTERED


def test_removing_keeps_what_other_programs_have_put_there():
    registry = FakeRegistry(CLASSES)
    association = Association(EXE, registry)
    association.register()
    # Later another program takes over .specdecon and adds itself to "Open with".
    for key, name, value in (
        (r".specdecon", "", "Other.File"),
        (r".specdecon\OpenWithProgids", "Other.File", ""),
        (r".specdecon\ShellNew", "NullFile", ""),
    ):
        with registry.CreateKeyEx(registry.HKEY_CURRENT_USER, rf"{CLASSES}\{key}") as handle:
            registry.SetValueEx(handle, name, 0, registry.REG_SZ, value)

    association.remove()

    assert classes_of(registry) == {
        r".specdecon": {"": "Other.File"},
        r".specdecon\OpenWithProgids": {"Other.File": ""},
        r".specdecon\ShellNew": {"NullFile": ""},
    }


def test_only_a_built_program_on_windows_can_register_itself(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert windows_association.of_this_program() is None

    # Run from its sources, sys.executable is Python, which is not what should be started.
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delattr(sys, "frozen")
    assert windows_association.of_this_program() is None


def test_the_built_windows_program_registers_its_own_exe(monkeypatch):
    registry = FakeRegistry(CLASSES)
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", EXE)
    monkeypatch.setattr(windows_association, "tell_explorer", lambda: None)

    windows_association.of_this_program().register()

    assert classes_of(registry) == REGISTERED


@pytest.mark.skipif(
    sys.platform != "win32" or not os.environ.get("CI"),
    reason="writes into the real registry: only on the Windows CI runner",
)
def test_a_round_trip_through_the_real_registry():
    import winreg

    # Made up for this run, so that nothing real is touched.
    mark = uuid.uuid4().hex
    kind = FileType(f".specdecon-test-{mark}", f"SpecDecon.Test.{mark}", "SpecDecon test")
    association = Association(
        EXE, winreg, file_types=(kind,), notify=windows_association.tell_explorer
    )

    def default_value(key):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{CLASSES}\{key}") as handle:
            return winreg.QueryValueEx(handle, "")[0]

    try:
        association.register()
        assert default_value(kind.suffix) == kind.prog_id
        assert default_value(rf"{kind.prog_id}\shell\open\command") == f'"{EXE}" "%1"'
        assert default_value(rf"{kind.prog_id}\DefaultIcon") == f'"{EXE}",0'
    finally:
        association.remove()
    for key in (kind.suffix, kind.prog_id):
        with pytest.raises(FileNotFoundError):
            default_value(key)
