#!/bin/sh
# Applies and restores everything in a real Plasma session without a screen, in a throwaway container.
# KONSOLE=1 tests the panel with Konsole, which takes over when foot does not start.
set -eu
here=$(dirname "$(readlink -f "$0")")
podman build -q -t tokmod-plasma "$here" >/dev/null
# Without a GPU KWin draws nothing, and foot waits for that before it takes a new size.
gpu=; [ ! -e /dev/dri ] || gpu="--device /dev/dri"
exec podman run --rm --user u $gpu -e KONSOLE -v "$here/../..:/repo:ro" tokmod-plasma dbus-run-session /repo/tests/e2e/session.sh
