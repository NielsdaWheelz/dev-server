#!/usr/bin/env python3
"""Exercise macOS host binding and apply admission without touching the host."""

import os
from pathlib import Path
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
LIVE_UUID = "A96BFC70-44D4-4F2D-96F4-1986E16E128F"
PRO_UUID = "7BC288B3-D60F-4C3D-8C2F-B104B3AC4EE0"
PLATFORM_DEVICE = {"IOPlatformUUID": LIVE_UUID}


class MacosTargetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.checkout = self.root / "checkout"
        self.bin = self.root / "bin"
        self.home = self.root / "home"
        self.stages = self.root / "tmp"
        for directory in (self.bin, self.home, self.stages, self.checkout / "packages",
                          self.checkout / "scripts"):
            directory.mkdir(parents=True)
        for name in ("lib", "assets"):
            shutil.copytree(ROOT / name, self.checkout / name)
        for name in ("workstation", "packages/Brewfile", "scripts/verify-mosh"):
            shutil.copy2(ROOT / name, self.checkout / name)

        # Mirror Darwin's /etc symlink. Only the final path components are checked.
        etc = self.root / "private/etc"
        etc.mkdir(parents=True)
        (self.root / "etc").symlink_to("private/etc")
        self.binding_dir = self.root / "etc/dev-server"
        self.binding_dir.mkdir(mode=0o755)
        self.record = self.binding_dir / "workstation-id"
        self.calls = self.root / "forbidden-calls"
        self.probes = self.root / "ioreg-calls"
        self.ioreg_output = self.root / "ioreg-output"
        self.ioreg_output.write_bytes(plistlib.dumps([PLATFORM_DEVICE]))
        self.env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin",
                    "TMPDIR": str(self.stages)}
        self.command("uname", 'printf "%s\\n" Darwin')
        self.command("id", '[ "$*" = -un ] || exit 96\nprintf "%s\\n" nnandal')
        (self.bin / "python3").symlink_to(sys.executable)
        self.command("ioreg", '[ "$*" = "-a -rd1 -c IOPlatformExpertDevice" ] || exit 96\n'
                     f'echo ioreg >> {shlex.quote(str(self.probes))}\n'
                     f'cat {shlex.quote(str(self.ioreg_output))}')
        for name in ("mktemp", "sudo", "brew", "pfctl", "ssh", "mosh"):
            self.command(name, self.tripwire(name))
        self.identity_copy()

    def command(self, name, body):
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def identity_copy(self, directory_owner=None, record_owner=None):
        path = "lib/personal-macos.sh"
        source = (ROOT / path).read_text()
        for literal, replacement in {
            '"/etc/dev-server"': repr(str(self.binding_dir)),
            '"/usr/sbin/ioreg"': repr(str(self.bin / "ioreg")),
            "/sbin/pfctl": str(self.bin / "pfctl"),
        }.items():
            self.assertEqual(source.count(literal), 1)
            source = source.replace(literal, replacement)
        # Replace the expected owner literals so the real fstat checks run unprivileged.
        owner = (os.getuid(), os.getgid())
        before, between, after = source.split("(0, 0)")
        (self.checkout / path).write_text(before + repr(directory_owner or owner) + between
                                         + repr(record_owner or owner) + after)

    def bind(self, content=f"macbook {LIVE_UUID}\n"):
        self.record.write_bytes(content.encode() if isinstance(content, str) else content)
        self.record.chmod(0o644)

    def run_command(self, *args):
        return subprocess.run(args, env=self.env, cwd=self.home, text=True,
                              capture_output=True, timeout=10)

    def workstation(self, *args, bash="/bin/bash"):
        return self.run_command(bash, self.checkout / "workstation", *args)

    def assert_rejected(self, result, diagnostic):
        self.assertEqual((result.returncode, result.stdout), (1, ""), result.stderr)
        self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
        self.assertIn(diagnostic, result.stderr)

    def tripwire(self, name):
        return f'echo {name} >> {shlex.quote(str(self.calls))}\nexit 97'

    def instrument(self, relative, function, body):
        path = self.checkout / relative
        source = path.read_text()
        opening = function + "() {\n"
        self.assertEqual(source.count(opening), 1)
        path.write_text(source.replace(opening, opening + body + "\n"))

    def guard_apply(self, *, allow_staging=False):
        blocked = {
            "lib/packages-macos.sh": ["packages_install"],
            "lib/personal-macos.sh": ["personal_macos_apply"],
            "lib/dotfiles.sh": ["dotfiles_install"],
            "lib/tmux.sh": ["tmux_verify_pin"],
            "lib/ai-tools.sh": ["ai_install"],
            "lib/memory.sh": ["memory_install"],
            "lib/skidbladnir.sh": ["skidbladnir_apply"],
            "lib/activation.sh": ["activation_apply"],
        }
        if allow_staging:
            (self.bin / "mktemp").unlink()
            self.instrument("lib/skidbladnir.sh", "skidbladnir_release_pin", "return 0")
            self.instrument("lib/personal-macos.sh", "personal_macos_stage_firewall", "return 0")
            receipt = shlex.quote(str(self.root / "staged-brewfile"))
            self.instrument("lib/activation.sh", "activation_check", f'''
                [[ ! -e "$workstation_declared_stage/secrets" ]] || exit 96
                cp "$workstation_declared_stage/packages/Brewfile" {receipt}
                exit 0''')
        else:
            blocked["workstation"] = ["workstation_stage_declared_inputs", "workstation_snapshot"]
            blocked["lib/skidbladnir.sh"] += ["skidbladnir_release_pin", "skidbladnir_agy_input",
                                             "skidbladnir_stage_agy_input"]
            blocked["lib/personal-macos.sh"].append("personal_macos_stage_firewall")
            blocked["lib/activation.sh"].append("activation_check")
        for relative, names in blocked.items():
            for name in names:
                self.instrument(relative, name, self.tripwire(name))

    def test_bound_targets(self):
        for target, uuid, ending in (("macbook", LIVE_UUID, "\n"), ("air", LIVE_UUID.lower(), "")):
            with self.subTest(target=target):
                self.bind(f"{target} {uuid}{ending}")
                result = self.workstation("target")
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, f"{target}\n", ""))

    def test_selector_requires_darwin_and_python3(self):
        self.env["PATH"] = str(self.bin)
        command = ("/bin/bash", "-euc", 'source "$1"; personal_macos_select_target', "selector",
                   self.checkout / "lib/personal-macos.sh")
        self.command("uname", "echo Linux")
        self.assert_rejected(self.run_command(*command), "requires darwin")
        self.command("uname", "echo Darwin")
        (self.bin / "python3").unlink()
        self.assert_rejected(self.run_command(*command), "requires python3")
        self.assertFalse(self.probes.exists())

    def test_missing_record_or_directory(self):
        self.assert_rejected(self.workstation("target"), "workstation-id")
        self.binding_dir.rmdir()
        self.assert_rejected(self.workstation("target"), "/etc/dev-server")

    def test_symlinked_directory(self):
        self.bind()
        elsewhere = self.root / "elsewhere"
        self.binding_dir.rename(elsewhere)
        self.binding_dir.symlink_to(elsewhere)
        self.assert_rejected(self.workstation("target"), "/etc/dev-server")

    def test_symlinked_record(self):
        self.bind()
        elsewhere = self.root / "elsewhere"
        self.record.rename(elsewhere)
        self.record.symlink_to(elsewhere)
        self.assert_rejected(self.workstation("target"), "workstation-id")

    def test_fifo_record_rejected_without_blocking(self):
        os.mkfifo(self.record)
        self.assert_rejected(self.workstation("target"), "must be a regular file")

    def test_wrong_uid_or_gid(self):
        self.bind()
        for owner in ((os.getuid() + 1, os.getgid()), (os.getuid(), os.getgid() + 1)):
            for subject in ("directory_owner", "record_owner"):
                with self.subTest(owner=owner, subject=subject):
                    self.identity_copy(**{subject: owner})
                    self.assert_rejected(self.workstation("target"), "must be owned by root:wheel")

    def test_unsafe_modes(self):
        self.bind()
        for mode in (0o600, 0o664):
            with self.subTest(mode=oct(mode)):
                self.record.chmod(mode)
                self.assert_rejected(self.workstation("target"), "with mode 0644")
        self.record.chmod(0o644)
        self.binding_dir.chmod(0o775)
        self.assert_rejected(self.workstation("target"), "writable only by root")

    def test_malformed_records(self):
        for content in (f" macbook {LIVE_UUID}", f"macbook  {LIVE_UUID}", f"macbook {LIVE_UUID} ",
                        f"macbook {LIVE_UUID} extra", f"macbook {LIVE_UUID}\n# comment",
                        f"macbook {LIVE_UUID}\n\n", f"macbook {LIVE_UUID}\r\n",
                        f"other {LIVE_UUID}", "air not-a-uuid"):
            with self.subTest(content=content):
                self.bind(content)
                self.assert_rejected(self.workstation("target"), "must contain one macbook or air")
        self.bind(b"a" * 257)
        self.assert_rejected(self.workstation("target"), "exceeds 256 bytes")
        self.bind(b"\xff")
        self.assert_rejected(self.workstation("target"), "valid utf-8")

    def test_copied_pro_binding(self):
        self.bind(f"macbook {PRO_UUID}\n")
        self.assert_rejected(self.workstation("target"), "does not match")

    def test_missing_duplicate_malformed_or_failing_ioreg(self):
        self.bind()
        for devices in ([], [PLATFORM_DEVICE, PLATFORM_DEVICE], PLATFORM_DEVICE, [LIVE_UUID]):
            with self.subTest(devices=devices):
                self.ioreg_output.write_bytes(plistlib.dumps(devices))
                self.assert_rejected(self.workstation("target"), "exactly one platform device")
        for device in ({}, {"IOPlatformUUID": "invalid"}, {"IOPlatformUUID": 42}):
            with self.subTest(device=device):
                self.ioreg_output.write_bytes(plistlib.dumps([device]))
                self.assert_rejected(self.workstation("target"), "invalid IOPlatformUUID")
        self.ioreg_output.write_bytes(b'<?xml version="1.0"?><plist><array>')
        self.assert_rejected(self.workstation("target"), "invalid plist")
        self.ioreg_output.write_bytes(plistlib.dumps([PLATFORM_DEVICE]))
        self.command("ioreg", f"cat {shlex.quote(str(self.ioreg_output))}\necho failed >&2\nexit 4")
        self.assert_rejected(self.workstation("target"), "could not read IOPlatformUUID")

    def test_air_apply_never_touches_pro_inputs(self):
        self.bind(f"air {LIVE_UUID}\n")
        for path in (self.checkout / "secrets/memory/bundle/macbook/collector.json",
                     self.checkout / "secrets/skidbladnir/agy-account",
                     self.home / ".config/fleet-security/desktop/macos.pf.conf"):
            path.parent.mkdir(parents=True)
            path.write_text("tripwire input\n")
            path.chmod(0o000)
            self.addCleanup(path.chmod, 0o600)
        self.guard_apply()
        result = self.workstation("apply")
        self.assertEqual((result.returncode, result.stderr), (2, ""))
        self.assertEqual(result.stdout.splitlines(), [
            "ACTION  air: air apply is not provisioned yet; macos targets are split to keep pro inputs isolated",
            "ACTION  air: 1 user action(s) required",
        ])
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.probes.read_text(), "ioreg\n")
        self.assertEqual(list(self.stages.iterdir()), [])

    def test_unbound_apply_exits_before_any_apply_calls(self):
        self.guard_apply()
        self.assert_rejected(self.workstation("apply"), "workstation-id")
        self.assertFalse(self.calls.exists())
        self.assertEqual(list(self.stages.iterdir()), [])

    def test_operator_is_required(self):
        self.bind()
        self.guard_apply()
        self.command("id", "echo someone-else")
        for verb in ("target", "apply"):
            with self.subTest(verb=verb):
                self.assert_rejected(self.workstation(verb), "run workstation as the operator nnandal")
        self.assertFalse(self.calls.exists())

    def test_id_must_succeed_on_both_platforms(self):
        self.bind()
        self.guard_apply()
        self.command("id", "echo nnandal\nexit 1")
        self.command("grep", '[ "$*" = "-Fxq ID=arch /etc/os-release" ]')
        self.instrument("lib/personal-arch.sh", "personal_arch_owned_host", "return 0")
        for platform, message in (("Darwin", "run workstation as the operator nnandal"),
                                  ("Linux", "run workstation apply as the operator nnandal")):
            self.command("uname", f"echo {platform}")
            for verb in ("target", "apply"):
                with self.subTest(platform=platform, verb=verb):
                    self.assert_rejected(self.workstation(verb), message)
        self.assertFalse(self.calls.exists())

    def test_target_arguments_are_rejected_before_probing(self):
        self.guard_apply()
        for verb in ("target", "apply"):
            with self.subTest(verb=verb):
                result = self.workstation(verb, "air")
                self.assertEqual((result.returncode, result.stdout), (64, ""), result.stderr)
        self.assertFalse(self.probes.exists())
        self.assertFalse(self.calls.exists())

    def test_macbook_stages_brewfile_without_private_inputs(self):
        self.bind()
        self.guard_apply(allow_staging=True)
        shells = sorted({"/bin/bash", shutil.which("bash") or "/bin/bash"})
        for shell in shells:
            with self.subTest(shell=shell):
                result = self.workstation("apply", bash=shell)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, "UP TO DATE  macbook\n", ""))
                self.assertEqual((self.root / "staged-brewfile").read_bytes(),
                                 (ROOT / "packages/Brewfile").read_bytes())
                self.assertEqual(list(self.stages.iterdir()), [])
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.probes.read_text(), "ioreg\n" * len(shells))

    @unittest.skipUnless(os.path.exists("/usr/bin/expect"), "verify-mosh requires /usr/bin/expect")
    def test_verify_mosh_help_anywhere_and_air_rejected_before_transport(self):
        script = self.checkout / "scripts/verify-mosh"
        self.command("uname", self.tripwire("uname"))
        for flag in ("--help", "-h"):
            result = self.run_command(script, flag)
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (0, "usage: scripts/verify-mosh (from macbook)\n", ""))
        self.command("uname", "echo Darwin")
        self.bind(f"air {LIVE_UUID}\n")
        self.assert_rejected(self.run_command(script), "requires the commissioned macbook target")
        self.assertEqual(self.probes.read_text(), "ioreg\n")
        self.assertFalse(self.calls.exists())


if __name__ == "__main__":
    unittest.main()
