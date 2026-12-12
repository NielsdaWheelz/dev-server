# native memory orientation rollout

the handoff to server-owned guidance requires jarvis mcp deployment and cold-start
qualification with the startup cue from the private prompts repo. the november
2026 evidence below covers the previous local guidance. it recorded one
cursor-continuation deviation and left arch unverified.

original problem: optional retrieval required agents to recognize missing history
before looking for it. initial orientation wording also allowed task work to
start before the view. the final shared guidance leads with startup orientation,
separates it from optional provider-local recall, and explicitly orders task-file
reads, commands, edits and delegation after complete frozen-view pagination.

## previous source

the retired local asset was an exact snapshot of the upstream native orientation
guidance plus one terminal newline. the immutable source is
[`c79cf1c03fa801291f9e6dee0384c6586a98d015`](https://github.com/NielsdaWheelz/universal-memory/blob/c79cf1c03fa801291f9e6dee0384c6586a98d015/src/universal_memory/tools.py):
4,648 bytes, sha-256
`fabc89711bdd4f7f312fbf5207bb2ef46696a91860bc21155a559c187f352e15`.
jarvis's `docs/universal-memory.md#orientation-lifecycle-and-outages` owns the
common lifecycle, coverage, note and outage contract. automatic capture and
shared-tree merges remain host-owned; this change adds no store or dependency.

[source pr 222](https://github.com/NielsdaWheelz/dev-server/pull/222) merged the
initial adoption as `cec89b0e4200d2521ec59db84ed64692f693178d`.
[startup repair pr 223](https://github.com/NielsdaWheelz/dev-server/pull/223)
merged the final snapshot as `d3b5c7a792008ddadb733d50aa106cfc0cbfa7c0`.
each merged tree equaled its reviewed source tree. source checks and installed
session evidence are reported separately below.

source verification, 2026-11-17:

- the snapshot matched the export from its immutable git object. the safe ast
  evaluator resolved prior string constants and concatenation without importing
  dependencies. common affirmative and save guidance remain byte-identical.
- the former installer passed isolated checks with all six
  accounts connected, each individually connected, all disconnected and no
  client configuration. exact bytes, `0600`, idempotent inodes/mtimes, removal of
  disconnected guidance and preservation of unrelated files passed. all three
  host declarations include the six intended profiles; they share this installer.
- independent review confirmed lifecycle and distribution. its note-retry finding
  was fixed upstream before adoption: external retries use the same submission
  id and identical arguments, including association; host-bound saves retain
  host-owned identity and recovery. shell syntax and diff checks passed.

## installed publication

all six codex and claude account prompt files were checked on each online host.
each final instruction file was 12,682 bytes, mode `0600`, sha-256
`8590c23d7d2c3cd2359bd4184d7c57e3ed63a5a0ef586e803d5d88280a205bae`.
devbox's managed memory asset also matched the source above, mode `0644`.

| host | final publication evidence, 2026-11-17 |
| --- | --- |
| macbook | six exact files; sixteen protected configuration/authentication/collector files unchanged at publication |
| devbox | six exact files and managed asset; eighteen protected files unchanged at publication |
| arch | skid unavailable; bounded ssh still timed out at 18:21Z; no writes |

protected comparisons include hashes, modes and inodes. after native session
checks, provider-owned `.claude-work/.claude.json` differed from the publication
baseline on both online hosts; the checks do not attribute its writer. those files
were retained, not restored. publication preservation does not claim unchanged
runtime state after launching sessions.

devbox publication requires a stopped application, passive observer and contained
host because atomic replacement invalidates existing file masks. after the final
explicit runtime-owner handoff, publication held `/opt/jarvis/.deploy.lock`,
restarted contained pid `3731846` at `18:17:16Z`, and passed service-identity
`codex-host verify` without generation. the application and observer remained
stopped at handback. selected release
`0c3edfc5bd102ae6db5e8f9768dc2ff0b6309530` and mapping sha-256
`9ef16fd0a753d2bae00f14ef111816baef8245cdec5eacfd3e2ea56fec4ed98d`
were unchanged. the runtime owner independently verified publication, initialized
fresh capture at `18:19:19Z`, and started the same application at `18:19:29Z`,
pid `3735981`, active/success with zero restarts. its stopped/restart receipts
preserve canonical resume 9, the pending genuine fixture and gmail cursor, with
no entered native/action/work/read/outbox obligations. memory availability
returned. no canonical control, migration, provider/collector upgrade or source-cut
reset was performed by this publication.

## loaded-session qualification

initial marker probes on both hosts showed codex reading the task without a view
and claude reading concurrently with tool discovery. a substantive macbook review
confirmed claude reading task source before finishing orientation. this motivated
the shared startup repair. an initially restricted codex review blocked memory
access; that probe mode is not evidence of an ordinary-profile connection failure.

final probes review the same small code fixture through each provider's ordinary
configured shell alias, without a model override. raw tool ordering is the
criterion; an agent's self-report is insufficient.

| host/profile | final observed result |
| --- | --- |
| macbook/codex-work | three calls, two unique pages of one snapshot, `[0,3664)`, admitted 6,556; complete before task work; exit 0 |
| macbook/claude-work | two pages of one snapshot, `[0,3664)`, admitted 6,556; oversized retained results read in full before task work; exit 0 |
| devbox/codex-work | three calls: first snapshot abandoned, second completed in two pages; `[0,3693)`, admitted 7,118; complete before task work; exit 0 |
| devbox/claude-work | two pages of one snapshot, `[0,3693)`, admitted 7,118; retained first page read in full before task work; exit 0 |

devbox codex opened a new snapshot instead of continuing the first cursor. it
subsequently completed the second snapshot without observed splicing, but this
did not follow the partial-read continuation instruction. the startup ordering
check passed; complete adherence to the guidance is not established. no further
wording change or publication window was taken on this evidence.

private receipts retain native session identifiers, transcript hashes, cursor
bounds and tool order. original native histories remain intact. qualification
evidence stays outside central memory, whose final reset is owned by the separate
runtime journey. complete ready coverage is not proof that capture is caught up.
these bounded sessions establish observed ordering, not general reliability or
useful recall. compaction/child behavior, stale cursors and outages were not
exercised live by this change; their required behavior comes from the common
contract and remains subject to separate qualification.

resolve by verifying server guidance in `initialize` and `server/discover` and
qualifying ordinary cold starts with cue-only prompts before replacing the
installed local guidance.
check complete frozen-view pagination before task work, inherited orientation
across compaction and delegation, stale cursors and explicit outage disclosure.
after qualification, run `sync` from the private `NielsdaWheelz/prompts` repo
once per host, including arch when reachable. use the stopped-host procedure on
devbox. see the
[orientation contract](../../SPEC.md#native-memory-orientation) and the
[activation record](universal-memory-activation.md).
