"""Bridge the selected ordinary agy profile's stdio to its declared Jarvis MCP."""

import json
import logging
import os
import re
import sys
from pathlib import Path

import anyio
import httpx2
from jarvis.memory_config import memory_origin
from mcp.client.streamable_http import streamable_http_client
from mcp.server.stdio import stdio_server


async def relay() -> None:
    if len(sys.argv) != 1 or os.environ.get("JARVIS_MEMORY_PROFILE") != "antigravity-personal":
        raise ValueError("profile unavailable")
    bundle = Path(__file__).resolve().parent
    origin = memory_origin(json.loads((bundle / "collector.json").read_bytes())["service_url"])
    key = "export JARVIS_MEMORY_ANTIGRAVITY_PERSONAL_BEARER="
    with (bundle / "clients.env").open() as credentials:
        token = next((line.removeprefix(key).rstrip("\n") for line in credentials if line.startswith(key)), "")
    if not re.fullmatch(r"jmem_[0-9a-f]{64}", token):
        raise ValueError("grant unavailable")

    async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}, trust_env=False,
                                  timeout=httpx2.Timeout(30, read=300)) as client:
        async with stdio_server() as (incoming, outgoing), streamable_http_client(
            origin + "/v1/mcp", http_client=client
        ) as (replies, requests):
            async with incoming, outgoing, anyio.create_task_group() as group:
                async def forward(source, target):
                    async for message in source:
                        if isinstance(message, Exception):
                            raise message
                        await target.send(message)
                    group.cancel_scope.cancel()

                group.start_soon(forward, incoming, requests)
                group.start_soon(forward, replies, outgoing)


if __name__ == "__main__":
    # Transport errors may contain inputs. Stderr is visible in the native client.
    logging.disable(logging.CRITICAL)
    try:
        anyio.run(relay)
    except Exception:
        sys.exit("the selected Jarvis memory connection is unavailable")
