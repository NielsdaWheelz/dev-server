#!/usr/bin/env python3
"""Use native configuration writers on private copies of the owned profile key."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from jarvis.collector import CollectorConfig

AGY_BEARER_PATTERN = r"jmem_[0-9a-f]{64}"


def unique_members(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate JSON member")
    return value


def member_spans(text: str, opening: int) -> dict[str, tuple[int, int, int]]:
    """Locate keys and values in a validated object without reprinting foreign JSON."""
    decoder = json.JSONDecoder()
    spans = {}
    cursor = opening + 1
    while True:
        while text[cursor].isspace():
            cursor += 1
        if text[cursor] == "}":
            return spans
        start = cursor
        key, cursor = decoder.raw_decode(text, cursor)
        cursor = text.index(":", cursor) + 1
        while text[cursor].isspace():
            cursor += 1
        _, end = decoder.raw_decode(text, cursor)
        spans[key] = start, cursor, end
        cursor = end
        while text[cursor].isspace():
            cursor += 1
        if text[cursor] == ",":
            cursor += 1


def agy_memory(owner_home: Path, output: Path, url: str, clients: Path | None) -> None:
    target = owner_home / ".gemini/config/mcp_config.json"
    if target.is_symlink():
        raise ValueError("symlinked agy registry")
    if clients is None and not target.exists():
        return
    raw = target.read_bytes().decode("utf-8") if target.exists() else ""
    text = raw if raw.strip() else "{}\n"
    document = json.loads(text, object_pairs_hook=unique_members)
    if not isinstance(document, dict) or not isinstance(document.get("mcpServers", {}), dict):
        raise ValueError("invalid agy registry")
    servers = document.get("mcpServers", {})
    name = "jarvis-memory"
    if name in servers:
        current = servers[name]
        legacy = {"command": "/bin/sh", "args": [str(owner_home / ".config/jarvis-memory/agy-launch")]}
        headers = current.get("headers") if isinstance(current, dict) else None
        if current != legacy and not (
            isinstance(headers, dict)
            and current.keys() == {"disabled", "headers", "serverUrl"}
            and type(current["disabled"]) is bool
            and current["serverUrl"] in (url, url + "/")
            and headers.keys() == {"Authorization"}
            and isinstance(headers["Authorization"], str)
            and re.fullmatch(r"Bearer " + AGY_BEARER_PATTERN, headers["Authorization"])
        ):
            raise ValueError("foreign agy memory entry")
    elif clients is None:
        return

    opening = text.index("{")
    root = member_spans(text, opening)
    if "mcpServers" in root:
        opening = root["mcpServers"][1]
    if clients is not None:
        prefix = "export JARVIS_MEMORY_ANTIGRAVITY_PERSONAL_BEARER="
        with clients.open(encoding="utf-8") as source:
            tokens = [line.removeprefix(prefix).rstrip("\n") for line in source if line.startswith(prefix)]
        if len(tokens) != 1 or not re.fullmatch(AGY_BEARER_PATTERN, tokens[0]):
            raise ValueError("agy grant unavailable")
        desired = {
            "disabled": False,
            "headers": {"Authorization": "Bearer " + tokens[0]},
            "serverUrl": url + "/",
        }
        if name not in servers:
            key, value = (name, desired) if "mcpServers" in root else ("mcpServers", {name: desired})
            addition = json.dumps(key) + ":" + json.dumps(value, separators=(",", ":"))
            if servers or ("mcpServers" not in root and document):
                addition += ","
            text = text[:opening + 1] + addition + text[opening + 1:]
        elif servers[name] != desired:
            _, start, end = member_spans(text, opening)[name]
            text = text[:start] + json.dumps(desired, separators=(",", ":")) + text[end:]
    else:
        entries = member_spans(text, opening)
        start, _, end = entries[name]
        following = text[end:].lstrip()
        if following.startswith(","):
            end = text.index(",", end) + 1
        elif len(entries) > 1:
            start = text.rindex(",", opening, start)
        text = text[:start] + text[end:]
    candidate = output / "antigravity-personal"
    with os.fdopen(os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(text.encode("utf-8"))
    if clients is not None:
        (output / "agy-connected").touch()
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
    mcp_url = collector.service_url + "/v1/mcp"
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
            or profile["url"] != mcp_url
        ):
            raise ValueError("invalid owned native profile mapping")
        if provider == "antigravity":
            agy_connect = profile["connect"]
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        agy_memory(owner_home, output, mcp_url, bundle.with_name("clients.env") if agy_connect else None)
    except (OSError, ValueError):
        (output / "agy-action").touch()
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
