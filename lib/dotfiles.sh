#!/usr/bin/env bash

dotfiles_asset() {
  printf '%s/dotfiles/%s\n' "$(dev_server_assets_dir)" "$1"
}

dotfiles_validate_declared_inputs() {
  local asset
  local -a assets=(
    gitconfig
    gitignore_global
    p10k.zsh
    tmux.conf
    zsh_helpers
    zshenv
    zshrc
  )

  for asset in "${assets[@]}"; do
    asset="$(dotfiles_asset "$asset")"
    [[ -f "$asset" && ! -L "$asset" ]] || die "invalid dotfile asset: $asset"
  done
}

dotfiles_install_dirs() {
  local platform="$1" home

  home="$(dev_server_home)"
  ensure_directory "$home/bin" 0755 || return 1
  ensure_directory "$home/.local" 0755 || return 1
  ensure_directory "$home/.local/bin" 0755 || return 1
  ensure_directory "$home/.local/share" 0755 || return 1
  ensure_directory "$home/.local/share/dev-server" 0755 || return 1
  ensure_directory "$home/.local/share/dev-server/git-plugins" 0755 || return 1
  ensure_directory "$home/.config" 0755 || return 1
  ensure_directory "$home/.ssh" 0700 || return 1
  ensure_directory "$home/.zsh" 0755 || return 1
  ensure_directory "$home/.tmux" 0755 || return 1
  ensure_directory "$home/.tmux/plugins" 0755 || return 1
  if [[ "$platform" == arch ]]; then
    ensure_directory "$home/src" 0755 || return 1
    ensure_directory "$home/src/work" 0755 || return 1
    ensure_directory "$home/src/personal" 0755 || return 1
    ensure_directory "$home/.ai-images" 0755 || return 1
  fi
}

dotfiles_install_zshrc() {
  local home="$1" candidate status
  candidate="$(mktemp "${TMPDIR:-/tmp}/dev-server-zshrc.XXXXXX")" || return 1
  if ! python3 - "$(dotfiles_asset zshrc)" "$home/.zshrc" >"$candidate" <<'PY'; then
import pathlib
import sys

template = pathlib.Path(sys.argv[1]).read_bytes()
path = pathlib.Path(sys.argv[2])
old = path.read_bytes() if path.exists() else b""
kept = {}
for name, first in (("zsh prompt", True), ("shell", False)):
    begin = ("# >>> skidbladnir managed " + name + " >>>").encode()
    end = ("# <<< skidbladnir managed " + name + " <<<").encode()
    if begin not in old and end not in old:
        kept[name] = b""
        continue
    start = b"\n" + begin + b"\n"
    stop = end + b"\n"
    if old.count(begin) != 1 or old.count(end) != 1 or start not in old or stop not in old:
        raise SystemExit("skid shell block is incomplete or duplicated")
    left = old.index(start)
    right = old.index(stop) + len(stop)
    if right <= left or (left != 0 if first else right != len(old)):
        raise SystemExit("skid shell block is outside its startup boundary")
    kept[name] = old[left:right]
if len(kept["zsh prompt"]) + len(kept["shell"]) > len(old):
    raise SystemExit("skid shell blocks overlap")
sys.stdout.buffer.write(kept["zsh prompt"] + template + kept["shell"])
PY
    rm -f -- "$candidate"
    return 1
  fi
  if install_managed_file "$candidate" "$home/.zshrc" 0644 shell.config; then
    status=0
  else
    status=$?
  fi
  rm -f -- "$candidate" || return 1
  return "$status"
}

dotfiles_stage_ssh_fleet() {
  (($# == 2)) || die 'dotfiles_stage_ssh_fleet needs target and stage directory'
  local target="$1" stage="$2" source expected actual bytes

  source="$(dev_server_home)/.config/fleet-security/$target/ssh-fleet.conf"
  if [[ ! -e "$source" && ! -L "$source" ]]; then
    return 0
  fi
  [[ -f "$source" && ! -L "$source" && -s "$source" ]] ||
    die "invalid private fleet ssh config: $source"
  bytes="$(LC_ALL=C wc -c <"$source")" || return 1
  ((bytes <= 65536)) || die "private fleet ssh config is too large: $source"
  expected="$(dev_server_declared_snapshot "$(dirname "$source")" ssh-fleet.conf)" || return 1
  cp -p "$source" "$stage/ssh-fleet.conf" || return 1
  actual="$(dev_server_declared_snapshot "$stage" ssh-fleet.conf)" || return 1
  [[ "$expected" == "$actual" ]] || die 'private fleet ssh config changed while staging; rerun'
}

dotfiles_install_ssh_fleet() {
  local home source config candidate status

  source="$(dev_server_assets_dir)/security/ssh-fleet.conf"
  if [[ ! -e "$source" && ! -L "$source" ]]; then
    return 0
  fi
  [[ -f "$source" && ! -L "$source" && -s "$source" ]] ||
    die "invalid staged fleet ssh config: $source"
  require_cmd ssh
  grep -Eq '^[[:space:]]*Host[[:space:]]+[^[:space:]]' "$source" ||
    die "staged fleet ssh config has no Host stanzas: $source"
  ssh -G -F "$source" localhost </dev/null >/dev/null 2>&1 ||
    die "invalid OpenSSH syntax in fleet ssh config: $source"

  home="$(dev_server_home)"
  config="$home/.ssh/config"
  if [[ -L "$config" || ( -e "$config" && ! -f "$config" ) ]]; then
    die "ssh config must be a regular file or absent: $config"
  fi
  candidate="$(mktemp "${TMPDIR:-/tmp}/dev-server-ssh-config.XXXXXX")" || return 1
  if ! python3 - "$home" "$config" >"$candidate" <<'PY'; then
import pathlib
import re
import shlex
import sys

home, config_path = sys.argv[1], pathlib.Path(sys.argv[2])
if re.search(r'[\n\r"]', home):
    raise SystemExit("home directory contains unsupported characters")
existing = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
include_target = f"{home}/.ssh/config.d/*"
accepted = {"config.d/*", "~/.ssh/config.d/*", include_target}
has_include = False
for raw_line in existing.splitlines():
    stripped = raw_line.strip()
    if not stripped or stripped.startswith("#"):
        continue
    match = re.match(r"^([A-Za-z]+)(?:[ \t]+|[ \t]*=[ \t]*)(.*)$", stripped)
    if not match:
        continue
    keyword = match.group(1).lower()
    if keyword in ("host", "match"):
        break
    if keyword == "include":
        try:
            tokens = shlex.split(match.group(2))
        except ValueError:
            tokens = match.group(2).split()
        if any(token in accepted for token in tokens):
            has_include = True
            break
if has_include:
    sys.stdout.write(existing)
else:
    quoted = f'"{include_target}"' if any(ch.isspace() for ch in include_target) else include_target
    header = f"# Managed host includes\nInclude {quoted}\n"
    if existing:
        if existing.startswith("\n"):
            sys.stdout.write(header + existing)
        else:
            sys.stdout.write(header + "\n" + existing)
    else:
        sys.stdout.write(header)
PY
    rm -f -- "$candidate"
    return 1
  fi
  if ! ssh -G -F "$candidate" localhost </dev/null >/dev/null 2>&1; then
    rm -f -- "$candidate"
    die "resulting ssh config failed OpenSSH validation: $config"
  fi

  if ! ensure_directory "$home/.ssh" 0700 ||
    ! ensure_directory "$home/.ssh/config.d" 0700 ||
    ! install_managed_file "$source" "$home/.ssh/config.d/00-fleet" 0600 ssh.fleet; then
    rm -f -- "$candidate"
    return 1
  fi
  if install_managed_file "$candidate" "$config" 0600 ssh.config; then
    status=0
  else
    status=$?
  fi
  rm -f -- "$candidate" || return 1
  ((status == 0)) || return "$status"
  ssh -G -F "$config" localhost </dev/null >/dev/null 2>&1 ||
    die "installed ssh config failed OpenSSH validation: $config"
}

dotfiles_install_files() {
  local home
  local status

  home="$(dev_server_home)"
  install_managed_file "$(dotfiles_asset zshenv)" \
    "$home/.zshenv" 0644 shell.config || return 1
  dotfiles_install_zshrc "$home" || return 1
  install_managed_file "$(dotfiles_asset zsh_helpers)" \
    "$home/.zsh_helpers" 0644 shell.config || return 1
  install_managed_file "$(dotfiles_asset p10k.zsh)" \
    "$home/.p10k.zsh" 0644 shell.config || return 1
  install_managed_file "$(dotfiles_asset tmux.conf)" \
    "$home/.tmux.conf" 0644 tmux.config || return 1
  install_managed_file "$(dotfiles_asset gitignore_global)" \
    "$home/.gitignore_global" 0644 shell.config || return 1

  atomic_install_file "$(dotfiles_asset gitconfig)" \
    "$home/.gitconfig" 0644 || return 1
  # Published by the shared atomic installer.
  # shellcheck disable=SC2154
  status="$dev_server_install_status"
  case "$status" in
  INSTALLED | UPDATED) render_result "$status" "$home/.gitconfig" ;;
  UP\ TO\ DATE) ;;
  *) die "invalid install result for $home/.gitconfig: $status" ;;
  esac
}

dotfiles_git_repo_exact() {
  local url="$1"
  local commit="$2"
  local repo="$3"
  local worktree

  [[ -d "$repo" && ! -L "$repo" && -d "$repo/.git" && ! -L "$repo/.git" ]] ||
    return 1
  [[ "$(git -C "$repo" remote get-url origin 2>/dev/null)" == "$url" ]] ||
    return 1
  [[ "$(git -C "$repo" rev-parse --verify HEAD 2>/dev/null)" == "$commit" ]] ||
    return 1
  worktree="$(git -C "$repo" status --porcelain --untracked-files=all 2>/dev/null)" ||
    return 1
  [[ -z "$worktree" ]]
}

dotfiles_prepare_git_generation() (
  local url="$1"
  local commit="$2"
  local generation="$3"
  local stage=''

  cleanup_git_stage() {
    [[ -z "$stage" ]] || rm -Rf -- "$stage"
  }
  trap cleanup_git_stage EXIT
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM

  stage="$(mktemp -d "$(dirname "$generation")/.git-stage.XXXXXX")" || return 1
  git init --quiet "$stage" || return 1
  git -C "$stage" remote add origin "$url" || return 1
  git -C "$stage" fetch --quiet --depth=1 origin "$commit" || return 1
  git -C "$stage" checkout --quiet --detach FETCH_HEAD || return 1
  dotfiles_git_repo_exact "$url" "$commit" "$stage" || return 1
  mv "$stage" "$generation" || return 1
  stage=''
)

dotfiles_atomic_symlink() (
  local target="$1"
  local link="$2"
  local temporary=''

  cleanup_link_stage() {
    [[ -z "$temporary" ]] || rm -f -- "$temporary"
  }
  trap cleanup_link_stage EXIT
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM

  temporary="$(mktemp "$(dirname "$link")/.$(basename "$link").link.XXXXXX")" ||
    return 1
  rm -f -- "$temporary" || return 1
  ln -s "$target" "$temporary" || return 1
  python3 - "$temporary" "$link" <<'PY' || return 1
import os
import sys

os.replace(sys.argv[1], sys.argv[2])
PY
  temporary=''
  [[ -L "$link" && "$(readlink "$link")" == "$target" ]]
)

dotfiles_prune_git_generations() {
  local url="$1"
  local desired="$2"
  local root="$3"
  local path commit

  while IFS= read -r -d '' path; do
    [[ "$path" == "$desired" ]] && continue
    commit="$(basename "$path")"
    [[ "$commit" =~ ^[0-9a-f]{40}$ ]] ||
      die "unowned Git plugin generation remains: $path"
    dotfiles_git_repo_exact "$url" "$commit" "$path" ||
      die "invalid Git plugin generation remains: $path"
    rm -Rf -- "$path" || die "could not prune Git plugin generation: $path"
  done < <(find "$root" -mindepth 1 -maxdepth 1 -print0)
}

dotfiles_cleanup_git_stages() {
  local root="$1"
  local path

  while IFS= read -r -d '' path; do
    [[ -d "$path" && ! -L "$path" ]] ||
      die "invalid interrupted Git plugin stage: $path"
    rm -Rf -- "$path" || die "could not remove interrupted Git plugin stage: $path"
  done < <(find "$root" -mindepth 1 -maxdepth 1 \
    -name '.git-stage.??????' -print0)
}

dotfiles_install_git_repo() {
  local url="$1"
  local commit="$2"
  local dest="$3"
  local generation plugin_root slug status head existing_target

  [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || die "invalid Git plugin commit: $commit"
  slug="$(basename "$dest")"
  [[ "$slug" =~ ^[A-Za-z0-9._-]+$ ]] || die "invalid Git plugin name: $slug"
  plugin_root="$(dev_server_home)/.local/share/dev-server/git-plugins/$slug"
  ensure_directory "$plugin_root" 0755 >/dev/null || return 1
  dotfiles_cleanup_git_stages "$plugin_root"
  generation="$plugin_root/$commit"

  if [[ -e "$dest" && ! -d "$dest" && ! -L "$dest" ]]; then
    die "Git plugin path is not a regular directory: $dest"
  fi
  if [[ -L "$dest" ]]; then
    existing_target="$(readlink "$dest")"
    case "$existing_target" in
    "$plugin_root"/[0-9a-f][0-9a-f]*) ;;
    *) die "Git plugin link is outside its managed generations: $dest" ;;
    esac
    head="$(basename "$existing_target")"
    [[ "$head" =~ ^[0-9a-f]{40}$ ]] || die "Git plugin link is invalid: $dest"
    dotfiles_git_repo_exact "$url" "$head" "$existing_target" ||
      die "Git plugin link target is invalid: $dest"
    if [[ "$head" == "$commit" ]]; then
      dotfiles_prune_git_generations "$url" "$generation" "$plugin_root"
      return 0
    fi
    status=UPDATED
  elif [[ -e "$dest" ]]; then
    die "unmanaged Git plugin at $dest; move it aside after preserving local changes, then rerun apply"
  else
    status=INSTALLED
  fi

  if [[ -e "$generation" || -L "$generation" ]]; then
    dotfiles_git_repo_exact "$url" "$commit" "$generation" ||
      die "immutable Git plugin generation is invalid: $generation"
  else
    dotfiles_prepare_git_generation "$url" "$commit" "$generation" ||
      die "could not prepare the declared Git plugin commit: $dest"
  fi
  dotfiles_atomic_symlink "$generation" "$dest" ||
    die "could not activate the declared Git plugin generation: $dest"
  dotfiles_prune_git_generations "$url" "$generation" "$plugin_root"
  render_result "$status" "Git plugin" "$(basename "$dest")@$commit"
}

dotfiles_install_shell_repos() {
  local home

  home="$(dev_server_home)"
  dotfiles_install_git_repo \
    https://github.com/Aloxaf/fzf-tab \
    24105b15714bfec37989ed5c5b6e60f572253019 \
    "$home/.zsh/fzf-tab" || return 1
  dotfiles_install_git_repo \
    https://github.com/romkatv/powerlevel10k.git \
    3308262dfbd743b6e1d3956a2b5572f7a049d692 \
    "$home/.zsh/powerlevel10k" || return 1
}

dotfiles_retire_tmux_plugins() {
  local home plugin root link target

  home="$(dev_server_home)"
  for plugin in tmux-resurrect tmux-continuum; do
    root="$home/.local/share/dev-server/git-plugins/$plugin"
    link="$home/.tmux/plugins/$plugin"
    [[ -L "$link" ]] || continue
    target="$(readlink "$link")" || return 1
    if [[ "$target" == "$root/${target##*/}" && "${target##*/}" =~ ^[0-9a-f]{40}$ ]]; then
      rm -- "$link" || return 1
      render_result CHANGED 'tmux plugins' "retired $plugin"
    fi
  done
}

dotfiles_retire_tpm() {
  local home root link target changed=0

  home="$(dev_server_home)"
  root="$home/.local/share/dev-server/git-plugins/tpm"
  link="$home/.tmux/plugins/tpm"
  if [[ -L "$link" ]]; then
    target="$(readlink "$link")" || return 1
    if [[ "$target" == "$root/${target##*/}" && "${target##*/}" =~ ^[0-9a-f]{40}$ ]]; then
      rm -- "$link" || return 1
      changed=1
    fi
  fi
  if [[ -d "$root" && ! -L "$root" ]]; then
    dotfiles_cleanup_git_stages "$root" || return 1
    dotfiles_prune_git_generations https://github.com/tmux-plugins/tpm '' "$root" || return 1
    rmdir "$root" || return 1
    changed=1
  fi
  ((changed == 0)) || render_result CHANGED 'tmux plugins' 'retired tpm'
}

dotfiles_install() {
  tmux_report_binary_activation
  dotfiles_validate_declared_inputs
  require_cmd find git python3
  dotfiles_install_dirs "$1" || return 1
  dotfiles_install_files || return 1
  dotfiles_install_ssh_fleet || return 1
  tmux_reload_if_changed || return 1
  dotfiles_retire_tmux_plugins || return 1
  dotfiles_retire_tpm || return 1
  dotfiles_install_shell_repos || return 1
}
