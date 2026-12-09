#!/usr/bin/env bash

ai_validate_inputs() {
  local instructions
  local profile
  local statusline

  profile="$(dev_server_assets_dir)/routers/ai-profile"
  [[ -f "$profile" && ! -L "$profile" ]] ||
    die "invalid AI profile wrapper: $profile"
  instructions="$(dev_server_assets_dir)/agent-instructions.md"
  [[ -f "$instructions" && ! -L "$instructions" && -s "$instructions" ]] ||
    die "invalid shared AI instructions: $instructions"
  statusline="$(dev_server_assets_dir)/claude/statusline.sh"
  [[ -f "$statusline" && ! -L "$statusline" && -s "$statusline" ]] ||
    die "invalid claude status line script: $statusline"
}

ai_install_dirs() {
  local home account

  home="$(dev_server_home)"
  ensure_directory "$home/bin" 0755 || return 1
  ensure_directory "$home/.local" 0755 || return 1
  ensure_directory "$home/.local/bin" 0755 || return 1
  ensure_directory "$home/.local/share" 0755 || return 1
  for account in .codex .codex-work .codex-work2 .claude .gemini; do
    if [[ -d "$home/$account" && ! -L "$home/$account" ]]; then
      continue
    fi
    ensure_directory "$home/$account" 0700 || return 1
  done
  for account in .claude-work .claude-work2; do
    ensure_directory "$home/$account" 0700 || return 1
  done
}

# The command is the installation interface; upstream owns its target layout.
# Reject scripts before execution so npm launchers and conflicts are not adopted.
ai_native_version() {
  local provider="$1" binary="$2" home output

  [[ -f "$binary" && -x "$binary" ]] || return 1
  python3 - "$binary" <<'PYTHON' || return 1
import sys

with open(sys.argv[1], "rb") as stream:
    magic = stream.read(4)
# ELF and the native Mach-O/fat headers, in either byte order.
if magic not in (b"\x7fELF", b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe",
                 b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe",
                 b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca",
                 b"\xca\xfe\xba\xbf", b"\xbf\xba\xfe\xca"):
    raise SystemExit(1)
PYTHON
  home="$(dev_server_home)"
  case "$provider" in
  codex)
    output="$(env -u CODEX_MANAGED_BY_NPM -u CODEX_MANAGED_BY_BUN \
      -u CODEX_MANAGED_BY_PNPM -u CODEX_MANAGED_BY_VITE_PLUS \
      -u CODEX_MANAGED_PACKAGE_ROOT \
      HOME="$home" CODEX_HOME="$home/.codex" "$binary" --version)" || return 1
    [[ "$output" =~ ^codex-cli\ ([0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?)$ ]] || return 1
    ;;
  claude)
    output="$(env -u CLAUDE_CONFIG_DIR HOME="$home" "$binary" --version)" || return 1
    [[ "$output" =~ ^([0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?)' (Claude Code)'$ ]] || return 1
    ;;
  agy)
    output="$(HOME="$home" "$binary" --version)" || return 1
    [[ "$output" =~ ^([0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?)$ ]] || return 1
    ;;
  *) return 1 ;;
  esac
  printf '%s\n' "${BASH_REMATCH[1]}"
}

ai_run_native_installer() (
  set -euo pipefail

  local provider="$1" home installer url repair
  home="$(dev_server_home)"
  # Managed shells already own path order; keep installers from adding a block.
  export PATH="$home/bin:$home/.local/bin:$PATH"
  case "$provider" in
  codex)
    url=https://chatgpt.com/codex/install.sh
    repair="rerun $url with CODEX_HOME=$home/.codex and CODEX_INSTALL_DIR=$home/.local/bin"
    cd "$home" || die "could not enter codex installation owner home: $home"
    ;;
  claude)
    url=https://claude.ai/install.sh
    repair="rerun $url with HOME=$home and CLAUDE_CONFIG_DIR unset"
    ;;
  *) die "unknown native provider: $provider" ;;
  esac
  require_cmd bash
  require_cmd curl
  installer="$(mktemp "${TMPDIR:-/tmp}/dev-server-$provider-install.XXXXXX")" ||
    die "could not allocate a $provider installer candidate"
  trap 'rm -f -- "$installer"' EXIT
  dev_server_download "$url" "$installer" ||
    die "could not download the official $provider installer"
  [[ -s "$installer" ]] || die "empty $provider installer candidate"
  bash -n "$installer" || die "invalid $provider installer syntax"
  case "$provider" in
  codex)
    env -u CODEX_MANAGED_BY_NPM -u CODEX_MANAGED_BY_BUN \
      -u CODEX_MANAGED_BY_PNPM -u CODEX_MANAGED_BY_VITE_PLUS \
      -u CODEX_MANAGED_PACKAGE_ROOT \
      -u CODEX_INSTALL_DEFER_SELECTION -u CODEX_INSTALL_IF_LATEST \
      -u CODEX_INSTALL_IF_CURRENT \
      HOME="$home" CODEX_HOME="$home/.codex" CODEX_INSTALL_DIR="$home/.local/bin" \
      CODEX_NON_INTERACTIVE=1 CODEX_INSTALL_DAEMON_ONLY=0 bash "$installer" </dev/null ||
      die "$provider native installation failed; partial state may remain; $repair"
    ;;
  claude)
    env -u CLAUDE_CONFIG_DIR HOME="$home" bash "$installer" ||
      die "$provider native installation failed; partial state may remain; $repair"
    ;;
  esac
)

ai_install_codex() {
  local home binary version previous_version=""
  home="$(dev_server_home)"
  binary="$home/.local/bin/codex"
  if [[ -e "$binary" || -L "$binary" ]]; then
    if ! previous_version="$(ai_native_version codex "$binary")"; then
      render_result ACTION 'AI tool codex' "invalid native command at $binary; preserve the conflict and follow docs/gateway-separation-runbook.md#native-ai-maintenance; repair with https://chatgpt.com/codex/install.sh using CODEX_HOME=$home/.codex CODEX_INSTALL_DIR=$home/.local/bin"
      return 2
    fi
  fi
  ai_run_native_installer codex || return $?
  version="$(ai_native_version codex "$binary")" ||
    die "codex native installation is invalid; partial state may remain; rerun https://chatgpt.com/codex/install.sh with CODEX_HOME=$home/.codex CODEX_INSTALL_DIR=$home/.local/bin"
  if [[ -z "$previous_version" ]]; then
    render_result INSTALLED 'AI tool' "codex@$version"
  elif [[ "$version" != "$previous_version" ]]; then
    render_result UPDATED 'AI tool' "codex@$version"
  else
    render_result 'UP TO DATE' 'AI tool' "codex@$version (version unchanged)"
  fi
}

ai_install_claude() {
  local home binary version
  home="$(dev_server_home)"
  binary="$home/.local/bin/claude"
  if [[ -e "$binary" || -L "$binary" ]]; then
    if ai_native_version claude "$binary" >/dev/null; then
      return 0
    fi
    render_result ACTION 'AI tool claude' "invalid native command at $binary; preserve the conflict and follow docs/gateway-separation-runbook.md#native-ai-maintenance; repair with https://claude.ai/install.sh using HOME=$home and CLAUDE_CONFIG_DIR unset"
    return 2
  fi
  ai_run_native_installer claude || return $?
  version="$(ai_native_version claude "$binary")" ||
    die "claude native installation is invalid; partial state may remain; rerun https://claude.ai/install.sh with HOME=$home and CLAUDE_CONFIG_DIR unset"
  render_result INSTALLED 'AI tool' "claude@$version"
}

ai_bootstrap_antigravity() (
  local binary="$1" stage installer candidate

  # The upstream installer also edits shell profiles. Keep that setup in staging.
  stage="$(mktemp -d "$(dirname "$binary")/.agy-install.XXXXXX")" || return 1
  trap 'rm -rf -- "$stage"' EXIT
  installer="$stage/install.sh"
  candidate="$stage/.local/bin/agy"
  dev_server_download https://antigravity.google/cli/install.sh "$installer" || return 1
  [[ -s "$installer" ]] && bash -n "$installer" || return 1
  if ! HOME="$stage" ZDOTDIR="$stage" XDG_CONFIG_HOME="$stage/.config" \
    bash "$installer" </dev/null >"$stage/install.log" 2>&1 ||
    ! ai_native_version agy "$candidate" >/dev/null; then
    cat "$stage/install.log" >&2
    return 1
  fi
  # Publish the checked file without replacing a concurrent installation.
  python3 -c 'import os, sys; os.link(sys.argv[1], sys.argv[2])' "$candidate" "$binary"
)

ai_install_antigravity() {
  local home binary version previous_version=''
  home="$(dev_server_home)"
  binary="$home/.local/bin/agy"
  if [[ -e "$binary" || -L "$binary" ]]; then
    if [[ -L "$binary" ]] || ! previous_version="$(ai_native_version agy "$binary")"; then
      render_result ACTION 'AI tool agy' "unexpected command at $binary; inspect and repair it manually before applying again"
      return 2
    fi
    if ! HOME="$home" "$binary" update </dev/null; then
      render_result ERROR 'AI tool agy' "native update failed; inspect $binary before applying again"
      return 1
    fi
  elif ! ai_bootstrap_antigravity "$binary"; then
    render_result ERROR 'AI tool agy' "official installer failed; inspect $binary before applying again"
    return 1
  fi

  if ! version="$(ai_native_version agy "$binary")"; then
    render_result ERROR 'AI tool agy' "native version verification failed; inspect $binary before applying again"
    return 1
  fi
  if [[ -z "$previous_version" ]]; then
    render_result INSTALLED 'AI tool' "agy@$version"
  elif [[ "$version" != "$previous_version" ]]; then
    render_result UPDATED 'AI tool' "agy@$version"
  else
    render_result 'UP TO DATE' 'AI tool' "agy@$version (version unchanged)"
  fi
}

ai_install_profile_env() {
  local home="$1"
  ensure_directory "$home/.local/share/dev-server" 0755 >/dev/null || return 1
  install_managed_file "$(dev_server_assets_dir)/memory/profile-env.sh" \
    "$home/.local/share/dev-server/memory-profile.sh" 0644 shell.config
}

ai_install_codex_profiles() (
  local home stage command

  home="$(dev_server_home)"
  ai_install_profile_env "$home" || return 1

  stage="$(mktemp -d "$home/bin/.codex-profiles.XXXXXX")" || return 1
  trap 'rm -rf -- "$stage"' EXIT
  python3 - "$home" "$stage" "$(dev_server_assets_dir)/routers/ai-native-launch" >"$stage/wrapper" <<'PY' || return 1
import hashlib
import json
from pathlib import Path
import shlex
import sys

home = sys.argv[1]
stage, forwarder = map(Path, sys.argv[2:])
accounts = {"codex": ".codex", "codex-work": ".codex-work", "codex-work2": ".codex-work2"}
print('#!/usr/bin/env bash\ncase "${0##*/}" in')
print(f'  codex) [[ -n "${{CODEX_HOME:-}}" ]] || CODEX_HOME={shlex.quote(home + "/.codex")}; export CODEX_HOME ;;')
for command, account in accounts.items():
    if command != "codex":
        print(f'  {command}) export CODEX_HOME={shlex.quote(home + "/" + account)} ;;')
print('  *) exit 64 ;;\nesac')
print(f'source {shlex.quote(home + "/.local/share/dev-server/memory-profile.sh")}')
print('case "$CODEX_HOME" in')
for account, root in (("codex-personal", ".codex"), ("codex-work", ".codex-work"), ("codex-work2", ".codex-work2")):
    print(f'  {shlex.quote(home + "/" + root)}) jarvis_memory_profile_env {shlex.quote(home)} {account} ;;')
print(f'  *) jarvis_memory_profile_env {shlex.quote(home)} "" ;;\nesac')
print('unset CODEX_MANAGED_BY_NPM CODEX_MANAGED_BY_BUN CODEX_MANAGED_BY_PNPM '
      'CODEX_MANAGED_BY_VITE_PLUS CODEX_MANAGED_PACKAGE_ROOT')
print(f'source {shlex.quote(home + "/.local/share/dev-server/ai-native-launch")}')
print(f'ai_profile_launch codex {shlex.quote(home + "/.local/bin/codex")} "$@"')

# Pin the generated program and shipped source, never a local replacement.
sys.stdout.flush()
(stage / "route.json").write_text(json.dumps({
    "executable": home + "/.local/bin/codex",
    "forwarder": home + "/.local/share/dev-server/ai-native-launch",
    "wrapperSHA256": hashlib.sha256((stage / "wrapper").read_bytes()).hexdigest(),
    "forwarderSHA256": hashlib.sha256(forwarder.read_bytes()).hexdigest(),
    "accounts": {name: home + "/" + root for name, root in accounts.items()},
}) + "\n")
PY
  for command in codex codex-work codex-work2; do
    install_managed_file "$stage/wrapper" "$home/bin/$command" 0755 shell.config || return 1
  done
  install_managed_file "$stage/route.json" "$home/.local/share/dev-server/codex-resume-route.json" 0644 shell.config
)

ai_install_profiles() {
  local home profile command

  home="$(dev_server_home)"
  profile="$(dev_server_assets_dir)/routers/ai-profile"
  [[ -f "$profile" && ! -L "$profile" ]] ||
    die "missing AI profile wrapper: $profile"
  install_managed_file "$(dev_server_assets_dir)/routers/ai-native-launch" \
    "$home/.local/share/dev-server/ai-native-launch" 0755 shell.config || return 1
  ai_install_codex_profiles || return 1
  install_managed_file "$(dev_server_assets_dir)/routers/agy" \
    "$home/bin/agy" 0755 shell.config || return 1
  install_managed_file "$(dev_server_assets_dir)/routers/agy-observer" \
    "$home/.local/share/dev-server/agy-observer" 0755 shell.config || return 1
  install_managed_file "$(dev_server_assets_dir)/routers/agy-enrollment" \
    "$home/.local/share/dev-server/agy-enrollment" 0755 shell.config || return 1
  install_managed_file "$(dev_server_assets_dir)/routers/agy-research" \
    "$home/.local/share/dev-server/agy-research" 0755 shell.config || return 1
  for command in claude-work claude-work2; do
    install_managed_file "$profile" \
      "$home/bin/$command" 0755 shell.config || return 1
  done
}

# skid's gateway resolves this reader on its service PATH, records the resolved
# path and runs it again until the assignment settles. a parked assignment can
# outlive several pins, so releases stay until the operator removes them after
# draining. only the opted-in mac login is enrolled; elsewhere the shim goes.
ai_install_agy_assignment_reader() {
  local home root shim pin release reader owned=0
  home="$(dev_server_home)"
  root="$home/.local/share/dev-server/agy-assignment-reader"
  shim="$home/bin/provider-runtime-agy-assignment"
  if [[ -L "$shim" && "$(readlink "$shim")" =~ ^"$root"/release-[0-9a-f]{40}/\.venv/bin/provider-runtime-agy-assignment$ ]]; then
    owned=1
  fi
  if [[ "$(uname -s)" != Darwin || ! -f "$home/.config/dev-server/skidbladnir-agy-account" ]]; then
    ((owned)) || return 0
    rm -f -- "$shim" || return 1
    render_result CHANGED agy.assignment-reader "removed $shim; releases remain under $root"
    return 0
  fi
  if [[ -e "$shim" || -L "$shim" ]] && ((!owned)); then
    render_result ACTION agy.assignment-reader "$shim is not dev-server's; inspect and remove it before applying again"
    return 2
  fi
  pin="$(cat "$(dev_server_assets_dir)/skidbladnir/agy-assignment-reader-pin")" || return 1
  [[ "$pin" =~ ^[0-9a-f]{40}$ ]] || die 'invalid agy assignment reader pin'
  release="$root/release-$pin"
  reader="$release/.venv/bin/provider-runtime-agy-assignment"
  # the marker is written last. an unmarked release is a failed stage no shim names.
  if [[ ! -f "$release/.dev-server-installed" ]]; then
    ensure_directory "$home/.local/share/dev-server" 0755 >/dev/null || return 1
    ensure_directory "$root" 0700 >/dev/null || return 1
    if ! (
      [[ ! -e "$release" ]] || rm -rf -- "$release" || exit 1
      trap 'rm -rf -- "$release"' EXIT
      trap 'exit 129' HUP
      trap 'exit 130' INT
      trap 'exit 143' TERM
      git init --quiet "$release" &&
        git -C "$release" fetch --quiet --no-tags --depth=1 \
          https://github.com/NielsdaWheelz/llm-calling.git "$pin" &&
        git -C "$release" checkout --quiet --detach FETCH_HEAD &&
        [[ "$(git -C "$release" rev-parse HEAD)" == "$pin" ]] || exit 1
      # console scripts embed the environment path, so it is final before uv runs.
      UV_PROJECT_ENVIRONMENT="$release/.venv" uv sync --quiet --project "$release" \
        --frozen --no-dev --no-editable --python 3.12 || exit 1
      [[ "$(printf '{}' | "$reader")" == '{"ok":false,"error":{"code":"rejected"}}' ]] || exit 1
      : >"$release/.dev-server-installed" || exit 1
      trap - EXIT
    ); then
      render_result ERROR agy.assignment-reader "could not install provider-runtime $pin; the previous reader is unchanged"
      return 1
    fi
    render_result INSTALLED agy.assignment-reader "provider-runtime $pin"
  fi
  if [[ "$(readlink "$shim")" != "$reader" ]]; then
    dev_server_atomic_symlink "$shim" "$reader" || return 1
    render_result CHANGED agy.assignment-reader "$shim -> provider-runtime $pin"
  fi
}

ai_install_instructions() {
  local instructions
  local instruction_home
  local relative account variable temporary selected

  instruction_home="$(dev_server_home)"
  instructions="$(dev_server_assets_dir)/agent-instructions.md"
  for relative in \
    .codex/AGENTS.md .codex-work/AGENTS.md .codex-work2/AGENTS.md \
    .claude/CLAUDE.md .claude-work/CLAUDE.md .claude-work2/CLAUDE.md .gemini/AGENTS.md; do
    account="${relative%%/*}"
    account="${account#.}"
    case "$account" in
    codex | claude) account="$account-personal" ;;
    gemini)
      account=antigravity-personal
      # A later common-rules revision may replace only bytes we last installed.
      ensure_directory "$instruction_home/.local/share/dev-server" 0755 >/dev/null || return 1
      if [[ ! -d "$instruction_home/.gemini" || -L "$instruction_home/.gemini" ]]; then
        ensure_directory "$instruction_home/.gemini" 0700 >/dev/null || return 1
      fi
      local receipt="$instruction_home/.local/share/dev-server/agy-rules.sha256"
      if [[ -L "$instruction_home/$relative" ]]; then
        render_result ACTION ai.instructions "existing agy rules are a symlink at $instruction_home/$relative"
        return 1
      fi
      if [[ -e "$instruction_home/$relative" ]] &&
        ! cmp -s "$instructions" "$instruction_home/$relative" &&
        { [[ ! -f "$receipt" ]] || [[ "$(dev_server_sha256 "$instruction_home/$relative")" != "$(cat "$receipt")" ]]; }; then
        render_result ACTION ai.instructions "existing agy rules differ at $instruction_home/$relative"
        return 1
      fi
      ;;
    esac
    variable="JARVIS_MEMORY_$(printf '%s' "$account" | tr '[:lower:]-' '[:upper:]_')_BEARER"
    selected="$instructions"
    temporary=''
    if [[ -f "$instruction_home/.config/jarvis-memory/clients.env" ]] &&
      grep -q "^export $variable=" "$instruction_home/.config/jarvis-memory/clients.env"; then
      temporary="$(mktemp "$(dirname "$instruction_home/$relative")/.memory-instruction.XXXXXX")" || return 1
      cat "$instructions" >"$temporary" || return 1
      printf '\n%s\n' 'shared memory is available throughout the session, across agents and projects.' >>"$temporary" || return 1
      cat "$(dev_server_assets_dir)/memory/instruction.md" >>"$temporary" || return 1
      selected="$temporary"
    fi
    if ! install_managed_file "$selected" \
      "$instruction_home/$relative" 0600 ai.instructions; then
      [[ -z "$temporary" ]] || rm -f -- "$temporary"
      return 1
    fi
    [[ -z "$temporary" ]] || rm -f -- "$temporary"
    if [[ "$account" == antigravity-personal ]]; then
      temporary="$(mktemp "$instruction_home/.local/share/dev-server/.agy-rules.XXXXXX")" || return 1
      if ! dev_server_sha256 "$instruction_home/$relative" >"$temporary" ||
        ! install_managed_file "$temporary" "$receipt" 0600 ai.instructions; then
        rm -f -- "$temporary"
        return 1
      fi
      rm -f -- "$temporary" || return 1
    fi
  done
}

# Install the status line while preserving user settings and update policy.
# A missing or empty file starts from {}.
ai_claude_settings() {
  require_cmd python3
  python3 - "$1" "$2" <<'PY'
import json
import os
import shlex
import stat
import sys

settings, script = sys.argv[1:]

def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON key: {key}")
        value[key] = item
    return value

def reject_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")

try:
    metadata = os.lstat(settings)
except FileNotFoundError:
    value = {}
else:
    if not stat.S_ISREG(metadata.st_mode):
        raise SystemExit(f"claude settings file is invalid: {settings}")
    if metadata.st_size > 1024 * 1024:
        raise SystemExit(f"claude settings file is too large: {settings}")
    if metadata.st_size:
        with open(settings, "r", encoding="utf-8") as stream:
            value = json.load(stream, object_pairs_hook=unique_object,
                              parse_constant=reject_constant)
    else:
        value = {}
if not isinstance(value, dict):
    raise SystemExit(f"claude settings must be an object: {settings}")
value["statusLine"] = {"type": "command", "command": shlex.quote(script)}
value["cleanupPeriodDays"] = 36500
json.dump(value, sys.stdout, indent=2, ensure_ascii=False)
sys.stdout.write("\n")
PY
}

ai_install_claude_settings() {
  local home script settings temporary account

  home="$(dev_server_home)"
  script="$home/bin/claude-statusline"
  install_managed_file "$(dev_server_assets_dir)/claude/statusline.sh" \
    "$script" 0755 claude.settings || return 1
  for account in .claude .claude-work .claude-work2; do
    settings="$home/$account/settings.json"
    temporary="$(mktemp "$home/$account/.settings.json.XXXXXX")" || return 1
    if ! ai_claude_settings "$settings" "$script" >"$temporary"; then
      rm -f -- "$temporary"
      return 1
    fi
    if ! install_managed_file "$temporary" "$settings" 0644 claude.settings; then
      rm -f -- "$temporary"
      return 1
    fi
    rm -f -- "$temporary" || return 1
  done
}

# Project only the supported result fields; never relay native account reports.
# Released rust-v0.166.0 app-server-daemon/src/lib.rs owns these camelCase fields.
ai_codex_daemon_result() {
  python3 -c '
import json
import re
import sys

version_pattern = r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?"

def valid_version(value):
    return isinstance(value, str) and re.fullmatch(version_pattern, value)

def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate field")
        value[key] = item
    return value

try:
    value = json.load(sys.stdin, object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise ValueError("expected object")
    operation = sys.argv[1]
    status = value.get("status")
    if operation == "start":
        if status not in ("started", "alreadyRunning"):
            raise ValueError("unknown start outcome")
        print(status)
    elif operation == "update":
        if status not in ("updated", "noUpdate", "unsupported"):
            raise ValueError("unknown update outcome")
        if status == "unsupported":
            print(status)
            raise SystemExit(0)
        installed = value.get("installedVersion")
        if not valid_version(installed) or value.get("runningVersion") != installed:
            raise ValueError("updated daemon unavailable")
        print(status, installed)
    elif operation == "version":
        version = value.get("appServerVersion")
        if status != "running" or not valid_version(version):
            raise ValueError("running version unavailable")
        print(version)
    else:
        raise ValueError("unknown operation")
except (ValueError, TypeError):
    raise SystemExit(2)
' "$1"
}

# Optional leading command (systemd-run) encloses the wrapper and its children.
ai_codex_daemon_native() {
  local home="$1" command="$2" operation="$3"
  shift 3
  case "$command" in codex | codex-work | codex-work2) ;; *) return 64 ;; esac
  HOME="$home" CODEX_HOME="$home/.$command" "$@" "$home/bin/$command" app-server daemon "$operation" </dev/null 2>/dev/null 9>&-
}

# Start/reuse first also bootstraps a missing native package. The updater owns
# activation and leaves an already-current daemon running; never force restart.
ai_maintain_codex_daemons() {
  (($# <= 1)) || return 64
  local versions="${1:-}" home command operation output result native_status status=0
  local start_status update_status installed_version running_version observation
  local -a arguments

  home="$(dev_server_home)"
  for command in codex codex-work codex-work2; do
    if ((status != 0)); then
      render_result ACTION "AI daemon $command" 'not attempted after an earlier account did not complete'
      continue
    fi
    if [[ ! -x "$home/bin/$command" ]] || ! command -v python3 >/dev/null 2>&1; then
      render_result ERROR "AI daemon $command" 'not attempted; install the account wrapper and python3 before maintenance'
      status=1
      continue
    fi
    start_status='' update_status='' installed_version='' running_version=''
    for operation in start update version; do
      # --yes requires --from-cli; the public-stable update is noninteractive.
      arguments=("$home" "$command" "$operation")
      if [[ -n "$versions" && "$operation" != version ]]; then
        arguments+=(systemd-run --user --scope --quiet --)
      fi
      if output="$(ai_codex_daemon_native "${arguments[@]}")"; then
        :
      else
        native_status=$?
        render_result ACTION "AI daemon $command" "native $operation failed (exit $native_status); changes may have applied; inspect with $command app-server daemon version before retrying"
        status=2
        break
      fi
      if ! result="$(printf '%s' "$output" | ai_codex_daemon_result "$operation")"; then
        render_result ACTION "AI daemon $command" "native $operation outcome unavailable; changes may have applied; inspect with $command app-server daemon version before retrying"
        status=2
        break
      fi
      case "$operation" in
      start) start_status="$result" ;;
      update)
        read -r update_status installed_version <<<"$result"
        if [[ "$update_status" == unsupported ]]; then
          render_result ACTION "AI daemon $command" 'native update unsupported; inspect the account installation with upstream codex commands before retrying'
          status=2
          break
        fi
        ;;
      version)
        running_version="$result"
        if [[ "$running_version" != "$installed_version" ]]; then
          render_result ACTION "AI daemon $command" "native package $installed_version selected but running $running_version observed; inspect the account daemon before retrying"
          status=2
          break
        fi
        ;;
      esac
    done
    ((status == 0)) || continue
    observation="running $running_version verified"
    if [[ -n "$versions" ]]; then
      if ! printf '%s\t%s\n' "$command" "$installed_version" >>"$versions"; then
        render_result ACTION "AI daemon $command" 'could not record selected version for observation after activation'
        status=2
        continue
      fi
      observation="selected $installed_version"
    fi
    if [[ "$update_status" == updated ]]; then
      render_result UPDATED "AI daemon $command" "native package updated; $observation"
    elif [[ "$start_status" == started ]]; then
      render_result STARTED "AI daemon $command" "native package current; $observation"
    else
      render_result 'UP TO DATE' "AI daemon $command" "native package current; $observation"
    fi
  done
  return "$status"
}

ai_install() {
  (($# >= 1 && $# <= 2)) || die 'ai_install needs the target and an optional agy account input'
  local target="$1" account="${2:-}" home footers row enrolled footer_status=0
  ai_validate_inputs
  ai_install_dirs || return 1
  if [[ -n "$account" ]]; then
    home="$(dev_server_home)"
    if ! enrolled="$(HOME="$home" "$(dev_server_assets_dir)/routers/agy-enrollment" apply "$target" <"$account" 2>&1)"; then
      render_result ERROR agy.enrollment "$enrolled"
      return 1
    fi
    if [[ "$enrolled" == changed ]]; then
      render_result CHANGED agy.enrollment 'installed the local subscriber and managed settings'
      render_result ACTION agy.login 'verify the stock personal agy login locally, and sign in there if prompted'
    fi
  fi
  ai_install_claude_settings || return 1
  ai_install_codex || return $?
  footers="$(python3 "$(dev_server_assets_dir)/../lib/codex-statusline.py" "$(dev_server_home)")" || footer_status=$?
  while IFS= read -r row; do
    [[ -z "$row" ]] || render_result "${row%%  *}" "${row#*  }"
  done <<<"$footers"
  ((footer_status == 0)) || return "$footer_status"
  ai_install_claude || return $?
  ai_install_profiles || return 1
  ai_install_instructions || return 1
  ai_install_antigravity || return $?
  ai_install_agy_assignment_reader
}
