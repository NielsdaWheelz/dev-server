# codex home startup shadows the work memory profile

on macbook and devbox, start native codex work2 0.174.0 with cwd set to the
user's home. `/mcp` reports jarvis-memory failed and the startup warning
names the missing **personal** bearer. the work2 wrapper correctly exports
only the work2 bearer and the installed work2 config names that bearer.
codex treats the personal `~/.codex/config.toml` as project config at home,
so the personal server settings shadow the work profile. the same launch
from the dev-server checkout opened a known shared record on each host.
both home and checkout test prompts and replies were captured.

workaround: launch from the intended repository instead of the home
directory. regenerating private bundles would not fix config precedence.

resolved when native work2 started at home reads shared memory under the
work2 identity, without exporting another profile's credentials or breaking
memory reads from a repository. recheck other profile pairs before deploying
a shared launcher fix.
