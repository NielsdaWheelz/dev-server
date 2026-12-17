#!/usr/bin/env python3
"""Exercise v1 wrapper compatibility and research isolation."""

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


class AgyMemoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.env = {"HOME": str(self.home), "PATH": os.environ["PATH"]}

    def test_codex_conflict_still_replaces_v1_helper(self):
        stub = self.home / ".local/share/dev-server/memory-profile.sh"
        stub.parent.mkdir(parents=True)
        stub.write_text("exit 99\n")
        codex = self.home / ".local/bin/codex"
        codex.parent.mkdir()
        codex.write_text("#!/bin/sh\nexit 1\n")
        codex.chmod(0o700)

        result = subprocess.run(["bash", "-euc", """
            source lib/common.sh
            source lib/ai-tools.sh
            ai_install macbook
        """], cwd=ROOT, env=self.env, capture_output=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(b"ACTION  AI tool codex", result.stdout)
        self.assertEqual(stub.read_bytes(), (ROOT / "assets/memory/profile-env.sh").read_bytes())
        subprocess.run(["/bin/bash", "-euc", """
            source "$HOME/.local/share/dev-server/memory-profile.sh"
            jarvis_memory_profile_env "$HOME" claude-work
        """], env=self.env, check=True)

    def test_profile_reinstall_preserves_plain_urls_and_v1_launchers(self):
        stub = self.home / ".local/share/dev-server/memory-profile.sh"
        stub.parent.mkdir(parents=True)
        stub.write_text("exit 99\n")
        url = "https://dev-server.example.invalid:8445/v1/mcp/"
        profiles = {}
        for name in ("codex", "codex-work", "codex-work2"):
            profiles[self.home / f".{name}/config.toml"] = f'[mcp_servers.jarvis-memory]\nurl = "{url}{name}"\n'
        for name in ("claude", "claude-work", "claude-work2"):
            path = ".claude.json" if name == "claude" else f".{name}/.claude.json"
            profiles[self.home / path] = json.dumps({"mcpServers": {"jarvis-memory": {"type": "http", "url": url + name}}})
        profiles[self.home / ".gemini/config/mcp_config.json"] = json.dumps(
            {"mcpServers": {"jarvis-memory": {"serverUrl": url + "agy-personal"}}})
        for path, contents in profiles.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents)
        for provider in ("agy", "claude", "codex"):
            native = self.home / ".local/bin" / provider
            native.parent.mkdir(exist_ok=True)
            native.write_text('#!/bin/sh\n[ "$1" = --version ] || exit 64\n'
                              '[ -z "${JARVIS_MEMORY_CLAUDE_PERSONAL_BEARER+x}" ] || exit 1\n'
                              'echo launched\n')
            native.chmod(0o700)

        subprocess.run(["bash", "-euc", """
            source lib/common.sh
            source lib/ai-tools.sh
            ai_install_dirs
            for pass in 1 2; do
                ai_install_profile_stub
                ai_install_profiles
            done
            source "$HOME/.local/share/dev-server/memory-profile.sh"
            jarvis_memory_profile_env
        """], cwd=ROOT, env=self.env, stdout=subprocess.DEVNULL, check=True)
        self.assertEqual(stub.read_text(), "jarvis_memory_profile_env() { return 0; }\n")
        self.assertEqual(stat.S_IMODE(stub.stat().st_mode), 0o644)
        for path, contents in profiles.items():
            self.assertEqual(path.read_text(), contents)
        self.assertFalse((self.home / ".config/jarvis-memory").exists())
        # A shell started before the cutover can still export the personal bearer.
        env = dict(self.env, JARVIS_MEMORY_CLAUDE_PERSONAL_BEARER="inherited")
        for command in ("agy", "claude-work", "claude-work2", "codex", "codex-work", "codex-work2"):
            with self.subTest(command=command):
                result = subprocess.check_output([self.home / "bin" / command, "--version"], env=env)
                self.assertEqual(result, b"launched\n")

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
