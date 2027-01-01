"""The global shortcut service of Plasma (org.kde.kglobalaccel), which runs inside KWin.

It reads kglobalshortcutsrc only at login and writes the file itself, so everything goes through D-Bus.
"""

import json
import subprocess

from . import Error
from .keys import Sequence

Action = tuple[str, str]  # component, action: their untranslated ids

SERVICE = "org.kde.kglobalaccel"
DAEMON = ("/kglobalaccel", "org.kde.KGlobalAccel")
COMPONENT = "org.kde.kglobalaccel.Component"


def _call(path: str, interface: str, method: str, signature: str = "", *args: str | int) -> list:
    command = ["busctl", "--user", "--json=short", "call", "--", SERVICE, path, interface, method]
    if signature:
        command += [signature, *map(str, args)]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise Error(f"Plasma's shortcut service refused {method}: {done.stderr.strip()}")
    return json.loads(done.stdout)["data"] if done.stdout.strip() else []


def _id(action: Action, friendly: str = "") -> list[str | int]:
    return [4, *action, friendly, ""]


def actions() -> dict[Action, tuple[str, list[Sequence]]]:
    """Every registered action with its label and keys. Of a multi-chord key only the first chord: see `keys`."""
    found = {}
    for path in _call(*DAEMON, "allComponents")[0]:
        for name, label, component, _, _, _, codes, _ in _call(path, COMPONENT, "allShortcutInfos")[0]:
            found[component, name] = (label, [(code, 0, 0, 0) for code in codes if code])
    return found


def keys(action: Action) -> list[Sequence]:
    data = _call(*DAEMON, "shortcutKeys", "as", *_id(action))[0]
    return sorted(tuple(codes) for (codes,) in data if any(codes))


def set_keys(action: Action, sequences: list[Sequence]) -> None:
    """What "Apply" in System Settings calls: takes effect at once, also in the program that owns the action."""
    args = [*_id(action), len(sequences)]
    for sequence in sequences:
        args += [4, *sequence]
    _call(*DAEMON, "setForeignShortcutKeys", "asa(ai)", *args)


def load_component(component: str, label: str) -> None:
    """Make the service read a new desktop file in kglobalaccel/, the way System Settings does."""
    _call(*DAEMON, "doRegister", "as", *_id((component, ""), label))
    _call(*DAEMON, "unregister", "ss", component, "")


def invoke(action: Action) -> None:
    """Does what pressing the action's key does."""
    path = _call(*DAEMON, "getComponent", "s", action[0])[0]
    _call(path, COMPONENT, "invokeShortcut", "s", action[1])


def forget_component(component: str) -> None:
    path = _call(*DAEMON, "getComponent", "s", component)[0]
    _call(path, COMPONENT, "cleanUp")
