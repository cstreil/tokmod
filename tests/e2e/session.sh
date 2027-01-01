#!/bin/bash
# Runs inside the container, in a D-Bus session.
set -euo pipefail
export XDG_RUNTIME_DIR=/tmp/run QT_QUICK_BACKEND=software LANG=C.UTF-8 XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6
export XDG_MENU_PREFIX=plasma-
mkdir -pm700 $XDG_RUNTIME_DIR
kbuildsycoca6 >/dev/null 2>&1
kwin_wayland --virtual --socket wl-test >/tmp/kwin.log 2>&1 &
for _ in {1..60}; do [ -S $XDG_RUNTIME_DIR/wl-test ] && break; sleep .5; done
WAYLAND_DISPLAY=wl-test plasmashell --no-respawn >/tmp/shell.log 2>&1 &
t=/repo/bin/tokmod
for _ in {1..60}; do $t keys actions 2>/dev/null | grep -q 'activate application launcher' && break; sleep .5; done
sleep 3
$t keys actions | grep -q "activate application launcher" || { cat /tmp/kwin.log /tmp/shell.log; echo "FAIL: no Plasma session"; exit 1; }

fail() { echo "FAIL: $*"; exit 1; }
has() { $t keys actions | grep -F "$1" | grep -qE ": (.* or )?$2( or .*)?\$" || fail "$1 should have $2: $($t keys actions | grep -F "$1")"; }
snapshot() { $t keys actions | grep -v '^tokmod-' ; }

snapshot > /tmp/before
echo "$(wc -l < /tmp/before) actions"

$t keys apply omarchy --dry-run > /tmp/dry
snapshot | diff /tmp/before - || fail "a dry run changed something"
[ ! -e ~/.local/state/tokmod ] && [ ! -e ~/.local/share/kglobalaccel ] || fail "a dry run wrote files"

$t keys apply omarchy | tee /tmp/apply
has 'kwin / Window Close ' 'Meta\+W'
has 'plasmashell / manage activities ' none
has 'kwin / Window to Desktop 7 ' 'Meta\+Shift\+7'
has 'tokmod-terminal.desktop / _launch' 'Meta\+Return'
$t keys apply omarchy | grep -q '^0 actions changed' || fail "applying twice changes something"

! $t keys apply macos 2>/dev/null || fail "macos must ask for the remapper"
$t keys apply macos --force > /tmp/macos
has 'kwin / Show Desktop ' F11
has 'kwin / Window Close ' 'Alt\+F4'
$t keys actions | grep -q '^tokmod-terminal' && fail "a launcher of the old profile is still there"

$t keys restore > /tmp/restore
snapshot | diff /tmp/before - || fail "restore did not bring everything back"
[ ! -e ~/.local/state/tokmod/shortcuts.json ] || fail "state left behind"
[ -z "$(ls ~/.local/share/kglobalaccel)" ] || fail "launchers left behind"

$t keys apply omarchy >/dev/null
has 'tokmod-terminal.desktop / _launch' 'Meta\+Return'
sleep 2   # the service writes its file with a delay
grep -A3 'tokmod-terminal' ~/.config/kglobalshortcutsrc
grep -E '^(Window Close|Window to Desktop 7|Walk Through Windows|Switch to Desktop 10)=' ~/.config/kglobalshortcutsrc

# A launcher of a profile of the user's own, started the way its key does it.
mkdir -p ~/.config/tokmod/profiles
cat > ~/.config/tokmod/profiles/mine.toml <<'END'
extends = "omarchy"
[launchers.test]
name = "Test"
command = ["touch", "/tmp/it was $launched"]
keys = ["Meta+F12"]
END
$t keys apply mine >/dev/null
busctl --user call org.kde.kglobalaccel /component/tokmod_test_desktop org.kde.kglobalaccel.Component invokeShortcut s _launch
for _ in {1..20}; do [ -e '/tmp/it was $launched' ] && break; sleep .5; done
[ -e '/tmp/it was $launched' ] || fail "the launcher did not start its command"
echo PASS
