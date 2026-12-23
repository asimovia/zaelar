// ============================================================================
// test_a_tab_says_the_interface_it_runs.mjs — the client's own revision (INI-102-T21), driven by the .py beside it.
//
// The page was served stamped «A» (`<meta name="zaelar-ui">`) and the engine serves «B» by the first check: the tab
// runs A, so it is stale at once — the first answer is never its baseline. Coming back to the foreground it says what
// it runs (A), with its shell and how it is installed. A shell with no stamp falls back to the first answer.
//
// Run: node tests/browser/unit/arranque/test_a_tab_says_the_interface_it_runs.mjs [watch.js URL] [stamp]
// ============================================================================
import assert from "node:assert/strict";

const stamp = process.argv[3] ?? "A";
const listeners = {}, asked = [];
globalThis.window = { addEventListener() {} };
globalThis.document = { visibilityState: "visible", addEventListener: (ev, fn) => { (listeners[ev] ||= []).push(fn); },
  querySelector: (sel) => (stamp && sel === 'meta[name="zaelar-ui"]' ? { content: stamp, dataset: { build: "41" } } : null) };
globalThis.location = { pathname: "/m", reload() {} };
globalThis.matchMedia = (q) => ({ matches: q === "(display-mode: standalone)" });
globalThis.setInterval = () => 0;
globalThis.fetch = async (url) => { asked.push(String(url)); return { ok: true, json: async () => ({ build: 42, ui_rev: "B" }) }; };

const url = process.argv[2] || new URL("../../../../frontend/app/update/watch.js", import.meta.url).href;
const W = await import(url);
W.startUpdateWatch(1e9);
await new Promise((r) => setImmediate(r));
if (stamp) {
  assert.equal(W.stale(), true, "THE BUG: the tab took the engine's first answer (B) as what it runs; it runs A");
  for (const f of listeners.visibilitychange || []) f();
  await new Promise((r) => setImmediate(r));
  const said = new URL(asked.at(-1), "http://x").searchParams;
  assert.deepEqual([said.get("at"), said.get("ui"), said.get("b"), said.get("shell"), said.get("mode")],
                   ["foreground", "A", "41", "mobile", "installed"], asked.at(-1));
  assert.ok((said.get("dev") || "").startsWith("mobile:"), "the foreground says WHICH screen: " + asked.at(-1));
  assert.ok(!new URLSearchParams(W.declare("open")).has("dev"), "THE BUG: on the stream an empty dev overwrote the screen's own");
  assert.ok(!asked[0].includes("?"), "a plain poll says nothing: only the moments are recorded");
  const open = new URLSearchParams(W.declare("open", "w_dev"));
  assert.equal(open.get("at") + open.get("ui") + open.get("dev"), "openAw_dev");
} else {
  assert.equal(W.stale(), false, "a shell with no stamp takes the first answer, as before");
}
console.log("ok — a tab says the interface it runs");
