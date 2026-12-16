// Smoke test: spawn the bridge, speak MCP to it over stdio, expect the Helious
// tool list and one real answer. Needs network access to api.helious.io.
import { spawn } from "node:child_process";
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
if (!bad.error && !bad.result?.isError) fail("an unknown tool did not produce an error");
console.log("PASS  unknown tool is reported as an error");

clearTimeout(timer);
child.stdin.end();
child.kill();
console.log("ALL SMOKE CHECKS PASSED");
process.exit(0);
