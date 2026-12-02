#!/usr/bin/env python3
"""Check the installed managed launch wire without contacting a provider."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path


ALIASES = {
    "codex": "codex",
    "codex-work": "codex",
    "codex-work2": "codex",
    "claude-work": "claude",
    "claude-work2": "claude",
}
WORKER = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
if args == ["--passage-protocol"]:
    print(1)
elif args == ["--session-protocol"]:
    print(os.environ.get("FIXTURE_PROTOCOL", "managed-session/2"))
elif args == ["--managed-execution"]:
    print(os.environ.get("FIXTURE_EXECUTION", "t3/0.1.13"))
else:
    state = Path(os.environ["FIXTURE_STATE"])
    scope = [os.environ.get(key, "") for key in ("HOME", "CODEX_HOME", "CLAUDE_CONFIG_DIR")]
    probing = args[0] == "--check-executable"
    if probing and any(key in os.environ for key in (
        "SKID_RESUME_THREAD", "SKID_MANAGED_SOCKET", "SKID_MANAGED_RESULTS",
        "SKID_MANAGED_INPUT_KEY_FILE", "SKID_LAUNCH_ID",
    )):
        sys.exit(90)
    if "OPENAI_API_KEY" in os.environ or "ANTHROPIC_API_KEY" in os.environ:
        sys.exit(91)
    with state.open("a") as output:
        print(json.dumps([args, scope, os.environ.get("SKID_RESUME_THREAD", "")]), file=output)
    if probing:
        if args != json.loads(os.environ["FIXTURE_GRANT"]):
            sys.exit(1)
        sys.exit(int(os.environ.get("FIXTURE_PROBE_STATUS", "0")))
"""


def check_alias(home, router, worker, alias, provider):
    account = home / ("." + alias)
    account.mkdir(mode=0o700)
    native = home / ".local/bin" / provider
    choice = [alias, provider, str(account)]
    scope = [str(home), str(account) if provider == "codex" else "",
             str(account) if provider == "claude" else ""]
    selected = [str(native), str(worker)]
    state = home / "observed.jsonl"
    model = ["--model", "a literal 'model'"]
    effort = ["--effort", "high"]
    fixed = (["--approval-policy", "never", "--sandbox", "danger-full-access"]
             if provider == "codex" else ["--permission-mode", "bypassPermissions"])
    options = fixed + model + effort
    preflight = ["--check-executable", provider, str(native)]
    workspace = home / "workspace"
    workspace_flags = ["--workspace", str(workspace)] if provider == "claude" else []
    dispatch = {
        "SKID_MANAGED_SOCKET": str(home / "fixture.sock"),
        "SKID_MANAGED_RESULTS": str(home / "results"),
        "SKID_MANAGED_INPUT_KEY_FILE": str(home / "input-key"),
        "SKID_LAUNCH_ID": "25634af0-3a36-4ed3-ade7-a1b704e70595",
    }
    failures = []

    def case(label, arguments, grant, observations, *, success=False, checking=False,
             expected_status=None, **extra):
        state.unlink(missing_ok=True)
        env = {
            "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
            "HOME": "/ambient",
            "CODEX_HOME": "/ambient/codex",
            "CLAUDE_CONFIG_DIR": "/ambient/claude",
            "OPENAI_API_KEY": "ambient-fixture-value",
            "ANTHROPIC_API_KEY": "ambient-fixture-value",
            "FIXTURE_STATE": str(state),
            "FIXTURE_GRANT": json.dumps(grant),
            **extra,
        }
        result = subprocess.run([str(router), *arguments], cwd=workspace, env=env, capture_output=True,
                                text=True, timeout=15)
        recorded = [json.loads(line) for line in state.read_text().splitlines()] if state.exists() else []
        expected_output = "".join(path + "\n" for path in selected) if success and checking else ""
        if expected_status is None:
            expected_status = (0,) if success else (64, 78)
        status = result.returncode in expected_status
        passed = status and result.stdout == expected_output and recorded == [
            [argv, scope, extra.get("SKID_RESUME_THREAD", "") if argv == effect else ""]
            for argv in observations
        ]
        print(("PASS" if passed else "FAIL"), alias, label, f"(status {result.returncode})", flush=True)
        if not passed:
            failures.append(label)

    fresh = preflight + options
    resume = preflight + ["--resume"] + options
    launch_fresh = preflight + workspace_flags + options
    launch_resume = preflight + ["--resume"] + workspace_flags + options
    check = ["check", *choice]
    launch = ["launch", *choice, *selected]
    effect = [provider, "--executable", str(native), "--socket", dispatch["SKID_MANAGED_SOCKET"],
              "--results", dispatch["SKID_MANAGED_RESULTS"], *options]
    case("fresh check with ambient resume", check + effort + model, fresh, [fresh],
         success=True, checking=True, SKID_RESUME_THREAD="ambient-thread")
    case("resume check", check + ["--resume"] + model + effort, resume, [resume],
         success=True, checking=True)
    case("fresh grant cannot resume", check + ["--resume"] + model + effort, fresh, [resume])
    case("resume grant cannot start fresh", check + model + effort, resume, [fresh])
    case("omitted effort stays omitted", check + model, fresh, [preflight + fixed + model])
    case("different effort refuses", check + model + ["--effort", "low"], fresh,
         [preflight + fixed + model + ["--effort", "low"]])
    case("duplicate model refuses", check + model + model, fresh, [])
    case("missing or empty value refuses", check + ["--model", ""], fresh, [])
    case("legacy codex override refuses", check + ["-c", 'model_reasoning_effort="high"'], fresh, [])
    case("permission override refuses", check + ["--sandbox", "read-only"], fresh, [])
    case("older worker refuses", check + model + effort, fresh, [], FIXTURE_PROTOCOL="1")
    case("different backend refuses before native contact", check + model + effort, fresh, [],
         FIXTURE_EXECUTION="native")
    case("account mismatch refuses", ["check", alias, provider, str(home)] + model + effort, fresh, [])
    case("fresh launch rechecks and dispatches", launch + model + effort, launch_fresh,
         [launch_fresh, effect], success=True, **dispatch)
    case("resume launch rechecks and dispatches", launch + effort + model, launch_resume,
         [launch_resume, effect],
         success=True, SKID_RESUME_THREAD="exact-thread", **dispatch)
    case("fresh-only grant prevents resume dispatch", launch + model + effort, launch_fresh, [launch_resume],
         SKID_RESUME_THREAD="exact-thread", **dispatch)
    case("stale worker selection refuses", ["launch", *choice, str(native), str(home)] + model + effort,
         fresh, [], **dispatch)
    case("stale native selection refuses", ["launch", *choice, str(home), str(worker)] + model + effort,
         fresh, [], **dispatch)
    if workspace_flags:
        case("workspace trust refusal prevents dispatch", launch + model + effort, launch_fresh, [launch_fresh],
             expected_status=(77,), FIXTURE_PROBE_STATUS="77", **dispatch)
    worktree = preflight + workspace_flags + fixed + ["--worktree"] + model + effort
    case("worktree unavailable prevents dispatch", launch + ["--worktree"] + model + effort, worktree, [worktree],
         expected_status=(79,), FIXTURE_PROBE_STATUS="79", **dispatch)
    return failures


def main():
    root = Path(__file__).resolve().parents[1]
    failures = []
    with tempfile.TemporaryDirectory(prefix="skid-launch-wire-") as temporary:
        home = Path(temporary).resolve()
        share = home / ".local/share/dev-server"
        worker = share / "skid-worker/bin/provider-runtime-worker"
        worker.parent.mkdir(parents=True)
        worker.write_text(WORKER)
        worker.chmod(0o700)
        router = share / "skid-agent-launch"
        shutil.copy2(root / "assets/routers/skid-agent-launch", router)
        router.chmod(0o700)
        shutil.copy2(root / "assets/memory/profile-env.sh", share / "memory-profile.sh")
        native_bin = home / ".local/bin"
        native_bin.mkdir()
        (home / "workspace").mkdir()
        for provider in set(ALIASES.values()):
            native = native_bin / provider
            native.write_text("#!/bin/bash\nexit 91\n")
            native.chmod(0o700)
        for alias, provider in ALIASES.items():
            failures.extend(check_alias(home, router, worker, alias, provider))
        assert not any((home / name).exists() for name in ("fixture.sock", "results", "input-key"))
    assert not home.exists()
    print("fixture teardown verified")
    if failures:
        raise SystemExit(f"{len(failures)} wire checks failed")


if __name__ == "__main__":
    main()
