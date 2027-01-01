import os
from pathlib import Path


def _xdg(variable: str, fallback: str) -> Path:
    return Path(os.environ.get(variable) or Path.home() / fallback)


CONFIG = _xdg("XDG_CONFIG_HOME", ".config") / "tokmod"
STATE = _xdg("XDG_STATE_HOME", ".local/state") / "tokmod"
CACHE = _xdg("XDG_CACHE_HOME", ".cache") / "tokmod"
DATA = _xdg("XDG_DATA_HOME", ".local/share")
USER_UNITS = _xdg("XDG_CONFIG_HOME", ".config") / "systemd/user"
