// ============================================================================
// test_a_widget_in_use_is_read_from_its_declared_stop.mjs — INI-090 S6.3b, the client's half.
//
// Measured: a video in the YouTube EMBED, phone locked — the app's presence read the page's own <audio>/<video>, saw
// nothing inside the embed, said he LEFT, and the engine slept under the video. What a widget is DOING is its
// manifest's: a reported field at the `when` of its declared stop. `state-reporter.js` `inUseNow` reads it on ANY
// output (a slideshow, a ride), where `soundingNow` keeps the audio-only reading the mic hold needs. The engine holds
// its idle stop on the same declaration (`widgets/state_render.in_use`). Nothing here names a widget in the code under
// test: each case reads the app's real manifest.
//
// Run: node tests/browser/unit/mobile/test_a_widget_in_use_is_read_from_its_declared_stop.mjs
// ============================================================================
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { readFileSync } from "node:fs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../../../..");
const man = (app) => JSON.parse(readFileSync(join(ROOT, "widgets", app, "manifest.json"), "utf8"));
globalThis.fetch = async (u) => {
  const m = String(u).match(/\/widgets\/([^/]+)\/manifest$/);
  return { ok: true, json: async () => (m ? man(m[1]) : {}) };
};
const rep = await import(join(ROOT, "frontend/app/widgets/state-reporter.js") + "?v=1");

// ── the pure reading: every declared stop, whatever its output; the audio reading stays audio-only ──
assert.deepEqual(rep.liveStopsOf(man("imagenes")), { slideshow: true }, "a slideshow turning is in use");
assert.deepEqual(rep.liveStopsOf(man("cycling")), { phase: "running" }, "a ride recording is in use");
assert.deepEqual(rep.liveStopsOf(man("youtube")), { playing: true });
assert.deepEqual(rep.liveStopsOf(man("agenda")), {}, "an agenda on screen is never in use");
assert.deepEqual(rep.stopsOf(man("imagenes")), {}, "a slideshow does not sound: the mic hold is unchanged");

// ── V2-969: awake unless provably still — a manifest not read, or a stop field not reported, is a doubt and holds ──
assert.equal(rep.mayRun(null, {}), true, "a manifest not read yet holds");
assert.equal(rep.mayRun({ playing: true }, {}), false, "a card with no player never says it: the engine weighs that doubt");
assert.equal(rep.mayRun({ playing: true }, { playing: true }), true, "at its when: in use");
assert.equal(rep.mayRun({ playing: true }, { playing: false }), false, "reported away from its when: still");
assert.equal(rep.mayRun({}, { view: "week" }), false, "no stop declared: never in use");
const early = rep.stateReporter("youtube", "youtube-early", { fetch: async () => ({ json: async () => ({ facts: [] }) }) });
assert.deepEqual(rep.inUseNow().map((r) => r.app), ["youtube"], "THE CLASS: a card whose manifest is not read yet holds");
early.dispose();

// ── live mounts: in use while the field is at its `when`, not before, not after ──
const quiet = { fetch: async () => ({ json: async () => ({ facts: [] }) }) };
const tick = () => new Promise((r) => setTimeout(r, 20));
const video = rep.stateReporter("youtube", "youtube", quiet);
const slides = rep.stateReporter("imagenes", "imagenes", quiet);
const agenda = rep.stateReporter("agenda", "agenda", quiet);
video.report({ playing: false }); slides.report({ slideshow: false }); agenda.report({ view: "week" });
await tick();                                                         // the manifests land
assert.deepEqual(rep.inUseNow().map((r) => r.app), [], "nothing runs");

let changes = 0;
rep.onSounding(() => changes++);
video.report({ playing: true });
assert.deepEqual(rep.inUseNow().map((r) => r.app), ["youtube"], "THE BUG: a video in the embed is in use");
slides.report({ slideshow: true });
assert.deepEqual(rep.inUseNow().map((r) => r.app).sort(), ["imagenes", "youtube"]);
assert.ok(changes >= 2, "a change of what is in use is said, a slideshow too");
assert.deepEqual(rep.soundingNow().map((r) => r.app), ["youtube"], "what SOUNDS is still only the video");
video.report({ playing: false }); slides.dispose();
assert.deepEqual(rep.inUseNow().map((r) => r.app), [], "paused, or closed, it holds nothing");
video.dispose(); agenda.dispose();
console.log("ok — a widget in use is read from its declared stop");
