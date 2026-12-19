// ============================================================================
// test_only_my_voice_is_taught_and_the_interim_is_timed.mjs — voz a tope R3 (soft) and R6 (node 4.622).
//
// R3 · A switch without a voice opens setup. Only the training wizard can keep a candidate.
// R6 · how late his words reach the screen was measured nowhere: the engine stamps his live line with `at`, and the
//      wall bridge times one update now and then to the next frame and logs it.
// Driven over the REAL `voice-lock.js` and `wall-bridge.js` with a fake trainer, clock and frame.
// Run: node tests/browser/unit/voice/test_only_my_voice_is_taught_and_the_interim_is_timed.mjs [teach|timed]
// ============================================================================
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const mem = new Map();
globalThis.localStorage = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };
globalThis.fetch = async () => ({ ok: true, json: async () => ({}), text: async () => "" });
globalThis.document = { documentElement: { lang: "en", setAttribute() {}, style: { setProperty() {} } }, querySelectorAll: () => [], querySelector: () => null, addEventListener() {} };
globalThis.window = { addEventListener() {}, location: { href: "http://localhost/", search: "" } };
globalThis.location = window.location;
const ROOT = new URL("../../../../", import.meta.url);
const read = (p) => readFileSync(new URL(p, ROOT), "utf8");
const only = process.argv[2];

if (!only || only === "teach") {
  const V = await import("../../../../frontend/app/services/voice-lock.js?v=1");
  const { MODEL_ID: kind } = await import("../../../../frontend/app/lib/speaker-id.js?v=2");
  let trains = 0, finish = null;
  V.useTrainer(({ onProgress }) => { trains++; onProgress(0, 4); return new Promise((r) => { finish = r; }); });

  const sent = [];
  V.useTransport((topic, data) => sent.push([topic, data]));
  assert.equal(V.voiceLock(), false, "no profile, even with the default preference");
  assert.deepEqual(sent.at(-1), ["zaelar-voicelock", {on: false, enrolled: false}]);
  assert.equal(V.verdict("other"), false);
  assert.equal(await V.pressVoiceLock("dock"), "settings");
  assert.equal(mem.has("hb_voice_lock"), false);
  assert.equal(trains, 0);
  assert.equal(V.lockTitleKey(), "orb.voice_lock_unenrolled");
  const p = V.train();
  assert.equal(trains, 1);
  assert.deepEqual(V.voiceTraining(), { count: 0, need: 4 });
  assert.equal(V.enrollAllowed(), true);
  finish({ ok: true, profile: { kind, vec: [0.1, 0.2, 0.3] }, restore: () => {} });
  assert.equal((await p).ok, true);
  assert.equal(V.voiceEnrolled(), false, "a candidate is not saved yet");
  V.keepTrained();
  assert.equal(V.voiceLock(), true);
  assert.equal(V.lockTitleKey(), "orb.voice_lock_uncalibrated");
  assert.equal(V.verdict("unsure"), false);
  assert.equal(V.threshold(), null);
  mem.set("zaelar_spk_threshold", "0.42");
  assert.equal(V.lockTitleKey(), "orb.voice_lock_on");
  assert.equal(V.verdict("other"), true);
  assert.equal(await V.pressVoiceLock("dock"), "off");
  assert.equal(await V.pressVoiceLock("menu"), "on");
  V.forgetVoice();
  assert.equal(V.voiceLock(), false);
  assert.equal(V.enrollAllowed(), false);
  assert.equal(await V.pressVoiceLock("dock"), "settings");
  assert.equal(mem.get("hb_voice_lock"), "1");
  assert.equal(trains, 1);
  const q = V.train();
  finish({ ok: false, why: "stopped" });
  assert.equal((await q).why, "stopped");
  assert.equal(V.voiceEnrolled(), false);
  assert.ok(!read("frontend/app/services/voice-train.js").includes("openMicHere"));
  assert.ok(read("frontend/app/components/Dock.js").includes('pressLock("dock")'));
  assert.ok(read("frontend/mobile/app/shell/MenuSheet.js").includes('pressLock("menu")'));
  assert.ok(read("frontend/app/components/Dock.js").includes("store.micBlocked().show ? store.micBlocked().msg : lockNote()"));
  console.log("ok teach");
}

if (!only || only === "timed") {
  const W = await import("../../../../frontend/app/services/wall-bridge.js");
  let t = 10_000; const frames = [], logged = [];
  const time = W.interimTimer({ now: () => t, frame: (fn) => frames.push(fn), measure: (m) => logged.push(m) });
  const ear = (at) => ({ kind: "wall", writer: "ear:phone", op: { op: "update", id: "iv1", text: "me estás" }, at });
  assert.equal(time(ear(9_800)), true, "his line's update, stamped by the engine, is timed");
  t = 10_040; frames.shift()();
  assert.deepEqual(logged[0], { lag_ms: 240, arrive_ms: 200, paint_ms: 40, op: "update" }, "lag = arrival + paint");
  t = 10_500; assert.equal(time(ear(10_300)), false, "sampled: not every interim");
  t = 10_000 + W.INTERIM_EVERY_MS; assert.equal(time(ear(t - 100)), true, "the next one after the interval");
  assert.equal(time({ kind: "wall", writer: "mouth", op: { op: "append" }, at: t }), false, "only his words");
  t += W.INTERIM_EVERY_MS; assert.equal(time({ ...ear(0), at: undefined }), false, "nothing to time without the engine's instant");
  // the bridge times what it routes, and the engine stamps his lines
  const BR = read("frontend/app/services/wall-bridge.js");
  assert.ok(/apply\(d\.writer, d\.op\);\s*time\(d\);/.test(BR), "route() times each event it applies");
  const WALL = read("nucleo/conversation_host/wall.py");
  assert.ok(WALL.includes('at = {"at": int(time.time() * 1000)} if writer.startswith("ear:") else {}'), "the engine stamps his line");
  console.log("ok timed");
}
