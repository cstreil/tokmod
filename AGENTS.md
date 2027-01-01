# tokmod

Keyboard profiles and an agent integration for Tokamak / KDE Linux. `README.md` explains the use.

- Python standard library only: the target system has no pip packages. `/usr` and `/opt` are read-only there.
- `tokmod/shortcuts.py` owns applying and restoring, `plan()` is the pure part. Original keys are saved before the first change.
- Shortcuts go through D-Bus (`tokmod/accel.py`), never through `kglobalshortcutsrc`.
- Ids in profiles are the untranslated ones of `tokmod keys actions`. An id that a system lacks is skipped with a note.
- `remap/root.sh` is the only code that runs as root. Keep it small and its input checked.
- The desktop user must not get access to input devices (no `input` group): the agent runs as that user.
- The agent panel: `kwin/tokmod-agent` moves the window, `panel/` keeps its terminal running, `tokmod/panel.py` installs both.
- `tokmod/history.py` is for any agent, so it watches files and has no hooks into one. Git only computes there, it never writes to the files.
- foot is optional everywhere: `terminal.command()` falls back to Konsole.
- Skills in `skills/` are for any agent: no instructions that only one of them understands.
- After a change run the checks under "Prüfen" in `README.md`. `tests/e2e` when shortcuts, the panel, foot or the installer are concerned.
