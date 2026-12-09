#!/usr/bin/env python3
"""Temporary release gate. Uses only a disposable home and native fixture."""
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile

REPO = Path(__file__).resolve().parents[1]


def run(home, *args, rc=0):
    env = dict(os.environ, HOME=str(home), dev_server_home_dir=str(home), XDG_DATA_HOME=str(home / ".local/share"))
    result = subprocess.run(args, cwd=REPO, env=env, text=True, capture_output=True)
    if result.returncode != rc:
        raise AssertionError(f"{Path(args[0]).name}: got {result.returncode}, expected {rc}: {result.stdout} {result.stderr}")
    return result.stdout


def check_apply(home, rc):
    run(home, "bash", "-c", """
source lib/common.sh
source lib/ai-tools.sh
ai_run_native_installer() { echo unexpected-stock-install >&2; return 91; }
ai_install_codex
""", rc=rc)


def archive(root, image, target, broken=""):
    path = root / ("kit-" + (broken or "valid") + ".tar.gz")
    meta = {"layoutVersion": 1, "version": "0.174.0", "target": target, "variant": "codex",
            "entrypoint": "bin/codex", "execServer": "bin/codex-exec-server",
            "resourcesDir": "codex-resources", "pathDir": "codex-path"}
    files = {"bin/codex": image, "bin/codex-exec-server": b"exec", "bin/codex-code-mode-host": b"host",
             "codex-path/rg": b"rg", "codex-resources/voice/lib/provider": b"voice",
             "codex-package.json": json.dumps(meta).encode()}
    if platform.system() == "Linux":
        files["codex-resources/bwrap"] = b"bwrap"
    if broken == "missing":
        del files["codex-path/rg"]
    with tarfile.open(path, "w:gz") as kit:
        for name in ("bin", "codex-path", "codex-resources"):
            info = tarfile.TarInfo(name)
            info.type = tarfile.DIRTYPE
            kit.addfile(info)
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.mode = 0o755 if name != "codex-package.json" else 0o644
            info.size = len(data)
            kit.addfile(info, io.BytesIO(data))
        if broken == "link":
            info = tarfile.TarInfo("codex-resources/voice/other")
            info.type = tarfile.SYMTYPE
            info.linkname = "/tmp"
            kit.addfile(info)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def prove(root, home):
    target = {"Darwin": "aarch64-apple-darwin", "Linux": "x86_64-unknown-linux-musl"}[platform.system()]
    source, executable = root / "version.c", root / "tiny"
    source.write_text('#include <stdio.h>\nint main(int n, char **v) { puts("codex-cli 0.174.0"); }\n')
    run(home, "cc", str(source), "-o", str(executable))
    image = executable.read_bytes()
    kit, sha = archive(root, image, target)
    tool = str(REPO / "scripts/provision-codex-receiver")
    skid = home / ".local/share/skidbladnir"
    signed = skid / "releases" / "private-fixture"
    (signed / "providers").mkdir(parents=True)
    (skid / "current").symlink_to(signed)
    pin = signed / "providers/codex-receiver.sha256"
    standalone = home / ".codex/packages/standalone"
    old = standalone / "releases" / ("0.174.0-" + target)
    (old / "bin").mkdir(parents=True)
    # The old mapped process and release must survive the single selection change.
    oldexe = old / "bin/codex"
    source.write_text('#include <stdio.h>\nint main(void) { puts("ready"); fflush(stdout); return getchar() == EOF; }\n')
    run(home, "cc", str(source), "-o", str(oldexe))
    current = standalone / "current"
    current.symlink_to(old)
    links = home / ".local/bin"
    links.mkdir(parents=True)
    visible = links / "codex"
    visible.symlink_to(current / "bin/codex")
    with subprocess.Popen([visible], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as live:
        try:
            assert live.stdout.readline() == b"ready\n" and live.poll() is None, "fixture writer never became ready"
            run(home, tool, str(kit), sha, rc=1)
            pin.write_text("0" * 64 + "\n")
            run(home, tool, str(kit), sha, rc=1)
            pin.write_text(hashlib.sha256(image).hexdigest() + "\n")
            run(home, tool, str(kit), "f" * 64, rc=1)
            for problem in ("link", "missing", "target"):
                badkit, badsha = archive(root, image, "wrong" if problem == "target" else target, problem)
                run(home, tool, str(badkit), badsha, rc=1)
            assert current.resolve() == old and list(old.parent.iterdir()) == [old]
            run(home, tool, str(kit), sha)
            check_apply(home, 0)
            generation = current.resolve()
            assert generation == standalone / "releases" / ("receiver-" + sha)
            assert visible.read_bytes() == image, "wrong selected executable"
            assert oldexe.is_file(), "retained release disappeared"
            assert live.poll() is None, f"verified prior image exited: {live.returncode}"
            inode = current.lstat().st_ino
            run(home, tool, str(kit), sha)
            assert current.lstat().st_ino == inode
            (generation / "codex-resources/voice/lib/provider").write_bytes(b"drift")
            check_apply(home, 2)
            run(home, tool, str(kit), sha, rc=1)
            assert current.lstat().st_ino == inode and live.poll() is None
        finally:
            if live.poll() is None:
                live.stdin.write(b"x")
                live.stdin.flush()
            assert live.wait(timeout=5) == 0
    run(home, "bash", "-c", """
source lib/common.sh
source lib/ai-tools.sh
dedicated="$HOME/.codex/packages/app-server-daemon/current/bin/codex"
legacy="$HOME/.codex/packages/standalone/current/bin/codex"
printf '{"status":"started","managedCodexPath":"%s"}' "$dedicated" | ai_codex_daemon_result start "$dedicated" || exit 1
printf '{"status":"started","managedCodexPath":"%s"}' "$legacy" | ai_codex_daemon_result start "$dedicated" && exit 1
exit 0
""")


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        home = root / "home"
        home.mkdir()
        check_apply(home, 2)
        if "--guard-only" in sys.argv:
            return
        prove(root, home)
    assert not root.exists()
    print("private fixture passed and removed")
    if os.getenv("REHEARSAL_EVIDENCE_DIR"):
        evidence = Path(os.environ["REHEARSAL_EVIDENCE_DIR"])
        (evidence / "provision.json").write_text(json.dumps({"platform": platform.platform(),
            "scopedNativeFixture": True, "originalProcessSurvived": True, "fixtureRemoved": True,
            "cases": ["missing pin", "wrong pin", "wrong archive digest", "unsafe member", "missing helper",
                      "wrong target", "apply", "idempotence", "helper drift", "daemon separation"]}, indent=2) + "\n")


if __name__ == "__main__":
    main()
