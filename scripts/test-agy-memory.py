#!/usr/bin/env python3
"""Exercise native agy memory reconciliation and research isolation."""

import json
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent.parent
PROFILE_CONFIG = ROOT / "assets/memory/profile-config.py"
URL = "https://dev-server.example.invalid:8443/v1/mcp"
BEARER = "JARVIS_MEMORY_ANTIGRAVITY_PERSONAL_BEARER"
TOKEN = "jmem_" + "a" * 64
OTHER_SERVER = {"command": "allowed", "args": ["café"]}
OTHER_CLIENT = "export JARVIS_MEMORY_CODEX_PERSONAL_BEARER=jmem_" + "b" * 64 + "\n"


def native(token=TOKEN, url=URL + "/"):
    return {"disabled": False, "headers": {"Authorization": "Bearer " + token}, "serverUrl": url}


class AgyMemoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.bundle = self.home / "bundle"
        self.bundle.mkdir()
        self.collector = self.bundle / "collector.json"
        self.collector.write_text(json.dumps({"machine": "macbook", "service_url": URL.removesuffix("/v1/mcp"), "homes": {}}))
        (self.bundle / "collector.env").write_text("")
        self.profiles = self.bundle / "profiles.json"
        self.clients = self.bundle / "clients.env"
        self.clients.write_text(OTHER_CLIENT + f"export {BEARER}={TOKEN}\n")
        self.target = self.home / ".gemini/config/mcp_config.json"
        self.config = self.home / ".config/jarvis-memory"
        self.legacy = {"command": "/bin/sh", "args": [str(self.config / "agy-launch")]}
        # Stand in for the collector config loader. The renderer itself is unmodified.
        jarvis = self.home / "jarvis"
        jarvis.mkdir()
        (jarvis / "__init__.py").touch()
        (jarvis / "collector.py").write_text(
            "import json\nfrom types import SimpleNamespace\n"
            "class CollectorConfig:\n"
            "    @staticmethod\n"
            "    def load(path):\n"
            "        return SimpleNamespace(**json.loads(path.read_bytes()))\n"
        )
        self.env = dict(os.environ, HOME=str(self.home), dev_server_home_dir=str(self.home),
                        dev_server_assets_root=str(ROOT / "assets"), PYTHONPATH=str(self.home))

    def declare(self, connect):
        profile = {"account": "antigravity-personal", "provider": "antigravity",
                   "state_root": str(self.home / ".gemini"), "connect": connect, "bearer_env": BEARER, "url": URL}
        self.profiles.write_text(json.dumps([] if connect is None else [profile]))

    def registry(self, entry=None):
        self.target.parent.mkdir(parents=True, exist_ok=True)
        servers = {"other": OTHER_SERVER}
        if entry is not None:
            servers["jarvis-memory"] = entry
        self.target.write_text(json.dumps({"mcpServers": servers}) + "\n")

    def render(self, connect=True):
        self.declare(connect)
        output = Path(tempfile.mkdtemp(dir=self.home))
        result = subprocess.run([sys.executable, PROFILE_CONFIG, self.profiles, self.collector, self.home, output],
                                env=self.env, capture_output=True, text=True, check=True, umask=0o022)
        return output, result.stdout

    def assert_registry(self, path, entry=None):
        servers = {"other": OTHER_SERVER}
        if entry is not None:
            servers["jarvis-memory"] = entry
        self.assertEqual(path.read_text(encoding="utf-8"),
                         json.dumps({"mcpServers": servers}, indent=2, ensure_ascii=False) + "\n")

    def assert_candidate(self, output, rows, entry=None):
        self.assertEqual({path.name for path in output.iterdir()}, {"antigravity-personal"})
        candidate = output / "antigravity-personal"
        self.assertEqual(rows, f"{candidate}\t{self.target}\n")
        self.assertEqual(stat.S_IMODE(candidate.stat().st_mode), 0o600)
        self.assert_registry(candidate, entry)

    def test_fresh_staging_preserves_other_servers(self):
        self.registry()
        self.assert_candidate(*self.render(), native())

    def test_desktop_leaves_headerless_registry_untouched(self):
        collector = json.loads(self.collector.read_bytes())
        collector["machine"] = "desktop"
        self.collector.write_text(json.dumps(collector))
        self.registry({
            "disabled": False,
            "serverUrl": "https://dev-server.tail6340bd.ts.net:8445/v1/mcp/agy-personal",
        })
        before = self.target.read_bytes(), self.target.stat().st_ino
        for connect in (True, False, None):
            with self.subTest(connect=connect):
                output, rows = self.render(connect)
                self.assertEqual(rows, "")
                self.assertEqual(list(output.iterdir()), [])
                self.assertEqual((self.target.read_bytes(), self.target.stat().st_ino), before)

    def test_adds_missing_server_map_and_keeps_top_level_settings(self):
        self.target.parent.mkdir(parents=True)
        self.target.write_text('{"other": [1, 2]}')
        output, _ = self.render()
        self.assertEqual(json.loads((output / "antigravity-personal").read_bytes()),
                         {"other": [1, 2], "mcpServers": {"jarvis-memory": native()}})

    def test_migrates_relay_and_rotates_owned_tokens(self):
        old = "jmem_" + "c" * 64
        for entry in (self.legacy, native(old), dict(native(old, URL), disabled=True)):
            with self.subTest(entry=entry):
                self.registry(entry)
                self.assert_candidate(*self.render(), native())

    def test_owned_entries_disconnect(self):
        for entry in (self.legacy, native(), native(url=URL)):
            with self.subTest(entry=entry):
                self.registry(entry)
                self.clients.unlink(missing_ok=True)
                self.assert_candidate(*self.render(connect=False))

    def test_foreign_entries_fail_closed(self):
        for entry in (
            native(url="https://different.example.invalid/v1/mcp/"),
            {"command": "/bin/false"},
            dict(native(), extra=True),
            dict(native(), headers={"Authorization": f"Bearer {TOKEN}", "Added": "foreign"}),
            native("jmem_invalid"),
        ):
            self.registry(entry)
            before = self.target.read_bytes(), self.target.stat().st_ino
            for connect in (True, False):
                with self.subTest(entry=entry, connect=connect):
                    output, rows = self.render(connect)
                    self.assertEqual(rows, "")
                    self.assertEqual({path.name for path in output.iterdir()}, {"agy-action"})
                    self.assertEqual((self.target.read_bytes(), self.target.stat().st_ino), before)

    def test_duplicate_registry_members_fail_closed(self):
        self.target.parent.mkdir(parents=True)
        self.target.write_text('{"mcpServers":{"other":{"command":"one","command":"two"}}}')
        output, rows = self.render()
        self.assertEqual(rows, "")
        self.assertEqual({path.name for path in output.iterdir()}, {"agy-action"})

    def test_invalid_bundle_bearer_fails_closed(self):
        self.registry(self.legacy)
        before = self.target.read_bytes()
        for line in ("", f"export {BEARER}=jmem_invalid\n", f"export {BEARER}={TOKEN}\n" * 2):
            self.clients.write_text(OTHER_CLIENT + line)
            output, rows = self.render()
            self.assertEqual(rows, "")
            self.assertEqual({path.name for path in output.iterdir()}, {"agy-action"})
            self.assertEqual(self.target.read_bytes(), before)

    def test_apply_installs_private_registry_and_removes_relay_artifacts(self):
        self.config.mkdir(parents=True)
        for name in ("agy-launch", "agy-relay.py"):
            (self.config / name).touch()
        self.registry(self.legacy)
        self.target.chmod(0o644)
        self.declare(True)
        pin = json.loads((ROOT / "assets/memory/release-pin.json").read_bytes())["revision"]
        release = self.home / ".local/share/jarvis-memory" / ("release-" + pin)
        retired = release.with_name("release-" + "0" * 40)
        unrelated = release.with_name("release-not-a-revision")
        retired.mkdir(parents=True)
        unrelated.mkdir()
        current = release.with_name("current")
        current.symlink_to(retired.name)
        binaries = release / ".venv/bin"
        binaries.mkdir(parents=True)
        (binaries / "jarvis-memory-collector").touch(mode=0o700)
        runner = binaries / "python"
        # Stub only the live endpoint probe, first deferring then accepting activation.
        runner.write_text('#!/bin/sh\nif [ "$1" = - ] && [ "$#" = 2 ]; then exit "$TEST_PROBE_STATUS"; fi\n'
                          'exec "$TEST_PYTHON" "$@"\n')
        runner.chmod(0o700)

        def apply(probe_status=0):
            env = dict(self.env, TEST_PIN=pin, TEST_PYTHON=sys.executable, TEST_PROBE_STATUS=str(probe_status))
            return subprocess.run(["bash", "-c", """
                set -euo pipefail
                source lib/common.sh
                source lib/memory.sh
                git() { [[ "$3" == rev-parse && "$4" == HEAD ]] && printf '%s\n' "$TEST_PIN"; }
                dev_server_stop_service() { :; }
                dev_server_service_state() { printf 'active\n'; }
                systemctl() { :; }
                memory_install arch macbook "$1"
                """, "test", self.bundle], cwd=ROOT, env=env, capture_output=True, text=True)

        for probe_status in (1, 0):
            with self.subTest(probe_status=probe_status):
                # Byte-identical native entries also need their mode repaired.
                self.target.chmod(0o644)
                result = apply(probe_status)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assert_registry(self.target, native())
                self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
                self.assertEqual(retired.exists(), bool(probe_status))
                self.assertEqual(current.resolve(), retired if probe_status else release)
                self.assertTrue(release.is_dir())
                self.assertTrue(unrelated.is_dir())
        self.assertEqual((self.config / "clients.env").read_text(), OTHER_CLIENT)
        self.assertFalse((self.config / "agy-launch").exists())
        self.assertFalse((self.config / "agy-relay.py").exists())

        self.registry({"command": "/bin/false"})
        before = self.target.read_bytes(), self.target.stat().st_ino
        result = apply()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("ACTION", result.stdout)
        self.assertIn("memory.agy", result.stdout)
        self.assertEqual((self.target.read_bytes(), self.target.stat().st_ino), before)

    def test_research_sandbox_denies_prompts_and_mcp_cache(self):
        work = self.home / "assignment"
        work.mkdir()
        with patch.dict(os.environ, dict(self.env, JARVIS_MEMORY_CLAUDE_PERSONAL_BEARER="inherited")):
            launch = runpy.run_path(str(ROOT / "assets/routers/agy-research"))["open_terminal"]
            with patch.dict(launch.__globals__, checked_native=lambda: (Path("/bin/sh"), "digest"),
                            checked_grant=lambda _: (work, {"skid": "/skid"}, self.home / "settings.json")), \
                    patch("os.chdir"), patch("os.execve") as execute:
                launch(work, "/bin/sh", "digest")
        policy = execute.call_args.args[1][2]
        self.assertFalse(any(key.startswith("JARVIS_MEMORY_") for key in execute.call_args.args[2]))
        reads, writes = policy.split("(deny file-write* ")
        for private in (self.home / "Documents/code/prompts", self.home / ".gemini/antigravity-cli/mcp"):
            with self.subTest(private=private):
                selector = f"(subpath {json.dumps(str(private))})"
                self.assertIn(selector, reads.split("(deny file-read* ")[-1])
                self.assertIn(selector, writes)
                if sys.platform == "darwin":
                    private.mkdir(parents=True)
                    protected = private / "fixture"
                    protected.write_text("private")
                    for operation in ('cat "$1"', ': >> "$1"'):
                        result = subprocess.run(["/usr/bin/sandbox-exec", "-p", policy,
                                                 "/bin/sh", "-c", operation, "test", protected],
                                                capture_output=True)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(b"Operation not permitted", result.stderr)


if __name__ == "__main__":
    unittest.main()
