"""Starts the agent of the user's choice and gives every agent the same skills."""

import os
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

from . import ROOT, Error, paths

CONFIG = paths.CONFIG / "config.toml"
DEFAULT = ["omp", "--allow-home"]
LINK = Path.home() / ".local/bin/tokmod"


def settings(section: str, key: str, default: list[str]) -> list[str]:
    """A list of strings from config.toml."""
    if not CONFIG.exists():
        return default
    try:
        value = tomllib.loads(CONFIG.read_text(encoding="utf-8")).get(section, {}).get(key, default)
    except tomllib.TOMLDecodeError as error:
        raise Error(f"{CONFIG}: {error}") from error
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise Error(f"{CONFIG}: {section}.{key} must be a list of strings")
    return value


def command() -> list[str]:
    value = settings("agent", "command", DEFAULT)
    if not value:
        raise Error(f"{CONFIG}: agent.command is empty")
    return value


def installed() -> bool:
    # Started by a shortcut, PATH may lack the folder that the agents' installers use.
    os.environ["PATH"] = f"{LINK.parent}:{os.environ.get('PATH', os.defpath)}"
    return bool(shutil.which(command()[0]))


def _prepare() -> list[str]:
    argv = command()
    if not installed():
        raise Error(f"The agent '{argv[0]}' is not installed. See README.md, or choose another one in {CONFIG}")
    os.chdir(Path.home())
    return argv


def run(args: list[str]) -> None:
    """Replaces this process with the agent, started in the home folder."""
    argv = _prepare() + args
    os.execvp(argv[0], argv)


def loop() -> None:
    """For the panel, whose terminal stays: when the agent ends, Enter starts it again."""
    while True:
        try:
            subprocess.run(_prepare())
        except Error as error:
            print(error)
        except KeyboardInterrupt:
            pass
        try:
            input("\nPress Enter to start the agent. ")
        except KeyboardInterrupt:
            pass
        except EOFError:
            return


def _links() -> dict[Path, Path]:
    # ~/.agents/skills is the shared place (OMP, Pi, Codex and others). Claude Code only reads its own.
    folders = [Path.home() / ".agents/skills"]
    if (Path.home() / ".claude").is_dir():
        folders.append(Path.home() / ".claude/skills")
    links = {folder / skill.name: skill for folder in folders for skill in (ROOT / "skills").iterdir()}
    return links | {LINK: ROOT / "bin/tokmod"}


def setup() -> list[Path]:
    links = _links()
    for link in links:
        if link.exists() and not link.is_symlink():
            raise Error(f"{link} exists and is not ours")
    for link, target in links.items():
        link.parent.mkdir(parents=True, exist_ok=True)
        link.unlink(missing_ok=True)
        link.symlink_to(target)
    return list(links)


def unsetup() -> list[Path]:
    ours = [link for link, target in _links().items() if link.is_symlink() and link.resolve() == target]
    for link in ours:
        link.unlink()
    return ours


def backup(files: list[str]) -> Path:
    """Copy files to a new folder under the state folder, keeping their full paths."""
    sources = [Path(os.path.abspath(Path(file).expanduser())) for file in files]
    for source in sources:
        if not source.is_file():
            raise Error(f"Not a file: {source}")
    base = paths.STATE / "backups" / time.strftime("%Y%m%d-%H%M%S")
    folder, n = base, 1
    while folder.exists():
        folder, n = base.with_name(f"{base.name}-{n}"), n + 1
    folder.mkdir(parents=True, mode=0o700)
    for source in sources:
        target = folder / source.relative_to("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return folder
