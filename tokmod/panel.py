"""The agent's terminal that slides in from the top: a service that runs Konsole, and a KWin script that moves it."""

import shutil
import subprocess
import time

from . import ROOT, Error, accel, paths, units

ID = "tokmod-agent"
UNIT = f"{ID}.service"
SCRIPT = paths.DATA / "kwin/scripts" / ID


def _kwin(path: str, interface: str, method: str, *args: str) -> str:
    command = ["busctl", "--user", "call", "org.kde.KWin", path, interface, method, *args]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise Error(f"KWin refused {method}: {done.stderr.strip()}")
    return done.stdout.strip()


def _enable(on: bool) -> None:
    """For the next logins in kwinrc, and in the running KWin."""
    value = ["true"] if on else ["--delete"]
    subprocess.run(["kwriteconfig6", "--file", "kwinrc", "--group", "Plugins", "--key", f"{ID}Enabled", *value], check=True)
    scripting = ("/Scripting", "org.kde.kwin.Scripting")
    _kwin(*scripting, "unloadScript", "s", ID)
    if not on:
        return
    # KWin deletes an unloaded script only in its event loop, and loading by hand right after an unload can
    # reuse the D-Bus object path of a script that is still there; the new script then never runs and the
    # shortcut stays silent. So let KWin load it itself, as it does at login.
    for _ in range(100):
        time.sleep(0.05)
        if _kwin(*scripting, "isScriptLoaded", "s", ID) == "b false":
            break
    time.sleep(0.2)
    _kwin(*scripting, "start")
    for _ in range(100):
        if _kwin(*scripting, "isScriptLoaded", "s", ID) == "b true":
            return
        time.sleep(0.05)
    raise Error("KWin did not load the agent panel script")


def install() -> None:
    shutil.rmtree(SCRIPT, ignore_errors=True)
    shutil.copytree(ROOT / "kwin" / ID, SCRIPT)
    _enable(True)
    text = (ROOT / "panel" / UNIT).read_text(encoding="utf-8")
    units.install(UNIT, text.replace("@TOKMOD@", str(ROOT / "bin/tokmod").replace("%", "%%")))
    units.start(UNIT)


def uninstall() -> None:
    units.uninstall(UNIT)
    _enable(False)
    shutil.rmtree(SCRIPT, ignore_errors=True)


def toggle() -> None:
    accel.invoke(("kwin", ID))
