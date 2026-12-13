#!/usr/bin/env bash

tmux_verify_pin() {
  local binary="${1:?tmux binary required}" observed
  observed="$("$binary" -V)" || die "could not read tmux version: $binary"
  [[ "$observed" == 'tmux 3.8-skid6' ]] || die "expected tmux 3.8-skid6 at $binary"
}

tmux_bootstrap_macos_if_absent() {
  [[ "$1" == macos ]] || return 0
  command -v tmux >/dev/null 2>&1 && return 0
  local home bin binary
  home="$(dev_server_home)"
  bin="$home/.local/bin"
  binary="$bin/tmux"
  if [[ ! -e "$binary" && ! -L "$binary" ]]; then
    mkdir -p "$home/.local" || return 1
    ensure_directory "$bin" 0755 || return 1
    (
      local stage
      stage="$(mktemp -d "$bin/.tmux-bootstrap.XXXXXX")" || return 1
      trap 'rm -rf -- "$stage"' EXIT
      trap 'exit 129' HUP
      trap 'exit 130' INT
      trap 'exit 143' TERM
      tmux_build_pinned "$stage/tmux" >"$stage/build.log" 2>&1 || {
        cat "$stage/build.log" >&2
        return 1
      }
      python3 - "$stage/tmux" "$binary" <<'PY'
import os
import sys

try:
    os.link(sys.argv[1], sys.argv[2])
except FileExistsError:
    raise SystemExit("tmux appeared during bootstrap; rerun apply to verify its pin")
except OSError as error:
    raise SystemExit(f"could not publish pinned tmux: {error.strerror}")
PY
    ) || return 1
    render_result INSTALLED tmux 3.8-skid6
  fi
  if [[ ":$PATH:" != *":$bin:"* ]]; then
    export PATH="$bin:$PATH"
  fi
}

# Build without changing the current client or server. The quiet-window
# operator publishes the verified artifact only after every host drains.
tmux_build_pinned() (
  (($# == 1)) || die 'tmux_build_pinned needs an output path'
  local target="$1" build_dir assets checksum
  local -a configure=(--enable-utf8proc)
  [[ "$target" == /* && ! -e "$target" && ! -L "$target" ]] || die 'tmux staging needs a new absolute output path'
  assets="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
  checksum="$(cat "$assets/tmux-3.8-skid6.patch.sha256")" || die 'tmux patch checksum is missing'
  [[ "$checksum" =~ ^[a-f0-9]{64}$ ]] || die 'invalid tmux patch checksum'
  [[ "$(dev_server_sha256 "$assets/tmux-3.8-skid6.patch")" == "$checksum" ]] || die 'tmux patch digest mismatch'
  require_cmd curl tar git autoreconf make cc pkg-config
  build_dir="$(mktemp -d "${TMPDIR:-/tmp}/dev-server-tmux.XXXXXX")" || die 'could not create tmux build directory'
  trap 'rm -rf -- "$build_dir"' EXIT
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM
  dev_server_download \
    'https://github.com/tmux/tmux/releases/download/3.8/tmux-3.8.tar.gz' \
    "$build_dir/tmux.tar.gz" || die 'could not download pinned tmux'
  [[ "$(dev_server_sha256 "$build_dir/tmux.tar.gz")" == 'e79c699c7e949dccd0a4a125e17b8d1261e311b16979dbc8eb34542f3966d82e' ]] ||
    die 'tmux source digest mismatch'
  tar -xzf "$build_dir/tmux.tar.gz" -C "$build_dir" || die 'could not extract pinned tmux'
  cd "$build_dir/tmux-3.8" || die 'tmux source directory is missing'
  git apply --whitespace=error "$assets/tmux-3.8-skid6.patch" || die 'could not apply pane-client patch'
  autoreconf -fi || die 'could not regenerate tmux configuration'
  if [[ "$(uname -s)" == Darwin ]]; then
    local prefix flags dir
    prefix="$(brew --prefix)" || return 1
    flags=''
    for dir in libevent ncurses utf8proc jemalloc; do
      flags="${flags:+$flags:}$prefix/opt/$dir/lib/pkgconfig"
    done
    export PKG_CONFIG_PATH="$flags${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
    configure=(--enable-utf8proc --enable-jemalloc)
  fi
  ./configure "${configure[@]}" || die 'could not configure pinned tmux'
  make -j2 || die 'could not build pinned tmux'
  tmux_verify_pin "$build_dir/tmux-3.8/tmux" || return 1
  install_managed_file "$build_dir/tmux-3.8/tmux" "$target" 0755 tmux.binary
)

# 0: live, including zero sessions; 1: absent; 2: observation failed.
tmux_server_present() {
  local observation status
  local LC_ALL=C

  if observation="$(tmux -N display-message -p '#{pid}' 2>&1)"; then
    [[ "$observation" =~ ^[1-9][0-9]*$ ]] || return 2
    return 0
  else
    status=$?
  fi
  if ((status == 1)); then
    case "$observation" in
    'no server running on '* | 'error connecting to '*' (No such file or directory)') return 1 ;;
    esac
  fi
  return 2
}

tmux_report_binary_activation() {
  local client_version server_version status
  local LC_ALL=C

  client_version="$(tmux -V 2>/dev/null)" ||
    die "could not resolve installed tmux version"
  [[ "$client_version" =~ ^tmux\ [!-~]{1,60}$ ]] ||
    die "installed tmux version is invalid"
  if tmux_server_present; then
    server_version="$(tmux -N display-message -p '#{version}' 2>/dev/null)" || {
      render_result DEFERRED tmux \
        "running server version unavailable; inspect it before maintenance"
      return 0
    }
    if [[ "$server_version" != "${client_version#tmux }" ]]; then
      render_result DEFERRED tmux \
        "running sessions use the prior server. wait for existing terminals and activate during a quiet window."
    fi
    return 0
  else
    status=$?
  fi
  if ((status != 1)); then
    render_result DEFERRED tmux \
      "server state unavailable; inspect it before maintenance"
    return 0
  fi
}

tmux_reload_if_changed() {
  local home desired_sha observed_sha status retired

  command -v tmux >/dev/null 2>&1 || return 0
  if tmux_server_present; then
    status=0
  else
    status=$?
  fi
  ((status == 0)) || {
    ((status == 1)) && return 0
    die 'could not observe tmux server state'
  }

  home="$(dev_server_home)"
  desired_sha="$(dev_server_sha256 "$home/.tmux.conf")" || return 1
  observed_sha="$(tmux -N show-options -gqv @dev-server-config-sha)" ||
    die 'could not observe the running tmux config identity'
  if [[ -n "$observed_sha" ]]; then
    [[ "$observed_sha" =~ ^[0-9a-f]{64}$ ]] ||
      die 'running tmux config identity is invalid'
  fi

  # Stop delayed legacy restores before removing their entry points. Admit only
  # complete native commands naming exact owned aliases or immutable generations.
  retired="$(
    python3 - "$home" <<'PY'
import re
import shlex
import subprocess
import sys

home = re.escape(sys.argv[1])
resurrect = re.compile(home + r"/(?:\.tmux/plugins/tmux-resurrect|\.local/share/dev-server/git-plugins/tmux-resurrect/[0-9a-f]{40})/scripts/(?:save|restore)\.sh")
tpm = re.compile(home + r"/(?:\.tmux/plugins/tpm|\.local/share/dev-server/git-plugins/tpm/[0-9a-f]{40})/bindings/(?:install|update|clean)_plugins")
changed = 0
for option in ("@resurrect-save-script-path", "@resurrect-restore-script-path"):
    value = subprocess.check_output(["tmux", "-N", "show-options", "-gqv", option], text=True).removesuffix("\n")
    if resurrect.fullmatch(value):
        subprocess.run(["tmux", "-N", "set-option", "-gqu", option], check=True)
        changed += 1
if subprocess.check_output(["tmux", "-N", "show-options", "-gq", "@continuum-restore"], text=True):
    subprocess.run(["tmux", "-N", "set-option", "-gqu", "@continuum-restore"], check=True)
    changed += 1
bindings = subprocess.check_output(["tmux", "-N", "list-keys"], text=True)
for line in bindings.splitlines():
    argv = shlex.split(line)
    if argv[:2] == ["bind-key", "-r"]:
        del argv[1]
    if len(argv) < 6 or argv[:2] != ["bind-key", "-T"]:
        continue
    command = argv[4:]
    if command[:2] == ["run-shell", "-b"]:
        del command[1]
    if (len(command) == 2 and command[0] == "run-shell" and
            (resurrect.fullmatch(command[1]) or tpm.fullmatch(command[1]))):
        subprocess.run(["tmux", "-N", "unbind-key", "-T", argv[2], argv[3]], check=True)
        changed += 1
print(changed)
PY
  )" || die 'could not retire owned tmux plugin controls'
  if [[ "$observed_sha" == "$desired_sha" ]]; then
    ((retired == 0)) || render_result CHANGED tmux 'retired plugin controls'
    return 0
  fi
  tmux -N source-file "$home/.tmux.conf" ||
    die 'could not reload tmux configuration'
  tmux -N set-option -gq @dev-server-config-sha "$desired_sha" ||
    die 'could not record the running tmux config identity'
  render_result RELOADED tmux
}
