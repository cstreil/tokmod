#!/bin/sh
# Runs install.sh the way the one-liner does, twice, then uninstall.sh. Downloads foot and A0 Lite.
# The parts that need root run in a second container. Uncommitted changes are not tested: it clones this repository.
set -eu
here=$(dirname "$(readlink -f "$0")")
podman build -q -t tokmod-plasma "$here" >/dev/null
podman run --rm --user u -v "$here/../..:/repo:ro" tokmod-plasma dbus-run-session bash -euc '
  export XDG_RUNTIME_DIR=/tmp/run LANG=C.UTF-8 TOKMOD_REPO=/repo; mkdir -pm700 /tmp/run; cd
  git config --global --add safe.directory "*"
  kbuildsycoca6 >/dev/null 2>&1; kwin_wayland --virtual --socket w >/tmp/k 2>&1 & sleep 4
  WAYLAND_DISPLAY=w plasmashell >/dev/null 2>&1 & sleep 5
  # No systemd and no other shell here: Zsh is tested below
  sed "s|\"\$t\" zsh|:|" /repo/install.sh > /tmp/i
  sh -s -- --force --no-remap --profile nonsense < /tmp/i && { echo "FAIL: wrong profile accepted"; exit 1; }
  [ ! -e ~/.local/bin/tokmod ]
  sh -s -- --force --no-remap < /tmp/i
  sh -s -- --force --no-remap < /tmp/i | grep -q "0 actions changed" || { echo "FAIL: second run"; exit 1; }
  export PATH=~/.local/bin:$PATH
  tokmod keys list; tokmod agent --version || true; foot --version; tokmod path
  tokmod history log | grep -q "Install tokmod"; tokmod history log | grep -q "First version\|Before installing"
  tokmod history log ~/.config/foot/foot.ini
  ~/.local/share/tokmod/uninstall.sh >/dev/null
  [ -z "$(find ~/.local/bin ~/.agents ~/.config/systemd ~/.local/share/kwin ~/.local/share/kglobalaccel -name "*tokmod*" -o -name "foot*" -o -name "tokamak*")" ] || { echo "FAIL: left behind"; exit 1; }
  echo "install PASS"'
# tokmod runs as a normal user: what only root can read has to work too. Instead of run0, a loop of root runs the commands.
podman run --rm -v "$here/../..:/repo:ro" tokmod-plasma bash -euc '
  mkfifo -m 666 /tmp/command /tmp/result
  while read -r line < /tmp/command; do code=0; $line || code=$?; echo $code > /tmp/result; done &
  printf "#!/bin/sh\necho \"\$*\" > /tmp/command\nexit \$(cat /tmp/result)\n" > /usr/bin/run0; chmod +x /usr/bin/run0
  echo "# skel" > /etc/skel/.zshrc; rm -f /home/u/.zshrc
  if runuser -u u -- test -r /etc/default/useradd; then echo "FAIL: readable, so this tests nothing"; exit 1; fi
  runuser -l u -c "/repo/bin/tokmod zsh"
  getent passwd u | grep -q ":/usr/bin/zsh$"; useradd new; getent passwd new | grep -q ":/usr/bin/zsh$"; [ -s /home/u/.zshrc ]
  runuser -l u -c "/repo/bin/tokmod zsh" | grep -q already; echo "zsh PASS"; kill %1'
