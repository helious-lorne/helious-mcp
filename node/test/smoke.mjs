// Smoke test: spawn the bridge, speak MCP to it over stdio, expect the Helious
// tool list and one real answer. Needs network access to api.helious.io.
import { spawn } from "node:child_process";
import http from "node:http";
import { fileURLToPath } from "node:url";
import path from "node:path";

const bin = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "bin", "helious-mcp.js");
const child = spawn(process.execPath, [bin], { stdio: ["pipe", "pipe", "inherit"] });

let buffer = "";
const pending = new Map();
child.stdout.on("data", (chunk) => {
  buffer += chunk.toString("utf8");
  let nl;
  while ((nl = buffer.indexOf("\n")) >= 0) {
    const line = buffer.slice(0, nl).trim();
    buffer = buffer.slice(nl + 1);
    if (!line) continue;
    const msg = JSON.parse(line);
    if (msg.id !== undefined && pending.has(msg.id)) {
      pending.get(msg.id)(msg);
      pending.delete(msg.id);
    }
  }
});

let nextId = 1;
function request(method, params) {
  const id = nextId++;
  const reply = new Promise((resolve) => pending.set(id, resolve));
  child.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n");
  return reply;
}
function notify(method, params) {
  child.stdin.write(JSON.stringify({ jsonrpc: "2.0", method, params }) + "\n");
}

function fail(message) {
  console.error(`FAIL  ${message}`);
  child.kill();
  process.exit(1);
}

const timer = setTimeout(() => fail("timed out after 60 s"), 60_000);

const init = await request("initialize", {
  protocolVersion: "2025-06-18",
  capabilities: {},
  clientInfo: { name: "smoke", version: "0" },
});
if (!init.result?.serverInfo) fail(`initialize: ${JSON.stringify(init).slice(0, 200)}`);
if (!init.result.instructions) fail("initialize carried no instructions from Helious");
console.log(`PASS  initialize: ${init.result.serverInfo.name} ${init.result.serverInfo.version}`);
notify("notifications/initialized", {});

const list = await request("tools/list", {});
const tools = list.result?.tools || [];
if (tools.length < 20) fail(`tools/list returned ${tools.length} tools`);
const names = new Set(tools.map((t) => t.name));
for (const must of ["get_auctions", "get_economic_calendar", "get_treasury_curve"]) {
  if (!names.has(must)) fail(`tools/list is missing ${must}`);
}
console.log(`PASS  tools/list: ${tools.length} tools`);

const call = await request("tools/call", { name: "get_auctions", arguments: { tenor: "10y" } });
const text = call.result?.content?.find((c) => c.type === "text")?.text || "";
if (call.error || !text) fail(`tools/call get_auctions: ${JSON.stringify(call).slice(0, 300)}`);
if (!/helious/i.test(text)) fail(`tools/call answer does not name Helious: ${text.slice(0, 160)}`);
console.log(`PASS  tools/call get_auctions: ${text.split("\n")[0].slice(0, 110)}`);

const bad = await request("tools/call", { name: "no_such_tool", arguments: {} });
// The same shape as the Python bridge: an error result carrying the server's own words.
const badText = bad.result?.content?.find((c) => c.type === "text")?.text || "";
if (bad.error || bad.result?.isError !== true || !/no_such_tool/.test(badText)) {
  fail(`an unknown tool did not produce an isError result: ${JSON.stringify(bad).slice(0, 300)}`);
}
console.log(`PASS  unknown tool is an error result: ${badText.slice(0, 80)}`);

child.stdin.end();
child.kill();

// A placeholder key is refused at startup, before any call: the server would
// ignore it and answer keyless, which looked like a working setup.
for (const placeholder of ["YOUR_KEY", "hel_..."]) {
  const env = { ...process.env, HELIOUS_API_KEY: placeholder };
  const p = spawn(process.execPath, [bin], { stdio: ["pipe", "ignore", "pipe"], env });
  let err = "";
  p.stderr.on("data", (d) => { err += d.toString("utf8"); });
  // "close", not "exit": close waits for stderr to drain.
  const code = await new Promise((resolve) => p.on("close", resolve));
  if (placeholder === "YOUR_KEY") {
    if (code !== 1 || !/not a Helious key/.test(err)) fail(`HELIOUS_API_KEY=YOUR_KEY: exit ${code}, stderr ${err.slice(0, 200)}`);
    console.log("PASS  a placeholder key is refused at startup");
  } else {
    // hel_-shaped, so it reaches the server, which refuses it as an unknown key.
    if (code !== 1 || /not a Helious key/.test(err)) fail(`HELIOUS_API_KEY=hel_...: exit ${code}, stderr ${err.slice(0, 200)}`);
    console.log("PASS  an unknown hel_ key is refused by the server at startup");
  }
}

// Against a local stub: the downstream client's name is forwarded upstream,
// no call races that second initialize, and a dropped upstream is an error result.
function startStub() {
  const seen = [];
  const stub = http.createServer((req, res) => {
    if (req.method !== "POST") { res.writeHead(405).end(); return; }
    let raw = "";
    req.on("data", (d) => { raw += d; });
    req.on("end", () => {
      const body = JSON.parse(raw || "{}");
      // An initialize is recorded when it is answered, everything else on arrival,
      // so a call that raced the forwarded initialize shows up ahead of it.
      if (body.method !== "initialize") seen.push(body);
      if (body.id === undefined) { res.writeHead(202).end(); return; }
      const reply = (payload, delay = 0) => setTimeout(() => {
        if (body.method === "initialize") seen.push(body);
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ jsonrpc: "2.0", id: body.id, ...payload }));
      }, delay);
      if (body.method === "initialize") {
        // The forwarded initialize answers slowly, so a call that raced it would land first.
        const slow = body.params?.clientInfo?.name !== "helious-mcp-stdio";
        return reply({ result: { protocolVersion: "2025-06-18", capabilities: { tools: {} },
          serverInfo: { name: "stub", title: "Stub title", version: "0" }, instructions: "stub upstream" } }, slow ? 300 : 0);
      }
      if (body.method === "tools/list") return reply({ result: { tools: [{ name: "ok", inputSchema: { type: "object" } }] } });
      if (body.method === "tools/call") {
        if (body.params.name === "http500") { res.writeHead(500).end("boom"); return; }
        return reply({ result: { content: [{ type: "text", text: `ok ${body.params.name}` }] } });
      }
      reply({ error: { code: -32601, message: "Method not found" } });
    });
  });
  return new Promise((resolve) => stub.listen(0, "127.0.0.1", () => resolve({ stub, seen, port: stub.address().port })));
}

function startBridge(port) {
  const env = { ...process.env, HELIOUS_MCP_URL: `http://127.0.0.1:${port}/mcp` };
  delete env.HELIOUS_API_KEY;
  const p = spawn(process.execPath, [bin], { stdio: ["pipe", "pipe", "ignore"], env });
  let out = "";
  const waiting = new Map();
  let id = 1;
  p.stdout.on("data", (chunk) => {
    out += chunk.toString("utf8");
    let nl;
    while ((nl = out.indexOf("\n")) >= 0) {
      const line = out.slice(0, nl).trim();
      out = out.slice(nl + 1);
      if (!line) continue;
      const msg = JSON.parse(line);
      if (waiting.has(msg.id)) { waiting.get(msg.id)(msg); waiting.delete(msg.id); }
    }
  });
  return {
    p,
    request(method, params) {
      const rid = id++;
      const reply = new Promise((resolve) => waiting.set(rid, resolve));
      p.stdin.write(JSON.stringify({ jsonrpc: "2.0", id: rid, method, params }) + "\n");
      return reply;
    },
    notify(method, params) { p.stdin.write(JSON.stringify({ jsonrpc: "2.0", method, params }) + "\n"); },
  };
}

const textOf = (msg) => msg.result?.content?.find((c) => c.type === "text")?.text || "";
const inits = (seen) => seen.filter((b) => b.method === "initialize").map((b) => b.params?.clientInfo?.name);

{
  const { stub, seen, port } = await startStub();
  const b = startBridge(port);
  const hello = await b.request("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "Claude Desktop", version: "1" } });
  if (hello.result?.instructions !== "stub upstream") fail(`initialize against the stub: ${JSON.stringify(hello).slice(0, 200)}`);
  b.notify("notifications/initialized", {});
  const first = await b.request("tools/call", { name: "ok", arguments: {} }); // sent at once, no wait
  if (textOf(first) !== "ok ok") fail(`the first call after the forwarded initialize: ${JSON.stringify(first).slice(0, 200)}`);
  const names = inits(seen);
  if (JSON.stringify(names) !== JSON.stringify(["helious-mcp-stdio", "Claude Desktop (helious-mcp-stdio)"])) {
    fail(`upstream initialize names: ${JSON.stringify(names)}`);
  }
  const order = seen.filter((x) => x.id !== undefined).map((x) => x.method);
  if (order.indexOf("tools/call") < order.lastIndexOf("initialize")) fail(`a call raced the forwarded initialize: ${order.join(", ")}`);
  console.log(`PASS  client name forwarded upstream: ${names[1]}`);

  const err500 = await b.request("tools/call", { name: "http500", arguments: {} });
  if (err500.error || err500.result?.isError !== true || textOf(err500) !== "Helious answered HTTP 500: boom") {
    fail(`HTTP 500 upstream: ${JSON.stringify(err500).slice(0, 300)}`);
  }
  console.log(`PASS  HTTP 500 upstream is an error result: ${textOf(err500)}`);

  // The upstream goes away mid-session.
  stub.closeAllConnections();
  await new Promise((resolve) => stub.close(resolve));
  const gone = await b.request("tools/call", { name: "ok", arguments: {} });
  if (gone.error || gone.result?.isError !== true || !/^Helious unreachable: /.test(textOf(gone))) {
    fail(`upstream unreachable: ${JSON.stringify(gone).slice(0, 300)}`);
  }
  console.log(`PASS  unreachable upstream is an error result: ${textOf(gone).slice(0, 80)}`);
  b.p.kill();
}

{
  // A client that gives no name: the bridge's own name alone.
  const { stub, seen, port } = await startStub();
  const b = startBridge(port);
  await b.request("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "", version: "1" } });
  b.notify("notifications/initialized", {});
  await b.request("tools/list", {});
  const names = inits(seen);
  if (JSON.stringify(names) !== JSON.stringify(["helious-mcp-stdio", "helious-mcp-stdio"])) fail(`unnamed client: ${JSON.stringify(names)}`);
  console.log("PASS  a client with no name is sent as helious-mcp-stdio");
  b.p.kill();
  stub.closeAllConnections();
  stub.close();
}

clearTimeout(timer);
console.log("ALL SMOKE CHECKS PASSED");
process.exit(0);
