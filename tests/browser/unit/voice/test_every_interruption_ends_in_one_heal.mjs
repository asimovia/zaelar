// ============================================================================
// test_every_interruption_ends_in_one_heal.mjs — after ANY interruption of the phone's audio the voice comes back by
// itself, through ONE door (V2-970, `services/voice-heal.js`).
//
// MEASURED in the car (cloud sessions, iOS app over Bluetooth): a call left the mic republished and silent after it
// ended (63 s, no audio reached the engine, until he killed the app); a route change with no interruption end left 4
// minutes of pure silence on the wire while the page said «mic revived». Each repair was a one-shot.
//
// Driven over the REAL `voice-heal.js` (and `mic-device.js`'s bounded acquire) with fakes, one section per kind:
//   1. LOCK / visibility — the capture ended while the page was frozen; the page shown again revives it.
//   2. CALL — the OS interruption holds the revive; its end revives; a revive that fails is tried AGAIN (backoff).
//   3. CALL with no end delivered — the wait is bounded (`INTERRUPTION_CAP_MS`), then it revives.
//   4. ROUTE change (Bluetooth) — a live, unmuted track carrying exact zeros is dead air → revived; unknown is not.
//   5. FOCUS lost — the wire stopped carrying the capture → revived; the speaker that cannot sound is woken.
//   6. A capture that will not come back asks for ONE tap (alert + red mic); healing clears both.
//   7. A getUserMedia that never answers is bounded and its late stream closed.
//   9. A GATE on a healthy mic (exact zeros that no revive changes) is asked about once, then left to his tap or a
//      non-zero peak — never a revive loop; the heal hides only its own alert; no speaker beat without a live voice.
//
// Run: node tests/browser/unit/voice/test_every_interruption_ends_in_one_heal.mjs
// ============================================================================
import assert from "node:assert/strict";

const mem = new Map([["hb_lang", "en"]]);
globalThis.localStorage = { getItem: k => (mem.has(k) ? mem.get(k) : null),
                            setItem: (k, v) => mem.set(k, String(v)), removeItem: k => mem.delete(k) };
globalThis.fetch = async () => ({ ok: true, json: async () => ({}), text: async () => "" });
globalThis.document = { documentElement: { lang: "en", setAttribute(){}, style: { setProperty(){} } },
                        querySelectorAll: () => [], querySelector: () => null, addEventListener(){} };
globalThis.window = { addEventListener(){}, location: { href: "http://localhost/" } };

const store = await import("../../../../frontend/app/core/store.js?v=2");
const heal = await import("../../../../frontend/app/services/voice-heal.js?v=1");
const { boundedAcquire, createMicDevice } = await import("../../../../frontend/app/services/mic-device.js?v=1");
const { createVoiceHeal, DEAD_AIR_MS, INTERRUPTION_CAP_MS, MUTED_GRACE_MS, BACKOFF_MS, TELL_AFTER, SPK_WAKE_MS } = heal;

store.setStarted(true); store.setMicMuted(false);

// One rig per section: a fake capture, fake clock, a revive that answers what the section says.
function rig({ level = 0.02, wire = true, interrupted = false, reviveOk = [true] } = {}) {
  const r = { clock: 1_000_000, level, wire, interrupted, tr: { readyState: "live", muted: false, enabled: true },
              revives: [], recovers: [], wakes: [], reviveOk: [...reviveOk], owed: false, open: true };
  r.heal = createVoiceHeal({
    open: () => r.open, track: () => r.tr, owed: () => r.owed, level: async () => r.level, wire: () => r.wire,
    interrupted: () => r.interrupted, now: () => r.clock, setT: () => 0, clearT: () => {},
    wake: (why) => r.wakes.push(why),
    revive: async (why) => {
      r.revives.push(why);
      const ok = r.reviveOk.length ? r.reviveOk.shift() : true;
      if (ok) { r.tr = { readyState: "live", muted: false, enabled: true }; r.level = 0.02; r.wire = true; r.owed = false; }
      return ok;
    },
    recover: (why) => r.recovers.push(why),
  });
  r.run = async (ms, step = 1000) => { for (let t = 0; t < ms; t += step) { r.clock += step; await r.heal.tick(); } };
  return r;
}
const section = async (name, fn) => { await fn(); console.log("ok " + name); };

// ══ 1 · LOCK: the capture ended while the page was frozen; the page shown again revives it ══════════════════════
await section("lock", async () => {
  const r = rig();
  await r.run(3000);
  assert.deepEqual(r.revives, [], "a flowing capture is left alone");
  r.tr.readyState = "ended";            // iOS ended it while frozen: no event reached the page
  r.heal.poke("visible");               // the page comes back to the front
  await r.heal.tick();
  assert.deepEqual(r.revives, ["heal_track_ended"], "the page shown again revives an ended capture at once");
  await r.run(5000);
  assert.equal(r.revives.length, 1, "once it flows, nothing more is tried");
});

// ══ 2 · CALL: held while the OS holds the audio; its end revives; a failed revive is tried again ══════════════
await section("call", async () => {
  const r = rig({ interrupted: true, reviveOk: [false, true] });
  r.tr.muted = true;                     // the call mutes the capture
  await r.run(20000);
  assert.deepEqual(r.revives, [], "no capture is asked for while the call holds the audio (it would be born muted)");
  r.interrupted = false;                 // the call ends
  await r.run(1000);
  assert.deepEqual(r.revives, ["heal_track_muted"], "the end of the call revives the capture");
  await r.run(BACKOFF_MS[1] - 1000);
  assert.equal(r.revives.length, 1, "a failed revive waits its backoff");
  await r.run(2000);
  assert.equal(r.revives.length, 2, "and is TRIED AGAIN — a failed revive is never the last word (measured: 63 s deaf)");
  await r.run(10000);
  assert.equal(r.revives.length, 2, "healed: nothing more");
});

// ══ 3 · CALL whose end iOS never delivers: the wait is bounded ═════════════════════════════════════════════════
await section("call_no_end", async () => {
  const r = rig({ interrupted: true });
  r.tr.muted = true;
  await r.run(INTERRUPTION_CAP_MS - 2000);
  assert.deepEqual(r.revives, [], "inside the cap the interruption is believed");
  await r.run(MUTED_GRACE_MS + 4000);
  assert.equal(r.revives.length, 1, "past the cap the end is presumed lost and the capture revived");
});

// ══ 4 · ROUTE change: dead air on a live, unmuted track; unknown is not dead ═══════════════════════════════════
await section("route", async () => {
  const r = rig({ level: 0 });           // the car took the route: the track looks live, the wire carries zeros
  await r.run(DEAD_AIR_MS - 1000);
  assert.deepEqual(r.revives, [], "a moment of exact zeros is given its grace");
  await r.run(2000);
  assert.deepEqual(r.revives, ["heal_dead_air"], "digital silence past the grace is a dead capture, whatever its flags say");
  const u = rig({ level: null });        // nothing can read a level: the context does not run, the sender says nothing
  await u.run(DEAD_AIR_MS * 3);
  assert.deepEqual(u.revives, [], "unknown is never taken for dead");
  const q = rig({ level: 0.0004 });      // a quiet car: a noise floor, not zeros
  await q.run(DEAD_AIR_MS * 3);
  assert.deepEqual(q.revives, [], "a quiet room is not dead air");
});

// ══ 5 · FOCUS lost: the wire stopped carrying the capture; a speaker that cannot sound is woken ═══════════════
await section("focus", async () => {
  const r = rig({ wire: false });
  await r.run(MUTED_GRACE_MS + 1000);
  assert.deepEqual(r.revives, ["heal_wire_closed"], "a publication that does not carry the open mic is revived");
  const s = rig();
  store.setDeviceConds({ mic: {}, spk: { context_interrupted: "AudioContext=interrupted" } });
  await s.run(SPK_WAKE_MS * 2);
  assert.ok(s.wakes.length >= 2, "a speaker that cannot sound is woken on the beat, not only on an event");
  assert.ok(s.wakes.length <= 3, "and bounded to one wake per SPK_WAKE_MS");
  store.setDeviceConds({ mic: {}, spk: {} });
  const before = s.wakes.length;
  await s.run(SPK_WAKE_MS * 2);
  assert.equal(s.wakes.length, before, "a healthy speaker is left alone");
  const o = rig();
  o.open = false;                        // no live voice: nothing to wake the speaker for
  store.setDeviceConds({ mic: {}, spk: { context_interrupted: "AudioContext=interrupted" } });
  await o.run(SPK_WAKE_MS * 3);
  assert.deepEqual(o.wakes, [], "the speaker beat runs only while the voice is up");
  store.setDeviceConds({ mic: {}, spk: {} });
  const t = rig({ reviveOk: [true] });   // a transient refusal at start: the real mic is owed
  t.owed = true;
  await t.run(1000);
  assert.deepEqual(t.revives, ["heal_transient"], "a chat-only stream standing in for a mic not taken yet is revived");
});

// ══ 6 · a capture that will not come back asks for ONE tap; healing clears the ask ═══════════════════════════
await section("tap", async () => {
  const r = rig({ level: 0, reviveOk: Array(TELL_AFTER + 5).fill(false) });
  await r.run(DEAD_AIR_MS + 1000);
  assert.equal(store.alert(), null, "one failure does not interrupt him");
  await r.run(BACKOFF_MS.slice(0, TELL_AFTER + 1).reduce((a, b) => a + b, 0) + 2000);
  const a = store.alert();
  assert.ok(a && a.msg && typeof a.onClick === "function", "a capture that will not come back says so and asks for one tap");
  assert.equal(store.micHealth().ok, false, "and the mic shows red (its tap is the recover door)");
  a.onClick();
  assert.deepEqual(r.recovers, ["heal_tap"], "the tap runs the mic's recover door inside the gesture");
  r.reviveOk = [true];
  await r.run(BACKOFF_MS[BACKOFF_MS.length - 1] + 2000);
  assert.equal(store.micHealth().ok, true, "healed: the mic is no longer red");
});

// ══ 7 · a getUserMedia that never answers is bounded, and its late stream is closed ══════════════════════════
await section("acquire", async () => {
  let resolve; const late = new Promise((r) => { resolve = r; });
  await assert.rejects(boundedAcquire(late, 20), (e) => e.name === "AcquireTimeout", "a device that never answers fails");
  const tr = { stopped: false, stop() { this.stopped = true; } };
  resolve({ getTracks: () => [tr] }); await new Promise((r) => setTimeout(r, 5));
  assert.equal(tr.stopped, true, "the stream that arrives late is closed, never left lit");
  const s = { getTracks: () => [] };
  assert.equal(await boundedAcquire(Promise.resolve(s), 50), s, "an answer in time is the stream");
});

// ══ 8 · a revived capture OFF the wire (the publication gone after a focus loss) is published again ═══════════
await section("rewire", async () => {
  let wired = false, republished = 0;
  const tr = () => ({ readyState: "live", muted: false, enabled: true, stop() {} });
  const st = (t) => ({ getAudioTracks: () => [t], getTracks: () => [t] });
  let cur = st(tr());
  const dev = createMicDevice({
    acquire: async () => st(tr()), adopt: async (s) => { cur = s; }, current: () => cur, wait: async () => {}, now: () => 0,
    probe: async () => ({ ended: false, muted: false, wired, level: 0.2 }),
    republish: async () => { republished++; wired = true; }, roomUp: () => true, soften: async () => false,
  });
  assert.equal(await dev.revive(() => false, { force: true }), true, "the capture comes back");
  assert.equal(republished, 1, "a capture the wire does not carry is published again, never believed");
});

// ══ 9 · a GATE on a healthy mic: zeros no revive changes are asked about once, never looped ═══════════════════
await section("gate", async () => {
  store.hideAlert(); store.setDeviceConds({ mic: {}, spk: {} });
  const r = rig({ level: 0, reviveOk: Array(50).fill(false) });   // a noise gate / input volume 0: zeros, mic fine
  await r.run(DEAD_AIR_MS + BACKOFF_MS.slice(0, TELL_AFTER + 1).reduce((a, b) => a + b, 0) + 3000);
  assert.equal(r.revives.length, TELL_AFTER, "dead air is revived until the tap is asked");
  assert.ok(store.alert(), "and the tap is asked");
  await r.run(120000);
  assert.equal(r.revives.length, TELL_AFTER, "after the ask, zeros are NOT revived again and again (a gate is not a loop)");
  r.level = 0.01;                        // he speaks past the gate
  await r.run(2000);
  assert.equal(store.alert(), null, "a non-zero peak clears the ask");
  assert.equal(store.micHealth().ok, true, "and the mic is no longer red");
  const e = rig({ reviveOk: Array(50).fill(false) });   // an ENDED capture keeps its unbounded retry
  e.tr.readyState = "ended";
  await e.run(120000);
  assert.ok(e.revives.length > TELL_AFTER + 2, "an ended capture is retried for as long as it stays dead");
  store.hideAlert(); store.setDeviceConds({ mic: {}, spk: {} });
  const m = rig({ level: 0, reviveOk: Array(50).fill(false) });   // its own alert, and only its own
  await m.run(DEAD_AIR_MS + BACKOFF_MS.slice(0, TELL_AFTER + 1).reduce((a, b) => a + b, 0) + 3000);
  store.showAlert("another piece's warning", () => {});
  m.level = 0.01;
  await m.run(2000);
  assert.equal(store.alert()?.msg, "another piece's warning", "healing hides only the heal's own alert");
  store.hideAlert();
});

console.log("ALL OK");
