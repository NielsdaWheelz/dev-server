# dev-server

one-user host configuration for the macbook pro `macbook`, the macbook air
`air`, the huawei laptop `arch`, the gaming workstation
[`desktop`](docs/desktop.md), and the hetzner `devbox`.

nexus and jarvis run on devbox.

```sh
./workstation apply
./devbox apply
```

one apply maintains host packages, configuration and ai tools. on skid hosts,
it also maintains skid and the three codex account daemons. finish important turns before daemon updates.
claude uses bootstrap/adoption. native package hooks can also
interrupt services and workloads. tmux servers and panes are not restarted by
host apply; an affected client may reconnect or need manual resume.

skid's reviewed [bootstrap pin](assets/skidbladnir/bootstrap-pin.json) selects
the installer and an exact signed release for the paired worker. the managed
cutover candidate waits for that release. only devbox receives authoritative
personal yaml. full removal uses
standalone `skid uninstall`; apply on a skid host installs it again. herdr and
herdr-mobile commands are retired; apply does not discard workers.

signed skid v0.24.2 is deployed on macbook and devbox after their approved
terminal cutovers. memory profiles and collectors pass installed functional
qualification; the owner-approved profile and host deferrals are tracked in the
[activation issue](docs/issues/universal-memory-activation.md). devbox also defers
docker activation while containers run. arch is outside this rollout. remaining checks are in
[qualification](docs/issues/unified-apply-qualification.md).
there is no separate update, offline or configuration-only mode.

exit `0` means requested in-scope work completed; `2` means pending activation,
manual action or unknown completion; `1` means failure; `64` means invalid
invocation. after unknown completion, inspect the reported result before retrying.
earlier completed changes remain after a failure.

skid hosts pin tmux 3.8 with skid's pane-client patch. `scripts/stage-tmux PATH`
builds a checked artifact at a new absolute path. apply verifies the pin and keeps
terminal activation separate.

stage while the current release serves work. for a signed live recovery cutover,
pause new starts and publish the checked executable atomically at the existing
terminal service launch path. do not stop the service or change its definition.
run the reviewed signed installer. it must admit the exact old server under an
unchanged service and verified runtime bundle. the published executable is for
the next service start. verify existing visits before resuming starts. changing
the supervisor bundle or service definition is not a live cutover.

to replace the running service instead, drain the default and private servers
in the quiet window. retain and hash the outgoing client outside the publish
paths and verify it still reaches the old server. on linux publish to
`~/.local/bin/tmux`, update the unit to that path and reload systemd. on macbook
publish at the existing launchd path. run the staged skid binary with
`update --retire-empty-tmux OUTGOING`. it rechecks emptiness and probes the new
service with a disposable pane. keep starts paused on failure. verify installed
visits after updating the gateways and clients, then delete the outgoing client.

when starting an interactive tmux server from automation, clear inherited
`NO_COLOR` first (`env -u NO_COLOR tmux ...`); the server otherwise passes that
automation setting to new panes and their applications.

[the specification](SPEC.md) defines ownership, activation, and failure behavior.
[fleet security](docs/fleet-security-spec.md) defines private ingress, the shared
tailnet policy, retired devices and the coordinated nexus cutover.
[`assets/security/fleet.json`](assets/security/fleet.json) defines symbolic
grants. [`scripts/render-fleet-network`](scripts/render-fleet-network) combines
them with private address bindings. the administrator reviews and publishes
the rendered policy in tailscale.
there is no retained test suite or repository ci workflow. changes use temporary
integration tests and direct verification; evidence belongs in the pull request.

skid owns tmux workspace recovery. host apply removes the owned resurrect and
continuum entry points, preserving running sessions, saved layouts and inert
plugin generations; existing tpm retirement remains. recovered panes start fresh shells; resume agent conversations
through their native commands.

## workstation

### commission a macos target

once at the mac's console, set `target` to `macbook` on the pro or `air` on the
air. write the live `<target> <IOPlatformUUID>` binding as `root:wheel` with mode
`0644`.

```sh
(
  set -eu
  target=CHANGE_ME  # set to macbook or air
  case "$target" in
    macbook|air) ;;
    *) printf '%s\n' 'set target to macbook or air' >&2; exit 1 ;;
  esac
  uuid="$(python3 - <<'PY'
import plistlib
import re
import subprocess

try:
    output = subprocess.check_output(
        ["/usr/sbin/ioreg", "-a", "-rd1", "-c", "IOPlatformExpertDevice"],
        stderr=subprocess.DEVNULL,
    )
    devices = plistlib.loads(output)
except Exception:
    raise SystemExit("could not read macos hardware identity")
if not isinstance(devices, list) or len(devices) != 1 or not isinstance(devices[0], dict):
    raise SystemExit("ioreg must report exactly one platform device")
uuid = devices[0].get("IOPlatformUUID")
if not isinstance(uuid, str) or not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", uuid):
    raise SystemExit("ioreg reported an invalid IOPlatformUUID")
print(uuid)
PY
  )"
  tmp="$(mktemp)"
  trap 'rm -f "$tmp"' EXIT
  printf '%s %s\n' "$target" "$uuid" >"$tmp"

  dir=/etc/dev-server
  binding="$dir/workstation-id"
  if [ -L "$dir" ]; then
    printf '%s\n' '/etc/dev-server must be a real directory' >&2
    exit 1
  fi
  sudo /usr/bin/install -d -o root -g wheel -m 0755 "$dir"
  if [ -L "$binding" ] || { [ -e "$binding" ] && [ ! -f "$binding" ]; }; then
    printf '%s\n' 'workstation-id must be a regular file or absent' >&2
    exit 1
  fi
  sudo /usr/bin/install -S -o root -g wheel -m 0644 "$tmp" "$binding"
  ./workstation target
)
```

commission a replacement at its own console with its own live uuid. apply
rejects an invalid or mismatched binding before staging. for battery life and
clean separation, `air` is a pure outbound-only ssh/mosh thin client. run skid
and coding agents on remote hosts over ssh or mosh until skid2 is ready. air
installs stock tmux, shell/ghostty configuration and its thin-client apps, and
omits local ai tools (`codex`, `claude`, `agy`), ai prompts/configs, local
skid, patched tmux, tcp 8443 access, agy fleet enrollment, universal memory and
background codex daemon maintenance. keep remote login off.
[physical enrollment and live checks](docs/issues/macbook-air-enrollment.md)
remain open.

### packages and configuration

both macs need homebrew and the app store version of tailscale, installed
manually and signed in. install `KakaoTalk` from the app store separately on
the air. render the tailnet policy, each mac's private firewall anchor, and
each workstation's fleet ssh config (`pro`/`macbook`, `desktop`,
`dev-server`/`devbox`, `huawei`/`arch`) from `assets/security/fleet.json` and
private `bindings.json` with
[`scripts/render-fleet-network`](scripts/render-fleet-network) before apply.
when `~/.config/fleet-security/<target>/ssh-fleet.conf` is present, apply
installs it as `~/.ssh/config.d/00-fleet` and ensures `~/.ssh/config` includes
it before any `Host` block.
the [fleet network procedure](docs/desktop-mosh.md#render-and-activate-the-fleet-network)
defines `bindings.json` and migration from the legacy desktop policy.
linux targets the owned huawei laptop and gigabyte tower. clean installs use
stock arch and pacman. the older huawei endeavouros install still uses pacman
and yay until the reinstall. workstations need git, curl, python 3, tmux,
tailscale, and native service tools. apply preserves existing github, ai-tool,
ssh, tailscale, and skid credentials.

both linux workstations install kde plasma, firefox with the 1password
extension, vlc with codecs, and weekly ssd trim and package-cache cleanup.
firefox handles web links and vlc handles mp4 and mkv by default. plasma
starts in breeze dark. personal application and theme choices take precedence.
steam, the nvidia driver and the saved three-display layout belong to the
tower. the huawei uses separate laptop power settings. [huawei clean install](docs/huawei-install.md)

arch's operator connections to macbook, devbox and nexus use the separate
protected `~/.ssh/id_ed25519_fleet` key. its original ssh identity is retained
for existing uses. encrypted backup and passphrase custody remain off-host in
the macbook's private `~/.config/fleet-security/` directory; no private key or
passphrase belongs in this repository. native ssh client configuration selects
the fleet identity only for those named administration routes.

linux apply prompts for sudo when run in a terminal. for noninteractive runs,
supply `ARCH_PASS` through the environment or the ignored repo `.env`, as
`ARCH_PASS=your-password`, with file mode `0600`.
values are literal, with optional enclosing single or double quotes; the file
is never executed. the environment takes precedence. sudo uses the managed
askpass helper, and pacman/yay run noninteractively. missing or rejected
credentials fail before host changes. no passwordless sudo is granted.

arch `apply` performs a full `pacman -Syu` with the declared packages before
reconciling the aur manifest. this avoids unsupported partial upgrades.
macos apply refreshes homebrew once, then applies [the shared brewfile](packages/Brewfile)
and the target's [macbook](packages/Brewfile.macbook) or [air](packages/Brewfile.air)
layer in order. air gets stock homebrew tmux. the pro layer supplies the build
dependencies for `scripts/stage-tmux`. on the pro, put pinned tmux on the path
before apply and use the quiet-window procedure for replacements. apply verifies
the app store tailscale installation and starts it when necessary.

host configuration is applied in order: native packages, dotfiles, exact-host
personal policy, ai tools, supplied memory configuration, skid and account daemon
maintenance where applicable. desktop login, reboot, busy containers, and tmux
binary activation are reported as `DEFERRED`. repo-owned activation never forces
them. native package installation/upgrade scripts can still restart their
services; schedule host applies accordingly. package changes have no automatic
rollback; native package managers own repair after a partial failure.

skid owns its service identity, xdg installation paths, dependencies and private
ingress. dev-server owns providers, account wrappers and personal desired yaml;
it installs no copied gateway, shell, ntfy or native-helper implementation.

arch touchpad policy lives in
[`assets/xorg/90-dev-server-huawei-touchpad.conf`](assets/xorg/90-dev-server-huawei-touchpad.conf).
xorg loads it when the display server starts. apply reports `DEFERRED` on every
run while an existing xorg process predates the installed policy; restart the
display server or reboot when convenient. this timestamp check tracks pending
activation, not device behavior. `xorg-xinput` is no longer required; apply
does not remove an already installed package.

macos installs ghostty and its meslo font through homebrew. edit
[`assets/dotfiles/ghostty-macos.config`](assets/dotfiles/ghostty-macos.config);
apply installs it at
`~/Library/Application Support/com.mitchellh.ghostty/config.ghostty`.
reload with `cmd+shift+,` or reopen ghostty. running terminals are left alone.

## ai accounts and services

the provider account homes are `.codex`, `.codex-work`, `.codex-work2`,
`.claude`, `.claude-work` and `.claude-work2`.
their authentication, configuration, history, memories, plugins and trust stay
in place. existing environment-override semantics remain intact.

the configured skid profile commands are exactly `codex`, `codex-work`,
`codex-work2`, `claude-work` and `claude-work2`. the managed router binds each
alias to its declared provider, native account and canonical executable. the
worker applies the existing profile permission defaults and qualifies writes
against the effective provider settings.
[the runbook](docs/gateway-separation-runbook.md#provider-and-jarvis-contract)
describes how jarvis uses the enrolled skid client.

normal `apply` on the managed hosts maintains codex through the checked
official installer even when its native command already works. this requires network
access, can advance the version on an unchanged checkout and can fail. upstream
defaults to latest unless its release selector, such as `CODEX_RELEASE`, says
otherwise. dev-server fixes the host-owner `HOME`, `CODEX_HOME=owner_home/.codex`
and `CODEX_INSTALL_DIR=owner_home/.local/bin`, independently of inherited
work-account selectors.
`UPDATED` means the before/after version differs; equal versions prove only no
observed version change. completed earlier operations remain after a failure;
there is no fallback or automatic rollback.

apply installs the antigravity cli as `~/.local/bin/agy` on each host and
runs `agy update` on an existing native installation. sign in interactively by
running `agy`. the interactive command `~/bin/agy` selects the personal stock
binary, clears inherited memory and api credentials, and launches with paid credits
off. remove old launchers or gemini cli and repair conflicts manually.
keep `~/.gemini` if you remove the gemini cli package. antigravity uses it too.

claude retains bootstrap/adoption only: missing commands use the official
installer; working native commands are not updated by apply. its
[activation-result defect](docs/issues/claude-native-update-activation.md) blocks
strict maintenance. invalid canonical commands are preserved and produce a
repair `ACTION`. daemon maintenance uses native start/reuse, update and version
checks; it does not force a restart or change account update settings or npm's
prefix. native update may interrupt clients. the official cli installer owns its
eligible release cleanup; account-daemon retention is upstream-owned.

future account and skid cli invocations follow the canonical selection without
a repository edit or gateway restart. an updated executable needs managed
qualification. direct `codex update` is not the checked
maintenance path: its [shell pipeline can hide download failure](docs/issues/codex-self-update-pipeline.md).
`codex-work update` also retains the separate
[upstream discovery limitation](docs/issues/codex-installation-discovery.md).
[the native maintenance runbook](docs/gateway-separation-runbook.md#native-ai-maintenance)
covers installation, manual context and repair. account daemons retain their
separate upstream-managed packages and updates.

account wrappers, native version inspection and the memory
configuration writer remove `CODEX_MANAGED_BY_NPM`, `CODEX_MANAGED_BY_BUN`,
`CODEX_MANAGED_BY_PNPM`, `CODEX_MANAGED_BY_VITE_PLUS` and
`CODEX_MANAGED_PACKAGE_ROOT` before invoking native codex. installer execution
clears the same keys and forces dedicated cli selection; the
[exact contract](SPEC.md#files-and-ai-tools) specifies preservation of upstream
release/transport selectors. selected accounts, memory credentials and existing
arguments remain intact. parent shells and running clients retain their
environments. profile-command changes use ordinary hub yaml application.

interactive zsh aliases add `--yolo` to codex commands and
`--dangerously-skip-permissions` to claude commands. the defaults live in
[`assets/dotfiles/zsh_helpers`](assets/dotfiles/zsh_helpers). after applying,
start a shell or `source ~/.zsh_helpers`. `command codex`, `command claude`, and
the corresponding work names bypass the alias for one invocation. the
managed router sets the matching provider defaults explicitly.

```sh
codex-work login
codex-work2 resume
claude-work2 auth login
```

on a fresh workstation, sign in from the interactive codex profile you intend
to use. a daemon started before a separate cli login can still show the
sign-in screen even when `codex-work login status` succeeds. once that
profile's daemon sessions are idle, `codex-work app-server daemon restart`
loads its saved login. use the command for the affected profile only.

codex owns each account's native daemon and discovery socket. `codex` honors
a nonempty `CODEX_HOME`, otherwise selecting `.codex` under the host-user home
recorded when installed; `codex-work` and `codex-work2` always select their named
homes there, independently of runtime `HOME`. ordinary wrappers pass arguments
unchanged. ordinary account commands are stock launches. bare `codex` follows
inherited `CODEX_HOME`; named wrappers select their normal account homes.
for selected native codex resumes, profile installation publishes
`~/.local/share/dev-server/codex-resume-route.json` from the generated wrapper
and shipped forwarder. skid checks the selected account and both files before
dispatching to the installed codex executable. reapply the workstation profiles
after a wrapper update so the route record and installed files agree.

skid agent creation uses the separately provisioned managed route and explicit
profile homes. shell launches remain owned by their terminals.
provider settings own ordinary daemon auto-start. apply on skid hosts starts or reuses,
updates and checks each account daemon; skid only observes existing account quota
and terminal evidence. it neither manages daemon lifetime nor associates a
provider conversation with a terminal.

host-owned codex daemon maintenance passes through each ordinary account wrapper,
loading only its memory credential before native exec. skid does not manage
daemon startup, upgrade or shutdown.

the former shared codex services and exact discovery links are retired;
cleanup-only deployment code is gone. account homes, credentials and native
daemon sockets remain upstream-owned. jarvis cognition recovery and activation
are separate owner tasks.

ordinary devbox apply installs ubuntu's bubblewrap apparmor profile and
configures earlyoom to prefer preserving codex and claude. development user
services get the same zero oom adjustment as login-shell workloads; apply
repairs the former inherited +200 without restarting those workloads. under
severe memory pressure, builds and editors can still be killed; the preference
does not make agents immune.

the private [`NielsdaWheelz/prompts` repo](https://github.com/NielsdaWheelz/prompts)
owns personal coding prompts for codex, claude and antigravity. run its `sync`
on each agent host to publish changes for new sessions. on devbox, stop jarvis and its
contained host before publishing, then restart the same-release contained host
and verify the effective thread before resuming cognition.
the jarvis mcp server owns [memory orientation guidance](SPEC.md#native-memory-orientation).

each codex account has the same coloured terminal footer across hosts. it shows
the model and reasoning effort, current directory, context used and weekly
limit. `codex-work` also shows its five-hour limit. apply writes only those
two tui settings through codex's own config api. open a new tui to see them.

[`assets/claude/statusline.sh`](assets/claude/statusline.sh) is installed as
`~/bin/claude-statusline` and set as the `statusLine` command in all three claude
account `settings.json` files; running sessions pick it up on the next update.
the footer shows the directory, git branch, model, effort and context use. it
calls the local `skid claude-usage` command for the active account's 5h, 7d
and fable used percentages. skid remembers each reading across restarts and
uses the newest measurement from any enrolled machine. available figures share
one line. the desktop usage band counts down each last known reset.
account update settings, project instructions, skills, other settings keys,
history and authentication remain separately owned. all three claude homes set
`cleanupPeriodDays` to 36,500; this retains other application data as well as
conversation history and increases disk use. claude documents no supported
disable sentinel. [claude directory reference](https://code.claude.com/docs/en/claude-directory).

## universal memory

jarvis owns the shared corpus, private server, admission and stopped cutover.
this repository owns host collectors and native client configuration. the
[default declaration](assets/memory/declaration.example.json) lists every
lane with admission and connection disabled. record actual controllers,
sharing authorization, recipients and processors before enabling a lane.
native developer profiles do not grant nexus application chats access.

render the private bundle with the qualified central jarvis release's python:

```sh
"$JARVIS_RELEASE/.venv/bin/python" scripts/memory-config.py \
  --declaration secrets/memory/declaration.json \
  --credentials secrets/memory/credentials.json \
  --output secrets/memory/bundle \
  --url "$MEMORY_URL" \
  --home "macbook=$MACBOOK_HOME" \
  --home "arch=$ARCH_HOME" \
  --home "desktop=$DESKTOP_HOME" \
  --home "devbox=$DEVBOX_HOME"
```

declare the same origin in the input; devbox requires its private tailscale
HTTPS origin on port 8443. memory owns only `/v1/memory` and `/v1/mcp`, preserving
skid's root handler. rendering creates missing scoped bearers once and preserves
existing credentials. `--rotate capture:macbook` or
`--rotate client:macbook:codex-personal` rotates only the named current identity.
the entire generated bundle is private; only `server.json` contains hashes.
jarvis's installer consumes that file separately. distribute only each host's
own directory under ignored `secrets/memory/bundle/<host>`.

the optional `nexus_client` declaration names one configured viewer, complete
selected processor labels, and independent `connect`, `admit` and required
`capture` flags. provide nullable `capture_bearer_sha256`; rendering fills hashes
from the one private credential source. the two nexus files are separate:

- `bundle/nexus/client.json` goes to api/interactive workers through
  `MEMORY_CLIENT_CONFIG_PATH`. it remains present for a configured owner when
  `connect=false`, with `bearer:null`, so capture admission stays independent of
  memory tool access. `--rotate client:nexus-owner` rotates only its mcp token.
- `bundle/nexus/capture.json` goes only to the existing background worker through
  `MEMORY_CAPTURE_CONFIG_PATH`. it contains an upload-only token when
  `capture && admit`, otherwise literal null. `--rotate capture:nexus-owner`
  rotates only that token. it grants no memory reads, notes or model tools.

both files are literal null when nexus is undeclared. nexus's stopped release
publication accepts `NEXUS_MEMORY_CLIENT_CONFIG` and `NEXUS_MEMORY_CAPTURE_CONFIG`,
validates their matching owner/admit/capture fields, and mounts the publisher at
`/run/secrets/nexus-memory-capture.json` using `NEXUS_MEMORY_CAPTURE_CONFIG_FILE`.
neither nexus token enters native host bundles. owner librarian send and
failed/cancelled retry may read memory and append admitted notes; future terminal
turns enter capture independently. other viewers and automated helpers receive
no memory grant. drain admitted runs before changing capture settings; disabling
capture preserves pending exports and captured history. historical import and
owner migration are deferred.

on devbox, the nexus host role owns a unix socket at
`/run/jarvis-nexus-memory/http.sock` that relays to the authenticated jarvis
memory api on `127.0.0.1:8768`. the proxy uses the dedicated
`jarvis-nexus-memory` group (gid 28080). nexus mounts the socket directory
read-only and adds this group for its api and two workers. jarvis still checks
the client or publisher bearer on each request.

to commission the socket independently of the rest of the devbox role, run
`ansible-playbook ansible/playbooks/nexus-memory-proxy.yml` from this checkout
before recreating the nexus services with their memory mounts. the playbook
requires the exact production devbox. the published directory is root-owned
with mode 0750 and the socket has mode 0660 under the same group.

ordinary `apply` installs a collector from
[`release-pin.json`](assets/memory/release-pin.json) and reconciles connected
profiles. it neither changes sharing authority nor rotates credentials. the
collector is a launchd owner job on macbook or a systemd user unit on linux.
desktop uses its own collector and client credentials. supply its private bundle
after jarvis accepts the desktop lanes. [desktop enrollment](#enroll-the-desktop).
before preparing a new release, ensure ordinary git read access to the pinned
public universal-memory source under that owner account. build credentials stay
outside the bundle and collector/native runtime environment.
an absent bundle or pending source pin reports an action. verification failure
reports deferred activation without advancing the active digest.

connected codex and claude profiles use a private bearer environment and a
native `jarvis-memory` entry at `/v1/mcp`.
[codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) ·
[claude MCP](https://code.claude.com/docs/en/mcp).

connected agy uses native streamable http at `/v1/mcp/` to avoid redirects.
apply migrates the owned legacy entry to native `jarvis-memory` and removes
the old helper files. the scoped bearer lives in mode `0600`
`~/.gemini/config/mcp_config.json`. apply formats the registry as two-space
json and preserves other servers. verify the connection in a fresh session
after apply.
[agy rollout checks](docs/issues/agy-native-memory-rollout.md).

memory shares private https 8443 with skid and owns only
`/v1/memory` and `/v1/mcp`; skid's root handler and unrelated handlers remain
intact. funnel and foreign owned handlers refuse activation.
[remaining host qualification](docs/issues/universal-memory-activation.md).

## agent fleet

put the selected subscriber email alone in a mode `0600` file at
`secrets/skidbladnir/agy-account` on the devbox apply controller. deliver the
same private input to the workstation apply checkout on macbook, desktop, and
the huawei laptop (`arch`). workstation apply enrolls the owner `nnandal` on
each of those targets. devbox apply passes the input to the owner `niels`.
an absent input leaves local enrollment as it is. a conflicting existing
enrollment or managed policy requires explicit resolution.

apply installs the local `~/.config/dev-server/skidbladnir-agy-account` marker
and the separate managed settings in
`~/.gemini/antigravity-cli/skid-managed/settings.json`. sign in through the
stock cli on each host as its owner. approve a workspace explicitly on that
host with
`~/.local/share/dev-server/agy-enrollment trust /absolute/workspace`.
the command stores the canonical directory and apply preserves that choice.
credentials, trust and history stay in each login.

after the [installed reader checks](docs/issues/managed-session-cutover.md#native-agy-inventory-cutover) pass, install the same address on the hub at
`~/.config/dev-server/skidbladnir-agy-fleet-account` and apply devbox. this
file is the publication switch. the paired skid release renders and validates
the yaml before apply installs it. ship this provisioning revision with a
signed skid pin that supports `skid config render`. apply reports the
provisioning bundle digest under `skid.provisioning`.
skid reconciles native observation on profile apply. to withdraw one host
after its work drains, remove its enrollment input and local marker, then
reapply to restore its prior status line. to withdraw the fleet profile, remove
the publication switch and apply devbox again.

on the qualified mac login, skid can prepare file-only research through
`~/.local/share/dev-server/agy-research prepare WORK`. the gateway supplies
the frozen input uuid, caller approval for native conversation task control and
an array of single filenames, byte digests and base64 file contents. the helper
stages those bytes under `WORK/research/corpus`. `check WORK` verifies the
corpus, policy and subscriber configuration and returns the pinned stock path
and digest. `open WORK NATIVE SHA256` rechecks them and opens an empty
stock terminal. skid reserves its first input until that process reports the
selected subscriber and an idle conversation. its native pre-invocation hook
checks the process, account and brief again before the model runs. staged or private gateways may set the absolute
`SKID_AGY_RESEARCH_HELPER` and `SKID_AGY_OBSERVER_EXECUTABLE` deployment paths.
the gateway resolves `provider-runtime-agy-assignment` on its service path and
reruns the release it recorded until the assignment settles. on the opted-in mac
login, ai apply installs that reader from the exact provider-runtime commit in
`assets/skidbladnir/agy-assignment-reader-pin`, a one-line data file, into
`~/.local/share/dev-server/agy-assignment-reader/release-SHA` and links it from
`~/bin`. repinning or opting out leaves releases in place for a parked
assignment; remove them by hand once drained. opting out removes only the link.
a link dev-server did not make requires action. the stock runtime
starts a fresh conversation and asks before each permitted read. the local
file guard restricts reads to the assigned corpus. the macos sandbox denies
reads and writes to the personal mcp registry, `~/Documents/code/prompts` and
`~/.gemini/antigravity-cli/mcp`. the gateway owns claim and
callback identity. the mac desktop and physical android client can open the same
file prompt. after the parent acknowledges the exact answer, skid removes the
private work files and keeps the native conversation. assignments that require
shell access are outside the qualified grant. ordinary interactive agy uses
the account’s personal configuration.

the [fleet yaml](assets/skidbladnir/config.yaml) declares each coding profile's
exact alias, provider and account home. ordinary host apply installs the signed skid release and its managed-session runtime. the native tools use the declared accounts. stage the yaml before upgrading an
existing hub under the [cutover runbook](docs/managed-session-cutover.md).
devbox bootstraps the fleet as its hub. workstations join it with
`skid connect`/`skid join`. `terminal: ghostty` is fleet-wide and only the mac
reads it; each host retains its login shell and self-selection default.
dev-server writes no roster or generated runtime config.

### enroll the desktop

1. sign the tower into tailscale with `sudo tailscale up`, then run
   `sudo tailscale set --operator="$USER"`. record its `tailscale ip -4` and
   `tailscale ip -6` in the private network policies. follow the
   [policy and firewall steps](docs/fleet-security-spec.md#tailnet-policy).
2. authorize the mac operator's ssh public key on the tower. compare
   `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` at the tower with the
   fingerprint shown on the first connection from the mac. enroll the
   tower's outbound key and verify all four sessions from the mac with
   `scripts/verify-mosh`. [mosh enrollment and recovery](docs/desktop-mosh.md)
3. confirm the installed jarvis session client accepts the `desktop` machine.
   run `skid connect` on the mac and enter its private invitation with
   `skid join --name desktop` on the tower. run `skid connect` on the tower
   once to publish its gateway. sign in to the profiles you intend to use.
4. shared memory has its own enrollment. the serving jarvis release must
   admit desktop lanes. render the owner declaration and install the private
   desktop bundle before running workstation apply. verify the collector
   baseline, a native memory read, and capture under the intended profile.
5. reboot and leave the tower at graphical login. run the
   [post-reboot checks](#verify-a-workstation-after-reboot) from the mac.

on reinstall, verify the new ssh host key at the tower, retire superseded
tailnet and skid identities, and enroll the replacement. restore owner data
from backup and sign in to the required providers.

### verify a workstation after reboot

leave the machine at the graphical login screen. from the mac, use the ssh
alias whose host key you already verified at the physical console.

```sh
scripts/verify-workstation desktop
scripts/verify-workstation desktop --skid-terminal
```

use `arch` for the huawei. the first form opens a fresh key-only ssh
connection, reports the boot id, queries the local docker engine, and checks
the user collector and its authenticated capture baseline for each configured
profile. compare the boot id with the previous run to prove a reboot occurred.
an absent or pending lane is reported by account. the second form also starts
one plain skid terminal, verifies its hostname against ssh and closes the
exact terminal it created. either form exits nonzero on a failed selected
check. neither form sends a provider or jarvis request.

two checks need a real request. record their results separately.

- for each intended signed-in native profile, start a persistent session on
  the target and send a unique disposable phrase. ask it to use its connected
  `memory_view` and reply with the phrase. verify the tool call succeeded and
  that the profile read the full paginated snapshot under normal startup
  instructions. from an enrolled profile on a second machine, search for the
  phrase and open the captured request and reply. verify both records show
  the intended source machine and account. a signed-out or skipped profile
  stays unverified. an active baseline alone does not prove a new turn was captured.
- to verify jarvis placement, ask jarvis in its ordinary owner chat to start
  a worker on the named machine, run `hostnamectl --static`, and return the
  output and terminal handle. inspect that exact handle with `skid info` and
  `skid read` on the mac and verify its machine and result. close only this
  test worker. if you skip the owner request, jarvis dispatch stays untested.

### hub configuration

on devbox, `~/.config/dev-server/skidbladnir-android-push.yaml` (or the matching
xdg config path) holds only the yaml's `android_push` block, whose google api key
stays out of this public repository. keep it mode `0600`. apply appends it to the
committed yaml, so profiles and every other setting change only in git. the
service-account private key remains in its separately configured private file.

`lib/skidbladnir.sh` delegates installation to skid's reviewed bootstrap. the
bootstrap pin fixes its source, checksum and exact signed release identity.
skid verifies the worker included in that release. only devbox receives the desired hub yaml. skid
owns services, shell integration, release cleanup and standalone uninstall.
ordinary apply does not reconstruct tmux; a runtime change needing a drained
terminal is reported as action required. see [the maintenance runbook](docs/gateway-separation-runbook.md).

codex daemon maintenance uses the account wrappers and upstream native commands.
a verified running version does not prove that cold configuration was reloaded
or that conversations continued.

jarvis's source adapter uses the matching cli and live installed computer state,
with no launch model/effort overrides. its service uid cannot read the enrolled
host user's private state under existing containment. installed worker cutover
is BLOCKED pending separate jarvis service-state integration. source checks are
neither that qualification nor fleet/phone deployment. preserve unrelated
settings, provider history and all existing workers throughout cutover.

## devbox

prerequisites:

- authenticated `hcloud` context `dev-infra`, local tailscale, `gh`, ssh,
  python 3, and `uvx`;
- operator key `~/.ssh/id_ed25519` and distinct deployment key
  `~/.ssh/dev-server-deploy`, regular private-key files with mode `0600`;
- `Include ~/.ssh/config.d/*` in the operator's ssh config;
- for a new server, a short-lived reusable tailscale auth key in
  `secrets/tailscale-auth-key`: one newline-terminated value, mode `0600`.

```sh
ssh-keygen -t ed25519 -f "$HOME/.ssh/dev-server-deploy" -C dev-server-deploy
chmod 0600 "$HOME/.ssh/dev-server-deploy"
install -d -m 0700 secrets
```

create the deployment key only if absent, place the bootstrap auth key in the
specified file, then run `./devbox apply`.

for a missing server, apply creates it with the steady private firewall, waits
for tailscale enrollment, and establishes its openssh host key over the tailnet.
initial trust relies on the unique named peer authenticated by tailscale; the
peer name is not a cryptographic binding to the hetzner server id. only after
cloud-init succeeds, native openssh is confirmed, and both principals authenticate
does apply save that key. public ssh is never opened.

an existing server uses strict tailnet openssh as `dev-server-deploy` and never
resets host keys. if creation stops before key enrollment, inspect cloud-init,
tailscale, and `/etc/ssh/ssh_host_ed25519_key.pub` through the hetzner console.
verify and enroll that key locally under `dev-server` before rerunning apply;
there is no automatic trust reset. `dev-server` remains the unprivileged `niels`
operator alias. missing github enrollment produces one exact manual action.

ansible owns ubuntu configuration. apply refreshes package metadata and selects
current candidates for declared packages. pgvector remains exactly pinned and
held. a reviewed change to the qualified pgvector pin authorizes its upgrade or
rollback on apply; application and database compatibility qualification belongs
to jarvis.
rootless docker setup is rebuilt only when its package, unit, or daemon config
changes and no container is running; otherwise activation is deferred.

### postgresql disk capacity

devbox apply arms `dev-server-disk-capacity.timer` and samples immediately,
then every ten minutes. set the reserves in
[`ansible/group_vars/devbox.yml`](ansible/group_vars/devbox.yml). size them
for the largest measured production burst plus growth during the time it
takes to respond.

the sampler writes each reading to the local journal. start the service for
an immediate reading.

```sh
ssh dev-server-deploy 'sudo -n systemctl start dev-server-disk-capacity.service'
ssh dev-server-deploy 'sudo -n journalctl -u dev-server-disk-capacity.service -o cat -n 10 --no-pager'
```

read the latest journal record's `reasons` to distinguish healthy, low and
unknown. use the included inspection command to investigate. if readings stop,
check the timer and its last service run.

nexus production uses the separate root-controlled system docker engine.
production callers use `dev-server-deploy` and explicitly select
`unix:///var/run/docker.sock`; `niels` remains unprivileged with its rootless
engine. host apply preserves the system engine even when it is idle. nexus's
reviewed boot guard must be installed before engine activation.

`ansible/roles/nexus_host/` supplies host prerequisites and bounds development at
`user-1000.slice`, including the retained system ci runner. nexus
owns compose, the encrypted native account, application release, its dedicated
postgres 15, database roles, backups and recovery. application commands remain in
the [nexus deployment runbook](../nexus-web/deployment.md); host apply does not
deploy nexus, unlock its account volume or change its data.

this repository supplies jarvis's shared prerequisites: utc host time,
postgresql 16 and qualified pgvector, the `jarvis` account, and ownership of
`/opt/jarvis` and `/var/lib/jarvis`. the
[jarvis repository](https://github.com/NielsdaWheelz/jarvis) creates
`/etc/jarvis` and manages its permissions and contents. it owns releases, the
python environment, database/roles, migrations, service, credentials, and
backup/recovery. dev-server never deploys jarvis or touches nexus application
state. jarvis is independent of developer rootless docker.

the former codex service installation is retired during host apply. cognition
recovery using the shared app-server remains separately owned; worker deployment
can proceed with jarvis stopped. its worker tools
reach each host through the fixed skid cli (see [agent fleet](#agent-fleet)).

## development

| slice | owner |
|---|---|
| command orchestration | `workstation`, `devbox` |
| file installation and result reporting | `lib/common.sh` |
| workstation packages, personal policy, dotfiles, tmux activation | `lib/packages-*.sh`, `lib/personal-*.sh`, `lib/dotfiles.sh`, `lib/tmux.sh` |
| ai binaries and account commands | `lib/ai-tools.sh`, `assets/routers/ai-profile` |
| memory bundle, collectors and native client configuration | `scripts/memory-config.py`, `lib/memory.sh`, `assets/memory/`, `ansible/roles/memory/` |
| devbox github identity and ssh client policy | `ansible/roles/github/`; `devbox` owns account enrollment checks |
| standalone skid consumer and personal yaml | `lib/skidbladnir.sh`, `assets/skidbladnir/` |
| devbox host configuration | `ansible/roles/`, `cloud-init-devbox.template.yaml` |

work one bounded slice per pr, following the
[verification workflow](SPEC.md#verification-and-development). keep validation
and activation with the subsystem that owns the state.

edit declarations, then apply on the intended host. apply includes rolling
software updates; review exact git, extension and skid bootstrap pin
changes in the repository. use subsystem-native status commands to investigate
a failure. there is no separate doctor or compatibility layer.

keep changes and verification proportional to this one-user system. record
unresolved work in [`docs/issues/`](docs/issues/), one file per issue; delete the
record when resolved. package-manager failures are repaired by rerunning their
native operation. skid owns its own service and release recovery.
