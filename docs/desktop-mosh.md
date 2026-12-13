# desktop and macbook mosh access

| run on | commands | remote account |
| --- | --- | --- |
| pro (`macbook`) | `mosh desktop`, `mosh dev-server` | `nnandal` on desktop, `niels` on dev-server |
| desktop | `mosh pro` (or `mosh macbook`), `mosh dev-server` | `nnandal` on pro, `niels` on dev-server |
| air | `mosh pro`, `mosh desktop`, `mosh dev-server`, `mosh huawei` | `nnandal` on pro/desktop/huawei, `niels` on dev-server |

each route uses native ssh on tcp `22` to start `mosh-server`, then udp `60000–61000` for the terminal. workstation apply installs mosh and the workstation firewalls. devbox apply installs mosh and admits traffic on `tailscale0`. the stock arch installer generates the desktop's declared `en_US.UTF-8` locale.

on the pro, enable remote login for `nnandal`. allow incoming connections to
`mosh-server` if the application firewall prompts. after a homebrew upgrade,
check the current binary with
`/usr/libexec/ApplicationFirewall/socketfilterfw --getappblocked "$(command -v mosh-server)"`.
the air uses outbound ssh and mosh to macbook, arch, desktop and devbox. keep
remote login off. until skid2 is ready, open a remote shell and run skid there.
the air has no tcp `8443` grant. for battery life it uses stock tmux and skips
local skid, memory and eager codex daemon activation.

## render and activate the fleet network

keep private `bindings.json` in `~/.config/fleet-security/` on the policy
administrator's mac. to migrate, seed a fresh file from the enrolled desktop
policy. in the editor, preserve any existing air address pair and airplay
lists. add the air's pair if enrolled. if the old policy lacks airplay lists,
copy desired receiver addresses from the legacy mac anchor or leave the
lists empty.

```sh
network="$HOME/.config/fleet-security"
(
  set -eu
  umask 077
  binding="$network/bindings.json"
  if [ -e "$binding" ] || [ -L "$binding" ]; then
    printf '%s\n' 'bindings.json already exists, edit it directly' >&2
    exit 1
  fi
  candidate=$(mktemp "$network/.bindings.XXXXXX")
  trap 'rm -f "$candidate"' EXIT
  jq -e 'select((.hosts | type) == "object") | {hosts, airplay: (.airplay // {})}' \
    "$network/desktop/tailnet-policy.hujson" > "$candidate"
  "${EDITOR:-vi}" "$candidate"
  jq -es 'length == 1 and (.[0] | (.hosts | type) == "object"
    and ((has("airplay") | not) or (.airplay | type) == "object")
    and (.hosts | has("air") == has("air-v6")))' "$candidate" >/dev/null
  chmod 0600 "$candidate"
  python3 -c 'import os, sys; os.link(sys.argv[1], sys.argv[2])' "$candidate" "$binding"
)
```

on first enrollment, start with `{"hosts": {}}` and fill in the addresses.
`hosts` requires `macbook`, `arch`, `desktop`, `devbox`, `phone`,
`retired-skq` and `retired-desktop`, each paired with a `-v6` key.
bind `air` and `air-v6` together when enrolled. ipv4 addresses belong to
`100.64.0.0/10` and ipv6 addresses to `fd7a:115c:a1e0::/48`. confirm current
bindings with `tailscale ip -4` and `tailscale ip -6`. retain the retired pairs
from the previous policy. addresses must be unique and have no zone suffixes
or embedded ipv6 link-local scope words.

the optional `airplay` object maps each enrolled mac target to a list of
distinct receiver ip addresses. copy the pro's receiver addresses from its
legacy anchor if that exception is still needed. an empty or omitted receiver
list disables the airplay and mdns rules on that mac.

```sh
scratch=$(mktemp -d)
scripts/render-fleet-network "$network/bindings.json" "$scratch/enrolled"
```

review the rendered grants, bindings and ipv4/ipv6 tests against the current
tailnet policy. review each mac anchor against its intended ingress. save the
reviewed artifacts privately and publish `tailnet-policy.hujson` through the
tailscale admin console. the provider evaluates the native tests when saving.

```sh
install -d -m 0700 "$network/macbook" "$network/air" "$network/desktop" "$network/arch"
install -m 0600 "$scratch/enrolled/tailnet-policy.hujson" "$network/tailnet-policy.hujson"
install -m 0600 "$scratch/enrolled/macbook/macos.pf.conf" "$network/macbook/macos.pf.conf"
install -m 0600 "$scratch/enrolled/macbook/ssh-fleet.conf" "$network/macbook/ssh-fleet.conf"
```

copy each target's rendered `ssh-fleet.conf` (and `air/macos.pf.conf` for the
air) to `~/.config/fleet-security/<target>/` on that workstation using mode
`0600`. keep the bindings and reviewed artifacts in a private backup. run
`./workstation apply` on each workstation to install `~/.ssh/config.d/00-fleet`
(giving every machine consistent `pro`, `desktop`, `dev-server`, and `huawei`
aliases with `StrictHostKeyChecking yes` and canonical `HostKeyAlias` values),
and on each mac to cross-check its live tailscale addresses and install its pf
anchor. apply on arch to admit the air's mosh traffic in the huawei's tailnet
zone.

## enroll the desktop ssh key

the mac uses its pinned desktop login and the operator alias provisioned by `./devbox apply`. [desktop ssh enrollment](desktop-install.md#restore-private-workstation-inputs) · [devbox ssh enrollment](../README.md#devbox)

on the desktop, restore its encrypted `~/.ssh/id_ed25519_fleet` key or create one as `nnandal`. for a new key, enter a passphrase at the prompts and save the same passphrase in the unlocked kde login wallet.

```sh
install -d -m 0700 ~/.ssh
if [ ! -e ~/.ssh/id_ed25519_fleet ]; then
  ssh-keygen -t ed25519 -a 64 -f ~/.ssh/id_ed25519_fleet -C desktop-fleet &&
    secret-tool store --label='desktop fleet ssh passphrase' application dev-server identity desktop-fleet-ssh
fi
```

enable the desktop's openssh user socket and unlock the key. after a restart, repeat `ssh-add` with the passphrase saved as `desktop fleet ssh passphrase` in the wallet.

```sh
systemctl --user enable --now ssh-agent.socket
SSH_AUTH_SOCK="$XDG_RUNTIME_DIR/ssh-agent.socket" ssh-add ~/.ssh/id_ed25519_fleet
```

add these entries to the desktop's `~/.ssh/config`, before broad defaults. on each destination, run `tailscale status --json | jq -r '.Self.DNSName | rtrimstr(".")'` to get the full magicdns name for its placeholder.

```sshconfig
Host dev-server
    HostName <dev-server-fqdn>
    User niels

Host macbook
    HostName <macbook-fqdn>
    User nnandal

Host dev-server macbook
    IdentityFile ~/.ssh/id_ed25519_fleet
    IdentityAgent /run/user/%i/ssh-agent.socket
    IdentitiesOnly yes
    AddKeysToAgent yes
    StrictHostKeyChecking yes
    ForwardAgent no
```

obtain each destination's `/etc/ssh/ssh_host_ed25519_key.pub` at its console or over an already pinned ssh connection. add each as `<full-magicdns-name> ssh-ed25519 <public-key-blob>` to the desktop's `~/.ssh/known_hosts`.

on the desktop, generate its source-restricted **public** authorization line.

```sh
printf 'from="%s,%s" %s\n' "$(tailscale ip -4)" "$(tailscale ip -6)" "$(cat ~/.ssh/id_ed25519_fleet.pub)"
```

append that line once to `~/.ssh/authorized_keys` for `nnandal` on the mac and `niels` on dev-server. preserve the other keys. when replacing a device, verify its new host key and addresses, replace its superseded authorization, and repeat the network and session checks.

## verify the four routes

with the desktop key unlocked, run this from the mac.

```sh
scripts/verify-mosh
```

the check uses the pinned mac-to-desktop ssh login to start the two desktop clients. each mosh session must return the destination's `uname -n` over udp and exit cleanly. a failed route makes the command exit nonzero.

for a failed route, run `ssh -o BatchMode=yes <alias> 'command -v mosh-server && locale charmap'` from the machine that started it. this checks the account, key, executable and utf-8 locale. if that passes and mosh still times out, check the published udp grant and destination firewall.

on 2026-12-10 all four routes passed twice on the enrolled machines. the two dev-server sessions returned `dev-server`, the desktop session returned `desktop`, and the macbook session returned `Niels-Eriks-MacBook-Pro.local`. the mac read back the published five-grant policy and nineteen native test cases. [network change](https://github.com/NielsdaWheelz/dev-server/pull/267) · [locale repair](https://github.com/NielsdaWheelz/dev-server/pull/268)
