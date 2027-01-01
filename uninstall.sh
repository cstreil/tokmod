#!/bin/sh
# Takes back what install.sh did. Stays: the agent itself, Zsh as the shell, your own profiles, this folder,
# the saved versions of the settings in ~/.local/state/tokmod/history.
set -eu
t=$(dirname "$(readlink -f "$0")")/bin/tokmod
"$t" keys restore
if [ -e /etc/tokmod/xremap.yml ]; then "$t" remap uninstall; fi
"$t" panel uninstall
"$t" foot uninstall
"$t" history uninstall
"$t" unsetup
