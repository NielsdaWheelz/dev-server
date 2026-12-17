#!/usr/bin/env python3
"""Exercise host binding, repeat installs and first-login display restoration."""

import contextlib
import io
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch


helper = Path(__file__).with_name("restore-workstation-private")
restore = runpy.run_path(str(helper))


class RestoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "layout.json"
        self.source.write_bytes(b'[{"name":"outputs"}]\r\n')

    def test_cli_transfers_to_matching_checkout_with_pinned_ssh_options(self):
        checkout = self.root / "Projects/dev-server"
        (checkout / "scripts").mkdir(parents=True)
        shutil.copy2(helper, checkout / "scripts" / helper.name)
        target = checkout / "workstation"
        target.write_text('#!/bin/sh\n[ "$1" = target ] && echo desktop\n')
        target.chmod(0o700)
        commands = self.root / "bin"
        commands.mkdir()
        # Run the actual receiver over a local pipe with dummy inputs. No real
        # ssh connection or workstation identity is used by this fixture.
        ssh = commands / "ssh"
        ssh.write_text('#!/bin/sh\ncase "$*" in *StrictHostKeyChecking=yes*) ;; *) exit 1;; esac\n'
                       'while [ "$#" -gt 1 ]; do shift; done\nexec sh -c "$1"\n')
        ssh.chmod(0o700)
        identity = commands / "id"
        identity.write_text('#!/bin/sh\n[ "$1" = -un ] && echo nnandal\n')
        identity.chmod(0o700)
        env = dict(os.environ, HOME=str(self.root), PATH=str(commands) + os.pathsep + os.environ["PATH"])
        pgrep = commands / "pgrep"
        pgrep.write_text("#!/bin/sh\nexit 1\n")
        pgrep.chmod(0o700)
        command = [helper, "desktop", "--display-layout", self.source]
        proc = subprocess.run(command, env=env, capture_output=True, check=True)
        self.assertEqual(proc.stdout, b"display layout restored\n")
        installed = self.root / ".config/kwinoutputconfig.json"
        self.assertEqual(installed.read_bytes(), self.source.read_bytes())
        self.source.write_text("[]")
        proc = subprocess.run(command, env=env, capture_output=True, check=True)
        self.assertEqual(proc.stdout, b"existing display layout preserved\n")
        self.assertNotEqual(installed.read_bytes(), self.source.read_bytes())
        self.assertFalse((checkout / "secrets").exists())

    def test_legacy_bundle_rejected_before_transfer(self):
        with patch("sys.argv", [str(helper), "desktop", str(self.root), "--display-layout", str(self.source)]), \
                contextlib.redirect_stderr(io.StringIO()), patch("subprocess.check_output") as probe, \
                self.assertRaises(SystemExit):
            restore["main"]()
        probe.assert_not_called()

    def test_wrong_remote_receives_no_layout(self):
        with patch("sys.argv", [str(helper), "desktop", "--display-layout", str(self.source)]), \
                patch("subprocess.check_output", return_value="arch\n"), \
                patch("subprocess.run") as send, self.assertRaisesRegex(SystemExit, "pinned destination"):
            restore["main"]()
        send.assert_not_called()

    def test_running_plasma_is_preserved(self):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)), \
                self.assertRaisesRegex(SystemExit, "before starting"):
            restore["receive"](b"[]", self.root)
        self.assertFalse((self.root / ".config/kwinoutputconfig.json").exists())


if __name__ == "__main__":
    unittest.main()
