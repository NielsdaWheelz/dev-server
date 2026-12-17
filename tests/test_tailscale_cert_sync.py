#!/usr/bin/env python3
"""Exercise certificate validation and atomic publication without root or a tailnet."""

import os
from pathlib import Path
import ssl
import stat
import subprocess
import tempfile
import unittest


SYNC = Path(__file__).resolve().parents[1] / "prod/files/tailscale-cert-sync"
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

        self.chain = self.root / "chain.crt"
        self.key = self.root / "leaf.key"
        tailscale = self.root / "tailscale"
        tailscale.write_text(f"""#!/bin/sh
set -eu
[ "$*" = "cert --cert-file $3 --key-file $5 {HOST}" ]
cp chain.crt "$3"
cp leaf.key "$5"
""")
        tailscale.chmod(0o755)
        # Keep a link to the staged inode so the test can distinguish a rename from a copy.
        chown = self.root / "chown"
        chown.write_text('#!/bin/sh\n[ "$1" = root:tailscale-certs ] && ln -f "$2" staged\n')
        chown.chmod(0o755)

        ca = "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign\n"
        self.ca = self.certificate("root", None, ca)
        self.intermediate = self.certificate("intermediate", "root", ca)

    def certificate(self, name, issuer, extensions, key=P256, days=14):
        # LibreSSL needs separate request and signing steps.
        subject = HOST if name == "leaf" else name
        signer = (["-CA", f"{issuer}.crt", "-CAkey", f"{issuer}.key", "-CAcreateserial"]
                  if issuer else ["-signkey", f"{name}.key"])
        (self.root / "extensions.cnf").write_text(extensions)
        subprocess.run([
            "openssl", "req", "-new", "-newkey", *key, "-nodes", "-subj", f"/CN={subject}",
            "-keyout", f"{name}.key", "-out", "request.csr",
        ], cwd=self.root, check=True, stderr=subprocess.PIPE)
        subprocess.run([
            "openssl", "x509", "-req", "-in", "request.csr", *signer, "-days", str(days),
            "-extfile", "extensions.cnf", "-out", f"{name}.crt",
        ], cwd=self.root, check=True, stderr=subprocess.PIPE)
        return (self.root / f"{name}.crt").read_bytes()

    def issue(self, key=P256, san=f"DNS={HOST}", days=14):
        config = "basicConstraints=critical,CA:FALSE\n"
        if san:
            config += f"subjectAltName=@names\n[names]\n{san}\n"
        self.leaf = self.certificate("leaf", "intermediate", config, key, days)
        self.chain.write_bytes(self.leaf + self.intermediate)

    def sync(self):
        result = subprocess.run([SYNC, self.directory], cwd=self.root, capture_output=True,
                                env=dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}"))
        self.assertEqual(list(self.directory.iterdir()), [self.pem])
        return result

    def test_atomic_key_first_replacement(self):
        for key, san in ((P256, f"DNS={HOST}"), (RSA, f"DNS.1=first.test\nDNS.2={HOST.upper()}\nDNS.3=last.test")):
            with self.subTest(key=key):
                self.issue(key, san)
                if key == RSA:
                    self.chain.write_bytes(self.leaf + self.intermediate + self.ca)
                before = self.pem.read_bytes()
                with self.pem.open("rb") as reader:
                    result = self.sync()
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(reader.read(), before)
                self.assertTrue(self.pem.samefile(self.root / "staged"))
                self.assertEqual(stat.S_IMODE(self.pem.stat().st_mode), 0o640)
                self.assertEqual(self.pem.read_bytes(), self.key.read_bytes() + self.chain.read_bytes())
                ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(str(self.pem))

    def assert_rejected(self, reason=None):
        before = self.pem.stat().st_ino
        result = self.sync()
        self.assertNotEqual(result.returncode, 0)
        if reason:
            self.assertIn(reason, result.stderr)
        self.assertEqual(self.pem.stat().st_ino, before)
        self.assertEqual(self.pem.read_bytes(), b"previous")
        self.assertFalse((self.root / "staged").exists())

    def test_failed_tailscale_cert(self):
        self.issue()
        # Fail after writing both files so the exit status alone prevents publication.
        with (self.root / "tailscale").open("a") as tailscale:
            tailscale.write("exit 1\n")
        self.assert_rejected()

    def test_chain_truncated_at_leaf_footer(self):
        self.issue()
        self.chain.write_bytes(self.leaf.rstrip(b"\n"))
        self.assert_rejected()

    def test_expired_intermediate(self):
        # Reissue the intermediate request from setUp with explicit past dates.
        (self.root / "index.txt").touch()
        (self.root / "serial").write_text("02\n")
        (self.root / "ca.cnf").write_text("""[root]
database = index.txt
serial = serial
new_certs_dir = .
default_md = sha256
policy = subject
[subject]
commonName = supplied
""")
        subprocess.run([
            "openssl", "ca", "-batch", "-notext", "-config", "ca.cnf", "-name", "root",
            "-cert", "root.crt", "-keyfile", "root.key", "-extfile", "extensions.cnf",
            "-startdate", "200101000000Z", "-enddate", "210101000000Z",
            "-in", "request.csr", "-out", "intermediate.crt",
        ], cwd=self.root, check=True, stderr=subprocess.PIPE)
        self.intermediate = (self.root / "intermediate.crt").read_bytes()
        self.issue()
        self.assert_rejected()

    def test_truncated_or_corrupt_intermediate(self):
        self.issue()
        ca = self.intermediate
        for damage, fragment in (
            ("short body", ca[:-64]),
            ("short header", ca[:14]),
            ("bad header", ca[1:]),
            ("stray cr", b"\r" + ca),
            ("wrong issuer", self.ca),
        ):
            with self.subTest(damage=damage):
                self.chain.write_bytes(self.leaf + fragment)
                self.assert_rejected()

    def test_corrupt_intermediate_signature(self):
        self.issue()
        der = bytearray(ssl.PEM_cert_to_DER_cert(self.intermediate.decode()))
        der[-1] ^= 1
        self.chain.write_bytes(self.leaf + ssl.DER_cert_to_PEM_cert(der).encode() + self.ca)
        self.assert_rejected()

    def test_non_v3_leaf_with_matching_san(self):
        self.issue()
        der = ssl.PEM_cert_to_DER_cert(self.leaf.decode())
        # Changing the version also breaks the signature, so check the rejection reason.
        for version in (1, 2, 4):
            with self.subTest(version=version):
                changed = der.replace(b"\xa0\x03\x02\x01\x02", b"\xa0\x03\x02\x01" + bytes([version - 1]), 1)
                self.chain.write_bytes(ssl.DER_cert_to_PEM_cert(changed).encode() + self.intermediate)
                self.assert_rejected(b"expected an X.509 v3 leaf")

    def test_key_file_cannot_smuggle_certificate(self):
        self.issue()
        self.key.write_bytes(self.key.read_bytes() + self.intermediate)
        self.assert_rejected()

    def test_dns_text_inside_uri_is_not_a_dns_name(self):
        self.issue(san=f"DNS=wrong.example\nURI=https://example.invalid/,DNS:{HOST}")
        self.assert_rejected()

    def test_mismatched_key(self):
        self.issue()
        key = self.key.read_bytes()
        self.issue()
        self.key.write_bytes(key)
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
