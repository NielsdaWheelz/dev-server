# host configuration contract

`dev-server` manages `macbook` (macbook pro), `air` (macbook air), `arch`
(huawei laptop), `desktop` (gigabyte tower) and `devbox` (hetzner).
its job is to install declared state, activate affected consumers, verify the
critical result, and report mutations, deferrals, or required actions.

native ai installation and obsolete provider retirement have dated acceptance.
[the validation record](docs/ai-native-installation-validation.md) records fleet
acceptance and cleanup.

## commands and update policy

```text
./workstation apply
./workstation target
./devbox apply
./workstation {help|--help|-h}
./devbox {help|--help|-h}
```

`apply` updates rolling host packages and the canonical codex cli, bootstraps
missing claude and applies configuration. skid hosts also install skid and
maintain the codex account daemons.
working native claude is adopted without maintenance. there is no gateway-only,
configuration-only, offline or separate upgrade command. only devbox receives
skid's authoritative yaml; standalone skid owns uninstall. apply does not discard
workers or install retired herdr runtime, hooks or gates.

on macos, `workstation target` and `apply` require operator `nnandal` and
`/etc/dev-server/workstation-id`, a `root:wheel` regular file with mode `0644`
containing one `<target> <IOPlatformUUID>` line. at the console, create the
directory with `sudo install -d -o root -g wheel -m 0755 /etc/dev-server` and
write the target and the live uuid from `ioreg`. [commissioning commands](README.md#commission-a-macos-target).
commission each replacement with its own live uuid. an invalid or mismatched
binding fails before staging. for battery life and clean separation, `air` is a
pure outbound-only ssh/mosh thin client: it installs stock homebrew tmux,
shared cli/shell dotfiles, ghostty and its desktop apps, and skips local ai
tools, prompts/configs, local skid, patched tmux, agy fleet enrollment,
universal memory and codex daemon activation. run skid and coding agents on
remote hosts via ssh or mosh until skid2 is ready. `verify-mosh` requires the
commissioned `macbook`.

signed skid v0.24.2 and unified apply are deployed on macbook and devbox. their
approved terminal cutovers are complete. memory profiles and collectors pass
installed functional qualification; owner-approved profile and host deferrals
remain in the [activation issue](docs/issues/universal-memory-activation.md).
devbox also defers busy docker activation. arch has since passed cold and
repeat codex daemon activation.
remaining qualification is recorded
[here](docs/issues/unified-apply-qualification.md).

| owner | apply |
|---|---|
| homebrew | update metadata and upgrade declared formulae and casks |
| pacman/yay | full `pacman -Syu` with declared packages, then declared aur packages |
| ubuntu apt | refresh metadata and reconcile declared packages to repository candidates |
| tmux | stock homebrew on air; skid hosts stage the patched pin with `scripts/stage-tmux` and activate in the fleet quiet window |
| codex official native installer | bootstrap missing codex; maintain working native codex on every apply, then revalidate |
| skid bootstrap | verify the reviewed bootstrap, then install the latest signed stable release |
| claude official native installer | bootstrap missing claude; adopt working native claude; maintenance awaits the upstream activation fix |
| repo pins | install declared exact versions |

native package managers resolve required dependencies. arch partial upgrades
are forbidden. ubuntu unattended security updates remain independently owned
by their native service. pgvector stays exactly pinned and held. apply does not
prune undeclared packages, upgrade the distribution, recreate a vps, reboot,
log out, or kill tmux. repo-owned docker activation defers while containers
run; native package installation/upgrade scripts can still restart their
services. a host apply is not a zero-interruption guarantee. package updates
are not transactional or automatically rolled back; native package managers
own partial-install repair.

an unchanged checkout can resolve newer rolling software. already-converged
managed configuration and pinned components must be left alone. unchanged ingress
must stay untouched. native codex daemon updates may interrupt clients.
native package managers and installers
own metadata and maintenance bookkeeping. exit `0` means
all requested in-scope work completed; `2` means deferral, manual action or
unknown completion; `1` means failure;
`64` means invalid invocation. no operation is implied when omitted.

result vocabulary is `INSTALLED`, `UPDATED`, `CHANGED`, `STARTED`, `RELOADED`,
`RESTARTED`, `DEFERRED`, `ACTION`, `UP TO DATE`, and `ERROR`. emit changes/actions
and one summary; native diagnostics may pass through. report `UP TO DATE` only
when no deferral remains.

## ownership and execution

### private host ingress

`assets/security/fleet.json` declares symbolic roles, grants, independent test
expectations, and canonical ssh host/client metadata (`pro`/`macbook`,
`desktop`, `dev-server`/`devbox`, `huawei`/`arch`).
[`scripts/render-fleet-network`](scripts/render-fleet-network) combines that
spec with private `bindings.json` to emit the tailnet policy, per-mac pf
anchors, and per-workstation `ssh-fleet.conf` files containing only that
target's granted `tcp:22` peer routes. when
`~/.config/fleet-security/<target>/ssh-fleet.conf` is present on a workstation,
apply stages it, validates its OpenSSH syntax, installs it to
`~/.ssh/config.d/00-fleet` (`0600`), and ensures `~/.ssh/config` includes
`config.d/*` before the first `Host` or `Match` stanza. the administrator
reviews and activates the policy in tailscale.
[schema and desktop policy migration](docs/desktop-mosh.md#render-and-activate-the-fleet-network).
devbox retains operator ssh and private skid/memory routes. skid retains its
direct computer mesh and phone access on 8443. the two retired computers
receive no grants and their membership is revoked. air may initiate only ssh
and mosh to macbook, arch, desktop and devbox. tcp 8443 and `tag:nexus-prod` are
denied from air, and air has zero inbound overlay grants.

workstation apply installs key-only, non-root openssh for `nnandal`, preserving
keys and required local forwarding. prove fresh operator-key login before
activation; an encrypted but unloaded key is not proof of usable access.

macos owns one pf anchor and its marked root hook before apple's filter anchor.
apply stages `~/.config/fleet-security/<target>/macos.pf.conf`. macbook can fall back
to the legacy `desktop/` anchor, then to the tracked anchor if no installed skid
peer would be lost. air requires its rendered anchor. before installing root
files, apply requires the app store tailscale cli's live ipv4 and ipv6 addresses
to match the anchor's local table exactly. macbook verifies effective ssh policy
for one peer from each address family. air installs the same ssh policy and
checks it and reports an action when remote login is on.

the anchors preserve loopback, outbound state and required network control
traffic. an optional per-mac airplay table enables the scoped wi-fi exception.
macbook's reverse-path rule has an [xnu limitation](docs/issues/macos-pf-urpf-xnu.md)
on ingress provenance. no utun number or polling daemon is used. the native
boot helper owns one pf enable reference. digest, live rule text and live
table-member drift reload only the owned anchor. initial root loading is
admitted only against the observed default root filter rules. the application
firewall is also enabled.

arch owns the restrictive public zone and a public-to-docker deny policy,
preserving host-local and inter-container traffic. native strict forward-port
policy prevents docker publications bypassing the declared boundary.

devbox retains its existing provider/ufw private boundary. all host activation
requires fresh permitted and denied connections in both address families;
configuration files and native syntax checks alone are insufficient.

orchestrators select the exact host, check controller prerequisites, stage a
coherent copy of declared input bytes and modes, and verify that copy before
consumption. source edits during a run cannot mix configuration revisions.
do not repeatedly hash the same staged closure after each subsystem.

subsystems own validation of their input declarations and installed state at
the mutation boundary. orchestration must not duplicate their schemas or
reimplement their state checks in a global remote preflight. ordinary managed
configuration drift is repaired through the owning installer. credentials,
foreign sockets, and privileged ownership conflicts require explicit action.
a later subsystem failure can leave earlier changes applied; rerun after repair.
there is no whole-host transaction or duplicated all-host admission gate.

host apply stages its declared inputs, then installs packages, dotfiles, personal
policy and ai tools. skid hosts continue with memory, skid and native daemon
maintenance. the final
activation runs in a target-local one-shot so it survives the invoking daemon's
loss. an unresolved result blocks another activation; inspect
`~/.local/state/dev-server/apply.json` and actual owners before retrying. this is
not a whole-host transaction; one apply per host at a time is a precondition.
linux workstation apply selects the owned huawei laptop or gigabyte tower.
the two share the arch package machinery, kde plasma, dotfiles, provider
accounts and signed skid installer. each has its own host policy and package
manifest. both clean installations use stock arch. the tower adds steam and
the huawei has its own power policy. apply enables plasma login for the next
boot. disk installation runs separately from apply. arch elevation uses
`ARCH_PASS` through askpass, including yay. values come from the environment,
literal ignored repo `.env`, or an interactive prompt. validate credentials
before host changes.

macos applies `packages/Brewfile` then the target layer after one homebrew
metadata refresh. the pro layer supplies the patched-tmux build dependencies,
and apply verifies the installed pin. replacements follow the quiet-window
contract. the air layer supplies stock tmux.

ansible owns ubuntu packages, privileged configuration, and native handlers.
it consumes the staged controller closure and reports real changes. native
package managers own resolution and partial-install repair; there is no package
rollback layer.

`lib/common.sh` owns atomic file installation, hashes, and result rendering.
subsystems own their activation state and pending deferrals.
the shared library does not own package policy, service names, product schemas, or a
workflow engine. product configuration semantics belong to the product;
deployment declarations own host paths, pins, identities, and launch arguments.

## durable writes and activation

managed files use compare-before-write and same-filesystem atomic promotion.
verify bytes and mode before rename; preserve credentials and account state.
a managed file is entirely repo-owned except explicitly named parser-backed
keys, currently cursor's `remote.SSH.remotePlatform`, codex's `tui.status_line`
and `tui.status_line_use_colors`, claude's `statusLine` and
`cleanupPeriodDays`, and the native `jarvis-memory` MCP server entry.
`~/.zshrc` also preserves standalone skid's existing `skidbladnir managed zsh
prompt` preamble and `skidbladnir managed shell` suffix byte-for-byte. the
`# >>> ... >>>` / `# <<< ... <<<` marker pairs must be complete, unique and at
their respective file boundaries; malformed blocks stop replacement. dev-server
owns the body between them and never creates skid's blocks or reads its receipts.
intentional symlinks have explicit owners and targets; do not overwrite
conflicting foreign paths.

critical activation compares desired identity with observed/recorded active
identity, not just this run's file changes. record active identity only after
successful activation and functional verification. a config file on disk is
not proof that a running service loaded it.

active digests live at `~/.local/state/dev-server/active/<consumer>.sha256`;
root-owned ssh uses `/var/lib/dev-server/active/ssh.sha256`. digests are regular
mode-`0600` files, atomically replaced. no principal owns activation proof for a
more privileged consumer. interrupted activation must remain retryable.

| change | owning consumer action |
|---|---|
| `tmux.config` | source a running server once; store the config-only hash in its live option |
| `shell.config` | future shells |
| `claude.settings` | live claude sessions reload settings and re-run the status line |
| `desktop.session` | defer to login or manual ghostty reload |
| `ssh.config` | validate, then reload ssh |
| `docker.config` | rebuild/restart only with no running containers; otherwise defer |
| `skid.config` | write authoritative hub yaml and request ordinary `skid apply` |
| `tailscale.serve` | reconcile private mapping; no tailscale restart |
| `system.reboot` | report only |

`lib/tmux.sh` stages the verified upstream source and pane-client patch without
changing the installed client. apply verifies the installed pin and defers
activation. a signed live recovery cutover publishes the staged executable at
the unchanged service launch path while starts are paused. skid admits the exact
surviving server and verifies the unchanged service definition and runtime
bundle. only the next service start uses the new executable. a changed runtime
or service definition requires the drained procedure. skid owns empty-server
retirement and checks new service readiness against the current pin.

package installation precedes activation; dotfiles install the config first.
skid is the sole workspace recovery owner. resurrect and continuum are no longer installed or
loaded. activation removes exact owned script options and bindings in every
native key table, then reloads the managed status line. only complete commands
targeting their owned aliases or immutable generations are retired; foreign
options, unrelated commands and compound bindings remain untouched. dotfiles
remove only the two exact owned plugin symlinks, retaining snapshots and inert
generations. existing one-way tpm checkout and binding retirement remains.

the config sets server options `exit-empty off` and `exit-unattached off`.
activation observes populated and empty servers without starting an absent
server or replacing live work. its config-only identity advances after
successful retirement and reload; failure remains retryable. repeated apply
leaves converged state alone.

finish or stop any legacy restore already executing during maintenance; apply
does not hunt processes. recovery
reconstructs the workspace with fresh shells. agent history remains native and
the user resumes the desired conversation.

consumer actions remain beside their subsystem. deduplicate within one run.
never infer a restart target from arbitrary processes. native package/service
scripts retain their supported behavior; report other stale sessions/services
rather than trying to restart them. temporary candidates are cleaned on exit.

## files and ai tools

exact-host desktop/hardware policy is separate from package installation.
macos homebrew owns ghostty and its font; the repo owns its configuration.
arch policy owns its declared hardware, boot, touchpad, and desktop settings.
xorg exclusively applies the touchpad declaration at display-server startup.
every apply compares the installed file's modification time with all live xorg
process starts and reports deferred activation until the file predates them.
equal-second ordering remains deferred; exited processes are not consumers.
restart the display server or reboot to activate changes. timestamp ordering
assumes normal host clock continuity and does not verify device behavior.
macos tailscale is app-store-owned; verify and optionally start the exact app,
but never install, update, replace, or sign in to it.

git plugins use exact immutable commit generations and atomic links. do not
adopt old in-place clones. cursor extension and other exact tool declarations
remain reviewable repository inputs. no generic profile/plugin framework,
compatibility state reader, or second package manager is introduced.

each host user has one canonical native command per provider:
`owner_home/.local/bin/codex` and `owner_home/.local/bin/claude`. `owner_home` is
the managed host-user home, independent of the caller's runtime `HOME`.
provider dispatch executes
those exact paths. the configured skid commands explicitly select ordinary
account wrappers, whose account and memory-credential semantics remain owned by
dev-server. skid injects no account, permission or daemon arguments.
the canonical commands may be upstream-managed symlinks. consumers retain the
canonical path rather than a resolved release path, npm package path or copied
executable. provider exec must remain native so skid observes the provider
process directly.

| owner | responsibility |
|---|---|
| upstream native installers | executable contents, release directories, integrity, selection, update metadata and native repair |
| dev-server ai tools | run checked official installers for codex maintenance and missing claude; verify canonical native providers; install account wrappers and owned configuration |
| dev-server launch, admission and memory configuration owners | remove inherited installer provenance before canonical native codex execution |
| user and upstream settings | upstream release selectors, account channels, automatic updates and manual upgrades; no repository provider-version pin |
| skid | use existing account homes and the codex account wrapper, which execs the canonical command; verify its own integration |

use the unchanged official standalone installers at
`https://chatgpt.com/codex/install.sh` and `https://claude.ai/install.sh`.
download each requested script to a temporary file over https, reject empty or
invalid shell syntax, and check execution status. run as the host owner with
`HOME=owner_home`. codex runs with cwd=`owner_home` and closed stdin, and fixes
`CODEX_HOME=owner_home/.codex`, `CODEX_INSTALL_DIR=owner_home/.local/bin` and
`CODEX_NON_INTERACTIVE=1`. claude bootstrap unsets `CLAUDE_CONFIG_DIR`.
inherited work-account context must not redirect the shared installation.
keep account wrappers ahead of canonical commands in the managed shell path.

codex installer execution clears the exact five provenance keys below, fixes
`CODEX_INSTALL_DAEMON_ONLY=0`, and unsets `CODEX_INSTALL_DEFER_SELECTION`,
`CODEX_INSTALL_IF_LATEST` and `CODEX_INSTALL_IF_CURRENT`. this requests the cli
without conditional-selection shortcuts. preserve upstream release/transport
selectors, including `CODEX_RELEASE`; absent a release selector, upstream's
default is latest. upstream owns layout, integrity, selection and bookkeeping.

| canonical command state | apply behavior |
|---|---|
| absent | invoke its official native installer; revalidate canonical native command/version; report `INSTALLED` |
| working native codex | run the checked official installer even when healthy; revalidate; report `UPDATED` only for a before/after version difference, including a downgrade |
| working native claude | adopt it without installer, updater or release lookup; retain personal update policy |
| broken link, invalid executable or conflicting script (including npm launchers) | preserve the path; report concrete native repair `ACTION`, status `2`; do not maintain it |

failed download, installer execution or post-install admission is `ERROR`, status
`1`. earlier completed operations remain applied; partial upstream state may
remain. report repair; no fallback or automatic rollback. equal versions emit
no provider mutation event and prove only no observed version change, not newest.
codex maintenance needs network access and may advance the version on an
unchanged checkout; normal apply can fail. admission validates the native
executable and expected provider version output without requiring a particular
version, absolute symlink target or release
directory schema. the canonical command is the installation interface.

on each host, apply also installs the antigravity cli at
`owner_home/.local/bin/agy`. bootstrap runs the checked official installer from
`https://antigravity.google/cli/install.sh` in a temporary home, verifies the native
binary and publishes it at the canonical path. an existing regular native
binary is maintained with `agy update` using the owner's home. apply verifies the
resulting version and reports installation, version change or unchanged version.
an invalid canonical command or symlink produces an `ACTION` for manual repair.
the operator owns sign-in, migration, uninstallation and cleanup of legacy
launchers or gemini cli. the human entry point is `~/bin/agy`; an accepted
antigravity profile uses the same launcher. capture-only deployment uses the
native `~/.gemini` state root. capture and access have separate grants.
when access is enabled, apply installs the native streamable http
`jarvis-memory` entry in mode `0600` `~/.gemini/config/mcp_config.json`.
the entry uses `serverUrl` with the declared origin and slashful `/v1/mcp/`,
`disabled: false` and the scoped bearer in `headers.Authorization`. apply
migrates the owned legacy stdio entry, updates an owned http entry on token
rotation and removes the owned entry on disconnect. apply renders two-space
json, preserves unrelated entries and reports action on a conflicting entry.
apply removes old helper files and filters the agy grant from installed
`clients.env`. the agy launcher clears inherited memory bearer variables.
after verifying the collector and publishing `current`, apply prunes other
collector release directories.

the sealed `agy-research` launcher denies kernel reads and writes to the
personal mcp registry, `~/Documents/code/prompts` and
`~/.gemini/antigravity-cli/mcp`. its tool policy denies mcp and restricts reads
to the assigned corpus.

claude maintenance is deferred because its native updater can return success
after launcher activation fails. preserve bootstrap/adoption until the
[upstream activation contract](docs/issues/claude-native-update-activation.md)
is corrected. normal apply must not invoke a claude updater. codex's direct
`update` command can hide installer-download failure through its shell pipeline;
the [pipeline issue](docs/issues/codex-self-update-pipeline.md) explains why apply
uses the checked official script instead.

installation ownership is independent of account selection. the three owned
native invocation sites remove exactly `CODEX_MANAGED_BY_NPM`,
`CODEX_MANAGED_BY_BUN`, `CODEX_MANAGED_BY_PNPM`,
`CODEX_MANAGED_BY_VITE_PLUS` and `CODEX_MANAGED_PACKAGE_ROOT` from the child
environment, including empty and `0` values. no wildcard removal; wrappers
render the managed owner home.

| native invocation owner | preserved context and execution |
|---|---|
| account wrappers published by `ai_install_codex_profiles` in `lib/ai-tools.sh` | bare `codex` preserves nonempty `CODEX_HOME`, otherwise selects `owner_home/.codex`; work/work2 force their named homes; select only that account's memory credential and exec canonical codex with literal `"$@"` |
| codex branch of `ai_native_version` | retain fixed owner home, `.codex`, native admission and version validation; remove provenance only from the inspection child |
| codex subprocess in `assets/memory/profile-config.py` | retain private staging home, native `mcp add/remove`, owned-key validation and publication; remove provenance from its copied environment |

sanitation emits no message and changes no parent environment or running client.
claude behavior, unrelated environment, arguments and existing errors/exit status
remain unchanged. ordinary launches use the native account wrappers. skid
agent launches use the managed router and the same named account homes. skid no
longer installs replacement provider functions. direct canonical invocations and external
package internals remain outside these owned boundaries.

normal workstation/devbox apply is the checked codex maintenance path.
upstream installation detection cannot find the shared installation when
`CODEX_HOME` selects a work account;
[the upstream issue](docs/issues/codex-installation-discovery.md) records that
remaining limitation. preserve simple profile wrappers; do not parse updater
arguments or create more cli installations. manual claude maintenance remains
upstream-owned and cannot promise strict activation-failure propagation; use
personal context and cwd rather than a work/project override. official installer
reruns use the same installation context as bootstrap.
a canonical selection change reaches future cli invocations without a dev-server
edit, skid reapply or gateway restart. existing processes retain their loaded code
until upstream activation or an operator action. ordinary apply updates the
account daemons through native commands, but does not change release-channel or
auto-update settings, configure npm's prefix or enforce ai-specific node/npm
minimum versions. host package declarations still own node/npm where needed.

ordinary host apply owns providers, account wrappers and daemon maintenance. upstream
cli/protocol changes can still need integration maintenance; shared canonical
paths are not a promise of compatibility with every future release.

`ai_install_codex_profiles` owns codex wrapper rendering/publication and the shared
memory credential helper. callers provide the existing owner home/assets context,
prepare directories and admit native codex. `ai_install_profiles` validates the
declared claude wrapper first, calls the codex owner, then publishes `claude-work`
and `claude-work2`. no skid identity plugin is staged or published.
full host apply retains that composition; provider-specific publication adds no
public command or selector.

`codex` preserves a nonempty `CODEX_HOME`, defaulting to `owner_home/.codex`;
the named work commands force `owner_home/.codex-work` or
`owner_home/.codex-work2`. each executes the canonical cli with unchanged
arguments. `ai-profile` supplies `claude-work` and `claude-work2`; bare
claude resolves to its existing native executable. normal homes remain
`.codex`, `.codex-work`, `.codex-work2`,
`.claude`, `.claude-work` and `.claude-work2`, with existing override and account-selection
semantics. they are shared user state.
preserve authentication, configuration, history, memories, plugins and trust.
named claude wrappers select their matching `CLAUDE_CONFIG_DIR` and own bearer.
new homes require their own login.

`assets/skidbladnir/config.yaml` declares the profile keys, labels and order
as personal desired state. command values are exactly `codex`, `codex-work`,
`codex-work2`, `claude-work` and `claude-work2`. the skid release supplies the managed launcher, worker and provider adapters.
dev-server supplies the native provider tools, account homes and fleet settings.
[cutover](docs/managed-session-cutover.md)

bare terminal-owned codex respects inherited `CODEX_HOME`; named work
wrappers force their normal homes. managed conversation custody belongs to
the host.

interactive zsh aliases independently retain their ordinary permission flags.
skid owns generic shell startup integration. dev-server no longer ships copied
shell-init/terminal-context code or injects provider aliases into skid shells.
provider settings and hooks remain personal configuration, not skid prerequisites.

the private [`NielsdaWheelz/prompts` repo](https://github.com/NielsdaWheelz/prompts)
owns personal coding prompts. its `sync` publishes `AGENTS.md` or `CLAUDE.md`
to the codex, claude and antigravity account homes for new sessions.
on devbox, publish native account configuration and prompt files only while
jarvis and its contained host are stopped. atomic prompt replacement invalidates
the contained host's file masks. restart the same-release host and verify the
effective thread before cognition resumes.

`assets/claude/statusline.sh` is installed as
`~/bin/claude-statusline`, and all three claude account `settings.json` files carry a
repo-owned `statusLine` key pointing at it. `cleanupPeriodDays` is globally
36,500 days on all three claude homes, before any memory activation. this retains
other claude application data too; disk consumption is the deliberate cost.
every other settings
key, authentication, history, project instructions, and skills remain user-owned.
status line updates apply live.
every host invokes `ai_install` for its declared target and installs the same
display-only statusline command. its single row shows directory, git branch or
detached commit, model and effort, and context use. it appends the used
percentages returned by `~/.local/bin/skid claude-usage` in 5h, 7d, fable order.
that command reads the active login's local cache and skid's saved fleet
readings. each percentage stays until a newer measurement for the same account
replaces it. a missing helper or a login with no known usage leaves the session
fields visible.
at a known width, drop trailing quota items until the full suffix fits with
four cells of margin. the desktop usage band owns reset countdowns.

## universal memory host configuration

the configured native machines are macbook, arch, desktop and devbox.
each machine uses its own collector configuration and credentials. the
installer verifies the collector declares the intended machine before applying
its bundle. air runs no local coding agents and skips ai tools and memory
staging and installation.
[desktop enrollment](README.md#enroll-the-desktop).

jarvis hosts the single archive/tree/view/search library and private memory
server. dev-server owns its host configuration, not another server, corpus,
database, collector state store or inference service. the accepted product
contract is jarvis's `docs/universal-memory.md`; jarvis's public `MemoryConfig`
validator owns admission and sharing semantics.

the declaration contains the twenty-four native `(machine, account)` lanes and
`(devbox, jarvis)`. one common recipient/processor declaration governs recorded
controller sharing authorizations. admission and connection are independent;
unresolved controllers, authorizations and client identities remain disabled.
the checked-in declaration denies every lane. nexus application access is a
separate consumer handoff: native developer profiles do not grant nexus chats
access or capture nexus conversations.

the optional `nexus-owner` backend client is separate from these lanes.
the same declaration names its configured viewer uuid, controller/authorization,
independent connection, note admission and capture, and complete nexus model
processor labels. required `capture` and nullable `capture_bearer_sha256` extend
that declaration; jarvis validates the shared authority and distinct hashes.
render two private files from it:

- `nexus/client.json`: `{client,owner_user_id,mcp_url,bearer,connect,admit,capture,processors}`
  for every configured owner, even when disconnected; `bearer` is null exactly
  when `connect=false`. api and interactive workers use this file for admission
  and optional memory tools. it contains no upload credential.
- `nexus/capture.json`: `{owner_user_id,capture,admit,base_url,bearer}` only when
  `capture && admit`; otherwise null. its upload-only bearer belongs to the
  existing nexus background worker, which receives no memory read/save bearer.

both files are literal null when the client is undeclared. no retired
`Present`/`Absent` wrapper is accepted. `base_url` is the same private origin as
the mcp endpoint, with no path, query or userinfo. `capture:nexus-owner` and
`client:nexus-owner` are separate identities in the existing credential source;
explicit rotation changes only the named active identity. disabling a scope
removes its hash and published secret while retaining its private credential
for later authorized re-enablement. no native host receives either nexus token.

nexus owns private publication, validates matching owner/admit/capture fields,
and mounts `MEMORY_CLIENT_CONFIG_PATH` only for api/interactive workers and
`MEMORY_CAPTURE_CONFIG_PATH` only for the background publisher. release inputs
are `NEXUS_MEMORY_CLIENT_CONFIG` and `NEXUS_MEMORY_CAPTURE_CONFIG`; compose uses
`NEXUS_MEMORY_CAPTURE_CONFIG_FILE` at `/run/secrets/nexus-memory-capture.json`.
capture is future-only and independent of `connect`; it grants no model tools.
sharing changes remain stopped maintenance: drain admitted runs before changing
owner/capture settings, retain pending exports on disable, and re-enable only
the same source. historical import and owner migration remain out of scope.

`scripts/memory-config.py` renders one private deployment bundle from the
operator's declaration and existing credentials, using the pinned jarvis
package's public validators. the first explicit rendering mints missing random
256-bit `jmem_` capture/client bearers; later rendering preserves them. rotation
is explicit. secrets and generated bundles live under ignored `secrets/memory/`,
never checked-in assets. the server declaration contains only sha-256 hashes.
configuration changes use jarvis's stopped maintenance boundary; an ordinary
host apply cannot establish controller permission or rotate credentials.

ordinary apply consumes the rendered host bundle when supplied, installing one
collector as the owner: launchd on macbook, systemd user units on arch, desktop and devbox.
the collector uses an exact qualified jarvis source revision and locked
dependencies. central and collector releases are independently qualified against
their shared capture, configuration and api contracts; their application
revisions need not match. preparing a new collector release requires ordinary
git read access to the pinned public universal-memory source under the owner
account. build credentials are never copied into the deployment bundle,
collector environment or native profiles. dependency preparation fails before
profile/service changes and removes its newly owned incomplete candidate.
it sweeps every thirty seconds without overlap, has no inference
or database credentials, and keeps progress in central postgres. an absent
bundle or pending release records an action; neither activates collection.
ordinary convergence preserves credentials and leaves a matching active
collector alone. changed collector inputs restart only this collector; failed
activation leaves its active digest unchanged.

connected profiles receive a scoped bearer and a native `jarvis-memory`
streamable http entry. codex and claude use the private client environment
and the declared `/v1/mcp` endpoint. agy uses its private registry and
`/v1/mcp/` to avoid redirects. native configuration owners preserve unrelated
settings. memory reconciliation leaves existing sessions running. verify each
connection in a fresh session.

on devbox, memory shares private HTTPS 8443 with skid and owns only
`/v1/memory` and `/v1/mcp` in tailscale serve. each forwards to its identical
path on `http://127.0.0.1:8768`; both `/v1/mcp` and `/v1/mcp/` must reach jarvis.
reuse the existing serve inspector/mutator, reject funnel or a foreign handler,
and preserve skid's root handler and every other port/path. the private bundle
uses `https://<devbox-tailnet-host>:8443` as its origin. the privileged
deployment principal owns that mutation. jarvis's listener and postgres remain
loopback-only. jarvis deployment owns the server declaration at
`/etc/jarvis/memory.json`, service maintenance and source cutover. configuring
these files is source delivery; fleet installation, actual authorization and
production activation retain their own qualification.

### native memory orientation

the jarvis mcp server owns memory orientation guidance in its instructions and
tool descriptions. the personal coding prompt carries the startup cue to
complete one frozen `memory_view` before task work or delegation, using inherited
orientation when sufficient. the lifecycle and outage contract lives in
[jarvis's memory spec](https://github.com/NielsdaWheelz/jarvis/blob/main/docs/universal-memory.md#orientation-lifecycle-and-outages).
qualify fresh-session behavior before replacing installed prompts that embed the
former guidance. see the [rollout record](docs/issues/memory-orientation-rollout.md).

## codex daemon ownership

upstream codex owns each account daemon, discovery, packages, selection and
updates. apply uses each `codex`, `codex-work` and `codex-work2` wrapper in
order: native `app-server daemon start` (start/reuse), plain `update`, then
`version`. a failed or uncertain operation stops dependent work and requires
inspection before retry. no forced restart or `--from-cli` pin is added; cli and
daemon versions may differ. upstream activation may interrupt clients; a running
version proves neither conversation continuity nor that settings requiring a
restart were loaded. managed sessions read native daemon status. an explicit, qualified account-wide
control can start, restart or stop the selected daemon.
account homes, credentials and history remain upstream-owned. native installers
own their supported cleanup; no independent daemon-package sweep is performed.

on linux, each native start or update runs in a user scope that can outlive the
activation job. the worker retains its activation lock. after the job exits,
apply reads each successfully maintained account's running version and compares
it with the version selected by its native updater. if the caller disconnects,
`python3 lib/activation.py check` can complete the pending reads from the staged
inputs. a missing socket or version mismatch requires operator attention.

ubuntu provisions the distro's bubblewrap apparmor profile and verifies user,
network and pid namespace creation. the host keeps both the unprivileged
user namespace and unconfined profile transition restrictions enabled.
earlyoom remains enabled and prefers preserving codex and claude. compare its
active arguments with the installed policy so interrupted activation is
repaired on the next apply; unchanged policy does not restart the service.
the development account's user manager uses `OOMScoreAdjust=-100`, which makes
systemd's default adjustment for its child services zero. apply activates this
without restarting user workloads and removes the former inherited +200 within
that manager's service tree, preserving other adjustments and login sessions.
linux skid gateways restart after unexpected clean exits as well as failures;
explicit service stops remain stopped.

the former shared codex runtime is retired. its service/helper/configuration
files, exact old discovery links and former client access grants are absent.
cleanup-only deployment code is deleted; apply preserves native discovery and
never stops jarvis to accommodate that removed runtime.

jarvis cognition recovery is a separate owner task, using a selected upstream
account daemon. worker deployment and herdr retirement can proceed
with jarvis stopped. this change supplies no cognition implementation or
readiness claim; jarvis activation and resume require their own acceptance.
worker control uses the matching skid cli and live installed state described below.

## deployment identity

`dev_server_home_dir` defaults to `$HOME`; shared provider and dotfile paths stay
owned by that host user. skid's installer owns its xdg paths, services, dependency
validation, shell integration and private tailscale routes. dev-server supplies
no service labels, ports, bearer, generated fleet roster or product host config.
`dev_server_render_assets DIR` only fixes the staged asset root; each owner
renders its own declarations. source bytes/modes remain coherent before use.

## jarvis session client and retirement

jarvis uses the same skid cli, launch, send and result as any other caller. its
installer verifies the enrolled cli digest and mounts live skid state read-only
at `/run/jarvis-skid-state` for the service uid. the service retains
`ProtectHome=true` and `NoNewPrivileges=true`. jarvis owns that installation
and verifies fleet inventory under its service identity. settle old actions and
qualify the matching release pair before reopening intake.
[cutover sequence](docs/managed-session-cutover.md)

herdr and herdr-mobile retirement is complete; cleanup-only code is deleted.
ordinary apply does not discard workers or recreate retired products. preserve
unrelated settings, ssh access, serve handlers, native accounts/history and
permanent signing backups. dated evidence remains in
[the validation record](docs/gateway-separation-validation.md).

## skid installation

`lib/skidbladnir.sh` downloads the reviewed bootstrap named by
`assets/skidbladnir/bootstrap-pin.json`, verifies its sha256, and passes the
reviewed signed release version and source sha. the signed archive must match
both before the installer changes services or selects the release. apply checks
the installed identity again after startup.
an absent reviewed release yields action required before apply proceeds on a
skid host. the signed skid release includes its managed session runtime.
skid owns installation, dependencies, runtime admission,
readiness and eligible release cleanup. a terminal-runtime replacement requiring
maintenance returns action required; host apply never stops tmux or rewrites its
checkpoint. an incompatible or unauthenticated release fails rather than changing
trust.

only devbox receives `assets/skidbladnir/config.yaml` at its authoritative xdg
configuration path, followed by `skid apply`. macbook, arch and desktop consume
the ordinary installer and enrolled state; they receive no copied desired yaml. membership,
order and stable machine handles belong to skid's `connect`/`join`, never a
second roster here. omit shell to retain each host's login shell, and omit
desktop default to retain self-selection. `terminal: ghostty` keeps the mac's
ghostty notification handling. the yaml names no hub; devbox is the hub because
it bootstraps the fleet and the other computers join it. a coding profile declares a provider, exact
installed alias and account home. the gateway uses the installed router for
selected executable admission. the worker owns native operation qualification,
and skid owns the writer claim for reopening a saved conversation. see the
[managed cutover](docs/managed-session-cutover.md).

the committed yaml is the whole desired hub yaml except `android_push`, whose
firebase client options include a google api key that stays out of this public
repository. when present, `${XDG_CONFIG_HOME:-~/.config}/dev-server/skidbladnir-android-push.yaml`
holds only that top-level block: a host-owned private file, mode `0600`, outside
git. apply appends it to the committed yaml and installs the result; a file with
any other top-level key is refused. the retired complete override,
`dev-server/skidbladnir.yaml`, is refused while present. service-account private
key bytes remain in the separately configured private file.

normal upgrades preserve skid/private state and provider data. standalone
`skid uninstall` is a separate explicit operation and retains its drain
requirement; host apply reinstalls declared skid. there is no legacy reader,
automatic conversion or repository-owned release rollback.

## devbox boundary

for an absent server: reject any existing named tailnet peer, create with the
steady private firewall, and wait for cloud-init to establish tailscale and the
deployment principal. enroll the unique named peer's openssh host key over the
tailnet into a private candidate. all subsequent connections check that key
strictly. promote it only after cloud-init succeeds, tailscale ssh is confirmed
disabled, and the operator key authenticates. then run ansible. neither the
cloud firewall nor ufw opens public ssh, including on failed creation. a new
server brings a new host key; explicitly enroll its verified identity.

initial enrollment trusts the peer name authenticated by tailscale's control
plane; it does not cryptographically bind the peer to a hetzner server id.
the operator must keep that name unambiguous during creation. if creation stops
before trust promotion, use the hetzner console to repair cloud-init/tailscale
and verify `/etc/ssh/ssh_host_ed25519_key.pub`, then enroll the verified key
locally under `dev-server`. rerunning uses the strict existing-server path.

for an existing server: strict tailnet openssh as `dev-server-deploy`, steady
cloud firewall, ansible. never open public ssh or reset known host keys. the
only preflight mutation is repair of the exact steady hetzner firewall to close
unexpected ingress. hetzner and tailnet observations are authoritative;
there is no executable or duplicate local cloud-state file.

hetzner firewall and ufw independently deny public application/ssh ingress.
when ufw is inactive, rebuild its persisted boundary before enabling it.
validate ssh configuration before reload. keep operator `niels` unprivileged;
only the distinct deployment principal/key has ansible elevation. missing
github enrollment is a manual action, not automatic account/key mutation.

rootless docker activation identity covers package version, generated unit,
and daemon config. immediately verify zero running containers before rebuilding
or restarting; otherwise defer and do not record activation success.

system docker hosts nexus production independently of developer rootless docker.
the root-controlled socket is `/var/run/docker.sock`; production callers select
it explicitly through `dev-server-deploy` elevation. `niels` has no effective
sudo grant or system-socket access. removal includes inherited cloud-init grants;
preserve the separately keyed deployment login before demotion.

dev-server owns cryptsetup, bounded persistent journald, required
directories and numeric container ownership, the private credential underlay and
system-engine availability. it requires nexus's reviewed boot-guard script,
unit and docker drop-in before engine activation; nexus owns those files, its
compose/slice, encrypted account, release, database/roles, backups and recovery.
an idle system engine remains enabled. no host apply mutates nexus application
state, starts a release or unlocks credentials.

development login scopes and rootless docker are bounded at `user-1000.slice`.
system services need their own classification: any retained ci runner gets a
development budget, while jarvis cognition remains production despite sharing
the developer uid. limits must preserve required production headroom and are
qualified against concurrent work; shared disk exhaustion remains a host-wide
risk. nexus keeps its existing backend leaf limits and separate postgres image.

provide utc time, postgresql 16, exactly qualified/held pgvector, the locked
`jarvis` account, and base ownership at `/opt/jarvis` and `/var/lib/jarvis`.
jarvis creates `/etc/jarvis` and manages its ownership, permissions, and contents.
it owns its release, environment, database/roles, migrations, service,
credentials, backups, and recovery. preserve those contents and nexus
state. jarvis is independent of developer rootless docker and is not an apply
postcondition.

the jarvis host also installs `file`, poppler's pdf utilities and `pandoc` for
native attachment inspection. python supplies ordinary csv/text handling.
jarvis owns original storage, cache permissions and the native read-only mount;
these packages add no extraction service or application activation.

a reviewed pgvector pin change authorizes the exact package upgrade or rollback
on apply. refresh package metadata, install the declared version and keep it
held. the signed postgresql archive supplies older pgvector builds for the
declared postgres major. jarvis qualifies application and database compatibility.
apply requires the exact pin.

## verification and development

package-manager success proves the requested package operation. additional
checks prove touched service activation, gateway authenticated health/executable,
credential preservation, private serve/ssh ingress, absent bootstrap exposure,
and required host/account boundaries. report pending login, reboot, container,
and tmux activation. no separate doctor duplicates these checks.

there is no retained test suite or repository ci workflow. for each bounded code
change, verify the finding, write a temporary integration or live test, define
the change, and compare behavior before and after it. review adversarially,
remove the temporary test, and record evidence and limitations in the pr.
commit, push, merge, and clean up before starting the next slice. run syntax
and native checks appropriate to the boundary; temporary tests do not provide
ongoing regression coverage.

use each owned workstation for its physical hardware acceptance. a service check is not a
provider model turn or device acceptance claim.

keep implementation proportional to the single-user fleet. prefer native
mechanisms and explicit subsystem contracts. add abstraction only when it
absorbs real complexity or enforces a named invariant. atomicity, credentials,
host-key continuity, private ingress, and standalone signed skid installation are retained.
record unresolved work in `docs/issues/`, one file per issue, and remove resolved
records. completed deployment plans and cutover instructions belong in git history.

