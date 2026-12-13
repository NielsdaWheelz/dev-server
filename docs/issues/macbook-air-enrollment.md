# enroll and verify the physical macbook air

air is an outbound-only ssh/mosh thin client for battery life. apply installs
stock tmux and provider tools and skips local skid, agy fleet enrollment,
memory and eager codex daemon activation. run skid remotely until skid2 is ready.
local fixtures cover staging, live self-address admission and remote login
handling. the physical air and published policy still need qualification.

at the air's console, bind its [live uuid](../../README.md#commission-a-macos-target).
install homebrew and the app store versions of tailscale and `KakaoTalk`
manually. sign in to tailscale and [render and publish the fleet policy](../desktop-mosh.md#render-and-activate-the-fleet-network)
with the air's two addresses. deliver its private anchor and leave remote
login off.

before cold `./workstation apply`, enroll air's ssh public key on macbook,
desktop and arch for `nnandal`, and on devbox for `niels` only. restrict the key
on each host to the air's enrolled tailscale ipv4 and ipv6 source addresses.

after apply, run the private `prompts` repo's `sync` and verify a fresh
provider session.

close after cold and repeat apply verify the package layers, stock tmux and
provider tools. verify outbound ssh and mosh over both address families to all
four peers, and run skid from those remote shells. verify denied tcp `8443`
from air to each peer, denied nexus production access and zero inbound overlay
access to air. after reboot, check the installed pf hook, tables and application
firewall. verify macbook's existing routes.
