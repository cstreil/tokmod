"""Zsh as the login shell: of this user, and the default for new ones. KDE Linux ships it set up that way."""

import os
import pwd
import shutil
import subprocess
from pathlib import Path

from . import Error

ZSH = "/usr/bin/zsh"
DEFAULTS = Path("/etc/default/useradd")
SKELETON = Path("/etc/skel/.zshrc")


def use_zsh() -> list[str]:
    """Returns what was changed."""
    if not os.access(ZSH, os.X_OK):
        raise Error(f"{ZSH} is missing")
    changed = []
    user = pwd.getpwuid(os.getuid())
    # /bin is a link to /usr/bin
    if os.path.realpath(user.pw_shell) != os.path.realpath(ZSH):
        _root("usermod", "--shell", ZSH, user.pw_name)
        changed.append(f"login shell of {user.pw_name}")
    if not _is_default():
        _root("useradd", "--defaults", "--shell", ZSH)
        changed.append("login shell of new users")
    # Without a .zshrc, Zsh starts with a questionnaire.
    zshrc = Path.home() / ".zshrc"
    if not zshrc.exists() and SKELETON.exists():
        shutil.copyfile(SKELETON, zshrc)
        changed.append(str(zshrc))
    return changed


def _is_default() -> bool:
    try:
        return f"SHELL={ZSH}" in DEFAULTS.read_text(encoding="utf-8").splitlines()
    except PermissionError:
        # Arch ships the file for root only. Setting the default makes it readable, so this asks for the password once.
        return False


def _root(*command: str) -> None:
    if subprocess.run(["run0", *command]).returncode:
        raise Error(f"Not done: {' '.join(command)}")
