"""The key remapper (xremap) for what Plasma cannot do: keys inside applications, such as Meta+C for copy.

It runs as a system service with a user of its own. The desktop user never gets access to the input devices, so
neither do the user's programs, the agent included.
"""

import hashlib
import io
import os
import pwd
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from . import ROOT, Error, paths
from .profiles import Profile

VERSION = "0.15.21"
URL = f"https://github.com/xremap/xremap/releases/download/v{VERSION}/xremap-linux-x86_64-full.zip"
SHA256 = "1a9ada9b8ea9c4e1e6c147574ca717228317c7fa8aa05211d6d33ee6ecee023d"  # of the binary in the archive

INSTALLED = Path("/etc/tokmod/xremap.yml")
BRIDGE = "tokmod-remap-bridge.service"
WANTS = paths.USER_UNITS / "graphical-session.target.wants" / BRIDGE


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


def install(profile: Profile) -> None:
    if not profile.remap:
        raise Error(f"Profile '{profile.name}' has no remap config")
    validate(profile.remap)
    _root("install", pwd.getpwuid(os.getuid()).pw_name, str(os.getuid()), binary(), SHA256, profile.remap)
    paths.USER_UNITS.mkdir(parents=True, exist_ok=True)
    unit = paths.USER_UNITS / BRIDGE
    unit.write_bytes((ROOT / "remap" / BRIDGE).read_bytes())
    WANTS.parent.mkdir(exist_ok=True)
    WANTS.unlink(missing_ok=True)
    WANTS.symlink_to(f"../{BRIDGE}")
    subprocess.run(["systemctl", "--user", "daemon-reload"])


def uninstall() -> None:
    _root("uninstall")
    subprocess.run(["systemctl", "--user", "stop", BRIDGE])
    WANTS.unlink(missing_ok=True)
    (paths.USER_UNITS / BRIDGE).unlink(missing_ok=True)
    subprocess.run(["systemctl", "--user", "daemon-reload"])
