from __future__ import annotations
import json
from pathlib import Path
from .models import Profile, EnvVariable, VarScope, VarType


class ProfileManager:
    def __init__(self):
        self._dir = Path.home() / ".wem" / "profiles"
        self._dir.mkdir(parents=True, exist_ok=True)

    def list_profiles(self) -> list[Profile]:
        profiles: list[Profile] = []
        for p in self._dir.glob("*.json"):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    profiles.append(Profile.from_dict(json.load(f)))
            except (json.JSONDecodeError, KeyError):
                continue
        return sorted(profiles, key=lambda p: p.name.lower())

    def save_profile(self, profile: Profile) -> None:
        path = self._dir / f"{self._safe(profile.name)}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(profile.to_dict(), f, indent=2, ensure_ascii=False)

    def delete_profile(self, name: str) -> None:
        path = self._dir / f"{self._safe(name)}.json"
        if path.exists():
            path.unlink()

    def export_profile(self, profile: Profile, file_path: str) -> None:
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(profile.to_dict(), f, indent=2, ensure_ascii=False)

    def import_profile(self, file_path: str) -> Profile:
        with open(file_path, "r", encoding="utf-8") as f:
            return Profile.from_dict(json.load(f))

    def export_env_file(self, variables: list[EnvVariable], file_path: str) -> None:
        with open(file_path, "w", encoding="utf-8") as f:
            for var in variables:
                value = var.value.replace('"', '\\"')
                f.write(f'{var.name}="{value}"\n')

    def import_env_file(self, file_path: str, scope: VarScope) -> list[EnvVariable]:
        variables: list[EnvVariable] = []
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                name, _, value = line.partition("=")
                value = value.strip().strip('"').strip("'")
                variables.append(EnvVariable(name=name.strip(), value=value, scope=scope))
        return variables

    @staticmethod
    def _safe(name: str) -> str:
        return "".join(c if c.isalnum() or c in "-_ " else "_" for c in name)
