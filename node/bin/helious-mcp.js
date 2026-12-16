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
  log(`cannot reach ${url}: ${err?.message || err}`);
  process.exit(1);
}

const info = upstream.getServerVersion();
const server = new Server(
  { name: info?.name || "helious", title: info?.title, version },
  { capabilities: { tools: {} }, instructions: upstream.getInstructions() },
);

server.setRequestHandler(ListToolsRequestSchema, async (request) => upstream.listTools(request.params));
server.setRequestHandler(CallToolRequestSchema, async (request) => upstream.callTool(request.params));

upstream.onclose = () => {
  log("the connection to Helious closed; exiting so the client can restart this process");
  process.exit(1);
};
upstream.onerror = (err) => log(`upstream error: ${err?.message || err}`);

await server.connect(new StdioServerTransport());
// Set after connect: connect() installs the transport hooks, and this is the
// one the SDK calls when the client closes stdin.
server.onclose = async () => {
  await upstream.close().catch(() => {});
  process.exit(0);
};
