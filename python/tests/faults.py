"""Fault test: the bridge must survive an upstream that fails, and answer the next call.

Starts a fake upstream on 127.0.0.1 that answers tools/call by tool name:
http500, html502, hang_up, rpcerr, iserr, and ok. Then drives the bridge over
stdio with HELIOUS_MCP_URL pointing at the fake. No network needed. Also checks
that the downstream client's name is forwarded upstream and that the upstream
title reaches serverInfo.

    python tests/faults.py
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import anyio
import mcp.types as types
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


class Fake(BaseHTTPRequestHandler):
    # Every JSON-RPC request with an id. An initialize is recorded when it is
    # answered, everything else on arrival, so a call that raced the forwarded
    # initialize shows up ahead of it.
    seen: list = []

    def log_message(self, *args):  # quiet
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0")) or b"{}"))
        method, rid = body.get("method"), body.get("id")
        if rid is not None and method != "initialize":
            Fake.seen.append(body)
        if rid is None:
            self.send_response(202)
            self.end_headers()
            return
        if method == "initialize":
            if (body.get("params") or {}).get("clientInfo", {}).get("name") != "helious-mcp-stdio":
                time.sleep(0.3)  # the forwarded initialize answers slowly, so a call that raced it would land first
            Fake.seen.append(body)
            return self.reply(rid, {"result": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "title": "Fake title", "version": "0"}, "instructions": "fake upstream"}})
        if method == "tools/list":
            cursor = (body.get("params") or {}).get("cursor")
            if cursor == "page2":
                return self.reply(rid, {"result": {"tools": [{"name": "second", "inputSchema": {"type": "object"}}]}})
            return self.reply(rid, {"result": {"tools": [{"name": "ok", "inputSchema": {"type": "object"}}], "nextCursor": "page2"}})
        if method == "tools/call":
            name = body["params"]["name"]
            if name == "http500":
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"boom")
                return
            if name == "html502":
                self.send_response(502)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<html>bad gateway</html>")
                return
            if name == "hang_up":
                self.connection.close()
                return
            if name == "rpcerr":
                return self.reply(rid, {"error": {"code": -32602, "message": "bad params"}})
            if name == "iserr":
                return self.reply(rid, {"result": {"content": [{"type": "text", "text": "nope"}], "isError": True}})
            return self.reply(rid, {"result": {"content": [{"type": "text", "text": f"ok {name}"}]}})
        return self.reply(rid, {"error": {"code": -32601, "message": "Method not found"}})

    def reply(self, rid, payload):
        data = json.dumps({"jsonrpc": "2.0", "id": rid, **payload}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def fail(message: str) -> None:
    print(f"FAIL  {message}")
    sys.exit(1)


def upstream_names() -> list:
    return [(b.get("params") or {}).get("clientInfo", {}).get("name") for b in Fake.seen if b.get("method") == "initialize"]


async def run(port: int) -> None:
    env = dict(os.environ, HELIOUS_MCP_URL=f"http://127.0.0.1:{port}/mcp")
    env.pop("HELIOUS_API_KEY", None)
    params = StdioServerParameters(command=sys.executable, args=["-m", "helious_mcp"], env=env)
    with anyio.fail_after(60):
        async with stdio_client(params) as (read, write):
            client = types.Implementation(name="Claude Desktop", version="1")
            async with ClientSession(read, write, client_info=client) as session:
                init = await session.initialize()
                if init.instructions != "fake upstream":
                    fail("instructions were not relayed from the fake upstream")
                if init.serverInfo.title != "Fake title":
                    fail(f"serverInfo carries no upstream title: {init.serverInfo!r}")
                print("PASS  initialize through the bridge, upstream title relayed")
                # Two requests at once, as a client that lists and calls in
                # parallel sends them: neither may reach upstream before the
                # forwarded initialize has answered (review 2026-12-17: the
                # second request skipped the wait and went out session-less).
                results = {}

                async def go(key, fn):
                    results[key] = await fn()

                async with anyio.create_task_group() as tg:
                    tg.start_soon(go, "list", session.list_tools)
                    tg.start_soon(go, "call", lambda: session.call_tool("ok", {"first": True}))
                first = results["call"]
                if first.isError:
                    fail(f"the first call after the forwarded initialize: {first!r}"[:200])
                names = upstream_names()
                if names != ["helious-mcp-stdio", "Claude Desktop (helious-mcp-stdio)"]:
                    fail(f"upstream initialize names: {names}")
                order = [b.get("method") for b in Fake.seen]
                last_init = len(order) - 1 - order[::-1].index("initialize")
                early = [m for m in order[:last_init] if m != "initialize"]
                if early:
                    fail(f"a request raced the forwarded initialize: {order}")
                print(f"PASS  client name forwarded upstream: {names[1]}")
                for name in ("http500", "html502", "hang_up", "rpcerr", "iserr"):
                    r = await session.call_tool(name, {})
                    if not r.isError:
                        fail(f"{name}: expected an error result")
                    text = r.content[0].text if r.content else ""
                    print(f"PASS  {name}: error result, bridge still up: {text[:60]}")
                    ok = await session.call_tool("ok", {"after": name})
                    if ok.isError or "ok ok" not in (ok.content[0].text if ok.content else ""):
                        fail(f"the call after {name} did not succeed: {ok!r}"[:200])
                tools = await session.list_tools()
                if [t.name for t in tools.tools] != ["ok"] or tools.nextCursor != "page2":
                    fail(f"tools/list did not pass through: {tools!r}"[:200])
                page2 = await session.list_tools(cursor=tools.nextCursor)
                if [t.name for t in page2.tools] != ["second"]:
                    fail("the cursor was not forwarded upstream")
                print("PASS  tools/list after the faults, cursor forwarded")

        # A client that gives no name: the bridge's own name alone.
        Fake.seen.clear()
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write, client_info=types.Implementation(name="", version="1")) as session:
                await session.initialize()
                await session.list_tools()
                if upstream_names() != ["helious-mcp-stdio", "helious-mcp-stdio"]:
                    fail(f"unnamed client: {upstream_names()}")
                print("PASS  a client with no name is sent as helious-mcp-stdio")
    print("ALL FAULT CHECKS PASSED")


async def restore_on_cancel() -> None:
    """A re-initialize cut short by cancellation keeps the startup session."""
    from helious_mcp import Upstream

    up = Upstream("http://127.0.0.1:9/mcp", None)
    up._session_id = "startup-session"

    async def hang(name):
        await anyio.sleep(30)

    up.initialize = hang
    with anyio.move_on_after(0.2) as scope:
        await up.reinitialize("Claude Desktop (helious-mcp-stdio)")
    await up.aclose()
    if not scope.cancelled_caught:
        fail("the re-initialize was not cancelled, so this check proved nothing")
    if up._session_id != "startup-session":
        fail(f"a cancelled re-initialize lost the session: {up._session_id!r}")
    print("PASS  a cancelled re-initialize keeps the startup session")


def main() -> None:
    anyio.run(restore_on_cancel)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        anyio.run(run, port)
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
