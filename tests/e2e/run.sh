#!/bin/sh
# Applies and restores the profiles in a real Plasma session without a screen, in a throwaway container.
set -eu
here=$(dirname "$(readlink -f "$0")")
podman build -q -t tokmod-plasma "$here" >/dev/null
exec podman run --rm --user u -v "$here/../..:/repo:ro" tokmod-plasma dbus-run-session /repo/tests/e2e/session.sh
