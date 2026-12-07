# devbox apply hides ansible task failures

on 2026-12-06, `./devbox apply` at `001e9081` reported only that ansible
exited 2 and deleted its captured output. the typed result stream survived but
did not identify the failed task. a diagnostic rerun with a private
`ANSIBLE_LOG_PATH` showed that the ai tools task stopped because the
`workspace_assets` role had not staged `routers/skid-agent-launch`.
the role fix was verified separately on devbox.

resolved when a failing role exposes the task and a safe diagnostic, or points
to a retained private log, without changing the apply exit or exposing secrets
from `no_log` tasks.
