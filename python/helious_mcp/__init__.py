"""Helious MCP server over stdio.

A thin bridge: this process speaks MCP on stdin/stdout, the way every desktop
client and agent framework can spawn, and forwards each call to the hosted
Helious server at https://api.helious.io/mcp over streamable HTTP. There is no
data or logic here; the hosted server is the product.

Environment:
  HELIOUS_API_KEY   optional. Your key from https://helious.io/pricing.
                    Without it the server answers on the keyless allowance.
  HELIOUS_MCP_URL   optional. Another endpoint, for testing.
"""

from __future__ import annotations

import os
import sys
from importlib.metadata import PackageNotFoundError, version as _dist_version

import anyio
import mcp.types as types
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.lowlevel.server import InitializationOptions
from mcp.server.stdio import stdio_server

DEFAULT_URL = "https://api.helious.io/mcp"

try:
    __version__ = _dist_version("helious-mcp")
except PackageNotFoundError:  # running from a checkout
    __version__ = "0.0.0"


def _log(message: str) -> None:
    # stdout is the protocol channel; everything human goes to stderr.
    print(f"helious-mcp: {message}", file=sys.stderr, flush=True)


async def _serve() -> None:
    url = os.environ.get("HELIOUS_MCP_URL", DEFAULT_URL)
    key = os.environ.get("HELIOUS_API_KEY")
    headers = {"User-Agent": f"helious-mcp/{__version__} (python {sys.version_info.major}.{sys.version_info.minor})"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    async with streamablehttp_client(url, headers=headers) as (read, write, _session_id):
        client_info = types.Implementation(name="helious-mcp-stdio", version=__version__)
        async with ClientSession(read, write, client_info=client_info) as upstream:
            init = await upstream.initialize()
            name = init.serverInfo.name or "helious"
            server: Server = Server(name, version=__version__, instructions=init.instructions)

            @server.list_tools()
            async def _list_tools() -> list[types.Tool]:
                result = await upstream.list_tools()
                return result.tools

            @server.call_tool(validate_input=False)
            async def _call_tool(tool: str, arguments: dict | None) -> types.CallToolResult:
                # The hosted server validates the arguments and reports its own
                # errors; pass its result through untouched, isError included.
                return await upstream.call_tool(tool, arguments or {})

            options = InitializationOptions(
                server_name=name,
                server_version=__version__,
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(), experimental_capabilities={}
                ),
                instructions=init.instructions,
            )
            async with stdio_server() as (stdin, stdout):
                await server.run(stdin, stdout, options)


def main() -> None:
    try:
        anyio.run(_serve)
    except KeyboardInterrupt:
        pass
    except Exception as exc:  # a dead upstream, a bad URL, no network
        _log(f"stopped: {type(exc).__name__}: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
