import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIREWALL = "com.nielseriknandal.dev-server.firewall"
BLOCK = """# >>> dev-server firewall >>>
anchor "dev-server"
load anchor "dev-server" from "/etc/pf.anchors/dev-server"
# <<< dev-server firewall <<<
"""

# Only the stub can see system paths. Map file operations into the test home.
SUDO = r"""#!/bin/bash
set -eu
echo "$*" >>"$HOME/log"
cmd=$1
shift
case $cmd in
  launchctl)
    case "$*" in
      "print system/com.openssh.sshd")
        case $REMOTE in
          on) exit 0 ;;
          error) echo "sudo: authorization failed" >&2; exit 1 ;;
        esac ;;
      "print-disabled system")
        case $REMOTE in
          enabled) echo '  "com.openssh.sshd" => enabled' ;;
          missing) echo '  "other" => disabled' ;;
          *) echo '  "com.openssh.sshd" => disabled' ;;
        esac
        [[ $REMOTE != disabled-error ]]
        exit ;;
      "print system/com.nielseriknandal.dev-server.firewall")
        if [[ -f $HOME/loaded ]]; then exit 0; fi ;;
      "bootout system/com.nielseriknandal.dev-server.firewall")
        if [[ $STUCK != service ]]; then rm "$HOME/loaded"; fi
        exit 0 ;;
      *) exit 99 ;;
    esac
    printf 'Bad request.\nCould not find service "%s" in domain for system\n' "${2#system/}" >&2
    exit 113 ;;
  pfctl)
    case "$*" in
      "-X 12345") [[ $RELEASE == ok ]] ;;
      "-s References") echo "$REFERENCES" ;;
      -sr) cat "$HOME/rules" ;;
      "-n -f "*) [[ $VALID == yes ]] ;;
      "-a dev-server -F all") ;;
      "-a dev-server -sr") if [[ $STUCK == rules ]]; then echo "block all"; fi ;;
      "-f /etc/pf.conf") if [[ $STUCK != anchor ]]; then : >"$HOME/rules"; fi ;;
      *) exit 99 ;;
    esac
    exit ;;
  /usr/sbin/sshd)
    [[ $* == "-T -C user=nnandal,host=100.64.0.1,addr=100.64.0.1" ]] || exit 99
    cat "$HOME/etc/ssh/sshd_config.d/00-fleet.conf"
    echo "$EXTRA"
    exit ;;
  install) [[ $INSTALL == ok ]] || exit 1; shift 4 ;;
  test|cat|rm|mktemp|awk|tee|chmod|mv) ;;
  *) exit 99 ;;
esac
args=()
for arg; do
  case $arg in
    /etc/*|/var/run/*|/Library/*|/usr/local/*) arg="$HOME$arg" ;;
    /*) [[ $arg == "$HOME"/* ]] || exit 99 ;;
  esac
  args+=("$arg")
done
"$cmd" "${args[@]}"
"""


class MacTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.ssh = self.home / "etc/ssh/sshd_config.d"
        self.ssh.mkdir(parents=True)
        self.legacy = self.ssh / "00-dev-server.conf"
        self.legacy.touch()
        self.fleet = self.ssh / "00-fleet.conf"
        self.pf = self.home / "etc/pf.conf"
        self.pf.write_text("# before\n" + BLOCK + 'anchor "com.apple/*"\n')
        self.token = self.home / "var/run/dev-server-firewall.token"
        self.token.parent.mkdir(parents=True)
        self.token.write_text("12345\n")
        (self.home / "loaded").touch()
        self.log = self.home / "log"
        sudo = self.home / "sudo"
        sudo.write_text(SUDO)
        sudo.chmod(0o755)
        self.worker = self.home / "Library/LaunchAgents/dev.niels.skid2.worker.plist"
        self.worker.parent.mkdir(parents=True)
        self.worker.touch()
        launchctl = self.home / "launchctl"
        launchctl.write_text("""#!/bin/bash
[[ $* == "print gui/$(id -u)/dev.niels.skid2.worker" ]] || exit 99
[[ $WORKER != missing ]] || exit 1
echo "  state = $WORKER"
echo "    state = active"
""")
        launchctl.chmod(0o755)

    def bootstrap(self, *args, status=0, rules="", **env):
        (self.home / "rules").write_text(rules)
        settings = dict(os.environ, HOME=str(self.home),
                        PATH=f"{self.home}:{os.environ['PATH']}", RELEASE="ok", VALID="yes",
                        REMOTE="off", REFERENCES="", EXTRA="", WORKER="running", STUCK="", INSTALL="ok")
        result = subprocess.run([ROOT / "macos/bootstrap-macos", *args], env=settings | env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr

    def test_explicit_role(self):
        for args in ((), ("",), ("unknown",), ("air", "macbook")):
            self.bootstrap(*args, status=64)
        self.assertFalse(self.log.exists())

    def test_release_and_reference_failures(self):
        for token in ("", "abc", "12345\n67890", "12345\n\n"):
            self.token.write_text(token)
            self.bootstrap("air", status=1)
            self.assertEqual(self.token.read_text(), token)
        self.assertNotIn("pfctl -X", self.log.read_text())
        self.token.write_text("12345\n")
        self.bootstrap("air", RELEASE="fail", status=1)
        self.assertEqual(self.token.read_text(), "12345\n")
        self.bootstrap("air", REFERENCES="Token : 12345", status=1)
        self.assertFalse(self.token.exists())
        self.bootstrap("air", REFERENCES="Token : 45678\nProcess : pfctl", status=1)
        self.assertNotIn("pfctl -a", self.log.read_text())

    def test_teardown_must_take_effect(self):
        for stuck in ("service", "rules", "anchor"):
            with self.subTest(stuck=stuck):
                (self.home / "loaded").touch()
                self.bootstrap("air", rules='anchor "com.apple/*" all\nanchor "dev-server" all',
                               STUCK=stuck, status=1)

    def test_invalid_candidate_preserves_pf(self):
        original = self.pf.read_text()
        self.bootstrap("air", VALID="no", status=1)
        self.assertEqual(self.pf.read_text(), original)
        self.assertNotIn("pfctl -f ", self.log.read_text())

    def test_macbook_teardown_and_key_only(self):
        self.bootstrap("macbook", REFERENCES="com.apple.foo 912345\nApplicationFirewall\nsocketfilterfw\nInternetSharing")
        self.assertFalse(self.token.exists())
        self.assertFalse(self.legacy.exists())
        self.assertEqual(self.pf.read_text(), '# before\nanchor "com.apple/*"\n')
        self.assertIn("kbdinteractiveauthentication no", self.fleet.read_text())
        self.assertIn("passwordauthentication no", self.fleet.read_text())
        self.assertEqual((self.home / "bin/agy").read_bytes(), (ROOT / "bin/agy").read_bytes())
        log = self.log.read_text()
        self.assertLess(log.index("install -o root -g wheel -m 0644"),
                        log.index("rm -f /etc/ssh/sshd_config.d/00-dev-server.conf"))
        self.assertIn("/usr/sbin/sshd -T -C user=nnandal,host=100.64.0.1,addr=100.64.0.1\n", log)
        self.assertIn(f"launchctl bootout system/{FIREWALL}", log)
        self.assertLess(log.index("pfctl -X 12345"), log.index("rm /var/run/"))
        self.assertLess(log.index("pfctl -n -f"), log.index("mv -f"))
        self.assertIn("pfctl -a dev-server -F all", log)
        self.assertIn("pfctl -f /etc/pf.conf", log)
        self.log.write_text("")
        self.bootstrap("macbook", WORKER="active")
        self.assertNotIn("pfctl -f ", self.log.read_text())

    def test_macbook_ssh_failure_preserves_firewall(self):
        self.bootstrap("macbook", INSTALL="fail", status=1)
        self.assertTrue(self.legacy.exists())
        for extra in ("allowusers intruder", "passwordauthentication yes", "kbdinteractiveauthentication yes"):
            self.bootstrap("macbook", EXTRA=extra, status=1)
        self.assertNotIn("pfctl", self.log.read_text())

    def test_macbook_requires_worker(self):
        for state in ("missing", "waiting"):
            self.bootstrap("macbook", WORKER=state, status=1)
        self.worker.unlink()
        self.bootstrap("macbook", status=1)

    def test_air_requires_persistent_sshd_disable(self):
        self.fleet.touch()
        for state in ("enabled", "missing", "disabled-error"):
            with self.subTest(state=state):
                self.log.write_text("")
                self.bootstrap("air", REMOTE=state, status=1)
                self.assertEqual(self.log.read_text().splitlines(), [
                    "launchctl print system/com.openssh.sshd", "launchctl print-disabled system",
                ])
                self.assertTrue(self.legacy.exists())
                self.assertTrue(self.fleet.exists())

    def test_air_requires_remote_login_off(self):
        self.fleet.touch()
        self.assertIn("remote login", self.bootstrap("air", REMOTE="on", status=1))
        self.assertIn("authorization failed", self.bootstrap("air", REMOTE="error", status=1))
        self.assertEqual(self.log.read_text(), "launchctl print system/com.openssh.sshd\n" * 2)
        self.assertTrue(self.fleet.exists())
        self.assertTrue(self.legacy.exists())
        self.log.write_text("")
        self.bootstrap("air", rules='anchor "dev-server" all')
        self.assertFalse(self.fleet.exists())
        self.assertFalse(self.legacy.exists())
        self.assertIn("pfctl -f /etc/pf.conf", self.log.read_text())
        self.assertFalse((self.home / "bin/agy").exists())
