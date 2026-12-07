#!/usr/bin/env bash

skidbladnir_release_pin() {
  local pin selected
  pin="$(dev_server_assets_dir)/skidbladnir/bootstrap-pin.json"
  dev_server_strict_json_file "$pin" 4096 || {
    render_result ERROR skid 'invalid bootstrap pin' >&2
    return 1
  }
  selected="$(
    python3 - "$pin" <<'PY'
import json
import re
import sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
if (not isinstance(value, dict) or set(value) != {
        "schemaVersion", "sourceSha", "installerSha256", "release"} or
        type(value["schemaVersion"]) is not int or value["schemaVersion"] != 2 or
        any(not isinstance(value[key], str) or re.fullmatch(pattern, value[key]) is None
            for key, pattern in (("sourceSha", r"[0-9a-f]{40}"),
                                 ("installerSha256", r"[0-9a-f]{64}")))):
    raise SystemExit("invalid standalone skid bootstrap pin")
release = value["release"]
if release is None:
    raise SystemExit(2)
if (not isinstance(release, dict) or set(release) != {"version", "sourceSha"} or
        any(not isinstance(release[key], str) or re.fullmatch(pattern, release[key]) is None
            for key, pattern in (("version", r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"),
                                 ("sourceSha", r"[0-9a-f]{40}")))):
    raise SystemExit("invalid signed skid release pin")
print("\t".join((value["sourceSha"], value["installerSha256"], release["version"], release["sourceSha"])))
PY
  )" || case "$?" in
    2) render_result ACTION skid 'managed cutover is waiting for a reviewed signed release' >&2; return 2 ;;
    *) render_result ERROR skid 'invalid bootstrap pin' >&2; return 1 ;;
  esac
  printf '%s\n' "$selected"
}

# profiles is the final list in the committed YAML. The fleet identity and each
# machine's opt-in are independent, so publishing a row never enrolls its hub.
skidbladnir_render_config() {
  local assets="$1" account="$2/skidbladnir-agy-fleet-account"
  cat -- "$assets/config.yaml" || return 1
  if [[ -e "$account" || -L "$account" ]]; then
    [[ -f "$account" && ! -L "$account" ]] || die 'agy fleet account must be a regular file'
    python3 - "$account" <<'PYAGY' || return 1
import json, sys
from pathlib import Path
email = Path(sys.argv[1]).read_text().removesuffix("\n")
if (email.count("@") != 1 or not all(email.split("@")) or len(email) > 254
        or any(c.isspace() or not c.isprintable() for c in email)):
    sys.exit("invalid agy fleet subscriber email")
print("""  - name: antigravity-personal
    label: "Antigravity · Personal"
    command: agy
    provider: antigravity
    home: ~/.gemini
    account_email: """ + json.dumps(email))
PYAGY
  fi
  if [[ -n "${3:-}" ]]; then cat -- "$3"; fi
}

# skid owns installation, services, dependencies, shell integration and removal.
# dev-server owns the reviewed release pair and desired yaml on the hub.
skidbladnir_apply() {
  local platform="$1" home assets pin source_sha installer_sha release_version release_sha
  local config private android_push desired_config status diagnostic
  case "$platform" in macos | arch | devbox) ;; *) return 64 ;; esac
  home="$(dev_server_home)"
  assets="$(dev_server_assets_dir)/skidbladnir"
  pin="$(skidbladnir_release_pin)" || return "$?"
  IFS=$'\t' read -r source_sha installer_sha release_version release_sha <<<"$pin"
  if [[ "$platform" == devbox ]]; then
    config="${XDG_CONFIG_HOME:-$home/.config}/skidbladnir"
    private="${XDG_CONFIG_HOME:-$home/.config}/dev-server"
    [[ ! -e "$private/skidbladnir.yaml" && ! -L "$private/skidbladnir.yaml" ]] ||
      die 'the complete skid yaml override is retired; keep only its android_push block in skidbladnir-android-push.yaml'
    android_push="$private/skidbladnir-android-push.yaml"
    if [[ -e "$android_push" || -L "$android_push" ]]; then
      [[ -f "$android_push" && ! -L "$android_push" ]] || die 'skid android_push yaml is not a regular file'
      awk '/^[^[:space:]#]/ && $0 != "android_push:" { bad = 1 } END { exit bad }' "$android_push" ||
        die 'skid android_push yaml may hold only the top-level android_push key'
    else
      android_push=
    fi
  fi
  if { diagnostic="$(
    local stage
    stage="$(mktemp -d "${TMPDIR:-/tmp}/dev-server-skid.XXXXXX")" || return 1
    # shellcheck disable=SC2329 # invoked by the exit trap.
    cleanup_skid_stage() {
      local rc=$?
      trap - EXIT
      if ! rm -R -- "$stage"; then
        printf '%s' ' [temporary installer cleanup failed]'
        rc=1
      fi
      exit "$rc"
    }
    trap cleanup_skid_stage EXIT
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM
    curl --connect-timeout 15 --max-time 60 --fail --silent --show-error \
      --location --proto '=https' --proto-redir '=https' --tlsv1.2 \
      "https://raw.githubusercontent.com/NielsdaWheelz/skidbladnir/$source_sha/scripts/install" \
      -o "$stage/install" || return 1
    [[ "$(dev_server_sha256 "$stage/install")" == "$installer_sha" ]] ||
      die 'standalone skid bootstrap checksum differs from the reviewed pin'
    if bash "$stage/install" "$release_version" --source-sha "$release_sha" >&3 2>"$stage/diagnostic"; then
      cat "$stage/diagnostic" >&2 || return 1
      return 0
    else
      status=$?
    fi
    python3 - "$stage/diagnostic" <<'PYDIAG' || return 1
import sys
with open(sys.argv[1], "rb") as stream:
    encoded = stream.read(4097)
text = encoded[:4096].decode("utf-8", errors="replace")
detail = " ".join("".join(char if char.isprintable() else " " for char in text).split())
print(detail + (" ..." if len(encoded) > 4096 else ""), end="")
PYDIAG
    return "$status"
  )"; } 3>&1; then
    if [[ "$("$home/.local/bin/skid" version)" != "$release_version $release_sha" ]]; then
      render_result ERROR skid 'installed gateway differs from the reviewed release identity'
      return 1
    fi
  else
    status=$?
    if ((status == 2)); then
      render_result ACTION skid "${diagnostic:-installation requires action; inspect skid before retrying}"
      return 2
    fi
    render_result ERROR skid "${diagnostic:-installation failed; inspect skid before retrying}"
    return 1
  fi
  render_result CHANGED skid 'reviewed signed release is ready'
  # Only the authoritative hub receives desired configuration: the committed yaml
  # plus the host's private android_push block. membership and generated state
  # belong to skid; enrollment is an explicit cutover operation.
  if [[ "$platform" == devbox ]]; then
    ensure_directory "$config" 0700 || return 1
    desired_config="$(mktemp "${TMPDIR:-/tmp}/dev-server-skid-config.XXXXXX")" || return 1
    if skidbladnir_render_config "$assets" "$private" "$android_push" >"$desired_config" &&
      install_managed_file "$desired_config" "$config/config.yaml" 0600 skid.config; then
      status=0
    else
      status=1
    fi
    if ! rm -f -- "$desired_config"; then
      render_result ERROR skid.config 'temporary configuration cleanup failed'
      return 1
    fi
    if ((status != 0)); then
      render_result ERROR skid.config 'could not install desired configuration'
      return 1
    fi
    if ! "$home/.local/bin/skid" apply; then
      render_result ERROR skid.config 'could not apply desired configuration'
      return 1
    fi
  fi
}
