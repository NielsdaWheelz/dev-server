# managed session cutover

this release uses one host-local t3 service per execution host. skid owns caller identity, terminal lifetime, drafts and action receipts. t3 owns the application thread, provider instance and upstream turn. dev-server installs their exact executable revisions and declares each account. [host provisioning](skid-t3-host-provisioning.md) · [fleet yaml](../assets/skidbladnir/config.yaml)

## select a release

1. select an immutable worker source available from the public repository. the installer uses its frozen dependency lock and checks passage protocol `1`, session protocol `managed-session/2` and execution backend `t3/0.1.13`. [worker pin](../assets/skidbladnir/worker-pin) · [installation](../lib/ai-tools.sh)
2. obtain a signed skid release from its release pipeline. verify each platform artifact, release source and bootstrap checksum. record the approved tag and exact source in the release pin. a null release causes workstation and devbox apply to stop before changing the host. [release pin](../assets/skidbladnir/bootstrap-pin.json) · [release checks](issues/managed-session-cutover.md)
3. in isolated state, run the normal installer and verify an ordinary terminal, agent start, exact resume, send, acknowledgement and wait on the final caller/host pair. verify old peers and incompatible workers cannot create a managed session. check desktop, physical android and jarvis on their supported paths. keep credentials and operator inventories private.

## replace an installed host

1. pause jarvis intake, peer dispatch and old desktop, phone and cli writers on all affected hosts. keep ssh and terminal services running. verify each caller is fenced, including old clients that can create terminals.
2. observe outstanding actions using their original ids. settle result and acknowledgement work through the old release. preserve drafts, exact provider/account/thread identities, tmux pane lifetimes and receipts. an ambiguous reply requires observation. unresolved work needs explicit disposition.
3. retire verified idle workers through their supported handshake. for older workers, obtain an explicit disposition and proof that the writer exited. preserve live native terminals, their scrollback and any uncertain writer claim.
4. stop the old gateway at its launchd or user-systemd boundary. on the existing hub, stage the fleet yaml plus the existing private android push block at `${XDG_CONFIG_HOME:-$HOME/.config}/skidbladnir/config.yaml`. the installer reads this file before the later provisioner reconciliation. drop the retired profile fields `managed` and `resume_command`, preserve previously accepted shell and profiles, and keep a private copy of the prior file. independently managed settings need the same scoped edit.
5. run normal apply on the hub, then each execution host. verify the expected signed gateway, pinned worker, local t3 origin and exact account. keep a host fenced if it requests a terminal restart or its provider binding differs.
6. compare surviving pane lifetimes and thread custody with the inventory. verify fresh and resumed managed sessions and terminal access before reopening each caller. a lost reply from an old terminal client needs an inventory check before another creation.

## account and checkout operations

the installed `skid-agent-launch check ALIAS PROVIDER AUTH_HOME` resolves the native executable and reviewed worker before launch. include the options the gateway will send, including explicit model, effort, resume and workspace when applicable. success returns both paths. provisioning checks the exact named wrapper and account home in t3 settings. the worker checks the live t3 environment, provider instance and account before opening a session. [launch router](../assets/routers/skid-agent-launch)

a fresh t3 worktree uses upstream thread launch. the optional native codex sidecar serves separate retained-account checkout operations. its release selection can remain empty while those operations are unavailable. [sidecar package](issues/codex-worktree-package.md)
