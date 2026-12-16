#!/usr/bin/env node
// Helious MCP server over stdio.
//
// A thin bridge: this process speaks MCP on stdin/stdout, the way every
// desktop client and agent framework can spawn, and forwards each call to the
// hosted Helious server at https://api.helious.io/mcp over streamable HTTP.
// There is no data or logic here; the hosted server is the product.
//
// Environment:
//   HELIOUS_API_KEY   optional. Your key from https://helious.io/pricing.
//                     Without it the server answers on the keyless allowance.
//   HELIOUS_MCP_URL   optional. Another endpoint, for testing.

import { createRequire } from "node:module";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";

const { version } = createRequire(import.meta.url)("../package.json");
const url = process.env.HELIOUS_MCP_URL || "https://api.helious.io/mcp";
const key = process.env.HELIOUS_API_KEY;
// Ask-style tools answer after a model finishes, so the upstream wait is generous.
const UPSTREAM_TIMEOUT_MS = 120_000;

const headers = { "User-Agent": `helious-mcp/${version} (node ${process.version})` };
if (key) headers.Authorization = `Bearer ${key}`;

function log(message) {
  // stdout is the protocol channel; everything human goes to stderr.
  process.stderr.write(`helious-mcp: ${message}\n`);
}

const upstream = new Client({ name: "helious-mcp-stdio", version }, { capabilities: {} });

try {
  await upstream.connect(new StreamableHTTPClientTransport(new URL(url), { requestInit: { headers } }));
} catch (err) {
  log(`cannot start against ${url}: ${err?.message || err}`);
  process.exit(1);
}

const info = upstream.getServerVersion();
const server = new Server(
  { name: info?.name || "helious", title: info?.title, version },
  { capabilities: { tools: {} }, instructions: upstream.getInstructions() },
);

// Each request is forwarded with the client's own cancellation signal and a
// long timeout. An upstream HTTP failure rejects this one request; the
// upstream client stays connected for the next.
server.setRequestHandler(ListToolsRequestSchema, async (request, extra) =>
  upstream.listTools(request.params, { signal: extra.signal, timeout: UPSTREAM_TIMEOUT_MS }),
);
server.setRequestHandler(CallToolRequestSchema, async (request, extra) =>
  upstream.callTool(request.params, undefined, { signal: extra.signal, timeout: UPSTREAM_TIMEOUT_MS }),
);

upstream.onerror = (err) => log(`upstream error: ${err?.message || err}`);

await server.connect(new StdioServerTransport());
// When the client closes stdin the transport stops reading and the process
// exits on its own once nothing is left to do; no hook is needed.
