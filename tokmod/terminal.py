"""foot as the default terminal. KDE Linux does not have it, so Arch's packages are unpacked in the home folder.

KDE Linux is built from Arch too: what else foot needs is in the image. Konsole stays and takes over when foot
does not start, for example after an update of the system.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from . import Error, paths
from .shortcuts import quote, write

ARCHIVE = "https://archive.archlinux.org/packages"
PACKAGES = {  # from Arch's package database
    "f/foot/foot-1.29.0-2": "e658a176a6496ec959f033a9ded27e1023b8f8bd1785553fb3acd35ba1100494",
    "f/fcft/fcft-3.4.1-2": "0b7159d56f522638b096891bee44844b1792536a506ad6b2c689d476cf705977",
    "l/libutf8proc/libutf8proc-2.12.0-1": "297205aba0d093921dbfbc70b9ecf7359838f0c3418b6265af960aed12bfd072",
    "r/resvg/resvg-0.51.0-1": "a4a83f1cc36ccbe5017c3ec43e6ddbe2ff91ee94266162f83a50f4318e820788",
}
FOLDER = paths.DATA / "tokmod-foot"
COMMAND = Path.home() / ".local/bin/foot"
DESKTOP = paths.DATA / "applications/foot.desktop"
SETTINGS = paths.CONFIG.parent / "foot/foot.ini"
STATE = paths.STATE / "terminal.json"  # what was the default before
KEYS = {"TerminalApplication": "foot", "TerminalService": "foot.desktop"}

WRAPPER = f"""#!/bin/sh
# Written by tokmod. Through the loader and not LD_LIBRARY_PATH, which everything started in the terminal would inherit.
d='{FOLDER}'
exec /lib64/ld-linux-x86-64.so.2 --library-path "$d/usr/lib" --argv0 "$0" "$d/usr/bin/foot" "$@"
"""
DEFAULTS = """# Written once by tokmod, yours from now on. All settings: man foot.ini
font=monospace:size=11
pad=8x8
"""


def command() -> list[str]:
    """The terminal to use: foot if it starts, else Konsole."""
    try:
        works = subprocess.run([COMMAND, "--version"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        works = False
    return [str(COMMAND)] if works else ["konsole"]


def _download(folder: Path) -> None:
    for package, sha256 in PACKAGES.items():
        url = f"{ARCHIVE}/{package}-x86_64.pkg.tar.zst"
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != sha256:
            raise Error(f"{url} is not the file this version of tokmod expects")
        if subprocess.run(["tar", "--zstd", "-xf", "-", "-C", folder, "usr"], input=data).returncode:
            raise Error(f"Could not unpack {url}")


def install() -> None:
    if COMMAND.exists() and "tokmod" not in COMMAND.read_text(encoding="utf-8", errors="replace"):
        raise Error(f"{COMMAND} exists and is not ours")
    mark = FOLDER / "packages"
    wanted = "\n".join(PACKAGES)
    if not mark.exists() or mark.read_text() != wanted:
        FOLDER.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=FOLDER.parent) as name:
            new = Path(name) / "new"
            new.mkdir()
            _download(new)
            (new / "packages").write_text(wanted)
            shutil.rmtree(FOLDER, ignore_errors=True)
            new.rename(FOLDER)
    write(COMMAND, WRAPPER)
    COMMAND.chmod(0o755)
    if command() == ["konsole"]:
        raise Error("foot does not start on this system; the default terminal was not changed")
    source = (FOLDER / "usr/share/applications/foot.desktop").read_text(encoding="utf-8")
    lines = [line for line in source.splitlines() if not line.startswith("TryExec=")]
    write(DESKTOP, "\n".join(f"Exec={quote(str(COMMAND))}" if l == "Exec=foot" else l for l in lines) + "\n")
    icons = FOLDER / "usr/share/icons/hicolor"
    shutil.copytree(icons, paths.DATA / "icons/hicolor", dirs_exist_ok=True)
    if not SETTINGS.exists():
        write(SETTINGS, DEFAULTS)
    if not STATE.exists():
        write(STATE, json.dumps({key: _read(key) for key in KEYS}))
    for key, value in KEYS.items():
        _write(key, value)


def uninstall() -> None:
    if STATE.exists():
        for key, before in json.loads(STATE.read_text(encoding="utf-8")).items():
            if _read(key) == KEYS[key]:  # unless the user chose another one since
                _write(key, before)
        STATE.unlink()
    for file in (FOLDER / "usr/share/icons/hicolor").rglob("*.*"):
        (paths.DATA / "icons/hicolor" / file.relative_to(FOLDER / "usr/share/icons/hicolor")).unlink(missing_ok=True)
    DESKTOP.unlink(missing_ok=True)
    if COMMAND.exists() and "tokmod" in COMMAND.read_text(encoding="utf-8", errors="replace"):
        COMMAND.unlink()
    shutil.rmtree(FOLDER, ignore_errors=True)


def _kdeglobals(program: str, key: str, *args: str) -> str:
    command = [program, "--file", "kdeglobals", "--group", "General", "--key", key, *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


def _read(key: str) -> str:
    return _kdeglobals("kreadconfig6", key)


def _write(key: str, value: str) -> None:
    _kdeglobals("kwriteconfig6", key, *([value] if value else ["--delete"]))


def run_panel(tokmod: Path, app_id: str) -> None:
    """Replaces this process with the terminal of the agent panel."""
    argv = command()
    if argv == ["konsole"]:
        argv += ["--separate", "--desktopfile", app_id, "--hide-menubar", "--hide-toolbars", "--hide-tabbar", "-e"]
    else:
        # In steps of whole characters its size would never be the one KWin asks for, and KWin would not move it.
        argv += [f"--app-id={app_id}", "--title=Agent", "--override=resize-by-cells=no"]
    os.execvp(argv[0], [*argv, str(tokmod), "agent-loop"])
