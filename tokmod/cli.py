import argparse
import sys

from . import ROOT, Error, accel, agent, history, panel, profiles, remap, shell, shortcuts, terminal
from .keys import show


def main() -> int:
    argv = sys.argv[1:]
    try:
        if argv[:1] == ["agent"]:  # its options are the agent's, argparse would claim them
            agent.run(argv[1:])
        args = _parser().parse_args(argv)
        args.run(args)
    except Error as error:
        print(f"tokmod: {error}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tokmod", description="Keyboard profiles and an AI agent for Tokamak")
    top = parser.add_subparsers(required=True, metavar="COMMAND")

    def add(group, name, run, text):
        command = group.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        return command

    keys = top.add_parser("keys", help="Shortcut profiles").add_subparsers(required=True, metavar="COMMAND")
    add(keys, "list", _list, "List the profiles")
    add(keys, "show", _show, "Print the keys of a profile").add_argument("profile")
    command = add(keys, "apply", _apply, "Switch to a profile")
    command.add_argument("profile")
    command.add_argument("-n", "--dry-run", action="store_true", help="only show what would change")
    command.add_argument("--force", action="store_true", help="also without the remapper that the profile needs")
    add(keys, "restore", _restore, "Give every action the keys it had before the first profile")
    command = add(keys, "actions", _actions, "List the actions of Plasma with their ids and keys")
    command.add_argument("filter", nargs="?", default="")
    add(keys, "check", _check, "Check all profiles without changing anything")

    group = top.add_parser("remap", help="Keys inside applications").add_subparsers(required=True, metavar="COMMAND")
    add(group, "install", _remap_install, "Install the remapper with the config of a profile").add_argument("profile")
    add(group, "status", lambda _: print("\n".join(remap.status())), "Show what works and what does not")
    add(group, "uninstall", lambda _: remap.uninstall(), "Remove the remapper")

    top.add_parser("agent", help="Start the agent; everything behind it is passed on")
    add(top, "agent-loop", lambda _: agent.loop(), "Start the agent again and again, for the panel")
    add(top, "agent-installed", lambda _: sys.exit(not agent.installed()), "Exit code 0 when the agent is there")
    group = top.add_parser("panel", help="The agent's terminal").add_subparsers(required=True, metavar="COMMAND")
    add(group, "install", lambda _: panel.install(), "Start it now and at every login")
    add(group, "uninstall", lambda _: panel.uninstall(), "Remove it")
    add(group, "run", lambda _: terminal.run_panel(ROOT / "bin/tokmod", panel.ID), "Its terminal, for the service")
    add(group, "toggle", lambda _: panel.toggle(), "Show or hide it")
    group = top.add_parser("foot", help="foot as the default terminal").add_subparsers(required=True, metavar="COMMAND")
    add(group, "install", lambda _: terminal.install(), "Install it in the home folder and make it the default")
    add(group, "uninstall", lambda _: terminal.uninstall(), "Remove it; the terminal from before is the default again")
    add(top, "zsh", _zsh, "Make Zsh the login shell")

    group = top.add_parser("history", help="Every version of the settings").add_subparsers(required=True, metavar="COMMAND")
    command = add(group, "save", _history_save, "Save what has changed now, without waiting for the service")
    command.add_argument("-m", "--message", help="what was changed and why")
    command = add(group, "log", lambda args: print(history.log(args.file, args.count)), "List the versions, of one file or all")
    command.add_argument("file", nargs="?")
    command.add_argument("-n", "--count", type=int, default=30)
    command = add(group, "show", lambda args: print(history.show(args.version)), "Show what a version changed")
    command.add_argument("version")
    command = add(group, "undo", lambda args: _written(history.undo(args.version)), "Take back one version, keep the later ones")
    command.add_argument("version")
    command = add(group, "restore", lambda args: _written(history.restore(args.version, args.files)), "Put files back as they were in a version")
    command.add_argument("version")
    command.add_argument("files", nargs="+")
    add(group, "install", lambda _: history.install(), "Save by itself, now and after every login")
    add(group, "uninstall", lambda _: history.uninstall(), "Stop that; what is saved stays")
    add(group, "watch", lambda _: history.watch(), "Save every minute, for the service")

    command = add(top, "backup", lambda args: print(agent.backup(args.files)), "Copy files away before changing them")
    command.add_argument("files", nargs="+")
    add(top, "setup", _setup, "Link tokmod and the agent skills into the home folder")
    add(top, "unsetup", _unsetup, "Remove these links")
    add(top, "path", lambda _: print(ROOT), "Print where this repository is")
    command = add(top, "launch", lambda args: shortcuts.launch(args.launcher), "Run a launcher of the active profile")
    command.add_argument("launcher")
    return parser


def _list(_) -> None:
    active = shortcuts.State.load().profile
    for name in profiles.names():
        print(f"{'*' if name == active else ' '} {name:12} {profiles.load(name).description}")


def _show(args) -> None:
    for (component, action), keys in profiles.load(args.profile).wanted().items():
        print(f"{show(keys)}: {component} / {action}")


def _print(result: shortcuts.Result) -> None:
    for action, keys in sorted(result.changes.items()):
        print(f"  {result.labels[action]}: {show(result.before[action])} -> {show(keys)}")
    for action in result.missing:
        print(f"  not on this system, skipped: {' / '.join(action)}")


def _apply(args) -> None:
    profile = profiles.load(args.profile)
    ready = remap.active(profile)
    if profile.needs_remap and not ready and not (args.force or args.dry_run):
        raise Error(f"'{profile.name}' needs the remapper: first run 'tokmod remap install {profile.name}'")
    result = shortcuts.apply(args.profile, args.dry_run)
    _print(result)
    print(f"{len(result.changes)} actions {'would change' if args.dry_run else 'changed'}.")
    if profile.remap and not ready:
        print(f"Keys inside applications need the remapper: tokmod remap install {profile.name}")
    if profile.notes:
        print(profile.notes)


def _restore(_) -> None:
    result = shortcuts.apply(None)
    _print(result)
    print(f"{len(result.changes)} actions changed.")
    if left := shortcuts.State.load().original:
        print(f"{len(left)} actions are not available at the moment. Run this again when they are.")
    if remap.INSTALLED.exists():
        print("The remapper is still installed: tokmod remap uninstall")


def _actions(args) -> None:
    for (component, name), (label, keys) in sorted(accel.actions().items()):
        line = f"{component} / {name} ({label}): {show(keys)}"
        if args.filter.lower() in line.lower():
            print(line)


def _check(_) -> None:
    for name in profiles.names():
        profile = profiles.load(name)
        count = len(profile.wanted())
        if profile.remap:
            remap.validate(profile.remap)
        print(f"{name}: {count} actions, ok")


def _remap_install(args) -> None:
    remap.install(profiles.load(args.profile))
    if remap.in_group():
        print("Installed.")
    else:
        print("Installed. Restart the computer once: until then Meta+C is Ctrl+C in terminals too.")
    print("Emergency stop until the next restart: Ctrl+Alt+Shift+Esc")


def _zsh(_) -> None:
    changed = shell.use_zsh()
    print(f"Changed, from the next login on: {', '.join(changed)}" if changed else "Zsh is the login shell already.")


def _history_save(args) -> None:
    version = history.save(args.message)
    print(f"Saved as {version}." if version else "Nothing has changed since the last version.")


def _written(files: list[str]) -> None:
    for file in files:
        print(file)
    print("Programs that are running may need a restart, Plasma a new login." if files else "Nothing to change.")


def _setup(_) -> None:
    for link in agent.setup():
        print(link)


def _unsetup(_) -> None:
    for link in agent.unsetup():
        print(f"removed {link}")
