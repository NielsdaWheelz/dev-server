#!/usr/bin/env python3
"""Exercise certificate validation and atomic publication without root or a tailnet."""

import os
from pathlib import Path
import ssl
import stat
import subprocess
import tempfile
import unittest


SYNC = Path(__file__).resolve().parents[1] / "assets/systemd/tailscale-cert-sync"
HOST = "dev-server.tail6340bd.ts.net"
P256 = ("ec", "-pkeyopt", "ec_paramgen_curve:P-256")
RSA = ("rsa:2048",)


class CertSyncTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.directory = self.root / "certs"
        self.directory.mkdir()
        self.pem = self.directory / f"{HOST}.pem"
        self.pem.write_bytes(b"previous")

        tailscale = self.root / "tailscale"
        tailscale.write_text(f"""#!/bin/sh
set -eu
[ "$*" = "cert --cert-file $3 --key-file $5 {HOST}" ]
cp cert.crt "$3"
cp key.key "$5"
""")
        tailscale.chmod(0o755)
        # Keep a link to the staged inode so the test can distinguish a rename from a copy.
        chown = self.root / "chown"
        chown.write_text('#!/bin/sh\n[ "$1" = root:tailscale-certs ] && ln -f "$2" staged\n')
        chown.chmod(0o755)

        for name, issuer in (("root", []), ("intermediate", ["-CA", "root.crt", "-CAkey", "root.key"])):
            subprocess.run([
                "openssl", "req", "-x509", "-newkey", *P256, "-nodes", *issuer, "-subj", f"/CN={name}",
                "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign",
                "-keyout", f"{name}.key", "-out", f"{name}.crt",
            ], cwd=self.root, check=True, stderr=subprocess.PIPE)

    def issue(self, key=P256, san=f"DNS={HOST}", days=14):
        config = "[req]\ndistinguished_name=dn\n[dn]\n[leaf]\nbasicConstraints=critical,CA:FALSE\n"
        if san:
            config += f"subjectAltName=@names\n[names]\n{san}\n"
        (self.root / "leaf.cnf").write_text(config)
        subprocess.run([
            "openssl", "req", "-newkey", *key, "-nodes", "-days", str(days), "-subj", f"/CN={HOST}",
            "-CA", "intermediate.crt", "-CAkey", "intermediate.key", "-config", "leaf.cnf",
            "-extensions", "leaf", "-keyout", "key.key", "-out", "cert.crt",
        ], cwd=self.root, check=True, stderr=subprocess.PIPE)
        with (self.root / "cert.crt").open("ab") as chain:
            chain.write((self.root / "intermediate.crt").read_bytes())

    def sync(self):
        result = subprocess.run([SYNC, self.directory], cwd=self.root, capture_output=True,
                                env=dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}"))
        self.assertEqual(list(self.directory.iterdir()), [self.pem])
        return result

    def test_atomic_key_first_replacement(self):
        for key, san in ((P256, f"DNS={HOST}"), (RSA, f"DNS.1=first.test\nDNS.2={HOST.upper()}\nDNS.3=last.test")):
            with self.subTest(key=key):
                self.issue(key, san)
                before = self.pem.read_bytes()
                with self.pem.open("rb") as reader:
                    result = self.sync()
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(reader.read(), before)
                self.assertTrue(self.pem.samefile(self.root / "staged"))
                self.assertEqual(stat.S_IMODE(self.pem.stat().st_mode), 0o640)
                self.assertEqual(self.pem.read_bytes(),
                                 (self.root / "key.key").read_bytes() + (self.root / "cert.crt").read_bytes())
                ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(str(self.pem))

    def assert_rejected(self):
        before = self.pem.stat().st_ino
        self.assertNotEqual(self.sync().returncode, 0)
        self.assertEqual(self.pem.stat().st_ino, before)
        self.assertEqual(self.pem.read_bytes(), b"previous")
        self.assertFalse((self.root / "staged").exists())

    def test_failed_tailscale_cert(self):
        self.issue()
        # Fail after writing both files so the exit status alone prevents publication.
        with (self.root / "tailscale").open("a") as tailscale:
            tailscale.write("exit 1\n")
        self.assert_rejected()

    def test_truncated_or_corrupt_intermediate(self):
        self.issue()
        chain = self.root / "cert.crt"
        ca = (self.root / "intermediate.crt").read_bytes()
        leaf = chain.read_bytes().removesuffix(ca)
        for damage, fragment in (
            ("short body", ca[:-64]),
            ("short header", ca[:14]),
            ("bad header", ca[1:]),
            ("stray cr", b"\r" + ca),
        ):
            with self.subTest(damage=damage):
                chain.write_bytes(leaf + fragment)
                self.assert_rejected()

    def test_key_file_cannot_smuggle_certificate(self):
        self.issue()
        key_bytes = (self.root / "key.key").read_bytes()
        (self.root / "key.key").write_bytes(key_bytes + (self.root / "intermediate.crt").read_bytes())
        self.assert_rejected()

    def test_dns_text_inside_uri_is_not_a_dns_name(self):
        for key in (P256, RSA):
            with self.subTest(key=key):
                self.issue(key, f"DNS=wrong.example\nURI=https://example.invalid/,DNS:{HOST}")
                self.assert_rejected()

    def test_mismatched_key(self):
        self.issue()
        key = (self.root / "key.key").read_bytes()
        self.issue()
        (self.root / "key.key").write_bytes(key)
        self.assert_rejected()

    def test_exact_dns_san_required_even_when_cn_matches(self):
        for san in (None, f"DNS={HOST.replace('.', 'x')}", f"DNS=prefix.{HOST}", f"DNS={HOST}.suffix.test"):
            with self.subTest(san=san):
                self.issue(san=san)
                self.assert_rejected()

    def test_expires_in_under_seven_days(self):
        self.issue(days=6)
        self.assert_rejected()


if __name__ == "__main__":
    unittest.main()
