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

# Select the private anchor before any host mutation. The operator publishes
# the matching tailnet policy separately.
personal_macos_stage_firewall() {
  local target="$1" stage="$2" installed="$3" network expected actual
  local fleet
  fleet="$(dev_server_home)/.config/fleet-security"
  network="$fleet/$target"
  case "$target" in
  macbook)
    if [[ ! -e "$network/macos.pf.conf" && ! -L "$network/macos.pf.conf" ]]; then
      network="$fleet/desktop"
    fi
    ;;
  air)
    [[ -e "$network/macos.pf.conf" || -L "$network/macos.pf.conf" ]] ||
      die 'air requires ~/.config/fleet-security/air/macos.pf.conf; generate it with scripts/render-fleet-network'
    ;;
  *) die "unsupported macos firewall target: $target" ;;
  esac
  if [[ -e "$network/macos.pf.conf" || -L "$network/macos.pf.conf" ]]; then
    [[ -f "$network/macos.pf.conf" && ! -L "$network/macos.pf.conf" && -s "$network/macos.pf.conf" ]] ||
      die 'invalid private macos firewall anchor'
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
            match = re.fullmatch(r"\s*table\s+<dev_server_skid>\s+const(?:\s+persist)?\s+\{([^}]*)\}\s*", line)
            if not match:
                raise SystemExit("unable to compare the installed skid peer table")
            return set(re.findall(r"[^,\s]+", match[1]))
    return set()


if peers(sys.argv[1]) - peers(sys.argv[2]):
    raise SystemExit("restore the private macbook or legacy desktop anchor before replacing private skid peers")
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
  local target="$1" assets asset destination mode result effective desired address local_address host cli peers
  local rules
  local label=com.nielseriknandal.dev-server.firewall
  local plist_changed=0
  local loaded=0

  [[ "$(uname -s)" == Darwin ]] || die 'macos security applies only on macos'
  assets="$(dev_server_assets_dir)/security"
  cli="$(packages_macos_tailscale_cli)" || die 'App Store Tailscale installation is unavailable'
  peers="$(TAILSCALE_BE_CLI=1 python3 - "$target" "$cli" "$assets/macos.pf.conf" <<'PYNETWORK'
import ipaddress
import json
import re
import subprocess
import sys
from pathlib import Path

target, cli, anchor = sys.argv[1:]


def address(value):
    if not isinstance(value, str) or "%" in value:
        raise ValueError("expected an IP address without a zone")
    return ipaddress.ip_address(value)


def table(name):
    candidates = re.findall(rf"^\s*table\s+<dev_server_{name}>([^\n]*)$", rules, re.M)
    if len(candidates) != 1:
        raise SystemExit(f"expected one dev_server_{name} table in the macos firewall anchor")
    match = re.fullmatch(r"\s+const(?:\s+persist)?\s+\{([^}]*)\}\s*(?:#.*)?", candidates[0])
    if not match:
        raise SystemExit(f"invalid dev_server_{name} table in the macos firewall anchor")
    try:
        ips = [address(value) for value in re.findall(r"[^,\s]+", match[1])]
    except ValueError:
        raise SystemExit(f"invalid address in dev_server_{name} table")
    if len(set(ips)) != len(ips):
        raise SystemExit(f"duplicate address in dev_server_{name} table")
    return ips


try:
    status = json.loads(subprocess.check_output([cli, "status", "--json"], stderr=subprocess.DEVNULL))
except (OSError, subprocess.CalledProcessError, ValueError):
    raise SystemExit("could not read App Store Tailscale status")
if not isinstance(status, dict) or status.get("BackendState") != "Running":
    raise SystemExit("App Store Tailscale must be running and signed in")
self_status = status.get("Self")
ips = self_status.get("TailscaleIPs") if isinstance(self_status, dict) else None
try:
    if not isinstance(ips, list) or len(ips) != 2:
        raise ValueError("expected two addresses")
    live = {ip.version: ip for ip in map(address, ips)}
    if live.keys() != {4, 6}:
        raise ValueError("expected both address families")
except ValueError:
    raise SystemExit("App Store Tailscale must report one IPv4 and one IPv6 self address")

rules = Path(anchor).read_text()
if set(table("local")) != set(live.values()):
    raise SystemExit("live Tailscale addresses do not match dev_server_local; check bindings and rerun scripts/render-fleet-network")
if target == "air":
    if any(table(name) for name in ("ssh", "mosh", "skid")):
        raise SystemExit("air requires empty inbound overlay tables")
elif target == "macbook":
    if re.search(r"^\s*table\s+<dev_server_ssh>", rules, re.M):
        ssh = table("ssh")
    else:
        ssh = table("operators") + table("desktop")
    for family in (4, 6):
        peer = next((ip for ip in ssh if ip.version == family), None)
        if peer is None:
            raise SystemExit(f"macbook anchor requires an IPv{family} ssh peer")
        print(peer, live[family])
else:
    raise SystemExit(f"unsupported macos firewall target: {target}")
PYNETWORK
)" || return 1

  rules="$(/sbin/pfctl -nv -a dev-server -f "$assets/macos.pf.conf" 2>/dev/null)" || return 1
  rules="$(sed '/^table /d' <<<"$rules")" || return 1
  if ! grep -Fxq 'pass quick on lo0 all flags S/SA keep state' <<<"$rules" ||
    ! grep -Fxq 'pass out proto tcp all flags any keep state' <<<"$rules" ||
    ! grep -Fxq 'pass out all flags S/SA keep state' <<<"$rules" ||
    [[ "${rules##*$'\n'}" != 'block drop in quick all' ]]; then
    die 'macos firewall anchor requires loopback, outbound state and a final inbound block'
  fi

  if [[ "$target" == air ]] && sudo launchctl print system/com.openssh.sshd >/dev/null 2>&1; then
    render_result ACTION sshd 'Remote Login is enabled on outbound-only air; disable Remote Login in System Settings'
    peers=$'127.0.0.1 127.0.0.1\n::1 ::1'
  fi
  if [[ -n "$peers" ]]; then
    sudo /usr/sbin/sshd -t -f "$assets/workstation-sshd.conf" || return 1
  else
    sudo /usr/sbin/sshd -G -f "$assets/workstation-sshd.conf" >/dev/null ||
      die 'invalid sshd policy fragment'
  fi
  plutil -lint "$assets/$label.plist" >/dev/null || return 1
  if [[ ! -d /usr/local/libexec ]]; then
    sudo mkdir -m 0755 /usr/local/libexec || return 1
  fi

  while IFS='|' read -r asset destination mode; do
    atomic_install_file_as_root "$assets/$asset" "$destination" "$mode" || return 1
    # Assigned by atomic_install_file_as_root.
    # shellcheck disable=SC2154
    case "$dev_server_install_status" in
    INSTALLED | UPDATED)
      render_result "$dev_server_install_status" "$destination"
      [[ "$asset" != "$label.plist" ]] || plist_changed=1
      ;;
    UP\ TO\ DATE) ;;
    *) die "invalid security install result: $destination" ;;
    esac
  done <<'FILES'
workstation-sshd.conf|/etc/ssh/sshd_config.d/00-dev-server.conf|0644
macos.pf.conf|/etc/pf.anchors/dev-server|0644
macos-firewall|/usr/local/libexec/dev-server-macos-firewall|0755
com.nielseriknandal.dev-server.firewall.plist|/Library/LaunchDaemons/com.nielseriknandal.dev-server.firewall.plist|0644
FILES
  if [[ -n "$peers" ]]; then
    sudo /usr/sbin/sshd -t || return 1
    while read -r address local_address; do
      host="$address"
      [[ "$target" != air ]] || host=localhost
      effective="$(sudo /usr/sbin/sshd -T -C "user=nnandal,host=$host,addr=$address,laddr=$local_address,lport=22" |
        awk '{$1=tolower($1); print}')" || return 1
      for desired in 'passwordauthentication no' 'kbdinteractiveauthentication no' \
        'permitrootlogin no' 'pubkeyauthentication yes' 'allowusers nnandal' 'gatewayports no' \
        'allowtcpforwarding yes' 'x11forwarding no'; do
        [[ "$(awk -v key="${desired%% *}" '$1 == key' <<<"$effective")" == "$desired" ]] ||
          die "effective ssh policy differs: $desired"
      done
    done <<<"$peers"
  fi

  result="$(sudo /usr/local/libexec/dev-server-macos-firewall)" ||
    die 'could not activate private macos ingress'
  [[ "$result" != changed ]] || render_result RELOADED macos.firewall
  [[ "$result" == changed || "$result" == unchanged ]] || die 'invalid firewall activation result'

  sudo launchctl print "system/$label" >/dev/null 2>&1 && loaded=1
  if ((loaded && plist_changed)); then
    sudo launchctl bootout "system/$label" || die "could not unload $label"
    loaded=0
  fi
  if ((!loaded)); then
    sudo launchctl bootstrap system "/Library/LaunchDaemons/$label.plist" || die "could not start $label"
    render_result STARTED "$label"
  fi
  if ! /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate | grep -Fq '(State = 1)'; then
    sudo /usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate on >/dev/null ||
      die 'could not enable macos application firewall'
    render_result CHANGED macos.application-firewall
  fi
  /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate | grep -Fq '(State = 1)' ||
    die 'macos application firewall is not enabled'
}

personal_macos_apply() {
  local target="$1" home

  personal_macos_validate_declared_inputs
  personal_macos_configure_security "$target"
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
