"""Smoke test: start the bridge as a subprocess, speak MCP to it over stdio,
expect the Helious tool list and one real answer. Needs network access to
api.helious.io. Run with:  python tests/smoke.py
"""

from __future__ import annotations

import sys

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


def fail(message: str) -> None:
    print(f"FAIL  {message}")
    sys.exit(1)


async def run() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "helious_mcp"])
    with anyio.fail_after(90):
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                if not init.instructions:
                    fail("initialize carried no instructions from Helious")
                if not init.serverInfo.title:
                    fail("serverInfo carries no title from Helious")
                print(f"PASS  initialize: {init.serverInfo.name} {init.serverInfo.version} ({init.serverInfo.title})")

                tools = (await session.list_tools()).tools
                if len(tools) < 20:
                    fail(f"tools/list returned {len(tools)} tools")
                names = {t.name for t in tools}
                for must in ("get_auctions", "get_economic_calendar", "get_treasury_curve"):
                    if must not in names:
                        fail(f"tools/list is missing {must}")
                print(f"PASS  tools/list: {len(tools)} tools")

                result = await session.call_tool("get_auctions", {"tenor": "10y"})
                text = next((c.text for c in result.content if c.type == "text"), "")
                if result.isError or not text:
                    fail(f"tools/call get_auctions: {result!r}"[:300])
                if "helious" not in text.lower():
                    fail(f"tools/call answer does not name Helious: {text[:160]}")
                print(f"PASS  tools/call get_auctions: {text.splitlines()[0][:110]}")

                bad = await session.call_tool("no_such_tool", {})
                if not bad.isError:
                    fail("an unknown tool did not produce an error")
                print("PASS  unknown tool is reported as an error")

    # A placeholder key is refused at startup, before any call: the server would
    # ignore it and answer keyless, which looked like a working setup.
    import os
    import subprocess

    for placeholder in ("YOUR_KEY", "hel_..."):
        env = {**os.environ, "HELIOUS_API_KEY": placeholder}
        try:
            p = subprocess.run([sys.executable, "-m", "helious_mcp"], input=b"", env=env,
                               capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            fail(f"HELIOUS_API_KEY={placeholder}: the bridge did not exit within 60 s")
        err = p.stderr.decode("utf-8", "replace")
        if placeholder == "YOUR_KEY":
            if p.returncode != 1 or "not a Helious key" not in err:
                fail(f"HELIOUS_API_KEY=YOUR_KEY: exit {p.returncode}, stderr {err[:200]}")
            print("PASS  a placeholder key is refused at startup")
        else:
            # hel_-shaped, so it reaches the server, which refuses it as an unknown key.
            if p.returncode != 1 or "not a Helious key" in err:
                fail(f"HELIOUS_API_KEY=hel_...: exit {p.returncode}, stderr {err[:200]}")
            print("PASS  an unknown hel_ key is refused by the server at startup")

    print("ALL SMOKE CHECKS PASSED")


if __name__ == "__main__":
    anyio.run(run)
