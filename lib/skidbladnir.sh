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

skidbladnir_agy_input() {
  local path=secrets/skidbladnir/agy-account
  if [[ -e "$1/$path" || -L "$1/$path" ]]; then
    [[ -f "$1/$path" && ! -L "$1/$path" && "$(file_mode "$1/$path")" == 600 ]] ||
      die 'the private agy account input must be a regular file with mode 0600'
    printf '%s\n' "$path"
  fi
}

skidbladnir_stage_agy_input() {
  local path
  path="$(skidbladnir_agy_input "$1")" || return 1
  if [[ -n "$path" ]]; then
    install -d -m 0700 "$2/secrets/skidbladnir" &&
      install -m 0600 "$1/$path" "$2/$path"
  fi
}

# Identify the installed provisioning code and its inputs independently of the
# skid binary. On the hub this is recomputed from the materialized assets.
# Enumerate current files because the Ansible overlay retains older assets.
skidbladnir_provisioning_revision() {
  dev_server_declared_snapshot "$1" lib/common.sh lib/ai-tools.sh lib/codex-receiver.py lib/skidbladnir.sh \
    assets/skidbladnir/config.yaml assets/skidbladnir/bootstrap-pin.json \
    assets/skidbladnir/agy-assignment-reader-pin assets/routers/agy assets/routers/agy-enrollment \
    assets/routers/agy-observer assets/routers/agy-research assets/claude/statusline.sh assets/memory/profile-env.sh
}

skidbladnir_render_config() {
  local skid="$1" assets="$2" private="$3"
  local account="$private/skidbladnir-agy-fleet-account"
  local push="$private/skidbladnir-android-push.yaml"
  local -a arguments=(config render "$assets/config.yaml")
  [[ ! -e "$private/skidbladnir.yaml" && ! -L "$private/skidbladnir.yaml" ]] ||
    die 'the complete skid yaml override is retired; keep only its android_push block in skidbladnir-android-push.yaml'
  if [[ -e "$push" || -L "$push" ]]; then
    [[ -f "$push" && ! -L "$push" ]] || die 'skid android_push yaml is not a regular file'
    arguments+=(--android-push "$push")
  fi
  if [[ -e "$account" || -L "$account" ]]; then
    [[ -f "$account" && ! -L "$account" ]] || die 'agy fleet account must be a regular file'
    arguments+=(--agy-account "$account")
  fi
  "$skid" "${arguments[@]}"
}

skidbladnir_publish_config() {
  local skid="$1" assets="$2" config="$3" private="$4" desired_config status
  ensure_directory "$config" 0700 || return 1
  desired_config="$(mktemp "${TMPDIR:-/tmp}/dev-server-skid-config.XXXXXX")" || return 1
  if (skidbladnir_render_config "$skid" "$assets" "$private") >"$desired_config" &&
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
    render_result ERROR skid.config 'could not render and install desired configuration'
    return 1
  fi
  if ! "$skid" apply; then
    render_result ERROR skid.config 'could not apply desired configuration'
    return 1
  fi
}

# skid owns installation, services, dependencies, shell integration and removal.
# dev-server owns the reviewed release pair and desired yaml on the hub.
skidbladnir_apply() {
  local platform="$1" home assets pin source_sha installer_sha release_version release_sha
  local revision status diagnostic
  case "$platform" in macos | arch | devbox) ;; *) return 64 ;; esac
  home="$(dev_server_home)"
  assets="$(dev_server_assets_dir)/skidbladnir"
  pin="$(skidbladnir_release_pin)" || return "$?"
  IFS=$'\t' read -r source_sha installer_sha release_version release_sha <<<"$pin"
  revision="$(skidbladnir_provisioning_revision "$assets/../..")" || return 1
  if [[ "$platform" == devbox && "$revision" != "${2:-}" ]]; then
    render_result ERROR skid.provisioning 'installed provisioning bundle differs from the staged controller inputs'
    return 1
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
  render_result 'UP TO DATE' skid.provisioning "$revision"
  local config_root="${XDG_CONFIG_HOME:-$home/.config}"
  if [[ "$platform" == devbox ]]; then
    skidbladnir_publish_config "$home/.local/bin/skid" "$assets" "$config_root/skidbladnir" "$config_root/dev-server"
  elif [[ -f "$home/.config/dev-server/skidbladnir-agy-account" ]] && ! "$home/.local/bin/skid" apply; then
    render_result ACTION skid.config 'could not refresh the local agy profile; run skid apply when the hub is reachable'
    return 2
  fi
}
