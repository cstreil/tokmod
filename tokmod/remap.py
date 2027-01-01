"""The key remapper (xremap) for what Plasma cannot do: keys inside applications, such as Meta+C for copy.

It runs as a system service with a user of its own. The desktop user never gets access to the input devices, so
neither do the user's programs, the agent included.
"""

import grp
import hashlib
import io
import json
import os
import pwd
import socket
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from . import ROOT, Error, paths, units
from .profiles import Profile

VERSION = "0.15.21"
URL = f"https://github.com/xremap/xremap/releases/download/v{VERSION}/xremap-linux-x86_64-full.zip"
SHA256 = "1a9ada9b8ea9c4e1e6c147574ca717228317c7fa8aa05211d6d33ee6ecee023d"  # of the binary in the archive

INSTALLED = Path("/etc/tokmod/xremap.yml")
SERVICE = "tokmod-remap.service"
BRIDGE = "tokmod-remap-bridge.service"


def active(profile: Profile) -> bool:
    """Whether the remap config of this profile is the installed one."""
    return bool(profile.remap) and INSTALLED.exists() and INSTALLED.read_bytes() == profile.remap.read_bytes()


def binary() -> Path:
    file = paths.CACHE / f"xremap-{VERSION}"
    if not file.exists() or hashlib.sha256(file.read_bytes()).hexdigest() != SHA256:
        with urllib.request.urlopen(URL, timeout=60) as response:
            data = zipfile.ZipFile(io.BytesIO(response.read())).read("xremap")
        if hashlib.sha256(data).hexdigest() != SHA256:
            raise Error(f"{URL} is not the file this version of tokmod expects")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        file.chmod(0o755)
    return file


def validate(config: Path) -> None:
    done = subprocess.run([binary(), "--validate-config", config], capture_output=True, text=True)
    if done.returncode:
        raise Error(f"{config}: {(done.stderr or done.stdout).strip()}")


def _root(*args: str | Path) -> None:
    if subprocess.run(["run0", ROOT / "remap/root.sh", *args]).returncode:
        raise Error("The system part did not finish; nothing else was changed")


def in_group() -> bool:
    """Whether this session may open the bridge. A new member of the group is one only after the next start."""
    try:
        return grp.getgrnam(f"tokmod-{os.getuid()}").gr_gid in os.getgroups()
    except KeyError:
        return False


def _window() -> str:
    """The name of the active window, asked the way the remapper does."""
    with socket.socket(socket.AF_UNIX) as bridge:
        bridge.settimeout(2)
        bridge.connect(f"/run/xremap/{os.getuid()}/xremap.sock")
        bridge.sendall(b'"ActiveWindow"\n')
        answer = json.loads(bridge.makefile().readline())
    return answer["ActiveWindow"]["wm_class"] or "no name"


def status() -> list[str]:
    """Every link between a key and the exception for terminals, for finding the broken one."""

    def output(*command: str) -> str:
        return subprocess.run(command, capture_output=True, text=True).stdout.strip()

    try:
        window = _window()
    except (OSError, ValueError, KeyError) as error:
        window = f"unknown ({error!r})"
    return [
        f"config installed:  {'yes' if INSTALLED.exists() else 'no'}",
        f"remapper:          {output('systemctl', 'is-active', SERVICE)}",
        f"group:             {'yes' if in_group() else 'no, restart the computer'}",
        f"bridge:            {output('systemctl', '--user', 'is-active', BRIDGE)}",
        f"active window:     {window}",
        "-- log of the remapper",
        output("journalctl", "-b", "-u", SERVICE, "-n", "12", "--no-pager", "-o", "cat"),
        "-- log of the bridge",
        output("journalctl", "--user", "-b", "-u", BRIDGE, "-n", "12", "--no-pager", "-o", "cat"),
    ]


def install(profile: Profile) -> None:
    if not profile.remap:
        raise Error(f"Profile '{profile.name}' has no remap config")
    validate(profile.remap)
    _root("install", pwd.getpwuid(os.getuid()).pw_name, str(os.getuid()), binary(), SHA256, profile.remap)
    units.install(BRIDGE, (ROOT / "remap" / BRIDGE).read_text(encoding="utf-8"))
    if in_group():
        units.restart(BRIDGE)


def uninstall() -> None:
    _root("uninstall")
    units.uninstall(BRIDGE)
