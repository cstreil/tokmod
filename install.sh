#!/bin/sh
# Installs or updates everything: the history of the settings, the keyboard profile, the remapper, the agent with its panel, foot, Zsh.
#   install.sh [--profile NAME] [--no-remap] [--no-agent] [--no-foot] [--force]
# Run from a copy of the repository it uses that copy; otherwise it gets one to ~/.local/share/tokmod.
set -eu

main() {
  profile=omarchy remap=1 agent=1 foot=1 force=
  while [ $# -gt 0 ]; do
    case $1 in
      --profile) profile=${2:?--profile needs a name}; shift;;
      --no-remap) remap=;;
      --no-agent) agent=;;
      --no-foot) foot=;;
      --force) force=1;;
      *) echo "usage: install.sh [--profile NAME] [--no-remap] [--no-agent] [--no-foot] [--force]" >&2; exit 2;;
    esac
    shift
  done
  [ "$(id -u)" != 0 ] || die "Run this as your own user. It asks for the password where it needs root."
  [ -n "$force" ] || [ "$(. /usr/lib/os-release; echo "$ID")" = kde-linux ] || die "This is for Tokamak and KDE Linux (--force to try anyway)."
  busctl --user status org.kde.kglobalaccel >/dev/null 2>&1 || die "Run this in a terminal of the Plasma session."

  here=$(dirname "$(readlink -f "$0")")
  if [ ! -f "$here/bin/tokmod" ] || [ ! -f "$here/tokmod/cli.py" ]; then
    here=${XDG_DATA_HOME:-$HOME/.local/share}/tokmod
    if [ -d "$here/.git" ]; then step "Updating $here"; git -C "$here" pull --ff-only
    else step "Downloading to $here"; git clone "${TOKMOD_REPO:-https://github.com/cstreil/tokmod.git}" "$here"; fi
  fi
  t=$here/bin/tokmod
  "$t" keys show "$profile" >/dev/null   # a wrong name ends here, before anything is changed

  step "History of the settings"; "$t" history save -m "Before installing tokmod"; "$t" history install
  step "Command and agent skill"; "$t" setup
  step "Zsh"; "$t" zsh
  if [ -n "$foot" ]; then step "foot as the default terminal"; "$t" foot install; fi
  if [ -n "$agent" ]; then
    if ! "$t" agent-installed; then
      step "A0 Lite"; curl -LsSf https://a0lite.agent-zero.ai/install.sh | sh
    fi
    step "Agent panel"; "$t" panel install
  fi
  if [ -n "$remap" ]; then step "Keys inside applications (asks for the password)"; "$t" remap install "$profile"; fi
  step "Shortcuts"; "$t" keys apply "$profile"

  "$t" history save -m "Install tokmod" >/dev/null

  step "Done"
  [ -z "$agent" ] || echo "The agent: Meta and the key left of 1."
  [ -z "$remap" ] || echo "Restart the computer once. Emergency stop of the key remapper: Ctrl+Alt+Shift+Esc."
  echo "Remove everything: $here/uninstall.sh"
}
step() { printf '\n\033[1m== %s\033[0m\n' "$1"; }
die() { echo "$1" >&2; exit 1; }

# At the end, so that a download that breaks off runs nothing.
main "$@"
