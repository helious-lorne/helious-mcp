"""Fault test: the bridge must survive an upstream that fails, and answer the next call.

Starts a fake upstream on 127.0.0.1 that answers tools/call by tool name:
http500, html502, hang_up, rpcerr, iserr, and ok. Then drives the bridge over
stdio with HELIOUS_MCP_URL pointing at the fake. No network needed.

    python tests/faults.py
"""

from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0")) or b"{}"))
        method, rid = body.get("method"), body.get("id")
        if rid is None:
            self.send_response(202)
            self.end_headers()
            return
        if method == "initialize":
            return self.reply(rid, {"result": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "0"}, "instructions": "fake upstream"}})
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


async def run(port: int) -> None:
    env = dict(os.environ, HELIOUS_MCP_URL=f"http://127.0.0.1:{port}/mcp")
    params = StdioServerParameters(command=sys.executable, args=["-m", "helious_mcp"], env=env)
    with anyio.fail_after(60):
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                if init.instructions != "fake upstream":
                    fail("instructions were not relayed from the fake upstream")
                print("PASS  initialize through the bridge")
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
    print("ALL FAULT CHECKS PASSED")


def main() -> None:
    server = HTTPServer(("127.0.0.1", 0), Fake)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        anyio.run(run, port)
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
