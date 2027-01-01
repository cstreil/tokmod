"""Applies a profile to Plasma and takes it back.

What an action had before is kept in the state file until `restore`. Another profile is always applied on top of
those original keys, never on top of the previous profile.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from . import ROOT, Error, accel, paths, profiles
from .accel import Action
from .keys import Sequence

STATE = paths.STATE / "shortcuts.json"
LAUNCHERS = paths.DATA / "kglobalaccel"

Keys = dict[Action, list[Sequence]]


@dataclass
class State:
    profile: str | None = None
    original: Keys = field(default_factory=dict)

    @classmethod
    def load(cls) -> "State":
        if not STATE.exists():
            return cls()
        data = json.loads(STATE.read_text(encoding="utf-8"))
        return cls(data["profile"], {(c, a): [tuple(s) for s in keys] for c, a, keys in data["original"]})

    def save(self) -> None:
        if not self.profile and not self.original:
            STATE.unlink(missing_ok=True)
            return
        data = {"profile": self.profile, "original": [[*action, keys] for action, keys in self.original.items()]}
        write(STATE, json.dumps(data, indent=1))


def write(file: Path, text: str) -> None:
    """Replace a file as a whole, never leaving half of it."""
    file.parent.mkdir(parents=True, exist_ok=True)
    new = file.with_name(f".{file.name}.new")
    new.write_text(text, encoding="utf-8")
    new.replace(file)


def plan(live: Keys, original: Keys, wanted: Keys) -> Keys:
    """The actions to change, with their new keys. A key the profile uses is taken from every other action."""
    taken = {sequence[0] for sequences in wanted.values() for sequence in sequences}
    changes = {}
    for action, now in live.items():
        if action in wanted:
            target = wanted[action]
        else:
            target = [s for s in original.get(action, now) if s[0] not in taken]
        if set(target) != set(now):
            changes[action] = target
    return changes


@dataclass
class Result:
    changes: Keys
    before: Keys
    missing: list[Action]
    labels: dict[Action, str]


def apply(name: str | None, dry_run: bool = False) -> Result:
    """Switch to a profile, or with None back to the original keys."""
    state = State.load()
    profile = profiles.load(name) if name else None
    wanted = profile.wanted() if profile else {}
    launchers = profile.launchers if profile else {}

    if not dry_run:
        for key, launcher in launchers.items():
            _write_launcher(key, launcher)
    registered = accel.actions()
    if not dry_run:
        for key, launcher in launchers.items():
            if (profiles.component(key), profiles.LAUNCH) not in registered:
                accel.load_component(profiles.component(key), launcher.name)
        registered = accel.actions()

    taken = {sequence[0] for sequences in wanted.values() for sequence in sequences}
    live = {}
    for action, (_, sequences) in registered.items():
        relevant = action in wanted or action in state.original or any(s[0] in taken for s in sequences)
        live[action] = accel.keys(action) if relevant else sequences
    changes = plan(live, state.original, wanted)
    ours = {(profiles.component(key), profiles.LAUNCH) for key in launchers}
    missing = [a for a in wanted if a not in registered and not (dry_run and a in ours)]
    result = Result(changes, live, missing, {action: label for action, (label, _) in registered.items()})
    if dry_run:
        return result

    # Saved before the first change, so that an interrupted run can be taken back too.
    for action in changes:
        if not _is_launcher(action):
            state.original.setdefault(action, live[action])
    state.profile = name or state.profile
    state.save()
    # Keys are freed before they are given away.
    for action, sequences in sorted(changes.items(), key=lambda item: item[0] in wanted):
        accel.set_keys(action, sequences)
    failed = [action for action, sequences in changes.items() if set(accel.keys(action)) != set(sequences)]
    if failed:
        raise Error(f"Plasma did not take the keys of: {', '.join(' / '.join(a) for a in failed)}")

    for file in LAUNCHERS.glob(profiles.component("*")):
        if file.name.removeprefix("tokmod-").removesuffix(".desktop") not in launchers:
            if (file.name, profiles.LAUNCH) in registered:
                accel.set_keys((file.name, profiles.LAUNCH), [])
                accel.forget_component(file.name)
            file.unlink()
    state.profile = name
    # An action whose program is gone at the moment keeps its entry; its keys cannot be given back now.
    state.original = {
        action: keys
        for action, keys in state.original.items()
        if action in wanted or action not in live or set(changes.get(action, live[action])) != set(keys)
    }
    state.save()
    return result


def _is_launcher(action: Action) -> bool:
    return action[0].startswith("tokmod-")


def quote(argument: str) -> str:
    """One argument of the Exec line of a desktop file: quoted, then escaped once more as a string value."""
    for char in '\\"`$':
        argument = argument.replace(char, "\\" + char)
    return '"' + argument.replace("\\", "\\\\").replace("%", "%%") + '"'


def _write_launcher(key: str, launcher: profiles.Launcher) -> None:
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={launcher.name}",
        f"Exec={quote(str(ROOT / 'bin/tokmod'))} launch {quote(key)}",
        "StartupNotify=false",
        "X-KDE-GlobalAccel-CommandShortcut=true",
    ]
    write(LAUNCHERS / profiles.component(key), "\n".join(lines) + "\n")


def launch(key: str) -> None:
    """Run a launcher of the active profile; replaces this process."""
    name = State.load().profile
    launcher = profiles.load(name).launchers.get(key) if name else None
    if not launcher:
        raise Error(f"The active profile has no launcher '{key}'")
    command = [part for item in launcher.command for part in _expand(item)]
    try:
        os.execvp(command[0], command)
    except FileNotFoundError as error:
        raise Error(f"Not installed: {command[0]}") from error


def _expand(item: str) -> list[str]:
    if item == "@terminal":
        from . import terminal  # imports this module

        return terminal.command()
    if item == "@browser":
        import subprocess

        asked = subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True, text=True)
        if not asked.stdout.strip():
            raise Error("No default browser is set")
        return ["kstart", "--application", asked.stdout.strip()]
    return [item]
