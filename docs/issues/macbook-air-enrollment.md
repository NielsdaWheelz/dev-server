# enroll and verify the physical macbook air

air is a pure outbound-only ssh/mosh thin client for battery life. apply
installs stock tmux, shell/ghostty configuration and thin-client desktop apps,
and skips local ai tools (`codex`, `claude`, `agy`), ai prompts/configs, local
skid, agy fleet enrollment, memory and codex daemon activation. run skid and
coding agents remotely until skid2 is ready. local fixtures cover staging, live
self-address admission and remote login handling. the physical air and published
policy still need qualification.

at the air's console, bind its [live uuid](../../README.md#commission-a-macos-target).
install homebrew and the app store versions of tailscale and `KakaoTalk`
manually. sign in to tailscale and [render and publish the fleet policy](../desktop-mosh.md#render-and-activate-the-fleet-network)
with the air's two addresses. deliver its private `macos.pf.conf` and
`ssh-fleet.conf` under `~/.config/fleet-security/air/` and leave remote login
off.

before cold `./workstation apply`, enroll air's ssh public key on macbook,
desktop and arch for `nnandal`, and on devbox for `niels` only. restrict the key
on each host to the air's enrolled tailscale ipv4 and ipv6 source addresses.

close after cold and repeat apply verify the package layers, stock tmux,
ghostty/shell config and zero local ai tool installation. verify outbound ssh
and mosh over both address families to all four peers, and run skid from those
remote shells. verify denied tcp `8443` from air to each peer, denied nexus
production access and zero inbound overlay access to air. after reboot, check
the installed pf hook, tables and application firewall. verify macbook's
existing routes.
