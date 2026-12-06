"""A stand-in for the standard library's winreg, so that what SpecDecon writes into the
Windows registry can be tested on every platform. It keeps only what SpecDecon uses,
and is as strict as Windows: a handle opened for reading cannot write, and a key with
subkeys cannot be deleted. (Windows ignores the case of names; this does not.)"""

HKEY_CURRENT_USER = "HKCU"
KEY_READ = 1
KEY_WRITE = 2
REG_SZ = 1


class _Handle:
    def __init__(self, path: str, access: int) -> None:
        self.path = path
        self.access = access

    def __enter__(self):
        return self

    def __exit__(self, *error) -> None:
        pass


class FakeRegistry:
    HKEY_CURRENT_USER = HKEY_CURRENT_USER
    KEY_READ = KEY_READ
    KEY_WRITE = KEY_WRITE
    REG_SZ = REG_SZ

    def __init__(self, *existing: str) -> None:
        """existing: keys under HKCU that are there from the start."""
        self.keys: dict[str, dict[str, str]] = {HKEY_CURRENT_USER: {}}
        for key in existing:
            self.CreateKeyEx(HKEY_CURRENT_USER, key)

    def contents(self) -> dict[str, dict[str, str]]:
        """Every key under HKCU, with its values. The default value has the name ""."""
        prefix = HKEY_CURRENT_USER + "\\"
        return {
            path.removeprefix(prefix): dict(values)
            for path, values in self.keys.items()
            if path != HKEY_CURRENT_USER
        }

    def CreateKeyEx(self, key, sub_key, reserved=0, access=KEY_WRITE):
        path = self._path(key)
        for part in sub_key.split("\\"):
            path = f"{path}\\{part}"
            self.keys.setdefault(path, {})
        return _Handle(path, access)

    def OpenKey(self, key, sub_key, reserved=0, access=KEY_READ):
        path = f"{self._path(key)}\\{sub_key}"
        if path not in self.keys:
            raise FileNotFoundError(path)
        return _Handle(path, access)

    def SetValueEx(self, key, value_name, reserved, kind, value):
        assert kind == REG_SZ and isinstance(value, str)
        self._allowed(key, KEY_WRITE)
        self.keys[key.path][value_name] = value

    def QueryValueEx(self, key, value_name):
        self._allowed(key, KEY_READ)
        if value_name not in self.keys[key.path]:
            raise FileNotFoundError(value_name)
        return self.keys[key.path][value_name], REG_SZ

    def DeleteValue(self, key, value_name):
        self._allowed(key, KEY_WRITE)
        if value_name not in self.keys[key.path]:
            raise FileNotFoundError(value_name)
        del self.keys[key.path][value_name]

    def DeleteKey(self, key, sub_key):
        path = f"{self._path(key)}\\{sub_key}"
        if path not in self.keys:
            raise FileNotFoundError(path)
        if self._subkeys(path):
            raise PermissionError(f"the key has subkeys: {path}")
        del self.keys[path]

    def QueryInfoKey(self, key):
        self._allowed(key, KEY_READ)
        return len(self._subkeys(key.path)), len(self.keys[key.path]), 0

    def EnumKey(self, key, index):
        self._allowed(key, KEY_READ)
        subkeys = self._subkeys(key.path)
        if index >= len(subkeys):
            raise OSError("no more data")
        return subkeys[index]

    def _subkeys(self, path: str) -> list[str]:
        prefix = path + "\\"
        return [
            other.removeprefix(prefix)
            for other in self.keys
            if other.startswith(prefix) and "\\" not in other.removeprefix(prefix)
        ]

    @staticmethod
    def _path(key) -> str:
        return key.path if isinstance(key, _Handle) else key

    @staticmethod
    def _allowed(handle, access: int) -> None:
        if not handle.access & access:
            raise PermissionError(f"the key was not opened for this: {handle.path}")
