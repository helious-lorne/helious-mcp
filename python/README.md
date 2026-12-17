# helious-mcp

<!-- mcp-name: io.helious/market-intelligence -->

**The Helious MCP server as a local command.** US Treasury auction results with the tail, economic releases scored against forecast, the yield curve and its regime, the economic calendar, Fed rate odds and the Helious news wire, for any MCP client that starts servers as a process.

```
uvx helious-mcp
```

or `pip install helious-mcp` and run `helious-mcp`.

This package is a bridge. It speaks MCP on stdin and stdout and forwards every call to the hosted server at `https://api.helious.io/mcp`. There is no data in the package; the hosted server is the product, and the tools are the same ones you get by pointing a client at the URL directly.

Use the URL when your client supports remote servers (Claude, ChatGPT, Cursor, VS Code and most others do). Use this package when it does not, or when you want the server inside a Python agent, a notebook, a CI job or a framework that spawns a process.

## Configure

Claude Desktop (`claude_desktop_config.json`), Cursor, Windsurf, Cline and most clients take the same shape:

```json
{
  "mcpServers": {
    "helious": {
      "command": "uvx",
      "args": ["helious-mcp"],
      "env": { "HELIOUS_API_KEY": "YOUR_KEY" }
    }
  }
}
```

Leave out `env` to start without a key. The keyless allowance is enough to see what the tools return; a key from [helious.io/pricing](https://helious.io/pricing) lifts the limits and serves live data on paid plans.

Claude Code:

```
claude mcp add helious -e HELIOUS_API_KEY=YOUR_KEY -- uvx helious-mcp
```

The bridge makes one HTTP request per call. A failure upstream (a 5xx during a deploy, a revoked key, a dropped connection) becomes an error answer to that one call and the next call goes through again. Replace `YOUR_KEY` or drop the `env` line. The bridge refuses to start with a literal `YOUR_KEY`, or any other value that is neither a Helious key (it starts `hel_`) nor a sign-in token, and says why on stderr; a revoked or mistyped `hel_` key is refused by the server at startup in the same way.

## From Python

The package is a command, not a client library. To call the tools from your own code, use the MCP client in the `mcp` package against `https://api.helious.io/mcp`, or the REST API documented at [helious.io/developers](https://helious.io/developers/).

## Environment

| Variable | Meaning |
|---|---|
| `HELIOUS_API_KEY` | Optional. Your Helious key. Sent as a bearer token. |
| `HELIOUS_MCP_URL` | Optional. Another endpoint, for testing. Defaults to `https://api.helious.io/mcp`. |

## Links

- Tool reference: [helious.io/developers/mcp-server](https://helious.io/developers/mcp-server/)
- Client configs for the remote URL: [github.com/heliousio/helious-mcp](https://github.com/heliousio/helious-mcp)
- Skills on reading the data: [github.com/heliousio/skills](https://github.com/heliousio/skills)
- MCP Registry name: `io.helious/market-intelligence`

## Licence

MIT for this package. Data served by Helious is covered by the [Helious terms](https://helious.io/terms.html). Helious is operated by TradeIQ Ltd, Glasgow, UK.
