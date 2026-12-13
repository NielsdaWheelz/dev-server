#!/usr/bin/env bash

personal_macos_desktop_deferred=0

personal_macos_select_target() {
  [[ "$(uname -s 2>/dev/null)" == Darwin ]] || { printf '%s\n' 'macos target selection requires darwin' >&2; return 1; }
  command -v python3 >/dev/null 2>&1 || { printf '%s\n' 'macos target selection requires python3' >&2; return 1; }

  python3 - <<'PYTARGET'
import os
import plistlib
import re
import stat
import subprocess

uuid = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
try:
    output = subprocess.run(
        ["/usr/sbin/ioreg", "-a", "-rd1", "-c", "IOPlatformExpertDevice"],
        capture_output=True, check=True,
    ).stdout
except (OSError, subprocess.CalledProcessError):
    raise SystemExit("could not read IOPlatformUUID from ioreg")

try:
    devices = plistlib.loads(output)
except Exception:
    raise SystemExit("ioreg reported an invalid plist")
if not isinstance(devices, list) or len(devices) != 1 or not isinstance(devices[0], dict):
    raise SystemExit("ioreg must report exactly one platform device")
live = devices[0].get("IOPlatformUUID")
if not isinstance(live, str) or not re.fullmatch(uuid, live):
    raise SystemExit("ioreg reported an invalid IOPlatformUUID")

try:
    dir_fd = os.open("/etc/dev-server", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(dir_fd)
        if not stat.S_ISDIR(info.st_mode):
            raise SystemExit("/etc/dev-server must be a directory")
        if (info.st_uid, info.st_gid) != (0, 0) or info.st_mode & 0o022:
            raise SystemExit("/etc/dev-server must be owned by root:wheel and writable only by root")

        # Open without blocking so fstat can reject a FIFO as well.
        file_fd = os.open("workstation-id", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        try:
            info = os.fstat(file_fd)
            if not stat.S_ISREG(info.st_mode):
                raise SystemExit("workstation-id must be a regular file")
            if (info.st_uid, info.st_gid) != (0, 0) or stat.S_IMODE(info.st_mode) != 0o644:
                raise SystemExit("workstation-id must be owned by root:wheel with mode 0644")
            if info.st_size > 256:
                raise SystemExit("workstation-id exceeds 256 bytes")
            content = os.read(file_fd, 257)
        finally:
            os.close(file_fd)
    finally:
        os.close(dir_fd)
    if len(content) > 256:
        raise SystemExit("workstation-id exceeds 256 bytes")
    entry = content.decode("utf-8")
except OSError as error:
    raise SystemExit(f"{error.filename or 'workstation-id'}: {error.strerror}")
except UnicodeError:
    raise SystemExit("workstation-id must be valid utf-8")

binding = re.fullmatch(r"(macbook|air) (" + uuid + r")\n?", entry)
if not binding:
    raise SystemExit("workstation-id must contain one macbook or air target and its UUID")
if binding[2].lower() != live.lower():
    raise SystemExit("workstation-id UUID does not match this mac's IOPlatformUUID")
print(binding[1])
PYTARGET
}

# Select the private anchor before any host mutation. The account-side policy is
# published separately by the operator from this same private directory.
personal_macos_stage_firewall() {
  local stage="$1" installed="$2" network expected actual
  network="$(dev_server_home)/.config/fleet-security/desktop"
  if [[ -e "$network/macos.pf.conf" || -L "$network/macos.pf.conf" ]]; then
    [[ -f "$network/macos.pf.conf" && -s "$network/macos.pf.conf" ]] || die 'invalid private macos firewall anchor'
    expected="$(dev_server_declared_snapshot "$network" macos.pf.conf)" || return 1
    cp -p "$network/macos.pf.conf" "$stage/macos.pf.conf" || return 1
    actual="$(dev_server_declared_snapshot "$stage" macos.pf.conf)" || return 1
    [[ "$expected" == "$actual" ]] || die 'private macos firewall changed while staging; rerun'
  elif [[ -e "$installed" ]]; then
    python3 - "$installed" "$stage/macos.pf.conf" <<'PYNETWORK'
import re
import sys
from pathlib import Path


def peers(name):
    for line in Path(name).read_text().splitlines():
        if re.match(r"^\s*table\s+<dev_server_skid>", line):
            match = re.fullmatch(r"\s*table\s+<dev_server_skid>\s+const\s+\{([^}]*)\}\s*", line)
            if not match:
                raise SystemExit("unable to compare the installed skid peer table")
            return {address.strip() for address in match[1].split(",")}
    return set()


if peers(sys.argv[1]) - peers(sys.argv[2]):
    raise SystemExit("restore ~/.config/fleet-security/desktop/macos.pf.conf before replacing private skid peers")
PYNETWORK
  fi
}

personal_macos_validate_declared_inputs() {
  local asset

  for asset in dotfiles/ghostty-macos.config security/workstation-sshd.conf \
    security/macos.pf.conf security/macos-firewall \
    security/com.nielseriknandal.dev-server.firewall.plist; do
    asset="$(dev_server_assets_dir)/$asset"
    [[ -f "$asset" && ! -L "$asset" ]] || die "invalid personal asset: $asset"
  done
}

personal_macos_configure_security() {
  local assets asset target mode result effective desired address
  local label=com.nielseriknandal.dev-server.firewall
  local plist_changed=0
  local loaded=0

  [[ "$(uname -s)" == Darwin ]] || die 'macos security applies only on macos'
  assets="$(dev_server_assets_dir)/security"
  sudo /usr/sbin/sshd -t -f "$assets/workstation-sshd.conf"
  /sbin/pfctl -n -a dev-server -f "$assets/macos.pf.conf" >/dev/null 2>&1
  plutil -lint "$assets/$label.plist" >/dev/null
  if [[ ! -d /usr/local/libexec ]]; then
    sudo mkdir -m 0755 /usr/local/libexec
  fi

  while IFS='|' read -r asset target mode; do
    atomic_install_file_as_root "$assets/$asset" "$target" "$mode" || return 1
    # Assigned by atomic_install_file_as_root.
    # shellcheck disable=SC2154
    case "$dev_server_install_status" in
    INSTALLED | UPDATED)
      render_result "$dev_server_install_status" "$target"
      [[ "$asset" != "$label.plist" ]] || plist_changed=1
      ;;
    UP\ TO\ DATE) ;;
    *) die "invalid security install result: $target" ;;
    esac
  done <<'FILES'
workstation-sshd.conf|/etc/ssh/sshd_config.d/00-dev-server.conf|0644
macos.pf.conf|/etc/pf.anchors/dev-server|0644
macos-firewall|/usr/local/libexec/dev-server-macos-firewall|0755
com.nielseriknandal.dev-server.firewall.plist|/Library/LaunchDaemons/com.nielseriknandal.dev-server.firewall.plist|0644
FILES
  sudo /usr/sbin/sshd -t
  for address in 100.106.186.126 fd7a:115c:a1e0::3438:ba7f; do
    effective="$(sudo /usr/sbin/sshd -T -C "user=nnandal,host=arch,addr=$address" |
      awk '{$1=tolower($1); print}')"
    for desired in 'passwordauthentication no' 'kbdinteractiveauthentication no' \
      'permitrootlogin no' 'pubkeyauthentication yes' 'allowusers nnandal' 'gatewayports no'; do
      grep -Fxq "$desired" <<<"$effective" || die "effective ssh policy differs: $desired"
    done
  done

  result="$(sudo /usr/local/libexec/dev-server-macos-firewall)" ||
    die 'could not activate private macos ingress'
  [[ "$result" != changed ]] || render_result RELOADED macos.firewall
  [[ "$result" == changed || "$result" == unchanged ]] || die 'invalid firewall activation result'

  sudo launchctl print "system/$label" >/dev/null 2>&1 && loaded=1
  if ((loaded && plist_changed)); then
    sudo launchctl bootout "system/$label"
    loaded=0
  fi
  if ((!loaded)); then
    sudo launchctl bootstrap system "/Library/LaunchDaemons/$label.plist"
    render_result STARTED "$label"
  fi
  if ! /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate | grep -Fq '(State = 1)'; then
    sudo /usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate on >/dev/null
    render_result CHANGED macos.application-firewall
  fi
  /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate | grep -Fq '(State = 1)' ||
    die 'macos application firewall is not enabled'
}

personal_macos_apply() {
  local home

  personal_macos_validate_declared_inputs
  personal_macos_configure_security
  home="$(dev_server_home)"
  ensure_directory "$home/Library/Application Support/com.mitchellh.ghostty" 0755 || return 1
  install_managed_file "$(dev_server_assets_dir)/dotfiles/ghostty-macos.config" \
    "$home/Library/Application Support/com.mitchellh.ghostty/config.ghostty" \
    0644 desktop.session || return 1
  # Published by the shared atomic installer.
  # shellcheck disable=SC2154
  if [[ "$dev_server_install_status" != 'UP TO DATE' ]]; then
    # Read by workstation_report_deferrals.
    # shellcheck disable=SC2034
    personal_macos_desktop_deferred=1
  fi
}
