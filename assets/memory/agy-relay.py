"""Bridge the selected ordinary agy profile's stdio to its declared Jarvis MCP."""

import asyncio
import fcntl
import json
import logging
import os
import re
import sys
from pathlib import Path

# The installer prunes unused immutable releases. Keep this interpreter's
# packages available for lazy imports until this process exits.
if __name__ == "__main__":
    try:
        release_fd = os.open(sys.prefix, os.O_RDONLY | os.O_DIRECTORY)
        fcntl.flock(release_fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except OSError:
        sys.exit("the selected Jarvis memory release is unavailable")

import anyio
import httpx2
from jarvis.memory_config import memory_origin
from mcp.client.stdio import PROCESS_TERMINATION_TIMEOUT
from mcp.client.streamable_http import streamable_http_client
from mcp.server.stdio import stdio_server
from mcp.shared.inbound import (
    MCP_METHOD_HEADER,
    MCP_NAME_HEADER,
    MCP_PROTOCOL_VERSION_HEADER,
    NAME_BEARING_METHODS,
    encode_header_value,
)
from mcp.shared.message import ClientMessageMetadata, SessionMessage
from mcp_types import (
    ErrorData, INTERNAL_ERROR, INVALID_PARAMS, JSONRPCError, JSONRPCRequest,
    JSONRPCResponse, PARSE_ERROR, PROTOCOL_VERSION_META_KEY,
)
from universal_memory.policy import BODY_BYTES


class MemoryHTTPClient(httpx2.AsyncClient):
    async def send(self, request, **options):
        # The memory service answers with JSON. A broken response belongs to this
        # request, including a failure after its headers arrived. Never replay a note.
        try:
            response = await super().send(request, **options)
            if response.headers.get("content-type", "").startswith("application/json"):
                try:
                    await response.aread()
                finally:
                    await response.aclose()
            return response
        except httpx2.RequestError:
            # The MCP transport turns a failed HTTP status into the matching RPC error.
            return httpx2.Response(503, request=request)


def error_reply(request_id, code, text):
    return SessionMessage(JSONRPCError(jsonrpc="2.0", id=request_id, error=ErrorData(code=code, message=text)))


def header_token(value):
    return isinstance(value, str) and re.fullmatch(r"[!-~]+", value) is not None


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

    # The default stdio reader uses a blocking thread. A POSIX pipe reader also
    # releases an idle relay on SIGINT while the native client still holds stdin.
    reader = asyncio.StreamReader(limit=BODY_BYTES)
    pipe, _ = await asyncio.get_running_loop().connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer,
    )
    async def lines():
        # The pinned MCP stdio reader consumes an async iterator of UTF-8 text.
        async for line in reader:
            try:
                yield line.decode("utf-8")
            except UnicodeDecodeError:
                yield ""  # The stdio parser reports a single malformed frame.

    undelivered = False
    try:
        async with (
            MemoryHTTPClient(
                headers={"Authorization": "Bearer " + token},
                trust_env=False,
                timeout=httpx2.Timeout(10, read=300),
            ) as client,
            stdio_server(stdin=lines()) as (incoming, outgoing),
            streamable_http_client(origin + "/v1/mcp/", http_client=client) as (replies, requests),
            incoming, outgoing, anyio.create_task_group() as group,
        ):
            initializing = None
            negotiated = None
            pending = set()
            input_closed = False
            drained = anyio.Event()

            async def from_native():
                nonlocal initializing, negotiated, input_closed, undelivered
                async for frame in incoming:
                    if isinstance(frame, Exception):
                        await outgoing.send(error_reply(None, PARSE_ERROR, "invalid native MCP frame"))
                        continue
                    msg = frame.message
                    headers = {}
                    if isinstance(msg, JSONRPCRequest) and msg.method == "initialize":
                        initializing, negotiated = msg.id, None
                    elif isinstance(msg, JSONRPCRequest):
                        # Modern stdio requests carry their version in the request.
                        # Legacy clients rely on the version returned by initialize.
                        params = msg.params or {}
                        meta = params.get("_meta")
                        version = meta.get(PROTOCOL_VERSION_META_KEY) if isinstance(meta, dict) else None
                        if isinstance(meta, dict) and PROTOCOL_VERSION_META_KEY in meta:
                            if not header_token(version) or not header_token(msg.method):
                                await outgoing.send(error_reply(msg.id, INVALID_PARAMS, "invalid MCP routing metadata"))
                                continue
                            headers[MCP_PROTOCOL_VERSION_HEADER] = version
                            headers[MCP_METHOD_HEADER] = msg.method
                            name = params.get(NAME_BEARING_METHODS.get(msg.method))
                            if isinstance(name, str):
                                headers[MCP_NAME_HEADER] = encode_header_value(name)
                    if negotiated is not None:
                        headers.setdefault(MCP_PROTOCOL_VERSION_HEADER, negotiated)
                    if isinstance(msg, JSONRPCRequest):
                        pending.add(msg.id)
                    frame.metadata = ClientMessageMetadata(headers=headers)
                    await requests.send(frame)
                input_closed = True
                if pending:
                    # A pipe can close its input while still reading the last reply.
                    with anyio.move_on_after(PROCESS_TERMINATION_TIMEOUT):
                        await drained.wait()
                    undelivered = bool(pending)
                group.cancel_scope.cancel()

            async def to_native():
                nonlocal initializing, negotiated
                async for frame in replies:
                    if isinstance(frame, Exception):
                        raise frame
                    msg = frame.message
                    if isinstance(msg, JSONRPCResponse) and msg.id == initializing:
                        initializing = None
                        negotiated = msg.result.get("protocolVersion")
                        if not header_token(negotiated):
                            negotiated = None
                            frame = error_reply(msg.id, INTERNAL_ERROR, "invalid negotiated MCP protocol version")
                    await outgoing.send(frame)
                    if isinstance(msg, (JSONRPCResponse, JSONRPCError)):
                        pending.discard(msg.id)
                        if input_closed and not pending:
                            drained.set()
                group.cancel_scope.cancel()

            group.start_soon(from_native)
            group.start_soon(to_native)
    finally:
        pipe.close()
    if undelivered:
        raise RuntimeError("native MCP input closed with undelivered replies")


if __name__ == "__main__":
    # Transport errors may contain inputs. Stderr is visible in the native client.
    logging.disable(logging.CRITICAL)
    try:
        anyio.run(relay)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception:
        sys.exit("the selected Jarvis memory connection is unavailable")
