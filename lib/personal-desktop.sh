#!/usr/bin/env bash

# Both the installation medium and the installed system see the baseboard.
personal_desktop_board() {
  [[ -r /sys/class/dmi/id/board_vendor && -r /sys/class/dmi/id/board_name ]] &&
    [[ "$(< /sys/class/dmi/id/board_vendor)" == 'Gigabyte Technology Co., Ltd.' ]] &&
    [[ "$(< /sys/class/dmi/id/board_name)" =~ ^Z390\ AORUS\ ULTRA(-CF)?$ ]]
}

personal_desktop_prepare_packages() {
  local repos
  # shellcheck disable=SC2154 # created by workstation before package installation.
  local config="$workstation_declared_stage/pacman.conf"
  repos="$(pacman-conf --repo-list)" || die 'could not read pacman configuration'
  if ! grep -Fxq multilib <<<"$repos"; then
    cp /etc/pacman.conf "$config"
    printf '\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n' >>"$config"
    pacman-conf --config "$config" --repo multilib Server >/dev/null ||
      die 'could not resolve multilib mirrors'
    personal_arch_install_root_file "$config" /etc/pacman.conf 0644
  fi
}

personal_desktop_memory() {
  local assets units swap_unit scope unit created source opts
  assets="$(personal_arch_asset systemd/desktop-memory)"
  units="$(dev_server_home)/.config/systemd/user"
  swap_unit=var-lib-workstation-swapfile.swap

  source="$(findmnt -n --types ext4 --target /var/lib --output SOURCE)" || die 'desktop memory storage requires ext4 on the internal nvme'
  [[ "$source" == /dev/nvme* ]] || die 'desktop memory storage requires the internal nvme'
  ensure_directory_as_root /var/lib/workstation 0700
  created="$(sudo flock /run/lock/dev-server-desktop-swap bash "$assets/prepare-swap")" || die 'could not prepare desktop swap'
  if [[ "$created" == created ]]; then render_result INSTALLED /var/lib/workstation/swapfile; fi
  personal_arch_install_root_file "$assets/$swap_unit" "/etc/systemd/system/$swap_unit" 0644

  ensure_directory_as_root /etc/systemd/system/tmp.mount.d 0755
  personal_arch_install_root_file "$assets/workstation-tmp.service" /etc/systemd/system/workstation-tmp.service 0644
  personal_arch_install_root_file "$assets/tmp.mount.conf" /etc/systemd/system/tmp.mount.d/50-workstation.conf 0644
  if ! systemctl is-enabled --quiet "$swap_unit"; then
    sudo systemctl --no-reload enable "$swap_unit"
    render_result CHANGED "$swap_unit" 'enabled at boot'
  fi
  sudo systemctl daemon-reload
  if ! systemctl is-active --quiet "$swap_unit"; then
    sudo systemctl start "$swap_unit"
    render_result STARTED "$swap_unit"
  fi
  opts="$(findmnt -n --target /tmp --output OPTIONS)"
  if [[ "$(findmnt -n --target /tmp --output FSROOT)" != /var/lib/workstation/tmp || ",$opts," != *,nosuid,* || ",$opts," != *,nodev,* ]]; then
    # shellcheck disable=SC2034 # workstation_report_deferrals reads this flag.
    personal_arch_reboot_deferred=1
  fi

  mkdir -p "$units"
  for unit in skid-work.slice skid-work-auto.slice; do
    install_managed_file "$assets/$unit" "$units/$unit" 0644 "$unit"
  done
  for scope in skid-shell skid-managed; do
    ensure_directory "$units/$scope-.scope.d" 0755
    install_managed_file "$assets/$scope.conf" "$units/$scope-.scope.d/50-desktop-memory.conf" 0644 "$scope memory"
  done
  # The user manager owns queued workers. Older gateways start workers as scopes.
  ensure_directory "$units/skid-managed-.service.d" 0755
  install_managed_file "$assets/skid-managed-service.conf" "$units/skid-managed-.service.d/50-desktop-memory.conf" 0644 'managed worker memory'
  systemctl --user daemon-reload
}

personal_desktop_apply() {
  local home config_dir audio_mutations
  personal_desktop_memory
  home="$(dev_server_home)"
  for config_dir in alsa-card-profile alsa-card-profile/profile-sets wireplumber wireplumber/wireplumber.conf.d; do
    ensure_directory "$home/.config/$config_dir" 0755
  done
  # shellcheck disable=SC2154 # common.sh counts changes made by install_managed_file.
  audio_mutations=$dev_server_result_mutations
  install_managed_file "$(personal_arch_asset audio/desktop-displays.conf)" \
    "$home/.config/alsa-card-profile/profile-sets/desktop-displays.conf" 0644 desktop.audio
  install_managed_file "$(personal_arch_asset audio/60-desktop-displays.conf)" \
    "$home/.config/wireplumber/wireplumber.conf.d/60-desktop-displays.conf" 0644 desktop.audio
  if ((dev_server_result_mutations != audio_mutations)) && systemctl --user is-active --quiet wireplumber.service; then
    systemctl --user restart wireplumber.service || die 'could not reload desktop audio configuration'
    render_result RESTARTED wireplumber.service
  fi
  personal_arch_plasma_apply kde/powerdevilrc
}
