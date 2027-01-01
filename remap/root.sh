#!/bin/sh
# The part of "tokmod remap" that needs root.
#   root.sh install USER UID BINARY SHA256 CONFIG
#   root.sh uninstall
# /usr is read-only on KDE Linux: everything goes to /etc and /var/lib/tokmod.
set -eu
here=$(dirname "$(readlink -f "$0")")
lib=/var/lib/tokmod
running() { [ -d /run/systemd/system ]; }

case ${1:-} in
install)
  [ $# = 6 ] || { echo "usage: root.sh install USER UID BINARY SHA256 CONFIG" >&2; exit 2; }
  user=$2 uid=$3 binary=$4 sha256=$5 config=$6
  [ "$(id -u "$user")" = "$uid" ] || { echo "$user does not have the id $uid" >&2; exit 1; }
  mkdir -p $lib /etc/tokmod /etc/sysusers.d /etc/modules-load.d /etc/udev/rules.d
  # Checked as root's own copy, which nobody can exchange any more.
  install -m 755 "$binary" $lib/xremap.new
  echo "$sha256  $lib/xremap.new" | sha256sum --check --quiet || { rm -f $lib/xremap.new; exit 1; }
  install -m 644 "$config" /etc/tokmod/xremap.yml.new
  $lib/xremap.new --validate-config /etc/tokmod/xremap.yml.new || { rm -f $lib/xremap.new /etc/tokmod/xremap.yml.new; exit 1; }
  mv $lib/xremap.new $lib/xremap
  mv /etc/tokmod/xremap.yml.new /etc/tokmod/xremap.yml

  cat > /etc/sysusers.d/tokmod-remap.conf <<END
g tokmod-$uid -
u tokmod-remap - "Keyboard remapper" / -
m tokmod-remap input
m $user tokmod-$uid
END
  systemd-sysusers /etc/sysusers.d/tokmod-remap.conf
  echo uinput > /etc/modules-load.d/tokmod-remap.conf
  echo 'KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"' > /etc/udev/rules.d/70-tokmod-remap.rules
  sed "s/@UID@/$uid/g" "$here/tokmod-remap.service" > /etc/systemd/system/tokmod-remap.service
  if running; then
    modprobe uinput
    udevadm control --reload
    udevadm trigger --settle --name-match=uinput
    systemctl daemon-reload
    systemctl enable tokmod-remap.service
    systemctl restart tokmod-remap.service
  fi;;
uninstall)
  if running && [ -e /etc/systemd/system/tokmod-remap.service ]; then systemctl disable --now tokmod-remap.service; fi
  rm -f /etc/systemd/system/tokmod-remap.service /etc/udev/rules.d/70-tokmod-remap.rules \
    /etc/modules-load.d/tokmod-remap.conf /etc/tokmod/xremap.yml
  # The user and the groups stay: removing them could hand their ids to somebody else.
  rm -rf $lib
  rmdir /etc/tokmod 2>/dev/null || true
  if running; then systemctl daemon-reload; udevadm control --reload; fi;;
*) sed -n '2,5s/^# //p' "$0" >&2; exit 2;;
esac
