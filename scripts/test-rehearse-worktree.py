#!/usr/bin/env python3
"""Exercise Docker mount inspection during rehearsal teardown."""

import json
from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch


require_unused = runpy.run_path(str(Path(__file__).with_name("rehearse-worktree")))["require_unused"]
SCRATCH = Path("/private/tmp/rehearsal-test")
EVIDENCE = Path("/private/tmp/rehearsal-test-evidence")
GONE, PRESENT, NEW = ("a" * 64, "b" * 64, "c" * 64)
MISSING = f"Error response from daemon: No such container: {GONE}\n"


class TeardownTests(unittest.TestCase):
    def inspect_docker(self, *responses):
        pending = iter(responses)

        def run(argv, *, text=False, check=False, **_kwargs):
            command, output, error = next(pending)
            actual = tuple(arg for arg in argv[3:] if arg != "--no-trunc") if argv[0] == "docker" else (argv[0],)
            self.assertEqual(actual, command)
            result = subprocess.CompletedProcess(argv, int(bool(error)), output if text else output.encode(), error)
            if check:
                result.check_returncode()
            return result

        with patch("subprocess.run", side_effect=run):
            require_unused(SCRATCH, EVIDENCE)
        self.assertIsNone(next(pending, None))

    def test_vanished_container_retries_full_snapshot(self):
        self.inspect_docker(
            (("container", "ls", "-aq"), f"{GONE}\n{PRESENT}\n", ""),
            (("container", "inspect", GONE, PRESENT), json.dumps([{"Id": PRESENT, "Mounts": []}]), MISSING),
            (("container", "ls", "-aq"), f"{PRESENT}\n", ""),
            (("container", "inspect", PRESENT), json.dumps([{"Id": PRESENT, "Mounts": []}]), ""),
            (("/usr/sbin/lsof",), "", ""),
        )

    def test_retry_still_detects_bind_mount(self):
        mount = {"Type": "bind", "Source": f"/host_mnt{SCRATCH}/checkout"}
        with self.assertRaisesRegex(RuntimeError, "container mount still present"):
            self.inspect_docker(
                (("container", "ls", "-aq"), GONE, ""),
                (("container", "inspect", GONE), "[]", MISSING),
                (("container", "ls", "-aq"), NEW, ""),
                (("container", "inspect", NEW), json.dumps([{"Id": NEW, "Mounts": [mount]}]), ""),
            )

    def test_other_error_in_same_batch_fails_closed(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.inspect_docker(
                (("container", "ls", "-aq"), f"{GONE}\n{PRESENT}\n", ""),
                (("container", "inspect", GONE, PRESENT), "[]", MISSING + "Docker connection failed\n"),
            )

    def test_persistent_churn_fails_closed(self):
        round_trip = (
            (("container", "ls", "-aq"), GONE, ""),
            (("container", "inspect", GONE), "[]", MISSING),
        )
        with self.assertRaises(subprocess.CalledProcessError):
            self.inspect_docker(*(round_trip * 3))

    def test_incomplete_inspect_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "incomplete Docker container inspection"):
            self.inspect_docker(
                (("container", "ls", "-aq"), PRESENT, ""),
                (("container", "inspect", PRESENT), "[]", ""),
            )


if __name__ == "__main__":
    unittest.main()
