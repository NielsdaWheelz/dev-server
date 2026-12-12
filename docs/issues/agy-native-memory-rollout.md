# qualify native agy memory on macbook

the temporary-home tests cover registry migration, rotation, disconnect,
bearer scrubbing and research kernel denials. the installed agy client's
native connection and cold-start behavior still need live proof.

after an authorized macbook rollout of pr 4 with `connect: true, admit: false`,
open a fresh ordinary agy session. verify `/mcp` lists `jarvis-memory`, an
unprompted turn completes a multipage `memory_view` before task reads, and
zoom, open and search work. verify `memory_save_note` is rejected for the
mcp-only grant. confirm a sealed research session cannot access the personal
registry, prompts checkout, mcp cache or memory endpoint.

merge and apply pr 5 only after that qualification passes and all resident
stdio relays have exited. after an authorized retirement apply, verify that
stale helpers are removed, fresh codex, claude and agy sessions can read
memory, and nexus reads and background uploads still work.
