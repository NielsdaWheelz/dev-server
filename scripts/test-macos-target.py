#!/usr/bin/env python3
"""Exercise macOS host binding and apply admission without touching the host."""

import json
import os
from pathlib import Path
import plistlib
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
LIVE_UUID = "A96BFC70-44D4-4F2D-96F4-1986E16E128F"
PRO_UUID = "7BC288B3-D60F-4C3D-8C2F-B104B3AC4EE0"
PLATFORM_DEVICE = {"IOPlatformUUID": LIVE_UUID}
BREWFILES = ("Brewfile", "Brewfile.macbook", "Brewfile.air")
SELF4, SELF6 = "100.64.42.1", "fd7a:115c:a1e0::1"
PEER4, PEER6 = "100.64.42.2", "fd7a:115c:a1e0::2"


class MacosTargetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.checkout = self.root / "checkout"
        self.bin = self.root / "bin"
        self.home = self.root / "home"
        self.stages = self.root / "tmp"
        for directory in (self.bin, self.home, self.stages, self.checkout / "packages",
                          self.checkout / "scripts"):
            directory.mkdir(parents=True)
        for name in ("lib", "assets"):
            shutil.copytree(ROOT / name, self.checkout / name)
        for name in ("workstation", "scripts/verify-mosh", *(f"packages/{name}" for name in BREWFILES)):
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
        source = source.replace("/usr/libexec/ApplicationFirewall/socketfilterfw",
                                str(self.bin / "socketfilterfw"))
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

    def shell(self, script, *args):
        return self.run_command("/bin/bash", "-euc", 'set -o pipefail\ncd "$1"; shift\n' + script,
                                "fixture", self.checkout, *args)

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

    def guard_apply(self):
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
                     self.checkout / "secrets/memory/bundle/air/collector.json",
                     self.home / ".config/fleet-security/desktop/macos.pf.conf"):
            path.parent.mkdir(parents=True)
            path.symlink_to("absent")
        account = self.checkout / "secrets/skidbladnir/agy-account"
        account.parent.mkdir(parents=True)
        account.write_text("owner@example.invalid\n")
        account.chmod(0o600)
        self.private_anchor("air", "air only\n")
        (self.bin / "mktemp").unlink()
        receipt = self.root / "staged"
        self.instrument("lib/packages-macos.sh", "packages_install", f'''
            [[ ! -e "$workstation_declared_stage/secrets/memory" ]] || exit 96
            mkdir -p {shlex.quote(str(receipt))}
            cp "$workstation_declared_stage"/packages/* {shlex.quote(str(receipt))}
            cp "$workstation_declared_stage/assets/security/macos.pf.conf" {shlex.quote(str(receipt))}
            echo packages >> {shlex.quote(str(self.calls))}
            return 0''')
        self.command("tmux", '[ "$*" = -V ] && echo "tmux 3.8-skid6"')
        for library, function, args in (
            ("tmux", "tmux_bootstrap_macos_if_absent", "macos"),
            ("dotfiles", "dotfiles_install", "macos"),
            ("personal-macos", "personal_macos_apply", "air"),
            ("skidbladnir", "skidbladnir_apply", "macos"),
        ):
            self.instrument(f"lib/{library}.sh", function,
                            f'[[ "$*" == {args} ]] || exit 96\n'
                            f'echo {function} >> {shlex.quote(str(self.calls))}\nreturn 0')
        self.instrument("lib/ai-tools.sh", "ai_install", f'''
            [[ "$1" == air && "$2" == "$workstation_declared_stage/secrets/skidbladnir/agy-account" ]] || exit 96
            [[ "$(cat "$2")" == owner@example.invalid ]] || exit 96
            echo ai_install >> {shlex.quote(str(self.calls))}
            return 0''')
        for library, function in (("activation", "activation_check"), ("activation", "activation_apply"),
                                  ("memory", "memory_install")):
            self.instrument(f"lib/{library}.sh", function, self.tripwire(function))
        result = self.workstation("apply")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "UP TO DATE  air\n", ""))
        self.assertEqual(self.calls.read_text().splitlines(), [
            "packages", "tmux_bootstrap_macos_if_absent", "dotfiles_install", "personal_macos_apply",
            "ai_install", "skidbladnir_apply",
        ])
        self.assertEqual({path.name for path in receipt.iterdir()}, {"Brewfile", "Brewfile.air", "macos.pf.conf"})
        for name in ("Brewfile", "Brewfile.air"):
            self.assertEqual((receipt / name).read_bytes(), (ROOT / "packages" / name).read_bytes())
        self.assertEqual((receipt / "macos.pf.conf").read_text(), "air only\n")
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
        (self.bin / "mktemp").unlink()
        self.private_anchor("desktop", "legacy desktop\n")
        receipt = self.root / "staged"
        receipt.mkdir()
        self.instrument("lib/activation.sh", "activation_check", f'''
            [[ ! -e "$workstation_declared_stage/secrets" ]] || exit 96
            cp "$workstation_declared_stage"/packages/* {shlex.quote(str(receipt))}
            cp "$workstation_declared_stage/assets/security/macos.pf.conf" {shlex.quote(str(receipt))}
            exit 0''')
        shells = sorted({"/bin/bash", shutil.which("bash") or "/bin/bash"})
        for shell in shells:
            with self.subTest(shell=shell):
                result = self.workstation("apply", bash=shell)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, "UP TO DATE  macbook\n", ""))
                self.assertEqual({p.name for p in receipt.iterdir()}, {"Brewfile", "Brewfile.macbook", "macos.pf.conf"})
                for name in ("Brewfile", "Brewfile.macbook"):
                    self.assertEqual((receipt / name).read_bytes(), (ROOT / "packages" / name).read_bytes())
                self.assertEqual((receipt / "macos.pf.conf").read_text(), "legacy desktop\n")
                self.assertEqual(list(self.stages.iterdir()), [])
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.probes.read_text(), "ioreg\n" * len(shells))

    def private_anchor(self, target, contents):
        path = self.home / ".config/fleet-security" / target / "macos.pf.conf"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)
        return path

    def test_private_firewall_priority_and_air_rejects_both_fallbacks(self):
        assets = self.checkout / "assets/security"
        staged = assets / "macos.pf.conf"
        installed = self.root / "installed"
        baseline = staged.read_bytes()
        command = 'source lib/common.sh; source lib/personal-macos.sh; personal_macos_stage_firewall "$@"'
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                if legacy:
                    self.private_anchor("desktop", "legacy desktop\n")
                self.assert_rejected(self.shell(command, "air", assets, installed), "scripts/render-fleet-network")
                self.assertEqual(staged.read_bytes(), baseline)
        self.private_anchor("macbook", "macbook preferred\n")
        result = self.shell(command, "macbook", assets, installed)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(staged.read_text(), "macbook preferred\n")

    def test_tracked_firewall_fallback_preserves_private_skid_peers(self):
        assets = self.checkout / "assets/security"
        installed = self.root / "installed"
        command = 'source lib/common.sh; source lib/personal-macos.sh; personal_macos_stage_firewall "$@"'
        installed.write_bytes((assets / "macos.pf.conf").read_bytes())
        self.assertEqual(self.shell(command, "macbook", assets, installed).returncode, 0)
        installed.write_text("table <dev_server_skid> const persist { 100.64.42.88 }\n")
        result = self.shell(command, "macbook", assets, installed)
        self.assertEqual(result.returncode, 1)
        self.assertIn("before replacing private skid peers", result.stderr)

    def prepare_tailscale(self, ips=(SELF4, SELF6), *, state="Running", cli_exit=0):
        app = self.root / "Tailscale.app"
        self.env["packages_macos_tailscale_app"] = str(app)
        receipt = app / "Contents/_MASReceipt/receipt"
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.touch()
        cli = app / "Contents/MacOS/Tailscale"
        cli.parent.mkdir(exist_ok=True)
        status = json.dumps({"BackendState": state, "Self": {"TailscaleIPs": ips}})
        cli.write_text(f"""#!/bin/sh
[ "$TAILSCALE_BE_CLI" = 1 ] && [ "$*" = 'status --json' ] || exit 96
echo status >> {shlex.quote(str(self.root / 'tailscale-calls'))}
printf '%s\\n' {shlex.quote(status)}
exit {cli_exit}
""")
        cli.chmod(0o755)

    def configure_security(self, target, *, remote_login=False, legacy=False, wrong_policy="",
                           table_only=False, apply=False, bootstrap_exit=None, fragment_exit=0):
        anchor = self.checkout / "assets/security/macos.pf.conf"
        if legacy:
            tables = f"table <dev_server_operators> const {{ {PEER4}, {PEER6} }}\n"
            tables += "table <dev_server_desktop> const { }\n"
        elif target == "macbook":
            tables = f"table <dev_server_ssh> const persist {{ {PEER4}, {PEER6} }}\n"
        else:
            tables = "".join(f"table <dev_server_{name}> const persist {{ }}\n" for name in ("ssh", "mosh", "skid"))
        rules = "" if table_only else ("pass quick on lo0 all\n"
                                       "pass out proto tcp all flags any keep state\n"
                                       "pass out all keep state\n"
                                       "block in quick all\n")
        anchor.write_text(f"table <dev_server_local> const persist {{ {SELF4}, FD7A:115C:A1E0:0:0:0:0:1 }}\n"
                          + tables + rules)
        # Use Apple's verbose parser where available, with a dry run and no live PF reads.
        self.command("pfctl", r'''[ "$1 $2 $3 $4" = "-nv -a dev-server -f" ] || exit 96
            if [ -x /sbin/pfctl ] && [ "$(uname -s)" = Darwin ]; then exec /sbin/pfctl "$@"; fi
            sed -e 's/^pass quick on lo0 all$/& flags S\/SA keep state/' \
                -e 's/^pass out all keep state$/pass out all flags S\/SA keep state/' \
                -e 's/^block in quick all$/block drop in quick all/' "$5"''')
        self.command("plutil", '[ "$1" = -lint ]')
        self.command("socketfilterfw", '[ "$1" = --getglobalstate ] && echo "(State = 1)"')
        self.command("sudo", f'''
            echo "sudo $*" >> {shlex.quote(str(self.calls))}
            case "$*" in
                'mkdir -m 0755 /usr/local/libexec') ;;
                'launchctl print system/com.openssh.sshd') exit {0 if remote_login else 1} ;;
                'launchctl print system/com.nielseriknandal.dev-server.firewall') exit {0 if bootstrap_exit is None else 1} ;;
                'launchctl bootstrap system /Library/LaunchDaemons/com.nielseriknandal.dev-server.firewall.plist')
                    exit {bootstrap_exit if bootstrap_exit is not None else 96} ;;
                '/usr/local/libexec/dev-server-macos-firewall') echo unchanged ;;
                '/usr/sbin/sshd -G -f '*) exit {fragment_exit} ;;
                '/usr/sbin/sshd -t'*) exit {0 if target == "macbook" or remote_login else 1} ;;
                '/usr/sbin/sshd -T -C '*)
                    cat <<'POLICY'
passwordauthentication no
kbdinteractiveauthentication no
permitrootlogin no
pubkeyauthentication yes
allowusers nnandal
gatewayports no
allowtcpforwarding yes
x11forwarding no
{wrong_policy}
POLICY
                    ;;
                *) exit 96 ;;
            esac''')
        return self.shell(f'''
            source lib/common.sh
            source lib/packages-macos.sh
            source lib/personal-macos.sh
            atomic_install_file_as_root() {{
                echo "install $2" >> {shlex.quote(str(self.calls))}
                dev_server_install_status='UP TO DATE'
            }}
            {"personal_macos_apply" if apply else "personal_macos_configure_security"} "$1"''', target)

    def test_security_checks_live_addresses_before_any_root_file(self):
        for ips, diagnostic in (
            (("100.64.42.88", SELF6), "do not match dev_server_local"),
            ((SELF4, "fd7a:115c:a1e0::88"), "do not match dev_server_local"),
            ((SELF4, SELF6, "100.64.42.9"), "report one IPv4 and one IPv6"),
            ((SELF4, f"{SELF6}%en0"), "report one IPv4 and one IPv6"),
            ((SELF4, SELF4), "report one IPv4 and one IPv6"),
            (None, "report one IPv4 and one IPv6"),
        ):
            with self.subTest(ips=ips):
                self.prepare_tailscale(ips)
                self.assert_rejected(self.configure_security("air"), diagnostic)
                self.assertFalse(self.calls.exists())

    def test_needs_login_rejected_even_with_matching_cached_ips(self):
        self.prepare_tailscale(state="NeedsLogin")
        self.assert_rejected(self.configure_security("air"), "must be running and signed in")
        self.assertEqual((self.root / "tailscale-calls").read_text(), "status\n")
        self.assertFalse(self.calls.exists())

    def test_failing_tailscale_cli_rejected_even_with_matching_output(self):
        self.prepare_tailscale(cli_exit=5)
        self.assert_rejected(self.configure_security("air"), "could not read App Store Tailscale status")
        self.assertFalse(self.calls.exists())

    def test_table_only_anchor_rejected_before_root_install(self):
        self.prepare_tailscale()
        self.assert_rejected(self.configure_security("air", table_only=True),
                             "anchor requires loopback, outbound state and a final inbound block")
        self.assertFalse(self.calls.exists())

    def test_apply_fails_without_reporting_started_when_bootstrap_fails(self):
        self.prepare_tailscale()
        (self.home / "Library/Application Support").mkdir(parents=True)
        result = self.configure_security("air", apply=True, bootstrap_exit=5)
        self.assert_rejected(result, "could not start com.nielseriknandal.dev-server.firewall")
        self.assertIn("sudo launchctl bootstrap system ", self.calls.read_text())
        self.assertFalse((self.home / "Library/Application Support/com.mitchellh.ghostty").exists())

    def test_macbook_checks_the_effective_policy_for_dynamic_peers(self):
        self.prepare_tailscale()
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                self.calls.unlink(missing_ok=True)
                result = self.configure_security("macbook", legacy=legacy)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
                calls = self.calls.read_text().splitlines()
                self.assertIn("install /etc/ssh/sshd_config.d/00-dev-server.conf", calls)
                self.assertIn("sudo /usr/sbin/sshd -t", calls)
                for peer, local in ((PEER4, SELF4), (PEER6, SELF6)):
                    self.assertIn(f"sudo /usr/sbin/sshd -T -C user=nnandal,host={peer},addr={peer},laddr={local},lport=22",
                                  calls)
        result = self.configure_security("macbook", wrong_policy="allowusers other-user")
        self.assertEqual(result.returncode, 1)
        self.assertIn("effective ssh policy differs: allowusers nnandal", result.stderr)

    def test_air_installs_security_without_ssh_keys_when_remote_login_is_off(self):
        self.prepare_tailscale()
        result = self.configure_security("air")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        calls = self.calls.read_text().splitlines()
        self.assertEqual((self.root / "tailscale-calls").read_text(), "status\n")
        self.assertIn("sudo launchctl print system/com.openssh.sshd", calls)
        self.assertIn("install /etc/ssh/sshd_config.d/00-dev-server.conf", calls)
        self.assertIn("install /etc/pf.anchors/dev-server", calls)
        self.assertIn("sudo /usr/local/libexec/dev-server-macos-firewall", calls)
        fragment = self.checkout / "assets/security/workstation-sshd.conf"
        self.assertLess(calls.index(f"sudo /usr/sbin/sshd -G -f {fragment}"),
                        calls.index("install /etc/ssh/sshd_config.d/00-dev-server.conf"))
        self.assertFalse(any("sudo /usr/sbin/sshd -t" in call for call in calls))

    def test_air_validates_the_sshd_fragment_before_root_install(self):
        self.prepare_tailscale()
        self.assert_rejected(self.configure_security("air", fragment_exit=1), "invalid sshd policy fragment")
        self.assertNotIn("install ", self.calls.read_text())

    def test_air_reports_remote_login_and_checks_effective_policy_when_active(self):
        self.prepare_tailscale()
        result = self.configure_security("air", remote_login=True)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout, "ACTION  sshd: Remote Login is enabled on outbound-only air; "
                         "disable Remote Login in System Settings\n")
        calls = self.calls.read_text().splitlines()
        self.assertIn("sudo /usr/sbin/sshd -t", calls)
        for peer in ("127.0.0.1", "::1"):
            self.assertIn(f"sudo /usr/sbin/sshd -T -C user=nnandal,host=localhost,addr={peer},laddr={peer},lport=22",
                          calls)

    def test_brewfile_layers_and_exact_air_casks(self):
        core, macbook, air = [(ROOT / "packages" / name).read_text().splitlines() for name in BREWFILES]
        self.assertEqual(sum(line.startswith("brew ") for line in core), 31)
        self.assertEqual(sum(line.startswith("cask ") for line in core), 2)
        self.assertEqual(macbook, ['brew "node"', 'cask "gcloud-cli"'])
        self.assertFalse(set(macbook) & set(core))
        self.assertEqual(air, [f'cask "{name}"' for name in ("discord", "firefox", "jetbrains-gateway",
                         "roam-research", "slack", "space-rabbit", "vlc", "whatsapp")])

    def test_homebrew_validates_and_applies_layers_in_order(self):
        self.prepare_tailscale()
        self.command("pgrep", "exit 0")
        self.command("open", self.tripwire("open"))
        self.command("brew", f'''
            echo "$* ${{HOMEBREW_NO_AUTO_UPDATE:-}}" >> {shlex.quote(str(self.calls))}
            case "$1" in update|bundle) touch "$HOME/updated-$1" ;; esac
            if [ "$*" = 'list --versions --cask' ] && [ -e "$HOME/updated-bundle" ]; then
                echo 'ghostty 1'
            fi
            exit 0''')
        command = '''source lib/common.sh; source lib/packages-macos.sh
            workstation_manifests=(packages/Brewfile packages/Brewfile.air)
            packages_install'''
        manifest = self.checkout / "packages/Brewfile.air"
        raw = manifest.read_bytes()
        manifest.unlink()
        manifest.symlink_to(ROOT / "packages/Brewfile.air")
        self.assert_rejected(self.shell(command), "invalid package manifest")
        self.assertFalse(self.calls.exists())
        manifest.unlink()
        manifest.write_bytes(b"x" * 65537)
        self.assert_rejected(self.shell(command), "package manifest is too large")
        self.assertFalse(self.calls.exists())
        manifest.write_bytes(raw)
        result = self.shell(command)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "UPDATED  Homebrew packages\n", ""))
        self.assertEqual([line.strip() for line in self.calls.read_text().splitlines()], [
            "update", "list --versions --formula", "list --versions --cask",
            *(f"bundle --upgrade --file {self.checkout / 'packages' / name} 1" for name in ("Brewfile", "Brewfile.air")),
            "list --versions --formula", "list --versions --cask",
        ])

    def tmux_fixture(self, during_build=""):
        isolated = self.root / "isolated-bin"
        isolated.mkdir()
        for name in ("awk", "basename", "cat", "chmod", "dirname", "mkdir", "mktemp", "rm", "stat", "tr", "uname"):
            (isolated / name).symlink_to(shutil.which(name))
        (isolated / "python3").symlink_to(sys.executable)
        target = self.home / ".local/bin/tmux"
        command = f'''
            source lib/common.sh
            source lib/tmux.sh
            export PATH={shlex.quote(str(isolated))}
            tmux_build_pinned() {{
                echo "$1" >> {shlex.quote(str(self.calls))}
                printf '%s\\n' '#!/bin/sh' 'echo tmux 3.8-skid6' >"$1"
                chmod 0755 "$1"
                {during_build}
            }}
        '''
        return isolated, target, command

    def test_tmux_bootstrap_only_builds_when_absent_on_macos(self):
        isolated, target, command = self.tmux_fixture()
        command += '''
            tmux_bootstrap_macos_if_absent "$1"
            if [[ "$2" == verify ]]; then tmux_verify_pin "$(command -v tmux)"; fi'''
        self.assertEqual(self.shell(command, "arch", "skip").returncode, 0)
        self.assertFalse(target.parent.exists())
        existing = isolated / "tmux"
        existing.write_text("#!/bin/sh\nexit 96\n")
        existing.chmod(0o755)
        self.assertEqual(self.shell(command, "macos", "skip").returncode, 0)
        self.assertFalse(target.parent.exists())
        existing.unlink()
        target.parent.mkdir(parents=True)
        for symlink in (False, True):
            if symlink:
                target.symlink_to("absent")
            else:
                target.write_text("existing non-executable\n")
            self.assertEqual(self.shell(command, "macos", "skip").returncode, 0)
            self.assertEqual(target.is_symlink(), symlink)
            if not symlink:
                self.assertEqual(target.read_text(), "existing non-executable\n")
            target.unlink()
        target.parent.rmdir()
        target.parent.parent.rmdir()
        self.assertFalse(self.calls.exists())
        result = self.shell(command, "macos", "verify")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertIn("INSTALLED  tmux: 3.8-skid6\n", result.stdout)
        candidates = self.calls.read_text().splitlines()
        self.assertEqual(len(candidates), 1)
        candidate = Path(candidates[0])
        self.assertEqual((candidate.name, candidate.parent.parent), ("tmux", target.parent))
        self.assertTrue(candidate.parent.name.startswith(".tmux-bootstrap."))
        self.assertEqual(list(target.parent.iterdir()), [target])
        self.assertEqual(stat.S_IMODE(target.parent.stat().st_mode), 0o755)

    def test_tmux_retry_adds_local_path_exactly_once(self):
        isolated, target, command = self.tmux_fixture()
        target.parent.mkdir(parents=True)
        target.write_text("#!/bin/sh\necho tmux 3.8-skid6\n")
        target.chmod(0o755)
        command += '''
            tmux_bootstrap_macos_if_absent macos
            tmux_verify_pin "$(command -v tmux)"
            tmux_bootstrap_macos_if_absent macos
            # Even an existing non-executable at the local path must not duplicate PATH.
            chmod 0644 "$(command -v tmux)"
            tmux_bootstrap_macos_if_absent macos
            printf '%s\n' "$PATH"
        '''
        result = self.shell(command)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f"{target.parent}:{isolated}\n", ""))
        self.assertFalse(self.calls.exists())

    def test_tmux_bootstrap_never_clobbers_a_concurrent_install(self):
        target = self.home / ".local/bin/tmux"
        _, _, command = self.tmux_fixture(
            f"echo 'concurrent binary' >{shlex.quote(str(target))}"
        )
        result = self.shell(command + "tmux_bootstrap_macos_if_absent macos")
        self.assertEqual(result.returncode, 1)
        self.assertIn("tmux appeared during bootstrap", result.stderr)
        self.assertNotIn("INSTALLED  tmux", result.stdout)
        self.assertTrue(self.calls.exists())
        self.assertEqual(target.read_text(), "concurrent binary\n")
        self.assertEqual(list(target.parent.iterdir()), [target])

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
