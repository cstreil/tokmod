"""Every version of the settings, in a local Git repository of its own, whoever changed them.

The repository sees the whole file system, but only files chosen here go in: settings, no browser profiles and no
passwords. Git never writes to these files. Undo lets it compute the result in an index, then writes file by file.
"""

import contextlib
import fcntl
import fnmatch
import os
import stat
import subprocess
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

from . import ROOT, Error, agent, paths, units

FOLDER = paths.STATE / "history"
UNIT = "tokmod-history.service"
INTERVAL = 60
LIMIT = 512 * 1024  # bytes; settings are smaller

HOME = Path.home().resolve()
ETC = Path("/etc")
# Of ~/.config only the files directly in it, where KDE has its settings, and these folders. Others hold whole
# profiles of browsers and chat programs, with their logins.
CONFIG = (
    "autostart", "environment.d", "fontconfig", "foot", "gtk-3.0", "gtk-4.0", "kdedefaults", "plasma-workspace",
    "systemd/user", "tokmod", "xdg-desktop-portal",
)
DATA = ("applications", "color-schemes", "kglobalaccel", "konsole", "kwin", "kxmlgui5", "plasma")
DOTFILES = (".bash_profile", ".bashrc", ".profile", ".zprofile", ".zshenv", ".zshrc")
SKIP = (
    # Plasma overwrites it from memory: undo with "tokmod keys"
    "kglobalshortcutsrc",
    # State that changes all the time
    "*staterc", "kconf_updaterc", "kactivitymanagerd*", "QtProject.conf", "mimeinfo.cache", "*.lock", "*.log", "*~",
    "ld.so.cache", ".updated", "adjtime", "resolv.conf",
    # Secrets
    "*token*", "*secret*", "*credential*", "*password*", "*cookie*", "*.key", "*.pem",
)
SKIP_FOLDERS = {ETC / "ssl", ETC / "ca-certificates"}
DESKTOP = ("plasma-org.kde.plasma.*", "plasmashellrc")  # plasmashell writes these from memory when it ends


def _git(*args: str, data: bytes | None = None, index: Path | None = None, check: bool = True) -> bytes:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env |= {"GIT_DIR": str(FOLDER), "GIT_WORK_TREE": "/", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
    for role in ("AUTHOR", "COMMITTER"):
        env |= {f"GIT_{role}_NAME": "tokmod", f"GIT_{role}_EMAIL": "tokmod@localhost"}
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    done = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd="/", env=env, input=data, capture_output=True)
    if check and done.returncode:
        raise Error(f"git {args[0]}: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout


@contextlib.contextmanager
def _locked() -> Iterator[None]:
    FOLDER.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(FOLDER / "tokmod.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (FOLDER / "HEAD").exists():
            _git("init", "--quiet")
            # Above every .gitattributes in the folders: files go in and come out byte for byte.
            (FOLDER / "info").mkdir(exist_ok=True)
            (FOLDER / "info/attributes").write_text("* -text -filter -ident -working-tree-encoding\n")
        # Nobody else uses the index, so this is from a process that was killed.
        (FOLDER / "index.lock").unlink(missing_ok=True)
        yield


def _wanted(file: Path) -> bool:
    if any(fnmatch.fnmatch(file.name.lower(), pattern.lower()) for pattern in SKIP):
        return False
    try:
        info = file.lstat()
    except OSError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    return stat.S_ISREG(info.st_mode) and info.st_size <= LIMIT and os.access(file, os.R_OK)


def _tree(folder: Path) -> Iterator[Path]:
    if folder.is_symlink() or not folder.is_dir():
        if _wanted(folder):
            yield folder
        return
    for name, folders, files in os.walk(folder):
        here = Path(name)
        # A link to a folder is kept as a link
        links = [item for item in folders if (here / item).is_symlink()]
        folders[:] = [item for item in folders if item not in links and item != ".git" and here / item not in SKIP_FOLDERS]
        yield from (here / item for item in files + links if _wanted(here / item))


def _files() -> set[str]:
    """What belongs in the history, relative to /."""
    config, data = paths.CONFIG.parent, paths.DATA
    roots = [HOME / name for name in DOTFILES] + [config / name for name in CONFIG] + [data / name for name in DATA]
    roots += [HOME / ".local/bin", ETC]
    for name in agent.settings("history", "extra", []):
        file = Path(name).expanduser()
        roots += [file, file.resolve()]  # of a link to a folder of dotfiles, what is in there too
    found = [file for root in roots for file in _tree(_real(root))]
    if config.is_dir():
        found += [file for file in map(_real, config.iterdir()) if (file.is_symlink() or file.is_file()) and _wanted(file)]
    return {str(file.relative_to("/")) for file in found}


def _real(file: Path) -> Path:
    """Git does not take a path that leads through a link."""
    file = Path(os.path.abspath(file))
    return file.parent.resolve() / file.name


def _lines(data: bytes) -> list[str]:
    return [os.fsdecode(line) for line in data.split(b"\0") if line]


def _join(names: list[str]) -> bytes:
    return b"".join(os.fsencode(name) + b"\0" for name in names)


def _save(message: str | None) -> str | None:
    gone = []
    for name in _lines(_git("ls-files", "-z")):
        file = Path("/", name)
        # Only what is gone. A file that has become too large or unreadable keeps its last version.
        if not os.path.lexists(file) or (file.is_dir() and not file.is_symlink()):
            gone.append(name)
    _git("update-index", "--force-remove", "-z", "--stdin", data=_join(gone))
    _git("update-index", "--add", "--remove", "--replace", "-z", "--stdin", data=_join(sorted(_files())))
    tree = _git("write-tree").decode().strip()
    head = _git("rev-parse", "--verify", "--quiet", "HEAD", check=False).decode().strip()
    if head:
        names = _lines(_git("diff-tree", "-r", "-z", "--name-only", "--no-renames", head, tree))
        if not names:
            return None
        if not message:
            message = ", ".join(Path(name).name for name in names[:4])
            message += f" and {len(names) - 4} more" if len(names) > 4 else ""
    commit = _git("commit-tree", tree, *(["-p", head] if head else []), data=(message or "First version").encode())
    _git("update-ref", "HEAD", commit.decode().strip())
    _git("gc", "--auto", "--quiet", check=False)
    return _git("rev-parse", "--short", "HEAD").decode().strip()


def save(message: str | None = None) -> str | None:
    """Returns the id of the new version, None when nothing has changed."""
    with _locked():
        return _save(message)


def watch() -> None:
    while True:
        try:
            if version := save():
                print(f"saved {version}", flush=True)
        except (Error, OSError) as error:
            print(error, flush=True)
        time.sleep(INTERVAL)


def _commit(version: str) -> str:
    found = _git("rev-parse", "--verify", "--quiet", "--end-of-options", f"{version}^{{commit}}", check=False)
    if not found:
        raise Error(f"No version '{version}' (see 'tokmod history log')")
    return found.decode().strip()


def _name(file: str) -> str:
    return str(_real(Path(file).expanduser()).relative_to("/"))


def log(file: str | None, count: int) -> str:
    with _locked():
        if not _git("rev-parse", "--verify", "--quiet", "HEAD", check=False):
            raise Error("Nothing saved yet: tokmod history save")
        only = ["--", f":(literal){_name(file)}"] if file else []
        text = _git("log", f"-{count}", "--date=format:%Y-%m-%d %H:%M", "--format=%h  %ad  %s", *only).decode(errors="replace")
    if file and not text:
        raise Error(f"{file} is not in the history. 'tokmod backup' copies it; config.toml can add it (see README.md)")
    return text.rstrip()


def show(version: str) -> str:
    with _locked():
        args = ("--no-ext-diff", "--no-textconv", "--no-renames", "--date=format:%Y-%m-%d %H:%M", "--format=%h  %ad  %s%n")
        return _git("show", *args, _commit(version)).decode(errors="replace").rstrip()


def undo(version: str) -> list[str]:
    """Takes back one version and keeps what came after it. Returns the files it wrote."""
    with _locked():
        commit = _commit(version)
        if not _git("rev-parse", "--verify", "--quiet", f"{commit}^", check=False):
            raise Error("This is the first version, there is nothing before it")
        title = _git("log", "-1", "--format=%s", commit).decode(errors="replace").strip()
        patch = _git("diff-tree", "-p", "--binary", "--full-index", "--no-renames", "--no-ext-diff", f"{commit}^", commit)
        names = _lines(_git("diff-tree", "-r", "-z", "--name-only", "--no-renames", f"{commit}^", commit))
        with _desktop_stopped(names):
            _save(None)
            with tempfile.TemporaryDirectory(dir=FOLDER) as folder:
                index = Path(folder) / "index"
                _git("read-tree", "HEAD", index=index)
                try:
                    _git("apply", "--cached", "--reverse", "--whitespace=nowarn", data=patch, index=index)
                except Error as error:
                    raise Error(
                        f"The same lines have changed again since, nothing was written.\n{error}\n"
                        f"To put whole files back as they were before: tokmod history restore {version}^ FILE..."
                    ) from error
                tree = _git("write-tree", index=index).decode().strip()
            return _write(tree, names, f"Undo {version}: {title}")


def restore(version: str, files: list[str]) -> list[str]:
    """Puts whole files back as they were in a version. Returns the files it wrote."""
    with _locked():
        commit, names = _commit(version), [_name(file) for file in files]
        for file, name in zip(files, names):
            if not _entry(commit, name) and not _entry("HEAD", name):
                raise Error(f"{file} is not in the history")
        with _desktop_stopped(names):
            _save(None)
            return _write(commit, names, f"Restore from {version}: {', '.join(Path(name).name for name in names)}")


def _entry(tree: str, name: str) -> tuple[str, str] | None:
    """Mode and blob of a file."""
    line = _git("ls-tree", "-z", tree, "--", f":(literal){name}").split(b"\t")[0].decode().split()
    return (line[0], line[2]) if line and line[1] == "blob" else None


def _write(tree: str, names: list[str], message: str) -> list[str]:
    changed = [name for name in names if _entry(tree, name) != _entry("HEAD", name)]
    # /etc first: when the password dialog is cancelled, nothing in the home folder has changed.
    changed.sort(key=lambda name: not Path("/", name).is_relative_to(ETC))
    for name in changed:
        file, entry = Path("/", name), _entry(tree, name)
        data = _git("cat-file", "blob", entry[1]) if entry else b""
        (_write_etc if file.is_relative_to(ETC) else _write_home)(file, entry and entry[0], data)
    _save(message)
    return [f"/{name}" for name in changed]


def _mode(file: Path, mode: str, new: int) -> int:
    """Git only knows whether a file is executable; the rest stays as it is."""
    known = stat.S_IMODE(file.stat().st_mode) & 0o666 if file.is_file() and not file.is_symlink() else new
    return known | ((known & 0o444) >> 2 if mode == "100755" else 0)


def _write_home(file: Path, mode: str | None, data: bytes) -> None:
    if mode is None:
        file.unlink(missing_ok=True)
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=file.parent, prefix=".tokmod-") as folder:
        new = Path(folder) / "new"
        if mode == "120000":
            new.symlink_to(os.fsdecode(data))
        else:
            new.write_bytes(data)
            new.chmod(_mode(file, mode, 0o600))
        new.replace(file)


def _write_etc(file: Path, mode: str | None, data: bytes) -> None:
    if mode is None:
        _root("rm", "-f", str(file))
    elif mode == "120000":
        _root("ln", "-sfn", os.fsdecode(data), str(file))
    else:
        with tempfile.NamedTemporaryFile(dir=FOLDER) as new:
            new.write(data)
            new.flush()
            _root("install", "-D", "-m", f"{_mode(file, mode, 0o644):o}", new.name, str(file))


def _root(*command: str) -> None:
    if subprocess.run(["run0", *command]).returncode:
        raise Error(f"Not done: {' '.join(command)}")


@contextlib.contextmanager
def _desktop_stopped(names: list[str]) -> Iterator[None]:
    """Panels and desktop are gone for a moment when it is their file. Otherwise plasmashell would overwrite it."""
    unit = "plasma-plasmashell.service"
    ours = any(fnmatch.fnmatch(Path(name).name, pattern) for name in names for pattern in DESKTOP)
    if not ours or subprocess.run(["systemctl", "--user", "--quiet", "is-active", unit], capture_output=True).returncode:
        yield
        return
    subprocess.run(["systemctl", "--user", "stop", unit], check=True)
    try:
        yield
    finally:
        subprocess.run(["systemctl", "--user", "start", unit])


def install() -> None:
    text = (ROOT / "history" / UNIT).read_text(encoding="utf-8")
    units.install(UNIT, text.replace("@TOKMOD@", str(ROOT / "bin/tokmod").replace("%", "%%")))
    units.restart(UNIT)


def uninstall() -> None:
    units.uninstall(UNIT)
