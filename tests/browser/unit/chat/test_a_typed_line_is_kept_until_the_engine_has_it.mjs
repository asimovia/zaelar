// test_a_typed_line_is_kept_until_the_engine_has_it.mjs — the outbox (frontend/app/services/outbox.js).
// Live 2026-11-08: a request typed during an engine stall went down a data channel nobody was listening on, the
// in-memory queue died with the reload, and the next session greeted him. A line is kept until `/api/chat` says ok.
import assert from "node:assert/strict";
import { createOutbox, OUTBOX_KEY, OUTBOX_TTL_MS } from "../../../../frontend/app/services/outbox.js";

function store() { const m = new Map(); return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)) }; }
const flush = () => new Promise((r) => setTimeout(r, 0));

// 1 · delivered → gone
{
  const s = store(), sent = [];
  const ob = createOutbox({ storage: s, send: async (t) => { sent.push(t); return { ok: true }; }, schedule: () => 1 });
  ob.add("put some music here");
  await flush();
  assert.deepEqual(sent, ["put some music here"]); assert.equal(ob.size(), 0);
}
// 2 · the engine cannot take it (network) → kept, a retry is scheduled, and a RELOAD (a new outbox on the same
//     storage) delivers it
{
  const s = store(); let timers = 0;
  const down = createOutbox({ storage: s, send: async () => ({ ok: false, reason: "network" }), schedule: () => ++timers });
  down.add("vicios ocultos, her music");
  await flush();
  assert.equal(down.size(), 1, "the line survives the failure"); assert.ok(timers >= 1, "and is tried again");
  const sent = [];
  const reloaded = createOutbox({ storage: s, send: async (t) => { sent.push(t); return { ok: true }; }, schedule: () => 1 });
  await reloaded.drain();
  assert.deepEqual(sent, ["vicios ocultos, her music"]); assert.equal(reloaded.size(), 0);
}
// 3 · no session yet → the session is brought up and the line waits for it
{
  const s = store(); let up = 0;
  const ob = createOutbox({ storage: s, send: async () => ({ ok: false, reason: "no_session" }), onNoSession: () => up++, schedule: () => 1 });
  ob.add("hello");
  await flush();
  assert.equal(up, 1); assert.equal(ob.size(), 1);
}
// 4 · an old line is not an order any more
{
  const s = store(); let t = 1_000_000;
  const ob = createOutbox({ storage: s, send: async () => ({ ok: false, reason: "network" }), now: () => t, schedule: () => 1 });
  ob.add("stale");
  await flush();
  t += OUTBOX_TTL_MS + 1;
  assert.equal(ob.size(), 0);
  assert.ok(JSON.parse(s.getItem(OUTBOX_KEY)).length <= 1);
}
// 5 · order is kept: the second line waits for the first
{
  const s = store(), sent = []; let fail = true;
  const ob = createOutbox({ storage: s, send: async (t) => { if (fail) return { ok: false, reason: "network" }; sent.push(t); return { ok: true }; }, schedule: () => 1 });
  ob.add("one"); await flush(); ob.add("two"); await flush();
  fail = false; await ob.drain();
  assert.deepEqual(sent, ["one", "two"]);
}
// 6 · a line keeps its id on his wall (`cid`, INI-042 #49) through a failure and a reload: every try sends the same one
{
  const s = store(), tries = [];
  const down = createOutbox({ storage: s, send: async (t, cid) => { tries.push([t, cid]); return { ok: false, reason: "network" }; }, schedule: () => 1 });
  down.add("w1", "c_abc");
  await flush();
  const reloaded = createOutbox({ storage: s, send: async (t, cid) => { tries.push([t, cid]); return { ok: true }; }, schedule: () => 1 });
  await reloaded.drain();
  assert.deepEqual(tries, [["w1", "c_abc"], ["w1", "c_abc"]]);
}
// 7 · the pipeline is not ready (`hold`) → nothing is sent, the line is kept, and it goes the moment the hold lifts
{
  const s = store(), sent = []; let held = true;
  const ob = createOutbox({ storage: s, hold: () => held, send: async (t) => { sent.push(t); return { ok: true }; }, schedule: () => 1 });
  ob.add("while connecting"); await flush();
  assert.deepEqual(sent, []); assert.equal(ob.size(), 1);
  held = false; await ob.drain();
  assert.deepEqual(sent, ["while connecting"]); assert.equal(ob.size(), 0);
}
// A pending view goes first. A stalled reporter cannot lose or indefinitely hold a typed line.
{
  const sent = [];
  let release;
  const ob = createOutbox({storage: store(), beforeSend: () => new Promise(resolve => { release = resolve; }),
    maxWait: 40, send: async (text, cid) => { sent.push([text, cid]); return {ok: true}; }});
  ob.add("first", "c1"); await flush();
  assert.equal(sent.length, 0);
  release(); await flush();
  assert.deepEqual(sent, [["first", "c1"]]);
  ob.add("next", "c2");
  await new Promise(resolve => setTimeout(resolve, 80));
  assert.deepEqual(sent, [["first", "c1"], ["next", "c2"]]);
  assert.equal(ob.size(), 0);
}
{
  const order = [];
  const ob = createOutbox({storage: store(), beforeSend: async () => {
    await new Promise(resolve => setTimeout(resolve, 400));
    order.push("view");
  }, send: async () => { order.push("line"); return {ok: true}; }});
  ob.add("after a slow view", "c3");
  await new Promise(resolve => setTimeout(resolve, 460));
  assert.deepEqual(order, ["view", "line"]);
}
console.log("ok");
