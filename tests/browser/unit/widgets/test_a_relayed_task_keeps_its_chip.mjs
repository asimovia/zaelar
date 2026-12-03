// ============================================================================
// test_a_relayed_task_keeps_its_chip.mjs — one chip per ROW, across its rounds.
//
// A long errand can need a second round: its session ends `relevada` and a new session, with a new id, continues the
// SAME row. The chips were keyed on the session id, so the first one went out and another was born — one request
// looked like two processes — and a board read between the two rounds added a third, keyed on the row id.
//
// It MOUNTS the real store and the real SSE handler and replays a baton being passed.
// Run: node tests/browser/unit/widgets/test_a_relayed_task_keeps_its_chip.mjs
// ============================================================================
import assert from "node:assert/strict";

const mem = new Map([["hb_lang", "en"], ["hb_i18n_en", JSON.stringify({})]]);
globalThis.localStorage = {
  getItem: k => (mem.has(k) ? mem.get(k) : null),
  setItem: (k, v) => mem.set(k, String(v)),
  removeItem: k => mem.delete(k),
};
let board = [];
globalThis.fetch = async (u) => ({ ok: true, json: async () => (String(u).startsWith("/api/tasks") ? { tasks: board } : {}),
                                   text: async () => "" });
globalThis.document = { documentElement: { lang: "en", setAttribute(){}, style: { setProperty(){} } },
                        querySelectorAll: () => [], querySelector: () => null,
                        addEventListener(){}, createElement: () => ({ style:{}, classList:{ add(){}, remove(){} },
                                                                      appendChild(){}, setAttribute(){} }),
                        head: { appendChild(){} }, body: { appendChild(){} } };
globalThis.window = { addEventListener(){}, location: { href: "http://localhost/" } };

let sink = null;
globalThis.EventSource = class { constructor(){ sink = this; } };

const store = await import("../../../../frontend/app/core/store.js?v=2");
const { openSSE } = await import("../../../../frontend/app/services/sse.js?v=2");
openSSE({ show(){}, close(){}, closeAll(){}, refreshData(){}, createWidget(){}, modifyWidget(){}, onDeleted(){},
          showConfirm(){}, hideConfirm(){}, move(){}, resize(){}, fullscreen(){}, refreshRegistry(){} });
const push = (obj) => sink.onmessage({ data: JSON.stringify(obj) });
const live = () => (store.tasks() || []).filter(t => !t.done && !t.internal);
const ids = () => live().map(t => String(t.id)).sort();
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const ROW = "07bd6a-1";
const row = (session, extra = {}) => ({ id: ROW, state: "running", title: "Book the inspection",
                                        ...(session ? { session } : {}), ...extra });
const clear = async () => { board = []; store.reconcileTasks([]); await sleep(10); store.setTasks([]); };

// ── the baton, as the events tell it: round 1 ends `relevada`, round 2 is named and starts ──
board = [row("1")];
push({ kind: "task", label: "start", id: "1", text: "Thinking…" });
push({ kind: "task", label: "🏷️ encargo nombrado", id: "1", text: "Book the inspection" });
store.reconcileTasks(board);
const born = live()[0];
assert.equal(live().length, 1);

board = [row("")];                                   // between rounds the row is alive and no session carries it
push({ kind: "task", label: "end", id: "1", status: "relevada", handoff: "context" });
await sleep(1300);                                   // past the «done» flash an ending would have cleared it on
assert.equal(live().length, 1, "the chip went out with its first round");

// the board read that `end` triggers lands in the gap: still that one chip, not a second one keyed on the row
store.reconcileTasks(board);
assert.equal(live().length, 1, `a board read between rounds made a twin: ${JSON.stringify(ids())}`);
assert.equal(live()[0].startedAt, born.startedAt, "it is the same chip, not a new one");

board = [row("2")];
push({ kind: "task", label: "🏷️ encargo nombrado", id: "2", text: "Book the inspection" });
push({ kind: "task", label: "start", id: "2", text: "Thinking…" });
assert.deepEqual(ids(), ["2"], "the next round was born as a second chip");
assert.equal(live()[0].side, born.side);
assert.equal(live()[0].hue, born.hue);
push({ kind: "task", label: "phase", id: "2", text: "reading the page" });
assert.equal(live()[0].note, "reading the page", "the round's activity shows inside the chip");
store.reconcileTasks(board);
assert.deepEqual(ids(), ["2"]);

// the row's real ending clears its one chip
board = [];
push({ kind: "task", label: "end", id: "2", status: "done" });
await sleep(1300);
assert.equal(live().length, 0);
await clear();

// ── the board alone settles it: the round-2 events were missed (a reconnect), the row names its new session ──
board = [row("1")];
push({ kind: "task", label: "start", id: "1", text: "Thinking…" });
store.reconcileTasks(board);
push({ kind: "task", label: "end", id: "1", status: "relevada" });
board = [row("2")];
store.reconcileTasks(board);
assert.deepEqual(ids(), ["2"], "the chip follows its row to the session that carries it now");
push({ kind: "task", label: "phase", id: "2", text: "second round" });
assert.equal(live().length, 1);
await clear();

// ── a baton nobody picked up: the row is gone from the board, so is its chip ──
board = [row("1")];
push({ kind: "task", label: "start", id: "1", text: "Thinking…" });
store.reconcileTasks(board);
push({ kind: "task", label: "end", id: "1", status: "relevada" });
store.reconcileTasks([]);
assert.equal(live().length, 0, "a relayed chip outlived its row");
await clear();

// ── two batons in the air: an event cannot say whose round it is, so the board decides, one chip per row ──
const A = { id: "aaa-1", state: "running", title: "A" }, B = { id: "bbb-2", state: "running", title: "B" };
board = [{ ...A, session: "1" }, { ...B, session: "2" }];
push({ kind: "task", label: "start", id: "1", text: "A" });
push({ kind: "task", label: "start", id: "2", text: "B" });
store.reconcileTasks(board);
push({ kind: "task", label: "end", id: "1", status: "relevada" });
push({ kind: "task", label: "end", id: "2", status: "relevada" });
board = [{ ...A, session: "4" }, { ...B, session: "3" }];
push({ kind: "task", label: "start", id: "3", text: "B" });
push({ kind: "task", label: "start", id: "4", text: "A" });
store.reconcileTasks(board);
assert.deepEqual(ids(), ["3", "4"], `one chip per row: ${JSON.stringify(live().map(t => [t.id, t.row]))}`);
assert.deepEqual(live().map(t => t.title).sort(), ["A", "B"]);
await clear();

// ── an unrelated errand that starts while a baton is in the air does not keep the relayed row's chip ──
board = [{ ...A, session: "1" }];
push({ kind: "task", label: "start", id: "1", text: "A" });
store.reconcileTasks(board);
push({ kind: "task", label: "end", id: "1", status: "relevada" });
push({ kind: "task", label: "start", id: "5", text: "B" });          // not A's round: a new errand
push({ kind: "task", label: "start", id: "6", text: "A" });          // A's round
board = [{ ...A, session: "6" }, { ...B, session: "5" }];
store.reconcileTasks(board);
assert.deepEqual(ids(), ["5", "6"]);
assert.deepEqual(live().map(t => `${t.id}:${t.title}`).sort(), ["5:B", "6:A"]);

console.log("ok — a relayed task keeps its chip");
process.exit(0);
