// ============================================================================
// test_the_voice_comes_back_by_one_policy.mjs — the client's recovery ladder (voz a tope V3, node 3.252).
//
// THE CLASS. A local fault was cured with a whole new session, and the way back from a real drop was broken:
//   · the desktop retried a dropped room only `if (started)`, right after the stop that cleared it → never came back;
//   · the phone restarted from an effect that READ `started`, so a drop or a failed start relaunched at once;
//   · the agent leaving a room that stayed `Connected` went unseen: deaf until the lock expired (session 25e4c7d0);
//   · a revived mic that did not flow restarted the session even with the room connected.
// Driven over the REAL modules (`voice-arrival.js`, `mic-device.js`, `core/reactive.js`) and over the real text of
// `session-lk.js::_agentLeft` and the phone shell's ⏻ effect, with injected timers.
//
//   · a mic refused for a moment at start (iOS NotReadableError mid-interruption) left a chat-only session deaf for good.
// Run: node tests/browser/unit/voice/test_the_voice_comes_back_by_one_policy.mjs [reconnect|agent_left|mic|silent]
// ============================================================================
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ROOT = new URL("../../../../", import.meta.url);
const read = (p) => readFileSync(new URL(p, ROOT), "utf8");
const A = await import("../../../../frontend/app/services/voice-arrival.js?v=1");
const { createMicDevice } = await import("../../../../frontend/app/services/mic-device.js?v=1");
const R = await import("../../../../frontend/app/core/reactive.js?v=2");
const LK = read("frontend/app/services/session-lk.js");

function block(src, from) {          // the text from `from` to its matching closing brace
  let i = src.indexOf("{", from), depth = 0;
  for (let j = i; j < src.length; j++) {
    if (src[j] === "{") depth++;
    else if (src[j] === "}" && --depth === 0) return src.slice(from, j + 1);
  }
  throw new Error("unbalanced");
}
function clock() {                    // fake timers: `tick(ms)` runs what is due
  let t = 0, id = 0; const q = new Map();
  return {
    setT: (fn, ms) => { q.set(++id, { fn, at: t + ms }); return id; },
    clearT: (k) => q.delete(k),
    tick(ms) { t += ms; for (const [k, v] of [...q]) if (v.at <= t) { q.delete(k); v.fn(); } },
  };
}
const only = process.argv[2];
const section = (name, fn) => (!only || only === name) && fn();

// ── 1 · a dropped room with the intention standing → ONE start(), after the backoff; both shells ─────────────────────
await section("reconnect", async () => {
  const c = clock(); let want = true, starts = 0, alerts = 0;
  const rec = A.createReconnect({ want: () => want, start: () => { starts++; }, onExhausted: () => alerts++, setT: c.setT, clearT: c.clearT });
  assert.equal(rec.schedule(), true, "a room that fell while he wants the voice is asked for again");
  assert.equal(rec.schedule(), false, "a second drop while one start is queued queues nothing more");
  c.tick(999); assert.equal(starts, 0, "not at once: the first step of the backoff is waited");
  c.tick(1); assert.equal(starts, 1, "one start() after the first step");
  rec.schedule(); c.tick(1999); assert.equal(starts, 1, "a failed start waits the NEXT step, longer");
  c.tick(1); assert.equal(starts, 2);
  rec.connected(); rec.schedule(); c.tick(1000); assert.equal(starts, 3, "a connected room starts the steps again");
  rec.now(500); c.tick(500); assert.equal(starts, 4, "the network back / the page shown: now, not at the next step");
  want = false; assert.equal(rec.schedule(), false, "⏻ off: no intention, no reconnect"); c.tick(60000); assert.equal(starts, 4);
  want = true; rec.schedule(); want = false; c.tick(60000); assert.equal(starts, 4, "an intention dropped while queued cancels it");
  want = true; rec.connected(); const before = starts;
  for (let i = 0; i < A.RECONNECT_BACKOFF_MS.length; i++) { rec.schedule(); c.tick(8000); }
  assert.equal(alerts, 0, "inside the window: «reconnecting…», no alarm");
  rec.schedule(); c.tick(8000);
  assert.equal(alerts, 1, "past the window it says so"); assert.equal(starts - before, A.RECONNECT_BACKOFF_MS.length + 1, "and keeps trying");

  // the session wires the policy to HIS INTENTION, never to `started` (the stop that tears a fallen room down clears it)
  assert.match(LK, /want: \(\) => _want && !_blockedRetry && !asleep\(\),/, "the policy reads _want");
  assert.match(LK, /room\.on\(RoomEvent\.Disconnected, \(\) => \{ if \(room === _r && started\) autoReconnect\(/);
  const stop = block(LK, LK.indexOf("export async function stop()"));
  const down = block(LK, LK.indexOf("async function _down()"));
  assert.ok(/_want = false;/.test(stop) && !/_want = false/.test(down), "only HIS stop clears the intention; a fallen room's teardown keeps it");
  const ar = block(LK, LK.indexOf("function autoReconnect("));
  assert.ok(/_down\(\);/.test(ar) && /_rec\.schedule\(\);/.test(ar) && !/\bstop\(\)/.test(ar), "a drop tears down with _down, then schedules");
  for (const ev of ['"online"', '"pageshow"', '"visibilitychange"']) assert.ok(LK.includes(`addEventListener(${ev}`), `${ev} brings the voice back`);

  // the phone shell: a start that fails is not relaunched by the ⏻ effect (it is the policy's, with its backoff)
  const MAIN = read("frontend/mobile/app/main.js");
  const fnAt = MAIN.indexOf("function ensureVoice()");
  const anchor = MAIN.indexOf("if (store.powerOff() || store.langOnboardOpen() || consent.pending()) return;");
  assert.ok(fnAt >= 0 && anchor >= 0, "the phone's ensureVoice / ⏻ effect moved: this test would be watching nothing");
  const src = block(MAIN, fnAt) + "\n" + block(MAIN, MAIN.lastIndexOf("createEffect(() => {", anchor)) + ");";
  const sig = (v) => R.createSignal(v);
  const [powerOff, setPowerOff] = sig(false), [lang] = sig(false), [pending] = sig(false), [cons] = sig(false);
  const [started, setStarted] = sig(false), [starting, setStarting] = sig(false);
  const store = { powerOff, langOnboardOpen: lang, powerOnPending: pending, started, starting };
  let mstarts = 0; const answers = [];
  const session = { start() { mstarts++; setStarting(true); setStarted(true); answers.push(() => { setStarted(false); setStarting(false); }); return Promise.resolve(); } };
  new Function("createEffect", "untrack", "store", "session", "consent", src)(R.createEffect, R.untrack, store, session, { pending: cons });
  assert.equal(mstarts, 1, "the phone starts the voice once at boot");
  for (let i = 0; i < 20 && answers.length; i++) answers.shift()();
  assert.equal(mstarts, 1, `a dropped/failed start was relaunched by the phone's effect ${mstarts - 1} times, with no backoff`);
  setPowerOff(true); setPowerOff(false); assert.equal(mstarts, 2, "⏻ coming back ON still brings the voice up");
  console.log("ok reconnect");
});

// ── 2 · the agent leaves a room that is still connected → the empty-room way out (`_noAgent`), bounded ───────────────
await section("agent_left", async () => {
  assert.ok(LK.includes("room.on(RoomEvent.ParticipantDisconnected, (p) => _agentLeft(_r, p));"), "the room's departures reach _agentLeft");
  const src = block(LK, LK.indexOf("function _agentLeft("));
  const run = (env) => new Function(...Object.keys(env), `${src}\nreturn _agentLeft;`)(...Object.values(env));
  const room = { remoteParticipants: new Map() };
  const did = [];
  const env = { room, started: true, arrival: A, asleep: () => false, api: { clientLog: (l) => did.push(l) },
                _down: () => { did.push("down"); return Promise.resolve(); }, _noAgent: (r) => did.push("noAgent:" + r), _agentRetry: "agentRetry" };
  const agent = { identity: "agent-AJ_x", isAgent: true }, person = { identity: "phone-1" };
  run(env)(room, agent); await new Promise((r) => setImmediate(r));
  assert.deepEqual(did, ["🤖 agent left the room", "down", "noAgent:agentRetry"], "an agent leaving a connected room is an empty room");
  did.length = 0;
  run(env)(room, person); await new Promise((r) => setImmediate(r));
  assert.deepEqual(did, [], "a person leaving is not the agent leaving");
  room.remoteParticipants.set("b", { identity: "agent-other" });
  run(env)(room, agent); await new Promise((r) => setImmediate(r));
  assert.deepEqual(did, [], "another agent still in the room: nothing to do");
  room.remoteParticipants.clear();
  run({ ...env, started: false })(room, agent); run(env)({ other: 1 }, agent); run({ ...env, asleep: () => true })(room, agent);
  await new Promise((r) => setImmediate(r));
  assert.deepEqual(did, [], "our own teardown, an old room, a sleeping tab: nothing");
  console.log("ok agent_left");
});

// ── 3 · a revive with the room connected repairs the smallest thing and never restarts the session ──────────────────
await section("mic", async () => {
  const track = (o = {}) => ({ readyState: "live", muted: false, enabled: true, stop() { this.readyState = "ended"; }, ...o });
  const stream = (tr) => ({ getAudioTracks: () => [tr], getTracks: () => [tr] });
  const mk = (o) => {
    const log = [], n = { acquire: 0, restart: 0 };
    let cur = stream(track());
    const dev = createMicDevice({
      acquire: async () => { n.acquire++; return stream(track()); }, adopt: async (s) => { cur = s; },
      current: () => cur, log: (w) => log.push(w), wait: async () => {}, now: () => 0,
      probe: async () => ({ ended: false, muted: false, level: o.flowing ? 0.2 : 0 }),
      republish: async () => {}, restart: async () => { n.restart++; }, ...o.dev,
    });
    return { dev, log, n };
  };
  // the track in place first: no new capture when it flows again
  let m = mk({ flowing: true, dev: { soften: async () => true, roomUp: () => true } });
  assert.equal(await m.dev.revive(), true); assert.equal(m.n.acquire, 0, "a track that flows again in place needs no new capture");
  assert.ok(m.log.includes("revived_in_place"));
  // a capture that never flows, room connected → no restart, ever
  m = mk({ flowing: false, dev: { soften: async () => false, roomUp: () => true } });
  assert.equal(await m.dev.revive(), false);
  assert.equal(m.n.restart, 0, "a connected room is never torn down for its mic");
  assert.ok(m.log.includes("not_flowing_room_up"));
  // the room is NOT connected → the old last rung stands
  m = mk({ flowing: false, dev: { roomUp: () => false } });
  await m.dev.revive(); assert.equal(m.n.restart, 1, "without a connected room the last rung still restarts");
  // the session hands in both
  assert.match(LK, /roomUp: \(\) => !!room && room\.state === ConnectionState\.Connected,/);
  assert.match(LK, /soften: async \(\) => \{/);
  console.log("ok mic");
});

// ── 4 · a TRANSIENT refusal at start: the real mic replaces the silent track in the same room, later ─────────────────
await section("silent", async () => {
  const track = (o = {}) => ({ readyState: "live", muted: false, enabled: true, stop() { this.readyState = "ended"; }, ...o });
  const stream = (tr, o = {}) => Object.assign({ getAudioTracks: () => [tr], getTracks: () => [tr] }, o);
  const silentTr = track({ label: "MediaStreamAudioDestinationNode" });
  let cur = stream(silentTr, { __silent: true, __transient: true });
  const n = { acquire: 0, restart: 0, adopted: null };
  const dev = createMicDevice({
    acquire: async () => { n.acquire++; return stream(track({ label: "iPhone Microphone" })); },
    adopt: async (s) => { n.adopted = s; cur = s; }, current: () => cur, wait: async () => {}, now: () => 0,
    probe: async () => ({ ended: false, muted: false, level: 0.3 }), republish: async () => {},
    restart: async () => { n.restart++; }, roomUp: () => true,
    soften: async () => false,
  });
  // the session's own `_reviveMic`, over the real device: a transient silent stream is revived, a denied one is not
  const src = block(LK, LK.indexOf("function _reviveMic("));
  const did = [];
  const env = { started: true, mic: { muted: () => false }, _gen: 1, _micDevice: dev, api: { clientLog: (l) => did.push(l) },
                _realMic: { cancel: () => did.push("cancel") }, health: { micCaptureResult: () => did.push("health") },
                store: { setMicBlocked: (b) => did.push("blocked:" + b.show) } };
  const revive = (st) => new Function(...Object.keys(env), "stream", `${src}\nreturn _reviveMic;`)(...Object.values(env), st);
  assert.equal(await revive(stream(track(), { __silent: true }))("lost"), false, "a permanent denial keeps the chat-only session");
  assert.equal(n.acquire, 0, "and never asks the browser again on its own");
  assert.equal(await revive(cur)("retry", { force: true }), true, "a transient refusal: the real mic is taken");
  assert.equal(n.acquire, 1); assert.equal(n.adopted.getAudioTracks()[0].label, "iPhone Microphone", "the real capture is adopted (replaceTrack)");
  assert.equal(n.restart, 0, "in the same room: no restart, no new room");
  assert.equal(silentTr.readyState, "ended", "the silent track is closed once the real one is in");
  assert.ok(did.includes("🎙️ real mic taken") && did.includes("cancel") && did.includes("blocked:false"), "the retries stop and the mic is no longer shown blocked");
  // the session marks it, retries it with backoff, and asks again on the way back to the front / on a route change
  assert.match(LK, /const _TRANSIENT_MIC = new Set\(\["NotReadableError", "AbortError"\]\);/);
  assert.match(LK, /captured\.__transient = _TRANSIENT_MIC\.has\(err\.name\);/);
  assert.match(LK, /if \(captured\.__transient\) _realMic\.schedule\(\);/);
  for (const ev of ["visible", "pageshow", "devicechange"]) assert.ok(LK.includes(`_realMicNow("${ev}")`), `${ev} asks for the real mic`);
  console.log("ok silent");
});
