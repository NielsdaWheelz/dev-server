# publish the optional codex worktree helper

the native retained-account checkout browser needs the upstream-manager sidecar for list, status and removal. fresh worktree creation through t3 uses the upstream thread launch operation. the sidecar release selection is currently empty. [selection](../../assets/skidbladnir/codex-worktree-pin.json)

build from the pinned source and frozen rust lock with `scripts/package-codex-worktree ARTIFACT_DIRECTORY`. this emits the executable and a manifest of source, toolchain, target and digest. the installer checks the target, checksum and protocol before placing it alongside the selected worker interpreter. [builder](../../scripts/package-codex-worktree) · [installer](../../lib/ai-tools.sh)

close this issue after immutable release artifacts exist for the intended targets, their digests are in the selection, and the installed worker completes the qualified retained operations against an isolated real checkout. keep a dirty or unverified checkout intact.
