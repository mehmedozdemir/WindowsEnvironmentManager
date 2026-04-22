from __future__ import annotations
import winreg
import ctypes
import ctypes.wintypes
from .models import EnvVariable, VarScope, VarType


class EnvManagerError(Exception):
    pass


class EnvManager:
    USER_KEY_PATH = r"Environment"
    SYSTEM_KEY_PATH = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"

    def get_variables(self, scope: VarScope) -> list[EnvVariable]:
        root, path = self._key_info(scope)
        variables: list[EnvVariable] = []
        try:
            with winreg.OpenKey(root, path, 0, winreg.KEY_READ) as key:
                i = 0
                while True:
                    try:
                        name, value, reg_type = winreg.EnumValue(key, i)
                        var_type = VarType.from_reg_type(reg_type)
                        if isinstance(value, (list, tuple)):
                            value = ";".join(str(x) for x in value)
                        variables.append(
                            EnvVariable(
                                name=name,
                                value=str(value),
                                scope=scope,
                                var_type=var_type,
                            )
                        )
                        i += 1
                    except OSError:
                        break
        except PermissionError as exc:
            raise EnvManagerError(
                f"Access denied reading {scope.value} variables"
            ) from exc
        return sorted(variables, key=lambda v: v.name.lower())

    def set_variable(self, var: EnvVariable) -> None:
        root, path = self._key_info(var.scope)
        try:
            with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, var.name, 0, var.var_type.to_reg_type(), var.value)
        except PermissionError as exc:
            raise EnvManagerError(
                "Access denied. System variables require administrator privileges."
            ) from exc

    def delete_variable(self, name: str, scope: VarScope) -> None:
        root, path = self._key_info(scope)
        try:
            with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, name)
        except PermissionError as exc:
            raise EnvManagerError(
                "Access denied. Administrator privileges required."
            ) from exc
        except FileNotFoundError as exc:
            raise EnvManagerError(f"Variable '{name}' not found.") from exc

    def rename_variable(self, old_name: str, new_var: EnvVariable) -> None:
        if old_name.lower() != new_var.name.lower():
            self.delete_variable(old_name, new_var.scope)
        self.set_variable(new_var)

    def broadcast_changes(self) -> None:
        HWND_BROADCAST = 0xFFFF
        WM_SETTINGCHANGE = 0x001A
        SMTO_ABORTIFHUNG = 0x0002
        result = ctypes.wintypes.DWORD()
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST,
            WM_SETTINGCHANGE,
            0,
            "Environment",
            SMTO_ABORTIFHUNG,
            5000,
            ctypes.byref(result),
        )

    def is_admin(self) -> bool:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    @staticmethod
    def _key_info(scope: VarScope) -> tuple:
        if scope == VarScope.USER:
            return winreg.HKEY_CURRENT_USER, EnvManager.USER_KEY_PATH
        return winreg.HKEY_LOCAL_MACHINE, EnvManager.SYSTEM_KEY_PATH
