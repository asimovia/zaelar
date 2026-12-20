// ============================================================================
// test_the_audio_trace_tells_every_episode.mjs — every route change, cut, app state and repair of the voice's audio is
// ONE row label (`🔈 audio`), a `step` of an episode that a cut opens and the capture back closes (V2-970,
// `services/audio-trace.js`, fed by `native-audio.js` and `voice-heal.js`).
//
// Driven over the REAL modules with a fake phone-app bridge and fake capture, without a car:
//   1. NAME   — a route row says port TYPES; what the device is called never leaves, whatever the bridge sends.
//   2. CALL with no end — the cut opens an episode, nothing says `back` while the OS holds the audio; its end is `free`,
//      the capture flowing again is `back` with the gap from `free`.
//   3. ZEROS after a route change — the capture's state is a row, the repair (its door, its result) is a row, `back`.
//   4. FROZEN — what the app kept while the page was frozen arrives when it is shown, with the time it HAPPENED, once.
//   5. DEDUPE — a run of the same step inside a minute is every row, never cut by the client log's per-text budget.
//   6. CAPS — an episode says at most `MAX_PER_EPISODE` rows, and says once that it was capped.
//
// Run: node tests/browser/unit/voice/test_the_audio_trace_tells_every_episode.mjs
// ============================================================================
import assert from "node:assert/strict";

const posts = [];
const mem = new Map([["hb_lang", "en"]]);
globalThis.localStorage = { getItem: k => (mem.has(k) ? mem.get(k) : null),
                            setItem: (k, v) => mem.set(k, String(v)), removeItem: k => mem.delete(k) };
globalThis.fetch = async (url, o) => {
  if (String(url).includes("/api/client-log")) { try { posts.push(JSON.parse(o.body)); } catch (_) {} }
  return { ok: true, json: async () => ({}), text: async () => "" };
};
const docL = {};
globalThis.document = { documentElement: { lang: "en", setAttribute(){}, style: { setProperty(){} } }, visibilityState: "visible",
                        querySelectorAll: () => [], querySelector: () => null,
                        addEventListener: (ev, fn) => { (docL[ev] = docL[ev] || []).push(fn); } };
const fire = (ev) => (docL[ev] || []).forEach((fn) => fn({}));

// The phone app's bridge: listeners by event, and the events it KEPT (its trail), each numbered.
const L = {}, kept = [];
let nseq = 0, trailAsked = [];
const emit = (event, step, d, { live = true } = {}) => {
  const e = { ...d, nseq: ++nseq, at: d.at || Date.now(), step };
  kept.push(e);
  if (live) (L[event] || []).forEach((cb) => cb(e));
  return e;
};
globalThis.window = { addEventListener(){}, location: { href: "http://localhost/" }, ZaelarNative: { audio: {
  onRouteChange: (cb) => { (L.audioRoute = L.audioRoute || []).push(cb); },
  onInterruption: (cb) => { (L.audioInterruption = L.audioInterruption || []).push(cb); },
  onApp: (cb) => { (L.audioApp = L.audioApp || []).push(cb); },
  trail: async (since) => { trailAsked.push(since); return { events: kept.filter((e) => e.nseq > since) }; },
} } };

const store = await import("../../../../frontend/app/core/store.js?v=2");
const tr = await import("../../../../frontend/app/services/audio-trace.js?v=1");
const native = await import("../../../../frontend/app/services/native-audio.js?v=1");
const { createVoiceHeal, DEAD_AIR_MS } = await import("../../../../frontend/app/services/voice-heal.js?v=1");

store.setStarted(true); store.setMicMuted(false);
const rows = () => posts.filter((p) => p.label === tr.LABEL).map((p) => p.trace);
const steps = (ep) => rows().filter((p) => ep == null || p.ep === ep).map((p) => p.step + (p.state ? ":" + p.state : ""));
const flush = () => new Promise((r) => setTimeout(r, 0));
const section = async (name, fn) => { await fn(); console.log("ok " + name); };

function rig({ level = 0.02, wire = true, interrupted = false, reviveOk = [true] } = {}) {
  const r = { clock: Date.now(), level, wire, interrupted, tr: { readyState: "live", muted: false, enabled: true }, reviveOk: [...reviveOk] };
  r.heal = createVoiceHeal({
    open: () => true, track: () => r.tr, level: async () => r.level, wire: () => r.wire, interrupted: () => r.interrupted,
    now: () => r.clock, setT: () => 0, clearT: () => {}, wake: () => {}, lifecycle: () => {},
    revive: async () => { r.heal.door("revived_in_place"); const ok = r.reviveOk.length ? r.reviveOk.shift() : true;
                          if (ok) { r.level = 0.02; r.tr = { readyState: "live", muted: false, enabled: true }; } return ok; },
    recover: () => {},
  });
  r.run = async (ms, step = 1000) => { for (let t = 0; t < ms; t += step) { r.clock += step; await r.heal.tick(); } };
  return r;
}

assert.equal(native.watch(), true, "inside the app the bridge is watched");

// ══ 1 · NAME: port types, never what the device is called ═══════════════════════════════════════════════════════
await section("name", async () => {
  emit("audioRoute", "route", { reason: "device_added", output: "bluetooth", out: "bt_hfp", in: "bt_hfp", prev_out: "speaker",
                                name: "Pat's AirPods", inputName: "Pat's AirPods", by: "Pat's AirPods", sampleRate: 16000, outputChannels: 1 });
  const r = rows().find((p) => p.step === "route");
  assert.ok(r, "a route change is a row");
  assert.equal(r.out, "bt_hfp"); assert.equal(r.in, "bt_hfp"); assert.equal(r.prev_out, "speaker"); assert.equal(r.rate, 16000); assert.equal(r.channels, 1);
  assert.ok(!JSON.stringify(posts).includes("Pat"), "what a device is called never leaves the phone");
});

// ══ 2 · CALL with no end: no `back` while the OS holds the audio; its end is `free`, then `back` ═══════════════
await section("call", async () => {
  posts.length = 0;
  const r = rig({ interrupted: true });
  emit("audioInterruption", "cut", { phase: "began", cause: "unknown" });
  const ep = tr.episode();
  assert.ok(ep > 0, "a cut opens an episode");
  r.tr.muted = true;
  await r.run(20000);
  r.tr.muted = false;                          // iOS unmutes the track while the call still holds the audio
  await r.run(3000);
  assert.ok(!steps(ep).includes("back"), "a capture inside a call is not back: an episode with no end says NEVER BACK");
  assert.ok(steps(ep).includes("mic:track_muted"), "the capture's state is a row on its transition");
  assert.ok(steps(ep).filter((s) => s === "mic:track_muted").length === 1, "a steady state is one row, not one per tick");
  emit("audioInterruption", "cut", { phase: "ended", shouldResume: true });
  r.interrupted = false;
  await r.run(2000);
  const s = steps(ep);
  assert.ok(s.indexOf("free") > s.indexOf("cut:ended") && s.indexOf("back") > s.indexOf("free"), "cut → free → back: " + s);
  const back = rows().find((p) => p.step === "back");
  assert.equal(typeof back.gap_ms, "number", "back says how long after the audio was free");
  assert.equal(tr.episode(), 0, "back closes the episode");
});

// ══ 3 · ZEROS after a route change: state, repair (door, result), back ═══════════════════════════════════════
await section("zeros", async () => {
  posts.length = 0;
  const r = rig({ level: 0, reviveOk: [true] });
  await r.run(DEAD_AIR_MS + 2000);
  const mic = rows().find((p) => p.step === "mic" && p.state === "dead_air");
  assert.ok(mic && mic.level === "zero", "digital silence is a row with its level bucket");
  const heal = rows().find((p) => p.step === "heal");
  assert.ok(heal && heal.result === "ok" && heal.door === "revived_in_place" && typeof heal.ms === "number",
            "a repair is a row: its door, its result, its time");
  await r.run(2000);
  assert.ok(steps(heal.ep).includes("back"), "the capture back closes the episode the repair opened");
});

// ══ 4 · FROZEN: the app's kept rows arrive when the page is shown, with their own time, once ════════════════
await section("frozen", async () => {
  posts.length = 0;
  const t1 = Date.now() - 90000, t2 = Date.now() - 20000;
  emit("audioInterruption", "cut", { phase: "began", cause: "lock", at: t1 }, { live: false });   // the page was frozen
  emit("audioInterruption", "cut", { phase: "ended", shouldResume: true, at: t2 }, { live: false });
  fire("visibilitychange"); await flush(); await flush();
  assert.ok(trailAsked.length >= 1, "shown again: the app's trail is read");
  const cuts = rows().filter((p) => p.step === "cut");
  assert.deepEqual(cuts.map((p) => p.at), [t1, t2], "each kept row carries the time it HAPPENED");
  assert.equal(cuts[0].cause, "lock");
  fire("visibilitychange"); await flush(); await flush();
  (L.audioInterruption || []).forEach((cb) => cb(kept[kept.length - 1]));   // the same event, live, late
  assert.equal(rows().filter((p) => p.step === "cut").length, 2, "a kept row is sent once, never again");
});

// ══ 5 · DEDUPE: the same step many times inside a minute is every row ═══════════════════════════════════════
await section("dedupe", async () => {
  posts.length = 0;
  for (let i = 0; i < 12; i++) tr.trace("free", { by: "route" });
  assert.equal(rows().filter((p) => p.step === "free").length, 12, "no step is dropped by the per-text budget");
});

// ══ 6 · CAPS: an episode says at most MAX_PER_EPISODE rows, and says it was capped once ══════════════════════
await section("caps", async () => {
  posts.length = 0;
  tr._reset();
  tr.trace("cut", { state: "began" });
  for (let i = 0; i < tr.MAX_PER_EPISODE + 20; i++) tr.trace("route", { reason: "configuration" });
  const ep = rows().filter((p) => p.ep === 1);
  assert.equal(ep.filter((p) => p.step !== "trace_capped").length, tr.MAX_PER_EPISODE, "bounded per episode");
  assert.equal(ep.filter((p) => p.step === "trace_capped").length, 1, "and the cap is said once");
});

// ══ 8 · VOICE OFF: what the phone does with no voice up is not an episode of the voice ═════════════════════════
await section("off", async () => {
  posts.length = 0; tr._reset();
  store.setStarted(false);
  emit("audioApp", "app", { state: "bg" });
  emit("audioInterruption", "cut", { phase: "began", cause: "unknown" });
  emit("audioRoute", "route", { reason: "device_added", output: "bluetooth", out: "bt_a2dp" });
  assert.equal(rows().length, 0, "no row while the voice is off");
  assert.equal(tr.episode(), 0, "and no episode opened");
  emit("audioInterruption", "cut", { phase: "ended" });
  store.setStarted(true);
});

// ══ 7 · LABELS: a capture is said by its kind on every path — client log, condition, participant attribute ══════
await section("labels", async () => {
  posts.length = 0;
  const health = await import("../../../../frontend/app/services/device-health.js?v=1");
  const { inputAttributes } = await import("../../../../frontend/app/services/mic-device.js?v=1");
  const L2 = {};
  const t = { label: "Pat's AirPods", muted: false, readyState: "live", enabled: true, getSettings: () => ({ sampleRate: 16000 }),
              addEventListener: (ev, fn) => { L2[ev] = fn; } };
  health.onMicLost(() => {});
  health.watchMicTrack(t, { setT: (fn) => { fn(); return 0; }, clearT: () => {} });
  t.muted = true; L2.mute && L2.mute(); t.readyState = "ended"; L2.ended && L2.ended();
  await flush();
  const attrs = inputAttributes(t, { output: "bluetooth", input: "bluetooth", in: "bt_hfp" });
  const out = JSON.stringify(posts) + JSON.stringify(store.deviceConds()) + JSON.stringify(attrs) + JSON.stringify(inputAttributes(t));
  assert.ok(posts.length > 0, "the capture's loss was reported");
  assert.ok(!out.includes("Pat"), "no capture label in any client row, condition or attribute: " + out.slice(0, 300));
  assert.equal(attrs["zaelar.mic"], "bt_hfp", "the input is declared by its kind");
});

console.log("ALL OK");
