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
import { CallToolRequestSchema, ErrorCode, ListToolsRequestSchema, McpError } from "@modelcontextprotocol/sdk/types.js";

const { version } = createRequire(import.meta.url)("../package.json");
const url = process.env.HELIOUS_MCP_URL || "https://api.helious.io/mcp";
const key = (process.env.HELIOUS_API_KEY || "").trim() || undefined;
// Ask-style tools answer after a model finishes, so the upstream wait is generous.
const UPSTREAM_TIMEOUT_MS = 120_000;

const headers = { "User-Agent": `helious-mcp/${version} (node ${process.version})` };
if (key) headers.Authorization = `Bearer ${key}`;

function log(message) {
  // stdout is the protocol channel; everything human goes to stderr.
  process.stderr.write(`helious-mcp: ${message}\n`);
}

// A Helious key starts hel_ and a sign-in token is three dot-separated parts.
// Anything else is a placeholder left in a config, like the README's YOUR_KEY.
// The server ignores a bearer value it does not recognise and answers on the
// keyless tier, so a forgotten placeholder used to look like a working setup
// with a key (install test, 2026-12-16). Refuse it here, before any call.
function placeholderKey(value) {
  return Boolean(value) && !value.startsWith("hel_") && value.split(".").length !== 3;
}

if (placeholderKey(key)) {
  log("HELIOUS_API_KEY is set but is not a Helious key (a key starts hel_, without the word Bearer). " +
      "Put your key from https://helious.io in it, or remove it to start without one.");
  process.exit(1);
}

const BRIDGE_NAME = "helious-mcp-stdio";

// The name the bridge introduces itself with upstream. The server tags its
// links with the client's name, cut to 32 characters, so the downstream
// client (Claude Desktop, Cursor) goes first and the bridge after it.
function forwardedName(downstream) {
  const name = typeof downstream === "string" ? downstream.trim() : "";
  return name ? `${name} (${BRIDGE_NAME})` : BRIDGE_NAME;
}

async function connectUpstream(name) {
  const client = new Client({ name, version }, { capabilities: {} });
  client.onerror = (err) => log(`upstream error: ${err?.message || err}`);
  await client.connect(new StreamableHTTPClientTransport(new URL(url), { requestInit: { headers } }));
  return client;
}

// The startup connect is also how a bad key is refused before any call.
let upstream;
try {
  upstream = await connectUpstream(BRIDGE_NAME);
} catch (err) {
  log(`cannot start against ${url}: ${err?.message || err}`);
  process.exit(1);
}

const info = upstream.getServerVersion();
const server = new Server(
  { name: info?.name || "helious", title: info?.title, version },
  { capabilities: { tools: {} }, instructions: upstream.getInstructions() },
);

// Once the downstream client has initialized, the bridge initializes upstream
// again under the forwarded name, on a fresh client (the hosted server is
// stateless). Every request waits for that swap, so none races it. If the
// second connect fails, the startup client carries on under the bridge's own
// name and the session keeps working.
let swap = null;
function ready() {
  if (swap) return swap;
  const downstream = server.getClientVersion();
  if (!downstream) return Promise.resolve(upstream); // not initialized yet
  const startup = upstream;
  swap = connectUpstream(forwardedName(downstream.name)).then(
    (client) => {
      upstream = client;
      startup.close().catch(() => {});
      return client;
    },
    (err) => {
      log(`kept the startup connection; the client name was not forwarded: ${err?.message || err}`);
      return startup;
    },
  );
  return swap;
}
server.oninitialized = () => { ready(); };

// The wording the Python bridge uses for the same failure, so both bridges
// answer a failed call the same way.
function errorText(err) {
  if (err instanceof McpError) {
    if (err.code === ErrorCode.RequestTimeout) {
      return `Helious unreachable: RequestTimeout: ${err.message.replace(/^MCP error -?\d+: /, "")}`;
    }
    // The hosted server's own JSON-RPC error, without the SDK's "MCP error <code>: " prefix.
    return err.message.replace(/^MCP error -?\d+: /, "");
  }
  if (Number.isInteger(err?.code) && err.code >= 400 && /^Streamable HTTP error: /.test(err.message || "")) {
    const detail = err.message.replace(/^Streamable HTTP error: (Error POSTing to endpoint: )?/, "").slice(0, 300).trim();
    return `Helious answered HTTP ${err.code}: ${detail}`;
  }
  if (err instanceof TypeError && err.cause) {
    // fetch() failed before any answer: refused, reset, DNS, TLS.
    const cause = err.cause;
    const kind = cause.code || cause.name || "Error";
    const why = cause.message || (cause.errors || []).map((e) => e.message).join("; ") || err.message;
    return `Helious unreachable: ${kind}: ${why}`;
  }
  return `Helious unreachable: ${err?.name || "Error"}: ${err?.message || err}`;
}

// Each request is forwarded with the client's own cancellation signal and a
// long timeout. An upstream failure becomes an error result for this one tool
// call (as in the Python bridge); the bridge stays up for the next. A call the
// client cancelled is rethrown, not turned into a result: the SDK sends no
// answer for a cancelled request either way, and a rethrow keeps that plain.
server.setRequestHandler(ListToolsRequestSchema, async (request, extra) =>
  (await ready()).listTools(request.params, { signal: extra.signal, timeout: UPSTREAM_TIMEOUT_MS }),
);
server.setRequestHandler(CallToolRequestSchema, async (request, extra) => {
  const client = await ready();
  try {
    return await client.callTool(request.params, undefined, { signal: extra.signal, timeout: UPSTREAM_TIMEOUT_MS });
  } catch (err) {
    if (extra.signal.aborted) throw err;
    return { isError: true, content: [{ type: "text", text: errorText(err) }] };
  }
});

await server.connect(new StdioServerTransport());
// When the client closes stdin the transport stops reading and the process
// exits on its own once nothing is left to do; no hook is needed.
