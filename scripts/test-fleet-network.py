#!/usr/bin/env python3
"""verify fleet rendering and validate generated anchors with apple pfctl."""

import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RENDER = ROOT / "scripts/render-fleet-network"
PEERS = ("macbook", "arch", "desktop", "devbox")
REQUIRED = (*PEERS, "phone", "retired-skq", "retired-desktop")
TAG = "tag:nexus-prod"
SUFFIXES = ("", "-v6")
EXPECTED = [
    (["macbook"], ["arch", "desktop", "devbox", TAG], ["tcp:22"]),
    (["arch"], ["macbook", "devbox", TAG], ["tcp:22"]),
    (["desktop"], ["macbook", "devbox"], ["tcp:22", "udp:60000-61000"]),
    (["macbook"], ["desktop", "devbox"], ["udp:60000-61000"]),
    ([*PEERS, "phone"], list(PEERS), ["tcp:8443"]),
    (["macbook", "desktop"], ["devbox"], ["tcp:8445"]),
    (["air"], list(PEERS), ["tcp:22", "udp:60000-61000"]),
    (["air"], ["devbox"], ["tcp:8445"]),
]


def bindings(with_air=True):
    return {"hosts": {alias: ip for index, name in enumerate((*REQUIRED, "air") if with_air else REQUIRED, 1)
                      for alias, ip in ((name, f"100.64.42.{index}"), (name + "-v6", f"fd7a:115c:a1e0::{index}"))}}


def tables(anchor):
    pairs = re.findall(r"^table <dev_server_(\w+)> const persist \{([^}]*)\}$", anchor, re.M)
    return {name: set(filter(None, (value.strip() for value in contents.split(",")))) for name, contents in pairs}


class FleetNetworkTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.bindings = self.directory / "bindings.json"

    def render(self, value, name="enrolled", renderer=RENDER):
        self.bindings.write_text(value if isinstance(value, str) else json.dumps(value))
        output = self.directory / name
        return subprocess.run([sys.executable, renderer, self.bindings, output], capture_output=True, text=True), output

    def render_ok(self, value, name="enrolled"):
        result, output = self.render(value, name)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        return output, json.loads((output / "tailnet-policy.hujson").read_text())

    def assert_rejected(self, value):
        result, output = self.render(value)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertTrue(result.stderr.startswith("render-fleet-network:"), result.stderr)
        self.assertFalse(output.exists())
        self.assertEqual(list(self.directory.iterdir()), [self.bindings])

    def test_grants_hosts_modes_and_deterministic_output(self):
        for with_air in (False, True):
            with self.subTest(air=with_air):
                value = bindings(with_air)
                output, policy = self.render_ok(value, f"enrolled-{with_air}")
                expected_files = {
                    "tailnet-policy.hujson",
                    "macbook/macos.pf.conf",
                    "macbook/ssh-fleet.conf",
                    "arch/ssh-fleet.conf",
                    "desktop/ssh-fleet.conf",
                }
                if with_air:
                    expected_files.update({"air/macos.pf.conf", "air/ssh-fleet.conf"})
                self.assertEqual({str(p.relative_to(output)) for p in output.rglob("*") if p.is_file()}, expected_files)
                for path in [output, *output.rglob("*")]:
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o600)
                self.assertEqual(policy["hosts"], value["hosts"])
                self.assertEqual(policy["tagOwners"], {TAG: ["NielsdaWheelz@github"]})
                self.assertEqual(policy["nodeAttrs"], [])
                self.assertEqual(policy["ssh"], [
                    {"action": "accept", "src": ["autogroup:member"], "dst": ["autogroup:self"], "users": ["autogroup:nonroot"]},
                    {"action": "check", "src": ["autogroup:member"], "dst": ["autogroup:self"], "users": ["root"]},
                ])
                expected = [grant for grant in EXPECTED if with_air or "air" not in grant[0]]
                self.assertEqual(len(policy["grants"]), len(expected))
                for grant, (src, dst, ports) in zip(policy["grants"], expected):
                    for key, roles in (("src", src), ("dst", dst)):
                        self.assertEqual(grant[key], [name + suffix for name in roles
                                                      for suffix in (("",) if name == TAG else SUFFIXES)])
                    self.assertEqual(grant["ip"], ports)
                value["hosts"] = dict(reversed(list(value["hosts"].items())))
                value["hosts"]["macbook-v6"] = "FD7A:115C:A1E0:0000:0000:0000:0000:0001"
                reordered, _ = self.render_ok(value, f"reordered-{with_air}")
                for name in expected_files:
                    self.assertEqual((output / name).read_bytes(), (reordered / name).read_bytes())

    def test_native_tests_cover_both_families_and_outbound_only_air(self):
        for with_air in (False, True):
            with self.subTest(air=with_air):
                _, policy = self.render_ok(bindings(with_air), f"enrolled-{with_air}")
                hosts = (*REQUIRED, "air") if with_air else REQUIRED
                aliases = {host + suffix for host in hosts for suffix in SUFFIXES} | {TAG}
                by_source = {(test["src"], test["proto"]): test for test in policy["tests"]}
                self.assertEqual(set(by_source), {(alias, proto) for alias in aliases for proto in ("tcp", "udp")})
                self.assertEqual(len(policy["tests"]), len(by_source))
                for (source, proto), test in by_source.items():
                    for verdict, destinations in ((True, test.get("accept", [])), (False, test["deny"])):
                        for endpoint in destinations:
                            dest, port = endpoint.rsplit(":", 1)
                            port = int(port)
                            self.assertIn(dest, aliases)
                            granted = any(source in grant["src"] and dest in grant["dst"] and (
                                f"{proto}:{port}" in grant["ip"] or
                                (60000 <= port <= 61000 and f"{proto}:60000-61000" in grant["ip"]))
                                for grant in policy["grants"])
                            self.assertEqual(verdict, granted, (source, proto, endpoint))
                for source, destinations in (("macbook", ("desktop", "devbox")),
                                             ("desktop", ("macbook", "devbox")), ("air", PEERS)):
                    if source in hosts:
                        for suffix in SUFFIXES:
                            self.assertIn(f"devbox{suffix}:8445", by_source[source + suffix, "tcp"]["accept"])
                            self.assertIn(f"devbox{suffix}:8445", by_source[source + suffix, "udp"]["deny"])
                            for destination in destinations:
                                for port in (60000, 61000):
                                    self.assertIn(f"{destination}{suffix}:{port}",
                                                  by_source[source + suffix, "tcp"]["deny"])
                if not with_air:
                    continue
                for suffix in SUFFIXES:
                    client = f"air{suffix}"
                    self.assertIn(f"{TAG}:22", by_source[client, "tcp"]["deny"])
                    self.assertIn(f"{TAG}:8443", by_source[client, "tcp"]["deny"])
                    for port in (60000, 61000):
                        self.assertIn(f"{TAG}:{port}", by_source[client, "udp"]["deny"])
                    for host in PEERS:
                        self.assertIn(f"{host}{suffix}:22", by_source[client, "tcp"]["accept"])
                        self.assertIn(f"{host}{suffix}:8443", by_source[client, "tcp"]["deny"])
                        for port in (60000, 61000):
                            self.assertIn(f"{host}{suffix}:{port}", by_source[client, "udp"]["accept"])
                        for port in (59999, 61001):
                            self.assertIn(f"{host}{suffix}:{port}", by_source[client, "udp"]["deny"])
                    for source in [*(host + suffix for host in REQUIRED), TAG]:
                        for proto, ports in (("tcp", (22, 8443, 8445)), ("udp", (60000, 61000, 8445))):
                            for port in ports:
                                self.assertIn(f"{client}:{port}", by_source[source, proto]["deny"])

    def test_anchors_follow_grants_and_gate_airplay(self):
        value = bindings()
        for receivers in ({}, {"macbook": ["192.0.2.8", "fe80::FE"], "air": ["192.0.2.9"]}):
            with self.subTest(receivers=receivers):
                value["airplay"] = receivers
                output, _ = self.render_ok(value, f"enrolled-{len(receivers)}")
                for mac in ("macbook", "air"):
                    anchor = (output / mac / "macos.pf.conf").read_text()
                    members = tables(anchor)
                    self.assertEqual(set(members), {"local", "ssh", "mosh", "skid", "airplay"})
                    for table, names in {
                        "local": (mac,),
                        "ssh": ("arch", "desktop", "air") if mac == "macbook" else (),
                        "mosh": ("desktop", "air") if mac == "macbook" else (),
                        "skid": (*PEERS, "phone") if mac == "macbook" else (),
                    }.items():
                        self.assertEqual(members[table], {value["hosts"][name + s] for name in names for s in SUFFIXES})
                    self.assertLessEqual(members["mosh"], members["ssh"])
                    self.assertEqual(members["airplay"], {ip.lower() for ip in receivers.get(mac, [])})
                    for table, port in (("ssh", 22), ("mosh", "60000:61000"), ("skid", 8443)):
                        self.assertEqual(f"from <dev_server_{table}> to <dev_server_local> port {port}" in anchor,
                                         mac == "macbook")
                    self.assertEqual("urpf-failed" in anchor, mac == "macbook")
                    self.assertEqual(anchor.count("pass in quick on en0"), 3 if receivers else 0)
                    self.assertEqual(anchor.count("port 5353"), 4 if receivers else 0)
                    self.assertTrue(anchor.endswith("block in quick all\n"))

    def test_mosh_without_ssh_is_rejected(self):
        renderer = self.directory / "scripts" / RENDER.name
        renderer.parent.mkdir()
        shutil.copyfile(RENDER, renderer)
        source = ROOT / "assets/security/fleet.json"
        spec = json.loads(source.read_text())
        spec["grants"][2]["ip"].remove("tcp:22")
        changed = self.directory / "assets/security/fleet.json"
        changed.parent.mkdir(parents=True)
        changed.write_text(json.dumps(spec))
        result, output = self.render(bindings(False), renderer=renderer)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("mosh sources must also have ssh access", result.stderr)
        self.assertFalse(output.exists())

    def test_malformed_bindings_are_rejected(self):
        for invalid in ([], {}, {"hosts": []}, {**bindings(), "other": {}}, '{"hosts": {}, "hosts": {}}'):
            with self.subTest(invalid=invalid):
                self.assert_rejected(invalid)
        for host, invalid in (("typo", "100.64.0.87"), ("macbook", None), ("macbook", 0),
                              ("macbook", "100.128.0.2"), ("macbook-v6", "fd7a:115c:a1e1::1"),
                              ("macbook-v6", "fd7a:115c:a1e0::9%en0"), ("macbook-v6", "100.64.0.8"),
                              ("macbook", "100.64.42.2"), ("macbook-v6", "FD7A:115C:A1E0:0::2")):
            with self.subTest(host=host, invalid=invalid):
                value = bindings()
                value["hosts"][host] = invalid
                self.assert_rejected(value)
        for missing in ("phone-v6", "retired-skq", "air", "air-v6"):
            with self.subTest(missing=missing):
                value = bindings()
                del value["hosts"][missing]
                self.assert_rejected(value)

    def test_invalid_airplay_is_rejected(self):
        for invalid in (None, [], {"desktop": []}, {"air": []}, {"macbook": "192.0.2.8"},
                        {"macbook": [42]}, {"macbook": ["192.0.2.8/32"]}, {"macbook": ["fe80::1%en0"]},
                        {"macbook": ["fe80::1", "fe80:0::1"]}, {"macbook": ["192.0.2.8", "192.0.2.8"]}):
            with self.subTest(invalid=invalid):
                self.assert_rejected({**bindings(False), "airplay": invalid})

    def test_airplay_rejects_embedded_link_local_scope(self):
        result, output = self.render({**bindings(), "airplay": {"macbook": ["fe80:3::1"]}})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("IPv6 link-local address has an embedded scope word", result.stderr)
        self.assertFalse(output.exists())

    def test_existing_output_is_untouched(self):
        output = self.directory / "enrolled"
        output.mkdir()
        result, _ = self.render(bindings())
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(list(output.iterdir()), [])
        output.rmdir()
        output.symlink_to(self.directory / "absent")
        result, _ = self.render(bindings())
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertTrue(output.is_symlink())

    @unittest.skipUnless(sys.platform == "darwin", "requires apple pfctl")
    def test_native_pf_syntax(self):
        for with_air, receivers in ((False, {}), (True, {}),
                                    (True, {"macbook": ["192.0.2.9"], "air": ["fe80::9"]})):
            with self.subTest(air=with_air, receivers=receivers):
                output, _ = self.render_ok({**bindings(with_air), "airplay": receivers},
                                           f"compiled-{with_air}-{len(receivers)}")
                for anchor in sorted(output.glob("*/macos.pf.conf")):
                    result = subprocess.run(["/sbin/pfctl", "-n", "-a", "dev-server", "-f", anchor],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("ssh"), "requires openssh client")
    def test_ssh_configs_follow_grants_and_parse_with_openssh(self):
        value = bindings(with_air=True)
        output, _ = self.render_ok(value, "ssh-check")
        self.assertFalse((output / "devbox").exists())
        self.assertFalse((output / "phone").exists())
        expected_targets = {
            "macbook": {
                "routes": ("desktop", "devbox", "arch"),
                "identity": "~/.ssh/id_ed25519",
                "agent": None,
                "add_keys": {"no", "false"},
            },
            "air": {
                "routes": ("macbook", "desktop", "devbox", "arch"),
                "identity": "~/.ssh/id_ed25519",
                "agent": None,
                "add_keys": {"no", "false"},
            },
            "desktop": {
                "routes": ("macbook", "devbox"),
                "identity": "~/.ssh/id_ed25519_fleet",
                "agent": f"/run/user/{os.getuid()}/ssh-agent.socket",
                "add_keys": {"yes", "true"},
            },
            "arch": {
                "routes": ("macbook", "devbox"),
                "identity": "~/.ssh/id_ed25519_fleet",
                "agent": None,
                "add_keys": {"no", "false"},
            },
        }
        host_meta = {
            "macbook": (("pro", "macbook"), "nnandal", "macbook", []),
            "desktop": (("desktop",), "nnandal", "desktop", []),
            "devbox": (("dev-server", "devbox"), "niels", "dev-server", ["SKIDBLADNIR_CONNECTION"]),
            "arch": (("huawei", "arch"), "nnandal", "huawei", []),
        }
        for client, expect in expected_targets.items():
            path = output / client / "ssh-fleet.conf"
            text = path.read_text()
            self.assertNotIn("Host air", text)
            for peer, (aliases, user, key_alias, send_env) in host_meta.items():
                for alias in aliases:
                    with self.subTest(client=client, alias=alias):
                        result = subprocess.run(["ssh", "-G", "-F", str(path), alias],
                                                stdin=subprocess.DEVNULL, capture_output=True, text=True)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        parsed = {}
                        for line in result.stdout.splitlines():
                            k, _, v = line.partition(" ")
                            parsed.setdefault(k, []).append(v)
                        if peer in expect["routes"]:
                            self.assertEqual(parsed["hostname"], [value["hosts"][peer]])
                            self.assertEqual(parsed["user"], [user])
                            self.assertEqual(parsed["hostkeyalias"], [key_alias])
                            self.assertIn(expect["identity"], parsed["identityfile"])
                            self.assertEqual(parsed["identitiesonly"], ["yes"])
                            self.assertEqual(parsed["stricthostkeychecking"], ["true"])
                            self.assertEqual(parsed["forwardagent"], ["no"])
                            self.assertEqual(len(parsed["addkeystoagent"]), 1)
                            self.assertIn(parsed["addkeystoagent"][0], expect["add_keys"])
                            if expect["agent"]:
                                self.assertEqual(parsed["identityagent"], [expect["agent"]])
                            else:
                                self.assertNotIn("identityagent", parsed)
                            if send_env:
                                self.assertEqual(parsed.get("sendenv"), send_env)
                            else:
                                self.assertNotIn("sendenv", parsed)
                        else:
                            self.assertEqual(parsed["hostname"], [alias])

    def test_invalid_ssh_fleet_spec_is_rejected(self):
        source = ROOT / "assets/security/fleet.json"
        cases = [
            lambda s: s["sshHosts"]["desktop"]["aliases"].append("pro"),
            lambda s: s["sshHosts"]["macbook"].update({"user": "bad user"}),
            lambda s: s["sshClients"]["desktop"].update({"identityAgent": "/run/user/%h/sock"}),
            lambda s: s["sshClients"]["desktop"].update({"addKeysToAgent": "yes"}),
            lambda s: s["sshHosts"].pop("arch"),
            lambda s: s["sshHosts"].update({"air": {"aliases": ["air"], "user": "nnandal", "hostKeyAlias": "air"}}),
        ]
        for index, mutate in enumerate(cases):
            with self.subTest(case=index):
                sandbox = self.directory / f"bad-ssh-{index}"
                renderer = sandbox / "scripts" / RENDER.name
                renderer.parent.mkdir(parents=True)
                shutil.copyfile(RENDER, renderer)
                spec = json.loads(source.read_text())
                mutate(spec)
                changed = sandbox / "assets/security/fleet.json"
                changed.parent.mkdir(parents=True)
                changed.write_text(json.dumps(spec))
                result, output = self.render(bindings(), name=f"bad-out-{index}", renderer=renderer)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
