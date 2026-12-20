import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { readFileSync } from "node:fs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../../../..");
globalThis.document = { visibilityState: "visible", addEventListener() {},
  documentElement: { classList: { contains: () => false }, getAttribute: () => null } };
globalThis.window = globalThis;
globalThis.location = { origin: "http://x", href: "http://x/m", search: "", pathname: "/m", protocol: "http:", host: "x" };
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
// a manifest is the app's own file: what sounds is read from its declaration, as the engine reads it
const manifest = (u) => { const m = String(u).match(/\/widgets\/([^/]+)\/manifest$/);
  return m ? JSON.parse(readFileSync(join(ROOT, "widgets", m[1], "manifest.json"), "utf8")) : null; };
globalThis.fetch = async (u) => ({ ok: true, json: async () => manifest(u) || {} });
Object.defineProperty(globalThis, "navigator", { configurable: true, value: { userAgent: "node",
  mediaDevices: { getUserMedia: () => Promise.reject(new Error("no device in a test")), enumerateDevices: async () => [] } } });
const tick = () => new Promise((r) => setTimeout(r, 5));

// the SAME ?v= every importer uses: another query string would be a second module instance
const store = await import(join(ROOT, "frontend/app/core/store.js") + "?v=2");
const native = await import(join(ROOT, "frontend/app/services/native-audio.js") + "?v=1");
const rep = await import(join(ROOT, "frontend/app/widgets/state-reporter.js") + "?v=1");
const mic = await import(join(ROOT, "frontend/app/services/mic.js") + "?v=1");
// ONE rule, two readers: the engine's half reads the same cases (test_what_sounds_is_one_rule.py)
const CASES = JSON.parse(readFileSync(join(dirname(fileURLToPath(import.meta.url)), "what_sounds_cases.json"), "utf8")).cases;
for (const c of CASES) assert.equal(rep.soundsBy(rep.stopsOf(c.manifest), c.report), c.sounds, c.name);

const acts = [];
const card = rep.stateReporter("musica", "musica", { fetch: async () => ({ json: async () => ({ facts: [] }) }) });
card.act = (name) => { acts.push(name); return Promise.resolve({ ok: true }); };
const live = () => { store.setStarted(true); store.setStarting(false); };


const modes = [];
let reroute, foreground;
window.ZaelarNative = { audio: {
  onInterruption() {}, onRouteChange(cb) { reroute = cb; }, onApp(cb) { foreground = cb; },
  setCapture(open) { modes.push(open); }, route: () => ({out:"bt_a2dp", outputChannels:2}),
}};
navigator.audioSession = {};
native.watch();
live(); await tick();
for (const out of ["bt_hfp", "car", "speaker"]) {
  card.report({playing:true}); await tick();
  assert.equal(mic.muted(), false);
  mic.setMuted(true, "voice"); await tick();
  assert.equal(navigator.audioSession.type, "playback");
  reroute({out, reason:"category"}); foreground({state:"fg"}); live(); await tick();
  assert.equal(mic.muted(), true);
  assert.equal(rep.soundingNow().length, 1);
  card.report({playing:false}); await tick();
  assert.equal(mic.muted(), true);
  mic.setMuted(false, "dock"); await tick();
  assert.equal(navigator.audioSession.type, "play-and-record");
}
assert.deepEqual(modes, [false,true,false,true,false,true,false,true]);
assert.deepEqual(acts, []);
// a manifest read that FAILS is logged and retried, never left as «does not sound» for good (disarm: no retry → red)
const warned = []; const realWarn = console.warn; console.warn = (m) => warned.push(String(m));
const fetch0 = globalThis.fetch; let fails = 1;
globalThis.fetch = async (u) => (String(u).endsWith("/widgets/youtube/manifest") && fails-- > 0
  ? { ok: false, status: 503, json: async () => ({}) } : fetch0(u));
card.report({ playing: false }); await tick();
const yt = rep.stateReporter("youtube", "youtube", { fetch: async () => ({ json: async () => ({ facts: [] }) }) });
yt.report({ playing: true }); await tick();
assert.deepEqual(rep.soundingNow().map((r) => r.app), [], "the first read failed: not yet");
assert.ok(warned.some((m) => m.includes("youtube") && m.includes("503")), "the failed read is logged");
await new Promise((r) => setTimeout(r, 1100));
assert.deepEqual(rep.soundingNow().map((r) => r.app), ["youtube"], "the retry read it: the video sounds");
console.warn = realWarn; globalThis.fetch = fetch0; yt.dispose(); await tick();
console.log("ok");
process.exit(0);
