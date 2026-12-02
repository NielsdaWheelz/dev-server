#!/usr/bin/env -S uv run --locked --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["PyYAML==6.0.3"]
# ///
"""Provision the host-local T3 release used by Skid's managed worker."""

import argparse
from contextlib import closing
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import socket
import subprocess
import tempfile
import time

import yaml


VERSION = "0.1.13"
DIGESTS = {
    ("Darwin", "arm64"): ("darwin-arm64", "d83b2e1ef9557e12f340a7299646203cdcdd5ee0af3272e6922c26410cfef396"),
    ("Linux", "aarch64"): ("linux-arm64", "c553c17db07030d032808989427db5022bf04027ebcec2218c69fb1a5fa1377f"),
    ("Linux", "x86_64"): ("linux-x64", "64e0f8446d3f618b157d4e5a0a6808ab3c8bf1a1b3e44eab3100e554be05e5d7"),
}
SCOPES = ("orchestration:read", "orchestration:operate")


class ProvisionError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise ProvisionError(message)


def request(port, path, token=None):
    # Direct loopback, without proxy discovery or redirects.
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=2)) as client:
        headers = {} if token is None else {"Authorization": f"Bearer {token}"}
        client.request("GET", path, headers=headers)
        response = client.getresponse()
        require(response.status == 200, "loopback T3 did not accept the request")
        return json.loads(response.read(65536))


def check(root, *, authenticate=True):
    userdata = root / "userdata"
    runtime = json.loads((userdata / "server-runtime.json").read_text())
    port = runtime["port"]
    require(type(port) is int and 1024 <= port <= 65535, "invalid T3 runtime port")
    origin = f"http://127.0.0.1:{port}"
    require(
        runtime["version"] == 1 and runtime["host"] == "127.0.0.1"
        and runtime["origin"] == origin and runtime["serverVersion"] == VERSION,
        "T3 runtime record differs from the pinned loopback release",
    )
    environment_id = (userdata / "environment-id").read_text().strip()
    descriptor = request(port, "/.well-known/t3/environment")
    require(
        environment_id and descriptor["environmentId"] == environment_id
        and descriptor["serverVersion"] == VERSION and descriptor["orchestrationProtocolVersion"] == 2,
        "loopback T3 environment, release or protocol mismatch",
    )
    credential = root / "skid.bearer"
    if authenticate:
        require(credential.stat().st_mode & 0o777 == 0o600, "T3 bearer must have mode 0600")
        token = credential.read_text().strip()
        require(re.fullmatch(r"[A-Za-z0-9._~-]+", token), "invalid T3 bearer file")
        session = request(port, "/api/auth/session", token)
        require(
            session["authenticated"] is True and session.get("sessionMethod") == "bearer-access-token"
            and set(session.get("permissions", ())) == set(SCOPES),
            "T3 did not accept the shared orchestration principal",
        )
    return {"origin": origin, "environmentId": environment_id, "credentialFile": str(credential)}


def install_release(root, archive, env):
    key = (platform.system(), platform.machine())
    require(key in DIGESTS, "no pinned T3 release for this host")
    target, expected = DIGESTS[key]
    release = root / "runtime" / "versions" / VERSION
    binary = release / "t3"
    if release.exists():
        require((release / ".install-complete").read_text().strip() == VERSION
                and (release / ".archive-sha256").read_text().strip() == expected,
                "installed archive identity differs")
        require_release(binary, env)
    else:
        release.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(dir=release.parent) as temp:
            staging = Path(temp)
            if archive is None:
                name = f"t3-{VERSION}-{target}.tar.gz"
                archive = staging / name
                subprocess.run(
                    ["curl", "--disable", "-fsSL", f"https://github.com/pingdotgg/t3code/releases/download/v{VERSION}/{name}",
                     "--output", archive],
                    check=True,
                )
            with archive.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            require(digest == expected, "T3 archive does not match the published SHA-256")
            extracted = staging / "release"
            extracted.mkdir()
            subprocess.run(
                ["tar", "-xzf", archive, "-C", extracted, "--strip-components=1"], check=True,
            )
            require_release(extracted / "t3", env)
            (extracted / ".install-complete").write_text(VERSION + "\n")
            (extracted / ".archive-sha256").write_text(expected + "\n")
            (extracted / "LICENSE.t3").write_bytes(
                Path(__file__).with_name("t3-LICENSE").read_bytes(),
            )
            extracted.rename(release)
    return binary


def require_release(binary, env):
    result = subprocess.run([binary, "--version"], env=env, capture_output=True, text=True, timeout=10)
    require(result.returncode == 0 and result.stdout.strip() == f"t3 v{VERSION}", "T3 release could not be verified")


def prepare_profiles(root, config_path, home, *, active):
    # Use the same operator-owned fleet declaration on the hub and its members.
    declared = yaml.safe_load(config_path.read_bytes())
    require(isinstance(declared, dict) and type(declared.get("version")) is int and declared["version"] == 1
            and isinstance(declared.get("profiles"), list), "invalid Skid profile declaration")
    path = root / "userdata" / "settings.json"
    drivers = ("codex", "claudeAgent")
    instances = {driver: {"driver": driver, "enabled": False} for driver in drivers}
    for profile in declared["profiles"]:
        require(isinstance(profile, dict), "invalid Skid profile")
        provider = profile.get("provider")
        if provider is None or provider == "":
            continue
        name, command = profile["name"], profile["command"]
        account = profile.get("home") or f"~/.{provider}"
        require(provider in ("codex", "claude"), "unsupported enrolled provider")
        require(isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", name),
                "invalid enrolled profile id")
        require(isinstance(command, str) and re.fullmatch(r"[A-Za-z0-9_-]+", command),
                "invalid installed profile command")
        require(isinstance(account, str), "invalid enrolled account home")
        launcher = home / "bin" / command
        account = home / account[2:] if account.startswith("~/") else Path(account)
        require(launcher.is_file() and os.access(launcher, os.X_OK), "installed profile launcher is unavailable")
        require(account.is_absolute() and account.is_dir(), "enrolled account home is unavailable")
        driver = "codex" if provider == "codex" else "claudeAgent"
        default_instance = name == driver and instances[name].get("enabled") is False
        require(name not in instances or default_instance, "duplicate or reserved provider instance id")
        config = {"binaryPath": str(launcher), "homePath": str(account)}
        if provider == "codex":
            config["setupMode"] = "existing"
        instances[name] = {"driver": driver, "enabled": True, "config": config}
    settings = json.loads(path.read_text()) if path.exists() else {}
    existing = settings.get("providerInstances", {})
    require(not any(name not in instances and value.get("driver") in drivers and value.get("enabled") is not False
                    for name, value in existing.items()),
            "T3 has an undeclared enabled Codex or Claude provider instance")
    require(not any(name in existing and existing[name] != value for name, value in instances.items()),
            "T3 provider instance differs from the enrolled profile")
    if not instances.keys() <= existing.keys():
        require(not active, "T3 profile setup must run before the service starts")
        path.parent.mkdir(exist_ok=True, mode=0o700)
        settings["providerInstances"] = {**existing, **instances}
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as stage:
            json.dump(settings, stage)
        os.replace(stage.name, path)


def prepare_service(home, root, port, binary, env):
    # Upstream takes one fixed label per user. Use the host's native supervisor
    # under a separate label and keep upstream's explicit service arguments.
    arguments = ["/usr/bin/env", "-i", *(f"{key}={value}" for key, value in env.items()),
                 str(binary), "serve", "--base-dir", str(root), "--host", "127.0.0.1", "--port", str(port)]
    if platform.system() == "Darwin":
        label = "dev.niels.skid-t3"
        domain = f"gui/{os.getuid()}"
        service = f"{domain}/{label}"
        path = home / "Library/LaunchAgents" / f"{label}.plist"
        content = plistlib.dumps({
            "Label": label,
            "ProgramArguments": arguments,
            "WorkingDirectory": str(root),
            "RunAtLoad": True,
            "KeepAlive": True,
            "ThrottleInterval": 5,
        })
        status = subprocess.run(["launchctl", "print", service], capture_output=True)
        require(status.returncode in (0, 113), "could not identify the Skid T3 launchagent")
        active = status.returncode == 0
        start = [["launchctl", "bootstrap", domain, path]]
    else:
        label = "skid-t3.service"
        config_home = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
        require(config_home.is_absolute(), "systemd user configuration directory must be absolute")
        path = config_home / "systemd/user" / label
        quoted = " ".join(json.dumps(arg, ensure_ascii=False).replace("%", "%%") for arg in arguments[1:])
        workdir = str(root).replace("%", "%%")
        # ':' disables systemd's environment substitution in these literal arguments.
        content = (
            "[Unit]\nDescription=Skid T3 Code\n"
            f"[Service]\nWorkingDirectory={workdir}\nExecStart=:/usr/bin/env {quoted}\n"
            "Restart=always\nRestartSec=5\n"
            "[Install]\nWantedBy=default.target\n"
        ).encode()
        status = subprocess.run(["systemctl", "--user", "is-active", label], capture_output=True, text=True)
        service_state = status.stdout.strip()
        require(service_state in ("active", "inactive", "failed", "unknown"),
                "could not identify the Skid T3 systemd user unit")
        active = service_state == "active"
        start = [["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", label]]
    if path.exists() or active:
        require(path.is_file() and path.read_bytes() == content, "existing Skid T3 service definition differs")
    return active, path, content, start


def provision(root, args):
    home = Path.home().resolve()
    root.mkdir(mode=0o700, exist_ok=True)
    require(root.stat().st_mode & 0o777 == 0o700, "Skid T3 data directory must have mode 0700")
    env = {
        "HOME": str(home),
        "PATH": f"{home}/bin:{home}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
        "T3CODE_LAN": "false",
        "T3CODE_TAILSCALE_SERVE": "false",
        "T3CODE_TELEMETRY_ENABLED": "false",
    }
    with (root / ".provision.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        binary = install_release(root, args.archive, env)
        active, unit, content, start = prepare_service(home, root, args.port, binary, env)
        if not active:
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", args.port))
        prepare_profiles(root, args.config, home, active=active)
        if not active:
            unit.parent.mkdir(parents=True, exist_ok=True)
            if not unit.exists():
                unit.write_bytes(content)
            for command in start:
                subprocess.run(command, check=True, capture_output=True)
        for attempt in range(30):
            try:
                connection = check(root, authenticate=False)
                break
            except (FileNotFoundError, ConnectionError):
                if attempt == 29:
                    raise ProvisionError("Skid T3 did not become ready")
                time.sleep(1)
        require(connection["origin"] == f"http://127.0.0.1:{args.port}", "running Skid T3 port differs")
        credential = Path(connection["credentialFile"])
        if not credential.exists():
            issue = [binary, "auth", "session", "issue", "--base-dir", root, "--label", "Skid", "--token-only"]
            for scope in SCOPES:
                issue += ["--scope", scope]
            result = subprocess.run(issue, env=env, check=True, capture_output=True, text=True, timeout=20)
            token = result.stdout.strip()
            require(re.fullmatch(r"[A-Za-z0-9._~-]+", token), "T3 issuer did not return a bearer")
            with credential.open("x") as stream:
                stream.write(token + "\n")
        return check(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    install = commands.add_parser("provision")
    inspect = commands.add_parser("check")
    for command in (install, inspect):
        command.add_argument("--skid-state", required=True, type=Path)
    install.add_argument("--port", default=4773, type=int)
    install.add_argument("--archive", type=Path)
    install.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        require(args.skid_state.is_absolute(), "give the absolute host Skid state path")
        state = args.skid_state.resolve(strict=True)
        require(state.is_dir(), "host Skid state is unavailable")
        root = state / "t3"
        require(not root.is_symlink(), "Skid T3 state must be an independent directory")
        if args.operation == "provision":
            require(os.getuid() != 0 and 1024 <= args.port <= 65535, "use the host operator and an unprivileged port")
            print(json.dumps(provision(root, args)))
        else:
            print(json.dumps(check(root)))
    except ProvisionError as error:
        parser.exit(1, f"skid t3: {error}\n")
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError, subprocess.SubprocessError, http.client.HTTPException):
        # Child output and response bodies can contain credentials.
        parser.exit(1, "skid t3: pinned service or private provisioning is unavailable\n")


if __name__ == "__main__":
    main()
