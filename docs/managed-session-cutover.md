# managed session cutover

the signed skid release includes the host runtime and both provider adapters. dev-server installs the release and the native tools, then applies the fleet’s enrolled profiles. jarvis uses the same skid session actions as a person.

## select a release

1. select the signed skid release containing the managed worker. verify the source and artifact digests.
2. obtain a signed skid release from its release pipeline. verify each platform artifact, release source and bootstrap checksum. record the approved tag and exact source in the release pin. a null release causes workstation and devbox apply to stop before changing the host. [release pin](../assets/skidbladnir/bootstrap-pin.json) · [release checks](issues/managed-session-cutover.md)
3. in isolated state, run the normal installer and verify an ordinary terminal, agent start, exact resume, send, acknowledgement and wait on the final caller/host pair. verify old peers and incompatible workers cannot create a managed session. check desktop, physical android and jarvis on their supported paths. keep credentials and operator inventories private.

## replace an installed host

1. pause jarvis intake, peer dispatch and old desktop, phone and cli writers on all affected hosts. keep ssh and terminal services running. verify each caller is fenced, including old clients that can create terminals.
2. observe outstanding actions using their original ids. settle result and acknowledgement work through the old release. preserve drafts, exact provider/account/thread identities, tmux pane lifetimes and receipts. an ambiguous reply requires observation. unresolved work needs explicit disposition.
3. retire verified idle workers through their supported handshake. for older workers, obtain an explicit disposition and proof that the writer exited. preserve live native terminals, their scrollback and any uncertain writer claim.
4. stop the old gateway at its launchd or user-systemd boundary. on the existing hub, stage the fleet yaml plus the existing private android push block at `${XDG_CONFIG_HOME:-$HOME/.config}/skidbladnir/config.yaml`. the installer reads this file before the later provisioner reconciliation. drop the retired profile fields `managed` and `resume_command`, preserve previously accepted shell and profiles, and keep a private copy of the prior file. independently managed settings need the same scoped edit.
5. run normal apply on the hub, then each execution host. verify the expected signed gateway, bundled worker and exact account. keep a host fenced if it requests a terminal restart or its provider binding differs.
6. compare surviving pane lifetimes and thread custody with the inventory. verify fresh and resumed managed sessions and terminal access before reopening each caller. a lost reply from an old terminal client needs an inventory check before another creation.
