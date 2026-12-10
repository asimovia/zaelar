// INI-090 S6.3 — while the agent is ON the screen never turns off by itself; ⏻ off lets it go. The browser drops the
// lock whenever the page hides, so it is asked again when the page comes back. Inside the phone app the native
// keep-awake (`ZaelarNative.screen`, the ZaelarScreen plugin) holds it instead of the web lock. He can still lock the
// screen by hand: nothing here prevents it.
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../../../..");
const docListeners = {};
globalThis.document = { visibilityState: "visible", addEventListener(k, f) { (docListeners[k] ||= []).push(f); },
  documentElement: { classList: { contains: () => false }, getAttribute: () => null } };
globalThis.window = globalThis;
globalThis.location = { origin: "http://x", href: "http://x/", search: "", pathname: "/", protocol: "http:", host: "x" };
const ls = {}; globalThis.localStorage = { getItem: (k) => ls[k] ?? null, setItem: (k, v) => { ls[k] = String(v); }, removeItem: (k) => { delete ls[k]; } };
const logs = [];
globalThis.fetch = async (u, init) => { if (String(u).includes("/api/client-log")) logs.push(JSON.parse(init.body));
  return { ok: true, json: async () => ({}) }; };
const locks = [];
let gate = null;   // when set, the request waits on it (a slow permission prompt)
const wakeLock = { request: async (kind) => { assert.equal(kind, "screen"); if (gate) await gate;
  const s = { released: false, release: async () => { s.released = true; } }; locks.push(s); return s; } };
Object.defineProperty(globalThis, "navigator", { configurable: true, value: { userAgent: "node", wakeLock } });
const tick = () => new Promise((r) => setTimeout(r, 5));
const held = () => locks.filter((s) => !s.released).length;
const visibility = async (v) => { document.visibilityState = v; (docListeners.visibilitychange || []).forEach((f) => f()); await tick(); await tick(); };

const store = await import(join(ROOT, "frontend/app/core/store.js") + "?v=2");
store.setPowerOff(true);
await import(join(ROOT, "frontend/app/services/screen-awake.js") + "?v=1");   // the shell imports it once: it installs itself
await tick(); await tick();
assert.equal(held(), 0, "the agent is off: the screen is his to turn off");

store.setPowerOff(false); await tick(); await tick();
assert.equal(held(), 1, "the agent is on: the screen is held on");

// the browser drops the lock when the page hides; it is asked again when the page comes back, never twice
locks.forEach((s) => { s.released = true; });
await visibility("hidden");
assert.equal(held(), 0);
await visibility("visible");
assert.equal(held(), 1, "back on screen with the agent on: held again");
await visibility("visible");
assert.equal(held(), 1, "one lock, never a second");

store.setPowerOff(true); await tick(); await tick();
assert.equal(held(), 0, "⏻ off: released");
await visibility("hidden"); await visibility("visible");
assert.equal(held(), 0, "off stays off when the page comes back");
assert.ok(logs.some((l) => l.state === "held") && logs.some((l) => l.state === "released"), "each change is an event");

// ⏻ off while the request is still pending: once it resolves, it is let go, never held
let open; gate = new Promise((r) => { open = r; });
store.setPowerOff(false); await tick();
store.setPowerOff(true); await tick();
open(); gate = null; await tick(); await tick();
assert.equal(held(), 0, "released during a pending request: not held");

// inside the phone app the native keep-awake is the holder, never a second web lock
const native = [];
globalThis.ZaelarNative = { screen: { keepAwake: (on) => { native.push(on); return Promise.resolve(); } } };
store.setPowerOff(false); await tick(); await tick();
assert.deepEqual(native, [true]); assert.equal(held(), 0, "the native holder, not the web lock");
store.setPowerOff(true); await tick(); await tick();
assert.deepEqual(native, [true, false], "⏻ off: the native keep-awake is released too");

// the native flag outlives a reload of the shell: a fresh holder that boots with the agent off lets it go anyway
native.length = 0;
await import(join(ROOT, "frontend/app/services/screen-awake.js") + "?v=reload");   // a new shell, its own module state
await tick(); await tick();
assert.equal(native.at(-1), false, "after a reload with the agent off, the native keep-awake is released");
console.log("ok");
