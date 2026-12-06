"""Windows: have a double-click on a project or template file open it with SpecDecon.

SpecDecon for Windows is a single .exe without an installer, which could register its
file types. The user asks for it in the Help menu instead. What is written goes under
HKEY_CURRENT_USER\\Software\\Classes: it is for the current user only and needs no
administrator rights. It names the .exe by its path, so after the .exe is moved or
renamed it has to be registered again.

Only of_this_program() needs Windows: Association works on whatever registry it is
given, which has the interface of the standard library's winreg.
"""

import sys
from collections.abc import Callable
from dataclasses import dataclass

from specdecon.core import PROJECT_SUFFIX, TEMPLATE_SUFFIX

_CLASSES = r"Software\Classes"
_OPEN_WITH = "OpenWithProgids"
_DEFAULT = ""  # the name of a key's default value


@dataclass(frozen=True)
class FileType:
    suffix: str  # with the dot
    prog_id: str  # the name Windows knows this kind of file by
    description: str  # what Explorer calls such a file


FILE_TYPES = (
    FileType(PROJECT_SUFFIX, "SpecDecon.Project", "SpecDecon project"),
    FileType(TEMPLATE_SUFFIX, "SpecDecon.Template", "SpecDecon template"),
)


class Association:
    """The file types of one .exe in the current user's part of the registry.

    register() and remove() raise OSError if Windows refuses a change.
    """

    def __init__(
        self,
        executable: str,
        registry,  # winreg, or a stand-in for it
        file_types: tuple[FileType, ...] = FILE_TYPES,
        notify: Callable[[], None] = lambda: None,  # called after a change
    ) -> None:
        self.executable = executable
        self._registry = registry
        self._file_types = file_types
        self._notify = notify

    def register(self) -> None:
        program = f'"{self.executable}"'
        for kind in self._file_types:
            # What the type is, before the file ending points to it.
            prog_id = rf"{_CLASSES}\{kind.prog_id}"
            self._set(prog_id, _DEFAULT, kind.description)
            self._set(rf"{prog_id}\DefaultIcon", _DEFAULT, f"{program},0")  # the .exe's
            self._set(rf"{prog_id}\shell\open\command", _DEFAULT, f'{program} "%1"')
            ending = rf"{_CLASSES}\{kind.suffix}"
            self._set(ending, _DEFAULT, kind.prog_id)
            self._set(rf"{ending}\{_OPEN_WITH}", kind.prog_id, "")
        self._notify()

    def remove(self) -> None:
        """Take back what register() wrote. What others have put there stays."""
        for kind in self._file_types:
            ending = rf"{_CLASSES}\{kind.suffix}"
            if self._get(ending, _DEFAULT) == kind.prog_id:
                self._delete_value(ending, _DEFAULT)
            self._delete_value(rf"{ending}\{_OPEN_WITH}", kind.prog_id)
            self._delete_if_empty(rf"{ending}\{_OPEN_WITH}")
            self._delete_if_empty(ending)
            self._delete_tree(rf"{_CLASSES}\{kind.prog_id}")
        self._notify()

    # The registry. A key or value that is not there is no error when removing.

    def _open(self, key: str, access: int):
        registry = self._registry
        return registry.OpenKey(registry.HKEY_CURRENT_USER, key, 0, access)

    def _set(self, key: str, name: str, value: str) -> None:
        registry = self._registry
        with registry.CreateKeyEx(
            registry.HKEY_CURRENT_USER, key, 0, registry.KEY_WRITE
        ) as handle:
            registry.SetValueEx(handle, name, 0, registry.REG_SZ, value)

    def _get(self, key: str, name: str) -> str | None:
        try:
            with self._open(key, self._registry.KEY_READ) as handle:
                return self._registry.QueryValueEx(handle, name)[0]
        except FileNotFoundError:
            return None

    def _delete_value(self, key: str, name: str) -> None:
        try:
            with self._open(key, self._registry.KEY_WRITE) as handle:
                self._registry.DeleteValue(handle, name)
        except FileNotFoundError:
            pass

    def _delete_if_empty(self, key: str) -> None:
        try:
            with self._open(key, self._registry.KEY_READ) as handle:
                subkeys, values, _ = self._registry.QueryInfoKey(handle)
        except FileNotFoundError:
            return
        if not subkeys and not values:
            self._registry.DeleteKey(self._registry.HKEY_CURRENT_USER, key)

    def _delete_tree(self, key: str) -> None:
        """Delete a key with all below it: Windows deletes only a key without subkeys."""
        try:
            with self._open(key, self._registry.KEY_READ) as handle:
                count = self._registry.QueryInfoKey(handle)[0]
                subkeys = [self._registry.EnumKey(handle, index) for index in range(count)]
        except FileNotFoundError:
            return
        for subkey in subkeys:
            self._delete_tree(rf"{key}\{subkey}")
        self._registry.DeleteKey(self._registry.HKEY_CURRENT_USER, key)


def tell_explorer() -> None:
    """Have Explorer show the change at once, not only after the next sign-in."""
    import ctypes

    SHCNE_ASSOCCHANGED, SHCNF_IDLIST = 0x08000000, 0x0000
    ctypes.windll.shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)


def of_this_program() -> Association | None:
    """For the running program; None unless it is the built .exe on Windows. (Run from
    its sources, sys.executable is Python itself.)"""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    import winreg

    return Association(sys.executable, winreg, notify=tell_explorer)
