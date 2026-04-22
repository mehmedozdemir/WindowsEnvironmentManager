from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import datetime
import winreg


class VarScope(Enum):
    USER = "User"
    SYSTEM = "System"


class VarType(Enum):
    STRING = "REG_SZ"
    EXPAND_SZ = "REG_EXPAND_SZ"
    MULTI_SZ = "REG_MULTI_SZ"

    @classmethod
    def from_reg_type(cls, reg_type: int) -> VarType:
        mapping = {
            winreg.REG_SZ: cls.STRING,
            winreg.REG_EXPAND_SZ: cls.EXPAND_SZ,
            winreg.REG_MULTI_SZ: cls.MULTI_SZ,
        }
        return mapping.get(reg_type, cls.STRING)

    def to_reg_type(self) -> int:
        mapping = {
            VarType.STRING: winreg.REG_SZ,
            VarType.EXPAND_SZ: winreg.REG_EXPAND_SZ,
            VarType.MULTI_SZ: winreg.REG_MULTI_SZ,
        }
        return mapping[self]

    def display_name(self) -> str:
        return {
            VarType.STRING: "String",
            VarType.EXPAND_SZ: "Expandable",
            VarType.MULTI_SZ: "Multi-String",
        }[self]


PATH_LIKE_VARS = frozenset(["PATH", "PATHEXT", "PSMODULEPATH"])


@dataclass
class EnvVariable:
    name: str
    value: str
    scope: VarScope
    var_type: VarType = VarType.STRING

    @property
    def is_path_like(self) -> bool:
        return self.name.upper() in PATH_LIKE_VARS

    def copy(self) -> EnvVariable:
        return EnvVariable(self.name, self.value, self.scope, self.var_type)


@dataclass
class Profile:
    name: str
    description: str = ""
    variables: list[EnvVariable] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "created_at": self.created_at,
            "variables": [
                {
                    "name": v.name,
                    "value": v.value,
                    "scope": v.scope.value,
                    "var_type": v.var_type.value,
                }
                for v in self.variables
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> Profile:
        variables: list[EnvVariable] = []
        for v in data.get("variables", []):
            try:
                variables.append(
                    EnvVariable(
                        name=v["name"],
                        value=v["value"],
                        scope=VarScope(v["scope"]),
                        var_type=VarType(v.get("var_type", "REG_SZ")),
                    )
                )
            except (KeyError, ValueError):
                continue
        return cls(
            name=data["name"],
            description=data.get("description", ""),
            variables=variables,
            created_at=data.get("created_at", ""),
        )
