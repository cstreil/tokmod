"""User services that start with the desktop."""

import subprocess

from . import paths, shortcuts

WANTS = paths.USER_UNITS / "graphical-session.target.wants"


def _systemctl(*args: str) -> None:
    subprocess.run(["systemctl", "--user", *args])


def install(name: str, text: str) -> None:
    shortcuts.write(paths.USER_UNITS / name, text)
    WANTS.mkdir(exist_ok=True)
    (WANTS / name).unlink(missing_ok=True)
    (WANTS / name).symlink_to(f"../{name}")
    _systemctl("daemon-reload")


def start(name: str) -> None:
    _systemctl("start", name)


def restart(name: str) -> None:
    _systemctl("restart", name)


def uninstall(name: str) -> None:
    _systemctl("stop", name)
    (WANTS / name).unlink(missing_ok=True)
    (paths.USER_UNITS / name).unlink(missing_ok=True)
    _systemctl("daemon-reload")
