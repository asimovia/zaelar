// 4.735 — in the phone app, music on a Bluetooth output closes the voice (a live voice makes the headset a mono call,
// measured on a device 2026-11-28); a tap on the orb pauses it and brings the voice back; when the conversation is over,
// what the tap paused resumes — never what his turn changed. The phone's speaker keeps the voice.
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
const session = await import(join(ROOT, "frontend/app/services/session.js") + "?v=3");
const native = await import(join(ROOT, "frontend/app/services/native-audio.js") + "?v=1");
const rep = await import(join(ROOT, "frontend/app/widgets/state-reporter.js") + "?v=1");
const hold = await import(join(ROOT, "frontend/app/services/media-hold.js") + "?v=1");
const mic = await import(join(ROOT, "frontend/app/services/mic.js") + "?v=1");
const { createEffect } = await import(join(ROOT, "frontend/app/core/reactive.js") + "?v=2");

// ONE rule, two readers: the engine's half reads the same cases (test_what_sounds_is_one_rule.py)
const CASES = JSON.parse(readFileSync(join(dirname(fileURLToPath(import.meta.url)), "what_sounds_cases.json"), "utf8")).cases;
for (const c of CASES) assert.equal(rep.soundsBy(rep.stopsOf(c.manifest), c.report), c.sounds, c.name);

const acts = [];
const card = rep.stateReporter("musica", "musica", { fetch: async () => ({ json: async () => ({ facts: [] }) }) });
card.act = (name) => { acts.push(name); return Promise.resolve({ ok: true }); };
const live = () => { store.setStarted(true); store.setStarting(false); };

hold.install();
native.setExternalOut(true);
live();
// ONE notion of «something sounds», the engine's (state_render.sounding): a declared stop field at its `when`, on an
// app that takes the audio output. A running countdown declares a stop but sounds nothing: it never switches him off
// (disarm: read any declared stop, or a field named `playing`, and the timer holds him)
const timer = rep.stateReporter("timer", "timer", { fetch: async () => ({ json: async () => ({ facts: [] }) }) });
timer.report({ phase: "running", playing: true }); live(); await tick(); await tick();
assert.equal(store.mediaHeld(), false, "a countdown is no media: the mic stays his");
assert.deepEqual(rep.soundingNow().map((r) => r.app), [], "nothing sounds");
timer.dispose();

// his «pon un vídeo»: the agent answers with the ring still lit from his turn — it is not waited for (measured: 12 s of
// call on the headset); only the agent's own words keep the voice open
store.pulseAttentionHit(12); store.setBotSpeaking(true);
card.report({ playing: true }); await tick();
assert.equal(store.mediaHeld(), false, "while the agent speaks the voice stays");
store.setBotSpeaking(false); await tick();
assert.equal(store.mediaHeld(), true, "it stops talking: the voice closes at once, the ring is not waited for");
store.clearAttentionHit(); await tick();
assert.equal(store.mediaHeld(), true, "music on Bluetooth with the conversation over: the voice closes");
assert.equal(store.screenState(), "held");
// the player pauses by itself for a moment when the route turns stereo (measured): that is not the music stopping
card.report({ playing: false }); await tick();
assert.equal(store.mediaHeld(), true, "a moment's pause keeps the hold (disarm: release at once and it loops)");
card.report({ playing: true }); await tick();

// every road that restarts the voice goes through start(), and start() refuses while held (disarm: drop the guard)
const attempt = session.start();   // its first, synchronous step is the one that marks «starting»
assert.equal(store.starting(), false, "a reconnect, a tap elsewhere, the voice arriving: none undoes the hold");
await attempt.catch(() => {}); await tick();
assert.equal(store.mediaHeld(), true);

// RULE 2 — his tap on the mic: it listens and the media KEEPS PLAYING (no pause), in call mode by his choice
// (the real engine cannot connect here: the test stands in for its arrival with `live()`, after its own attempt settled)
const micBefore = store.micMuted();
hold.listen("test"); await tick();
assert.deepEqual(acts, [], "the tap never pauses the media");
assert.equal(store.mediaHeld(), false);
live(); await tick();
assert.equal(store.attentionHit(), true, "the voice the tap asked for opens the ring: he can talk");
// his capture paused WebKit's player by itself (measured): played again ONCE through the card's door
card.report({ playing: false }); await tick();
assert.deepEqual(acts, ["resume"], "what the capture paused plays again once");
card.report({ playing: false }); await tick();
assert.deepEqual(acts, ["resume"], "…once, never a loop");
card.report({ playing: true }); store.clearAttentionHit(); await tick();
assert.equal(store.mediaHeld(), false, "a tap during media never ends held (disarm: the loop of 28-nov)");

// RULE 3 — remembered for the next tracks of this session
card.report({ playing: false }); await tick(); card.report({ playing: true }); live(); await tick();
assert.equal(store.mediaHeld(), false, "the next video keeps listening (disarm: drop the remembered choice)");
assert.equal(hold.listening(), true);
// HIS mute during media brings the default back (the dock's mute: services/mic.js, the one write)
mic.setMuted(true, "dock"); await tick();
assert.equal(hold.listening(), false, "his mute during media: the default again");
assert.equal(store.mediaHeld(), true, "…and the media switches the voice off again");

// EVERY CYCLE THE SAME (V2-956, «it works only the first time», 2026-12-03): tap → call mode, his mute → stereo, five
// times in a row, read from the route rows of the audio trace (`🔈 audio`, step `route`: port type and rate). The OS here is the measured physics
// (§2.3): the headset is a call while the voice's connection is open, stereo 48 kHz once it is closed. Disarm: a tap
// that does not open his switch comes up muted, reads as «his mute during media» and is held again — cycle 2 is red.
const routes = [];
const fetch1 = globalThis.fetch;
globalThis.fetch = async (u, o) => {
  if (String(u).endsWith("/api/client-log")) { const b = JSON.parse(o.body); if (b.label === "🔈 audio" && b.trace.step === "route") routes.push(`${b.trace.out} ${b.trace.rate}Hz`); }
  return fetch1(u, o);
};
const AIRPODS = { output: "bluetooth", name: "AirPods Pro" };
const osRoute = () => (store.started()
  ? { ...AIRPODS, out: "bt_hfp", in: "bt_hfp", sampleRate: 24000 }
  : { ...AIRPODS, out: "bt_a2dp", in: "mic", sampleRate: 48000 });
let onRoute = null;
globalThis.ZaelarNative = { audio: {
  route: async () => osRoute(), onRouteChange: async (cb) => { onRoute = cb; return () => {}; }, onInterruption: async () => () => {},
} };
assert.equal(native.watch(), true);
let was = store.started();
createEffect(() => { const now = store.started(); if (now !== was) { was = now; onRoute && onRoute({ ...osRoute(), reason: "categoryChange" }); } });
const lastRoute = () => routes[routes.length - 1] || "";
for (let i = 1; i <= 5; i++) {
  hold.listen("dock-mic"); await tick();                // his tap on the held mic
  live(); await tick();                                 // the voice comes up (the room, in a real engine)
  assert.equal(store.mediaHeld(), false, `cycle ${i}: his tap is not undone by his earlier mute`);
  assert.equal(store.micMuted(), false, `cycle ${i}: his tap opened the mic`);
  assert.match(lastRoute(), /bt_hfp 24000Hz/, `cycle ${i}: call mode while he talks`);
  mic.setMuted(true, "dock"); await tick();             // his mute
  assert.equal(store.mediaHeld(), true, `cycle ${i}: his mute holds the voice again`);
  assert.equal(store.started(), false, `cycle ${i}: the voice is closed`);
  await new Promise((r) => setTimeout(r, 900));         // the route the app reads at the voice's close (its edge row)
  assert.match(lastRoute(), /bt_a2dp 48000Hz/, `cycle ${i}: stereo again`);
}
const changes = routes.filter((r, i) => r !== routes[i - 1]);   // a route read twice in a row is the same route
assert.equal(changes.filter((r) => /a2dp/.test(r)).length, 5, "five times stereo, one per mute: " + routes.join(" | "));

// RULE 4 — the media's end puts back his pre-media switch: open before the media → open after (his mute inside the
// media does not outlive it); and RULE 5 — closed before the media → closed after (his mute outside media is his)
native.setExternalOut(false); await tick();
assert.equal(store.mediaHeld(), false);
assert.equal(store.micMuted(), micBefore, "the media is over: the mic as it was before it");
mic.setMuted(true, "dock"); native.setExternalOut(true); store.setStarted(false); live(); await tick();
assert.equal(store.mediaHeld(), true, "his own mute, then media: held");
hold.listen("dock-mic"); live(); await tick();
assert.equal(store.micMuted(), false, "his tap opens it to talk");
native.setExternalOut(false); await tick();
assert.equal(store.micMuted(), true, "the media is over: his mute from before it is back");
mic.setMuted(false, "dock"); native.setExternalOut(true); live(); await tick();

// RULE C — his standing rule «listen» (a rules row): the media never switches the mic off
assert.equal(hold.ruleFrom({ groups: [{ rows: [
  { key: "listen_during_media", value: false, source: "default", active: true },
  { key: "listen_during_media", value: true, source: "user", active: true, created_at: 5 } ] }] }), true, "his row wins");
assert.equal(hold.ruleFrom({ groups: [{ rows: [{ key: "listen_during_media", value: false, source: "default" }] }] }), false);
// and the rule really drives the hold (disarm: ignore the rule and the next media switches him off)
const realFetch = globalThis.fetch;
globalThis.fetch = async (u) => ({ ok: true, json: async () => (String(u).includes("/api/rules")
  ? { ok: true, groups: [{ rows: [{ key: "listen_during_media", value: true, source: "user", active: true, created_at: 9 }] }] } : {}) });
await hold.refreshRule(); await tick();
store.setMicMuted(true); await tick(); store.setMicMuted(false); await tick();   // even after his mute in media
card.report({ playing: false }); await tick(); card.report({ playing: true }); live(); await tick();
assert.equal(store.mediaHeld(), false, "his rule «listen»: the media never switches the mic off");
globalThis.fetch = async (u) => ({ ok: true, json: async () => (String(u).includes("/api/rules")
  ? { ok: true, groups: [{ rows: [{ key: "listen_during_media", value: false, source: "default", active: true }] }] } : {}) });
await hold.refreshRule(); store.setMicMuted(true); await tick(); store.setMicMuted(false); await tick();
globalThis.fetch = realFetch;

// THE PHONE'S EAR stays off while media plays (measured on his iPhone: started under WebKit's playback it put the
// headset back in the call profile): held in wake mode, nothing listens — to talk during music, the orb
assert.equal(hold.listening(), false, "the default is back (his mute above)");
const ear = { calls: [] };
globalThis.ZaelarNative = { audio: {
  listen: (lang) => { ear.calls.push("listen:" + lang); return Promise.resolve({ ok: true, why: "listening" }); },
  stopListening: () => { ear.calls.push("stop"); return Promise.resolve({ ok: true }); },
  onHeard: () => {}, onEarStopped: () => {},
} };
store.setAttentionMode("wakeword"); store.setAssistantName("Johnny");
card.report({ playing: false }); await tick(); card.report({ playing: true }); live(); await tick();
assert.equal(store.mediaHeld(), true);
assert.ok(!ear.calls.some((c) => c.startsWith("listen:")), "held in wake mode: the phone's ear does NOT listen during music");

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

// the phone's speaker: the voice stays
native.setExternalOut(false); card.report({ playing: true }); live(); await tick();
assert.equal(store.mediaHeld(), false, "no Bluetooth output: the voice is today's");
console.log("ok");
process.exit(0);
