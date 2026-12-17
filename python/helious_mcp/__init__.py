"""Helious MCP server over stdio.

A thin bridge: this process speaks MCP on stdin/stdout, the way every desktop
client and agent framework can spawn, and forwards each call to the hosted
Helious server at https://api.helious.io/mcp. There is no data or logic here;
the hosted server is the product.

The hosted server is stateless and answers every JSON-RPC request in one
HTTP POST, so the bridge makes one POST per call with httpx. An HTTP failure
upstream (a 5xx during a deploy, a revoked key, a dropped connection) becomes
an error answer to that one call; the bridge keeps running and the next call
goes through again.

Environment:
  HELIOUS_API_KEY   optional. Your key from https://helious.io/pricing.
                    Without it the server answers on the keyless allowance.
  HELIOUS_MCP_URL   optional. Another endpoint, for testing.
"""

from __future__ import annotations

import json
import os
import sys
from importlib.metadata import PackageNotFoundError, version as _dist_version
from typing import Any

import anyio
import httpx
import mcp.types as types
from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.lowlevel.server import InitializationOptions
from mcp.server.stdio import stdio_server
from mcp.shared.exceptions import McpError

DEFAULT_URL = "https://api.helious.io/mcp"
PROTOCOL_VERSION = "2025-06-18"
TIMEOUT = httpx.Timeout(30.0, read=120.0)

try:
    __version__ = _dist_version("helious-mcp")
except PackageNotFoundError:  # running from a checkout
    __version__ = "0.0.0"


def _log(message: str) -> None:
    # stdout is the protocol channel; everything human goes to stderr.
    print(f"helious-mcp: {message}", file=sys.stderr, flush=True)


class Upstream:
    """One POST per JSON-RPC request to the hosted server."""

    def __init__(self, url: str, key: str | None) -> None:
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
            "User-Agent": f"helious-mcp/{__version__} (python {sys.version_info.major}.{sys.version_info.minor})",
        }
        if key:
            headers["Authorization"] = f"Bearer {key}"
        self._url = url
        self._client = httpx.AsyncClient(headers=headers, timeout=TIMEOUT)
        self._session_id: str | None = None
        self._next_id = 0

    async def aclose(self) -> None:
        await self._client.aclose()

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        """Send one notification; the server answers 202 and nothing is awaited."""
        headers = {"mcp-session-id": self._session_id} if self._session_id else {}
        try:
            await self._client.post(self._url, json={"jsonrpc": "2.0", "method": method, "params": params or {}}, headers=headers)
        except httpx.HTTPError as exc:
            _log(f"notification {method} not delivered: {type(exc).__name__}")

    async def rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send one request and return its JSON-RPC envelope. Raises McpError on transport or HTTP failure."""
        self._next_id += 1
        req = {"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params or {}}
        headers = {"mcp-session-id": self._session_id} if self._session_id else {}
        try:
            resp = await self._client.post(self._url, json=req, headers=headers)
        except httpx.HTTPError as exc:
            raise McpError(types.ErrorData(code=types.INTERNAL_ERROR, message=f"Helious unreachable: {type(exc).__name__}: {exc}")) from exc
        sid = resp.headers.get("mcp-session-id")
        if sid:
            self._session_id = sid
        if resp.status_code == 404:
            self._session_id = None
        if resp.status_code >= 400:
            detail = resp.text[:300].strip() or resp.reason_phrase
            raise McpError(types.ErrorData(code=types.INTERNAL_ERROR, message=f"Helious answered HTTP {resp.status_code}: {detail}"))
        ctype = resp.headers.get("content-type", "")
        try:
            if ctype.startswith("text/event-stream"):
                envelope = _last_data_event(resp.text, req["id"])
            else:
                envelope = resp.json()
        except ValueError as exc:
            raise McpError(types.ErrorData(code=types.INTERNAL_ERROR, message=f"Helious sent a body the bridge could not read: {exc}")) from exc
        if not isinstance(envelope, dict):
            raise McpError(types.ErrorData(code=types.INTERNAL_ERROR, message="Helious sent an answer that is not a JSON-RPC object"))
        return envelope


def _last_data_event(text: str, want_id: int) -> dict[str, Any]:
    """The JSON-RPC response for want_id out of a server-sent-events body."""
    found: dict[str, Any] | None = None
    for line in text.splitlines():
        if not line.startswith("data:"):
            continue
        try:
            msg = json.loads(line[5:].strip())
        except ValueError:
            continue
        if isinstance(msg, dict) and msg.get("id") == want_id:
            found = msg
    if found is None:
        raise ValueError("no response for the request id in the event stream")
    return found


def _result_or_raise(envelope: dict[str, Any]) -> Any:
    if "error" in envelope and envelope["error"] is not None:
        err = envelope["error"]
        code = err.get("code", types.INTERNAL_ERROR) if isinstance(err, dict) else types.INTERNAL_ERROR
        message = err.get("message", "error") if isinstance(err, dict) else str(err)
        raise McpError(types.ErrorData(code=code, message=message, data=err.get("data") if isinstance(err, dict) else None))
    return envelope.get("result")


def placeholder_key(value: str | None) -> bool:
    """True for a key that is neither a Helious key (hel_...) nor a sign-in
    token (three dot-separated parts): a placeholder left in a config, like the
    README's YOUR_KEY. The server ignores a bearer value it does not recognise
    and answers on the keyless tier, so a forgotten placeholder used to look
    like a working setup with a key (install test, 2026-12-16)."""
    return bool(value) and not value.startswith("hel_") and len(value.split(".")) != 3


async def _serve() -> None:
    url = os.environ.get("HELIOUS_MCP_URL") or DEFAULT_URL
    key = (os.environ.get("HELIOUS_API_KEY") or "").strip() or None
    if placeholder_key(key):
        _log("HELIOUS_API_KEY is set but is not a Helious key (a key starts hel_, without the word Bearer). "
             "Put your key from https://helious.io in it, or remove it to start without one.")
        sys.exit(1)
    upstream = Upstream(url, key)
    try:
        init = _result_or_raise(await upstream.rpc("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "helious-mcp-stdio", "version": __version__},
        }))
    except McpError as exc:
        await upstream.aclose()
        _log(f"cannot start: {exc.error.message}")
        sys.exit(1)

    await upstream.notify("notifications/initialized")
    info = (init or {}).get("serverInfo") or {}
    name = info.get("name") or "helious"
    instructions = (init or {}).get("instructions")
    server: Server = Server(name, version=__version__, instructions=instructions)

    @server.list_tools()
    async def _list_tools(request: types.ListToolsRequest) -> types.ListToolsResult:
        # The SDK passes the request (or None on a tool-cache miss); the cursor goes upstream.
        params: dict[str, Any] = {}
        if request is not None and request.params is not None and request.params.cursor:
            params["cursor"] = request.params.cursor
        result = _result_or_raise(await upstream.rpc("tools/list", params))
        return types.ListToolsResult.model_validate(result or {"tools": []})

    @server.call_tool(validate_input=False)
    async def _call_tool(tool: str, arguments: dict | None) -> types.CallToolResult:
        try:
            result = _result_or_raise(await upstream.rpc("tools/call", {"name": tool, "arguments": arguments or {}}))
        except McpError as exc:
            # The hosted server's own errors and any HTTP failure come back as an error result for
            # this one call; the bridge stays up for the next one.
            return types.CallToolResult(content=[types.TextContent(type="text", text=exc.error.message)], isError=True)
        if not isinstance(result, dict):
            return types.CallToolResult(content=[types.TextContent(type="text", text="Helious sent an empty answer")], isError=True)
        return types.CallToolResult.model_validate(result)

    options = InitializationOptions(
        server_name=name,
        server_version=__version__,
        capabilities=server.get_capabilities(notification_options=NotificationOptions(), experimental_capabilities={}),
        instructions=instructions,
    )
    try:
        async with stdio_server() as (stdin, stdout):
            await server.run(stdin, stdout, options)
    finally:
        await upstream.aclose()


def main() -> None:
    try:
        anyio.run(_serve)
    except KeyboardInterrupt:
        pass
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - the last line a user sees must name the cause
        leaf: BaseException = exc
        while getattr(leaf, "exceptions", None):  # exception groups, on any Python version
            leaf = leaf.exceptions[0]  # type: ignore[attr-defined]
        _log(f"stopped: {type(leaf).__name__}: {leaf}")
        sys.exit(1)


if __name__ == "__main__":
    main()
