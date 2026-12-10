# desktop and macbook mosh access

| run on | commands | remote account |
| --- | --- | --- |
| macbook | `mosh desktop`, `mosh dev-server` | `nnandal` on desktop, `niels` on dev-server |
| desktop | `mosh macbook`, `mosh dev-server` | `nnandal` on macbook, `niels` on dev-server |

each route uses native ssh on tcp `22` to start `mosh-server`, then udp `60000–61000` for the terminal. workstation apply installs mosh and the workstation firewalls. devbox apply installs mosh and admits traffic on `tailscale0`. the stock arch installer generates the desktop's declared `en_US.UTF-8` locale.

on a fresh mac, enable remote login for `nnandal`. allow incoming connections to `mosh-server` if the mac application firewall prompts. after a homebrew upgrade, check the current binary with `/usr/libexec/ApplicationFirewall/socketfilterfw --getappblocked "$(command -v mosh-server)"`.

## restore the network

the mac keeps its enrolled policy and pf anchor in `~/.config/fleet-security/desktop/`. restore those two private files from backup if the device addresses still match. to reconstruct them, run the following commands from the repository root on the mac.

```sh
umask 077
network="$HOME/.config/fleet-security/desktop"
scratch=$(mktemp -d)
jq '.hosts' "$network/tailnet-policy.hujson" > "$scratch/hosts.json"
```

for first enrollment, take `.hosts` from `assets/security/tailnet-policy.hujson` instead. add `desktop` and `desktop-v6` and confirm every binding. use `tailscale ip -4` and `tailscale ip -6` on the enrolled machines. the huawei is `arch` and hetzner is `devbox`. the huawei's re-enrollment changed both of its addresses. preserve both retired device pairs. keep the evaluated addresses private.

```sh
scripts/render-desktop-network "$scratch/hosts.json" "$scratch/enrolled"
/sbin/pfctl -n -a dev-server -f "$scratch/enrolled/macos.pf.conf"
```

compare the generated grants, bindings and tests with the live tailscale policy, and the anchor with the installed mac rules. carry forward any separately managed changes before publishing. the renderer writes only the review directory. after review, save the two private inputs and back them up.

```sh
install -d -m 0700 "$network"
install -m 0600 "$scratch/enrolled/tailnet-policy.hujson" "$scratch/enrolled/macos.pf.conf" "$network/"
```

publish the reviewed policy in the tailscale admin console's json editor. run `./workstation apply` on the mac to install and activate its anchor. for a firewall-only update on an already managed mac, install the private anchor and call the installed loader.

```sh
sudo install -o root -g wheel -m 0644 "$network/macos.pf.conf" /etc/pf.anchors/dev-server &&
  sudo /usr/local/libexec/dev-server-macos-firewall
```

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
