#!/usr/bin/env python3
"""Use native configuration writers on private copies of the owned profile key."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from jarvis.collector import CollectorConfig
from universal_memory.types import Lane


def agy_memory(owner_home: Path, output: Path, connect: bool) -> None:
    target = owner_home / ".gemini/config/mcp_config.json"
    relay = owner_home / ".config/jarvis-memory/agy-relay.py"
    desired = {
        "command": str(owner_home / ".local/share/jarvis-memory/current/.venv/bin/python"),
        "args": ["-I", "-B", str(relay)],
    }
    if not target.exists() and not connect:
        return
    if target.is_symlink():
        if connect:
            raise ValueError("symlinked agy configuration")
        return
    raw = target.read_bytes() if target.exists() else b""
    try:
        document = json.loads(raw) if raw else {}
        servers = document.get("mcpServers", {})
        current = servers.get("jarvis-memory")
    except (ValueError, AttributeError):
        if connect:
            raise ValueError("invalid agy MCP configuration") from None
        return
    if connect:
        if "jarvis-memory" in servers and current != desired:
            raise SystemExit("agy memory server conflicts with an existing jarvis-memory entry")
        print(str(Path(__file__).with_name("agy-relay.py")) + "\t" + str(relay))
        if current == desired:
            return
        document.setdefault("mcpServers", {})["jarvis-memory"] = desired
    else:
        if current != desired:
            return
        del servers["jarvis-memory"]
    candidate = output / "antigravity-personal"
    candidate.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n")
    candidate.chmod(0o600)
    print(str(candidate) + "\t" + str(target))


def main() -> None:
    bundle, collector_path, owner_home, output = (Path(value) for value in sys.argv[1:])
    profiles = json.loads(bundle.read_bytes())
    collector = CollectorConfig.load(collector_path)
    if not isinstance(profiles, list):
        raise ValueError("invalid profile mapping")
    accounts = {profile["account"] for profile in profiles}
    # A client can connect without enrolling its native history for capture.
    capture_accounts = set(collector.homes)
    if len(accounts) != len(profiles) or not capture_accounts <= accounts <= capture_accounts | {"antigravity-personal"}:
        raise ValueError("profile mapping differs from the native homes")
    agy_connect = False
    for profile in profiles:
        account = profile["account"]
        home = collector.homes.get(account)
        provider = "antigravity" if account == "antigravity-personal" else home.provider
        root = owner_home / (
            ".gemini" if provider == "antigravity" else
            f".{provider}" if account.endswith("-personal") else f".{account}"
        )
        if (
            profile.keys()
            != {"account", "provider", "state_root", "connect", "bearer_env", "url"}
            or profile["provider"] != provider
            or Path(profile["state_root"]) != root
            or (home is not None and (home.state_root != root or home.provider != provider))
            or type(profile["connect"]) is not bool
            or profile["bearer_env"]
            != "JARVIS_MEMORY_" + account.upper().replace("-", "_") + "_BEARER"
            or profile["url"] != collector.service_url + "/v1/mcp"
        ):
            raise ValueError("invalid owned native profile mapping")
        if provider == "antigravity":
            Lane.model_validate({"machine": collector.machine, "account": account, "provider": provider})
            agy_connect = profile["connect"]
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    agy_memory(owner_home, output, agy_connect)
    for profile in profiles:
        root = Path(profile["state_root"])
        provider = profile["provider"]
        account = profile["account"]
        if provider == "antigravity":
            continue
        if provider == "codex":
            target = root / "config.toml"
            value = tomllib.loads(target.read_text()) if target.exists() else {}
            current = value.get("mcp_servers", {}).get("jarvis-memory")
            desired = {
                "url": profile["url"],
                "bearer_token_env_var": profile["bearer_env"],
            }
        else:
            target = (
                owner_home / ".claude.json"
                if account == "claude-personal"
                else root / ".claude.json"
            )
            value = json.loads(target.read_bytes()) if target.exists() else {}
            current = value.get("mcpServers", {}).get("jarvis-memory")
            desired = {
                "type": "http",
                "url": profile["url"],
                "headers": {"Authorization": "Bearer ${" + profile["bearer_env"] + "}"},
            }
        if current == (desired if profile["connect"] else None):
            continue
        if provider == "claude":
            servers = value.setdefault("mcpServers", {})
            if profile["connect"]:
                servers["jarvis-memory"] = desired
            else:
                servers.pop("jarvis-memory", None)
            candidate = output / account
            candidate.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
            os.chmod(candidate, 0o600)
            print(str(candidate) + "\t" + str(target))
            continue
        with tempfile.TemporaryDirectory(
            prefix=".native-config-", dir=output
        ) as temporary:
            stage = Path(temporary)
            name = "config.toml"
            if target.exists():
                shutil.copyfile(target, stage / name)
            environment = dict(os.environ)
            environment.pop("CODEX_MANAGED_BY_NPM", None)
            environment.pop("CODEX_MANAGED_BY_BUN", None)
            environment.pop("CODEX_MANAGED_BY_PNPM", None)
            environment.pop("CODEX_MANAGED_BY_VITE_PLUS", None)
            environment.pop("CODEX_MANAGED_PACKAGE_ROOT", None)
            environment.pop("CODEX_HOME", None)
            environment.pop("CLAUDE_CONFIG_DIR", None)
            environment["CODEX_HOME"] = str(stage)
            command = [str(owner_home / ".local/bin/codex"), "mcp"]
            if profile["connect"]:
                command += [
                    "add",
                    "jarvis-memory",
                    "--url",
                    profile["url"],
                    "--bearer-token-env-var",
                    profile["bearer_env"],
                ]
            else:
                command += ["remove", "jarvis-memory"]
            subprocess.run(
                command,
                env=environment,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            result = stage / name
            updated = tomllib.loads(result.read_text())
            actual = updated.get("mcp_servers", {}).get("jarvis-memory")
            if actual != (desired if profile["connect"] else None):
                raise ValueError("native writer did not install the declared server")
            for document in (value, updated):
                servers = document.get("mcp_servers", {})
                servers.pop("jarvis-memory", None)
                # The native writer omits the empty stdio argument default.
                for server in servers.values():
                    if "command" in server and server.get("args") == []:
                        server.pop("args")
                if not servers:
                    document.pop("mcp_servers", None)
            if value != updated:
                raise ValueError("native writer changed unrelated configuration")
            candidate = output / account
            shutil.copyfile(result, candidate)
            os.chmod(candidate, 0o600)
        print(str(candidate) + "\t" + str(target))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError):
        raise SystemExit(
            "could not render native memory configuration; private inputs are omitted"
        ) from None
