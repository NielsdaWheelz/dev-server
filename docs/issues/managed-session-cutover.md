# qualify the installed gateway release

workstation and devbox apply select skid v0.38.0. the bootstrap forwards the pinned source to the signed executable. the bundled worker comes from the same source as the gateway. [release selection](../../assets/skidbladnir/bootstrap-pin.json)

close this issue after the published platform archives verify with only the v2 root manifest and a normal apply on each required host demonstrates the gateway and its bundled worker on both native providers. check the supported callers before reopening writes. [cutover procedure](../managed-session-cutover.md)

## native agy inventory cutover

adding one agy profile to the hub affects every inventory reader, including hosts that never enroll an agy account. the released host validator rejects the provider and the released jarvis reader rejects the fleet response. leave `~/.config/dev-server/skidbladnir-agy-fleet-account` absent through staging.

publish the pinned provider-runtime and universal-memory revisions, then the kernel, then jarvis. run the collector installer from the dev-server candidate with an empty uv cache and the declared github origins. publish dev-server last. keep each pinned commit reachable through release or re-pin its consumers after a squash or rebase.

merging dev-server changes the next ordinary apply. an unreachable collector revision stops later workstation and devbox activation steps. verify the actual merged jarvis tree before releasing it.

before creating that marker, record the running revision of every active gateway, desktop, android and jarvis inventory reader. submit the candidate inventory with agy and an existing provider to each reader. both rows must remain visible with the correct available operations. an offline member must upgrade and pass this check before rejoining the fleet. record the actual results with the fleet release evidence. a local worktree or a tested parser alone does not establish installed compatibility.
