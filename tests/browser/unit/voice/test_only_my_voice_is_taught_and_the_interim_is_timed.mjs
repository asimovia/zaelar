// ============================================================================
// test_only_my_voice_is_taught_and_the_interim_is_timed.mjs — voz a tope R3 (soft) and R6 (node 4.622).
//
// R3 · measured on the phone: «Stick to my voice» on, no voice learned, a whole session of `no_enrollment` and no
//      verdicts — it filtered nothing while the button read «on». The tap (a ☰ quick switch since S6.5) now TEACHES the voice (the existing
//      training, kept at once) and, until there is one, the button says «learn your voice», never «on».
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

  assert.equal(V.voiceLock(), true, "on by default");
  assert.equal(V.lockWaits(), true, "on with no voice: grey, it filters nothing");
  assert.equal(V.lockTitleKey({ teaches: true }), "orb.voice_lock_learn", "the dock says «learn your voice», never «on»");
  // a tap teaches it
  const p = V.pressVoiceLock("dock");
  assert.equal(trains, 1, "on with no voice learned, the tap opens the training");
  assert.equal(V.voiceLock(), true, "and the switch stays on");
  assert.deepEqual(V.voiceTraining(), { count: 0, need: 4 });
  assert.equal(V.lockTitleKey({ teaches: true }), "orb.voice_lock_training");
  finish({ ok: true, profile: { kind, vec: [0.1, 0.2, 0.3] }, restore: () => {} });
  assert.equal(await p, "learned");
  assert.equal(V.voiceEnrolled(), true, "the learned voice is kept: the dock's tap was the ask");
  assert.equal(V.lockWaits(), false); assert.equal(V.lockTitleKey({ teaches: true }), "orb.voice_lock_on");
  // with a voice, the tap switches it, as before
  assert.equal(await V.pressVoiceLock("dock"), "off"); assert.equal(await V.pressVoiceLock("dock"), "on"); assert.equal(trains, 1);
  // a tap during a training stops it; a failed training keeps nothing
  V.forgetVoice();
  const q = V.pressVoiceLock("dock"); assert.equal(trains, 2);
  assert.equal(await V.pressVoiceLock("dock"), "cancel");
  finish({ ok: false, why: "stopped" });
  assert.equal(await q, "train_stopped"); assert.equal(V.voiceEnrolled(), false);
  // the ☰ quick switch wires it (INI-090 S6.5: it left the dock for the padlock) and the dock still draws its line
  const TRAIN = read("frontend/app/services/voice-train.js");
  const MENU = read("frontend/mobile/app/shell/MenuSheet.js");
  const DOCK = read("frontend/app/components/Dock.js");   // the one dock both shells mount
  assert.ok(TRAIN.includes("return pressVoiceLock(by).then(sayLockResult);"), "the «only my voice» press teaches");
  assert.ok(MENU.includes('() => pressLock("menu")'), "the ☰ quick switch presses it");
  assert.ok(MENU.includes("t(lockTitleKey({ teaches: true }))"), "and says what the press does now");
  assert.ok(DOCK.includes("store.micBlocked().show ? store.micBlocked().msg : lockNote()"), "the sentence to read shows over the dock");
  for (const lang of ["es", "en"]) {
    const b = JSON.parse(read(`i18n/genesis/${lang}/ui.json`));
    for (const k of ["orb.voice_lock_learn", "orb.voice_lock_training"]) assert.ok(b[k], `${lang}: ${k}`);
  }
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
