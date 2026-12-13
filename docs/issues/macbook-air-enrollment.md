# enroll and verify the physical macbook air

the thin-client apply path, layered packages and outbound-only network policy
are implemented. local fixtures cover staging, live self-address admission,
remote login handling and deferred memory. the physical air and published
tailnet policy still need qualification.

at the air's console, bind its [live uuid](../../README.md#commission-a-macos-target).
install homebrew and the app store versions of tailscale and `KakaoTalk`
manually. sign in to tailscale and [render and publish the fleet policy](../desktop-mosh.md#render-and-activate-the-fleet-network)
with the air's two addresses. deliver its private anchor and leave remote
login off.

before running cold `./workstation apply` on air:

1. update `assets/skidbladnir/bootstrap-pin.json` to a signed release compatible
   with `tmux 3.8-skid6`. pr #272 pins that tmux version in `lib/tmux.sh`, while
   the current `skid v0.41.5` pin requires `3.8-skid4`.
2. enroll air's ssh public key on macbook, desktop and arch for `nnandal`,
   and on devbox for `niels` only. restrict the key on each host to the air's
   enrolled tailscale ipv4 and ipv6 source addresses.

after apply, run the private `prompts` repo's `sync` and verify a fresh
provider session.

close after a cold and repeat apply verify the package layers, tmux pin,
provider tools, skid, and no eager codex daemon or universal memory setup.
verify outbound ssh, mosh and skid to macbook, arch, desktop and devbox over
both address families, and deny inbound ssh, mosh and skid from fleet peers.
check the installed pf hook, tables and application firewall after a reboot,
and preserve macbook's existing routes.
