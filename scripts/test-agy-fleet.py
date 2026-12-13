#!/usr/bin/env python3
"""Verify Antigravity enrollment, observer and hub config publication."""

import contextlib
import io
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent.parent
AGY = ROOT / "assets/routers/agy-enrollment"
OBSERVER = ROOT / "assets/routers/agy-observer"
ACCOUNT = "owner@example.invalid"


class AgyFleetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.marker = self.home / ".config/dev-server/skidbladnir-agy-account"
        self.settings = self.home / ".gemini/antigravity-cli/skid-managed/settings.json"
        self.native = self.settings.parent.parent / "settings.json"
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / ".config"),
                        dev_server_home_dir=str(self.home), dev_server_root=str(ROOT),
                        dev_server_assets_root=str(ROOT / "assets"))

    def enroll(self, target="macbook", address=ACCOUNT, user="nnandal"):
        output = io.StringIO()
        with patch.dict(os.environ, self.env), patch("sys.argv", [str(AGY), "apply", target]), \
                patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO((address + "\n").encode()))), \
                patch("pwd.getpwuid", return_value=pwd.struct_passwd((user, "", 0, 0, "", "", ""))), \
                contextlib.redirect_stdout(output):
            runpy.run_path(str(AGY))["main"]()
        return output.getvalue().strip()

    def observe(self, verb):
        return subprocess.run([OBSERVER, verb], env=self.env, capture_output=True)

    def test_subscriber_launcher_scrubs_memory_bearers(self):
        helper = self.home / ".local/share/dev-server/memory-profile.sh"
        helper.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / "assets/memory/profile-env.sh", helper)
        native = self.home / ".local/bin/agy"
        native.parent.mkdir()
        native.write_text('#!/bin/sh\n[ "$1" = --version ] || exit 64\nexec /usr/bin/env\n')
        native.chmod(0o700)
        bearer_names = {f"JARVIS_MEMORY_{account}_BEARER" for account in (
            "CODEX_PERSONAL", "CODEX_WORK", "CODEX_WORK2", "CLAUDE_PERSONAL", "CLAUDE_WORK",
            "CLAUDE_WORK2", "ANTIGRAVITY_PERSONAL", "CAPTURE",
        )}
        env = dict.fromkeys(bearer_names, "inherited")
        env["HOME"] = str(self.home)
        result = subprocess.run([ROOT / "assets/routers/agy", "--version"], env=env,
                                capture_output=True, text=True, check=True)
        child_names = {line.partition("=")[0] for line in result.stdout.splitlines()}
        self.assertFalse({name for name in child_names if name.startswith("JARVIS_MEMORY_")})

    def test_adopts_matching_enrollment_and_keeps_exact_workspace_trust(self):
        self.marker.parent.mkdir(parents=True)
        self.marker.write_text(ACCOUNT.upper() + "\n")
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text(json.dumps({"auth": {"vendorSetting": 2}, "other": "kept"}))
        self.assertEqual(self.enroll(), "changed")
        self.assertEqual(self.marker.read_text(), ACCOUNT.upper() + "\n")
        value = json.loads(self.settings.read_bytes())
        self.assertEqual(value["auth"], {"type": "oauth-personal", "vendorSetting": 2})
        self.assertEqual(value["other"], "kept")
        self.assertIs(value["useG1Credits"], False)
        self.assertIs(value["enableTerminalSandbox"], True)
        self.assertEqual(value["toolPermission"], "request-review")
        self.assertEqual(value["trustedWorkspaces"], [])
        for path in [self.marker, self.settings]:
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

        workspace = self.home / "directory with spaces"
        workspace.mkdir()
        alias = self.home / "alias"
        alias.symlink_to(workspace)
        subprocess.run([AGY, "trust", alias], env=self.env, check=True, capture_output=True)
        self.assertEqual(json.loads(self.settings.read_bytes())["trustedWorkspaces"], [str(workspace)])
        previous = self.settings.read_bytes(), self.settings.stat().st_ino
        self.assertEqual(self.enroll(target="desktop"), "")
        self.assertEqual((self.settings.read_bytes(), self.settings.stat().st_ino), previous)

    def test_conflicts_keep_existing_files_and_other_login_unenrolled(self):
        with self.assertRaisesRegex(ValueError, "requires the niels login"):
            self.enroll(target="devbox", user="jarvis")
        self.assertFalse(self.marker.exists())
        publication = self.marker.with_name("skidbladnir-agy-fleet-account")
        publication.parent.mkdir(parents=True)
        publication.write_text("different@example.invalid\n")
        with self.assertRaisesRegex(ValueError, "publication account differs"):
            self.enroll(target="devbox", user="niels")
        publication.write_text(ACCOUNT + "\n")
        self.assertEqual(self.enroll(target="devbox", user="niels"), "changed")
        settings = self.settings.read_bytes()
        with self.assertRaisesRegex(ValueError, "existing antigravity account differs"):
            self.enroll(target="arch", address="another@example.invalid")
        self.assertEqual(self.settings.read_bytes(), settings)
        conflict = b'{"enableTerminalSandbox": false}\n'
        self.settings.write_bytes(conflict)
        with self.assertRaisesRegex(ValueError, "enableTerminalSandbox"):
            self.enroll()
        self.assertEqual(self.settings.read_bytes(), conflict)

    def test_air_admits_the_local_operator(self):
        with self.assertRaisesRegex(ValueError, "requires the nnandal login"):
            self.enroll(target="air", user="niels")
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.enroll(target="air"), "changed")
        self.assertEqual(self.marker.read_text(), ACCOUNT + "\n")
        self.assertEqual(self.enroll(target="air"), "")

    def test_observer_readiness_checks_current_receipt_and_status_line(self):
        skid = self.home / ".local/bin/skid"
        skid.parent.mkdir(parents=True)
        skid.write_text("#!/bin/sh\nexit 99\n")
        skid.chmod(0o700)
        receipt_dir = self.home / ".local/share/dev-server"
        receipt_dir.mkdir(parents=True)
        self.native.parent.mkdir(parents=True)
        original = {"statusLine": {"command": "echo owner", "type": "command"}}
        self.native.write_text(json.dumps(original))
        self.assertEqual(self.observe("check").returncode, 89)
        self.assertEqual(self.observe("install").returncode, 0)
        before = self.native.read_bytes()
        self.assertEqual(self.observe("check").returncode, 0)
        self.assertEqual(self.native.read_bytes(), before)
        self.native.write_text(json.dumps({"statusLine": {"command": "echo changed"}}))
        self.assertEqual(self.observe("check").returncode, 87)
        self.assertEqual(self.observe("install").returncode, 87)
        self.assertEqual(self.observe("remove").returncode, 0)
        self.assertEqual(json.loads(self.native.read_bytes())["statusLine"]["command"], "echo changed")

    def test_private_staging_and_provisioning_revision(self):
        source = self.home / "source"
        copy = self.home / "copy"
        source.mkdir()
        copy.mkdir()
        account = source / "secrets/skidbladnir/agy-account"
        staged = copy / account.relative_to(source)

        def shell(command, *arguments):
            return subprocess.run(
                ["bash", "-c", "set -euo pipefail; source lib/common.sh; source lib/skidbladnir.sh; " + command,
                 "test", *arguments], cwd=ROOT, env=self.env, capture_output=True,
            )

        stage = 'skidbladnir_stage_agy_input "$@"'
        self.assertEqual(shell(stage, source, copy).returncode, 0)
        self.assertFalse(staged.exists())
        account.parent.mkdir(parents=True)
        account.write_text(ACCOUNT + "\n")
        account.chmod(0o644)
        self.assertNotEqual(shell(stage, source, copy).returncode, 0)
        self.assertFalse(staged.exists())
        account.chmod(0o600)
        self.assertEqual(shell(stage, source, copy).returncode, 0)
        self.assertEqual(staged.read_text(), ACCOUNT + "\n")
        self.assertEqual(stat.S_IMODE(staged.stat().st_mode), 0o600)

        shutil.copytree(ROOT / "lib", copy / "lib")
        shutil.copytree(ROOT / "assets", copy / "assets")
        revision = 'skidbladnir_provisioning_revision "$@"'
        expected = shell(revision, ROOT)
        self.assertEqual(expected.returncode, 0, expected.stderr)
        (copy / "assets/skidbladnir/retired-release.json").write_text("{}\n")
        installed = shell(revision, copy)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertEqual(installed.stdout, expected.stdout)
        for dependency in ("assets/skidbladnir/config.yaml", "assets/skidbladnir/bootstrap-pin.json",
                           "assets/skidbladnir/agy-assignment-reader-pin",
                           "assets/routers/agy", "assets/routers/agy-observer", "assets/routers/agy-research",
                           "assets/memory/profile-env.sh"):
            with self.subTest(dependency=dependency):
                path = copy / dependency
                contents = path.read_bytes()
                path.write_bytes(contents + b"\n")
                current = shell(revision, copy)
                self.assertEqual(current.returncode, 0, current.stderr)
                self.assertNotEqual(current.stdout, expected.stdout)
                path.write_bytes(contents)

    @unittest.skipUnless(os.environ.get("SKID_FLEET_TEST_BINARY"), "set SKID_FLEET_TEST_BINARY to the candidate")
    def test_hub_installs_only_a_valid_composed_candidate(self):
        skid = self.home / "skid"
        # Run the candidate's real offline parser. The fixture has no live hub.
        skid.write_text('#!/bin/sh\n[ "$1" = apply ] || exec "$SKID_FLEET_TEST_BINARY" "$@"\n')
        skid.chmod(0o700)
        assets = self.home / "assets"
        assets.mkdir()
        base = assets / "config.yaml"
        base.write_text((ROOT / "assets/skidbladnir/config.yaml").read_text() + 'editor: \'code "$1"\'\n')
        private = self.home / "private"
        private.mkdir()
        config = self.home / "config"
        push = private / "skidbladnir-android-push.yaml"
        push.write_text("android_push:\n  project_id: sample-app\n  application_id: app\n  sender_id: srv\n  api_key: test\n")
        account = private / "skidbladnir-agy-fleet-account"
        installed = config / "config.yaml"

        def publish():
            return subprocess.run(
                ["bash", "-c", 'set -euo pipefail; source lib/common.sh; source lib/skidbladnir.sh; '
                 'skidbladnir_publish_config "$@"', "test", skid, assets, config, private],
                cwd=ROOT, env=self.env, capture_output=True,
            )

        result = publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        initial = installed.read_text()
        self.assertNotIn("antigravity-personal", initial)
        self.assertIn("android_push:", initial)
        self.assertIn("editor:", initial)
        existing = ["personal", "work", "work2", "claude-work", "claude-work2"]
        self.assertEqual(re.findall(r"^[ \t]+(?:- )?name: (\S+)", initial, re.M), existing)
        account.write_text(ACCOUNT + "\n")
        result = publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        enabled = installed.read_bytes()
        self.assertEqual(enabled.count(b"antigravity-personal"), 1)
        self.assertEqual(re.findall(r"^[ \t]+(?:- )?name: (\S+)", enabled.decode(), re.M),
                         existing + ["antigravity-personal"])
        self.assertIn(ACCOUNT.encode(), enabled)
        self.assertNotIn(ACCOUNT.encode(), result.stdout + result.stderr)
        self.assertIn(b"editor:", enabled)
        self.assertIn(b"android_push:", enabled)
        previous = installed.stat().st_ino
        for _ in range(2):
            self.assertEqual(publish().returncode, 0)
            self.assertEqual(installed.read_bytes(), enabled)
        self.assertEqual(installed.stat().st_ino, previous)
        push.write_text("editor: foreign\n")
        self.assertNotEqual(publish().returncode, 0)
        self.assertEqual(installed.read_bytes(), enabled)
        self.assertEqual(installed.stat().st_ino, previous)


if __name__ == "__main__":
    unittest.main()
