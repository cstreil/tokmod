"""Shortcut profiles: TOML files in profiles/ of this repository and in ~/.config/tokmod/profiles, which win."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import ROOT, Error, paths
from .accel import Action
from .keys import Sequence, parse, show

LAUNCH = "_launch"
FIELDS = {"description", "extends", "notes", "remap", "needs_remap", "shortcuts", "launchers"}


@dataclass
class Launcher:
    name: str
    command: list[str]
    keys: list[str]


@dataclass
class Profile:
    name: str
    description: str = ""
    notes: str = ""
    remap: Path | None = None  # xremap config
    needs_remap: bool = False  # the keys only make sense with it
    shortcuts: dict[Action, list[str]] = field(default_factory=dict)
    launchers: dict[str, Launcher] = field(default_factory=dict)

    def wanted(self) -> dict[Action, list[Sequence]]:
        """The keys of every action the profile sets. No key may be used twice."""
        texts = self.shortcuts | {(component(i), LAUNCH): entry.keys for i, entry in self.launchers.items()}
        result = {action: [parse(key) for key in keys] for action, keys in texts.items()}
        owner = {}
        for action, sequences in result.items():
            for sequence in sequences:
                if sequence in owner:
                    raise Error(f"{self.name}: {show([sequence])} is used for both {owner[sequence]} and {action}")
                owner[sequence] = action
        return result


def component(launcher: str) -> str:
    return f"tokmod-{launcher}.desktop"


def _folders() -> list[Path]:
    return [paths.CONFIG / "profiles", ROOT / "profiles"]


def names() -> list[str]:
    return sorted({file.stem for folder in _folders() for file in folder.glob("*.toml")})


def load(name: str, _seen: tuple[str, ...] = ()) -> Profile:
    if name in _seen:
        raise Error(f"Profiles extend each other in a circle: {' -> '.join((*_seen, name))}")
    file = next((f for folder in _folders() if (f := folder / f"{name}.toml").is_file()), None)
    if not file:
        raise Error(f"No profile '{name}' (there are: {', '.join(names())})")
    try:
        data = tomllib.loads(file.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise Error(f"{file}: {error}") from error
    if unknown := data.keys() - FIELDS:
        raise Error(f"{file}: unknown settings: {', '.join(sorted(unknown))}")

    profile = load(data["extends"], (*_seen, name)) if "extends" in data else Profile(name)
    profile.name = name
    profile.description = data.get("description", profile.description)
    profile.notes = data.get("notes", profile.notes).strip()
    profile.needs_remap = data.get("needs_remap", profile.needs_remap)
    if "remap" in data:
        profile.remap = (file.parent / data["remap"]).resolve()
    for owner, entries in data.get("shortcuts", {}).items():
        for action, keys in entries.items():
            profile.shortcuts[owner, action] = _strings(file, action, keys)
    for key, entry in data.get("launchers", {}).items():
        base = profile.launchers.get(key)
        merged = (vars(base) if base else {}) | entry
        if merged.keys() != {"name", "command", "keys"} or not merged["command"]:
            raise Error(f"{file}: launcher '{key}' needs exactly: name, command, keys")
        profile.launchers[key] = Launcher(
            merged["name"], _strings(file, key, merged["command"]), _strings(file, key, merged["keys"])
        )
    return profile


def _strings(file: Path, name: str, value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise Error(f"{file}: '{name}' must be a list of strings")
    return value
