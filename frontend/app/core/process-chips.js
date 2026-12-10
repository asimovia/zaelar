// ============================================================================
// process-chips.js — the chips of the processes that are running: one per ROW of the task board.
//
// Part of the store (`store.js` re-exports it; nobody imports this file directly): the `tasks` signal, the SSE
// `task` events that move it, and the reconcile against the engine's live board (`/api/tasks?scope=live`).
// ============================================================================
import { createSignal } from "./reactive.js?v=2";

// ---- background activity indicators (liquid blobs FLANKING the orb, left & right) ----
// Every in-flight SlowBrain task (widget build/modify, web task, memory, deep reasoning) becomes ONE liquid blob +
// a short gerund label ("Creando un widget…") placed in a PRECISE zone to the LEFT or RIGHT of the orb — never on
// top of the orb, the captions above it, or the connection line at the bottom-left (that scattered-everywhere
// layout was the operator's complaint). New tasks alternate sides (balance left↔right) and STACK vertically inside
// their zone. Fed by SSE "task" events (kind "task", label start/end) from nucleo/dispatch.py. Side + breathing
// phase are frozen at start so the blob doesn't jump on re-render. On end it flashes "done", then clears.
// NOT a floating toast — it's ambient background-activity, no message content, tied to the canvas.
// V2-608 F7 — a task carries TWO texts, because they answer two different questions and only one of them may
// move. `title` is the errand's NAME (V2-530: a fragment of the dialogue, the same name the flow board and the
// worker share) — it is what the «Procesos» row is ABOUT, and it must hold still. `note` is what the worker is
// doing right now (phase / progress / plan) and changes every few seconds. They used to be ONE `text` field that
// every writer overwrote in turn, so the operator watched the row's TITLE mutate through «leyendo brickset.com…»
// and progress reports until the updates happened to stop — «no entiendo por qué el título ha ido cambiando».
export const [tasks, setTasks] = createSignal([]);   // [{ id, row, title, note, pct, startedAt, done, relayed, waiting, paused, side, delay, hue }]
// ONE CHIP PER ROW, ACROSS ITS ROUNDS. A session that ends `relevada` passed the baton: its row lives on and a new
// session, with a new id, continues it. The chip is the row's, so it stays lit (`relayTask`) and the first event that
// names an id no chip holds is its next round: the chip takes that id (`_heir`). With two batons in the air at once
// nobody can tell whose round it is from the event alone, so nothing is adopted and the board settles it by row
// (`reconcileTasks`).
export const relayTask = (id) => setTasks(xs => xs.map(t => String(t.id) === String(id) && !t.done ? { ...t, relayed: true } : t));
const _heir = (xs, id) => {
  if (xs.some(t => String(t.id) === String(id))) return xs;
  const waiting = xs.filter(t => t.relayed && !t.done);
  return waiting.length === 1 ? xs.map(t => t === waiting[0] ? { ...t, id, relayed: false } : t) : xs;
};
export const startTask = (id, title) => setTasks(xs => {
  xs = _heir(xs, id);
  // A settled name never downgrades back to the brief: the 🏷️ naming event can land before `start` does on a
  // reconnect, so an existing title wins over the one this event carries.
  if (xs.some(t => t.id === id)) return xs.map(t => t.id === id ? { ...t, title: t.title || title || "", done: false } : t);
  const live = xs.filter(t => !t.done);                   // balance across the two zones by ACTIVE count
  const onLeft = live.filter(t => t.side === "l").length;
  const onRight = live.filter(t => t.side === "r").length;
  const side = onLeft <= onRight ? "l" : "r";             // fill the emptier side first (ties → left)
  const delay = -(Math.random() * 3).toFixed(2);          // desync the slow breathing so they don't pulse in unison
  const hue = Math.round((Math.random() * 2 - 1) * 38);   // ±38° hue-rotate → each blob a slightly different tint
  return [...xs, { id, title: title || "", note: "", startedAt: Date.now(), done: false, side, delay, hue }];
});
// The errand got its NAME (dispatch names it once, in the background — «🏷️ encargo nombrado»). This is the only
// writer allowed to REPLACE a non-empty title.
export const retitleTask = (id, title) => setTasks(xs => {
  if (!title) return xs;
  xs = _heir(xs, id);
  if (!xs.some(t => t.id === id)) return [...xs, { id, title, note: "", startedAt: Date.now(), done: false, side: "l", delay: 0, hue: 0 }];
  return xs.map(t => t.id === id ? { ...t, title } : t);
});
// Live activity (phase / declared plan). Touches `note`, NEVER `title`. Creates the row if the lifecycle events
// arrived out of order (a phase can beat `start` across a reconnect) — that was the old `startTask(phase)` call's
// one legitimate job, and the reason the title kept changing was that it did the rest of it too.
export const noteTask = (id, note) => setTasks(xs => {
  xs = _heir(xs, id);
  if (!xs.some(t => t.id === id)) return [...xs, { id, title: "", note: note || "", startedAt: Date.now(), done: false, side: "l", delay: 0, hue: 0 }];
  return xs.map(t => t.id === id ? { ...t, note: note || t.note, done: false } : t);
});
export const endTask = (id) => {
  setTasks(xs => xs.map(t => t.id === id ? { ...t, done: true } : t));   // settle to a solid teal dot…
  setTimeout(() => setTasks(xs => xs.filter(t => t.id !== id)), 1100);   // …then it clears
};
// V2-059: STRUCTURED progress from the brain worker → note + step/% (pct −1 = unknown). Idempotent create.
export const setTaskProgress = (id, note, pct, done, total) => setTasks(xs => {
  const tag = (total ? `${Math.min(done || 0, total)}/${total}` : "");
  const clean = (note || "").trim();
  xs = _heir(xs, id);
  if (!xs.some(t => t.id === id)) return [...xs, { id, title: "", note: clean, startedAt: Date.now(), done: false, side: "l", delay: 0, hue: 0, pct, stepTag: tag }];
  return xs.map(t => t.id === id ? { ...t, note: clean || t.note, pct, stepTag: tag } : t);
});
// V2-038: RECONCILE the chips against the TRUTH (GET /api/tasks reads the server's RAM record). Upon (re)connecting,
// a server restart/crash may have left orphaned chips (a killed task that never emitted `end`) → here we
// drop those that no longer exist and mark `waiting` for the one awaiting the operator's response. End of the disconnected piece.
// 2026-08-18: also FILTER by `status` instead of assuming everything received is alive. The server no longer sends completed tasks
// (`dispatch.active_sessions` filters them), but this side cannot depend on that: every row entering here is rendered «in progress»,
// so a leaked `done` would resurrect the ghost chip we had just fixed — and would also COVER its own ✓ history row (ChatWall
// discards from history the ids that are alive). Two guards for the same truth, on both sides of the seam.
// V2-728 — the field is `state` (the task vocabulary) where it used to be `status` (the worker's). Keeping
// the OLD name working matters: the SSE path and an older server both still speak it, and a guard that
// silently stopped recognising a state would pass everything through — which is the ghost chip this line
// exists to stop, reintroduced by a rename.
const _LIVE_STATES = new Set(["pending", "running", "waiting", "queued"]);
const _isLive = (s) => {
  if (!s) return true;
  const st = s.state || s.status;
  return !st || _LIVE_STATES.has(st);
};
// The START, from whichever of the two shapes arrived. The durable row (V2-728) carries `started_at` in
// epoch SECONDS; the old RAM projection carried `age_s`, an elapsed count. Both still reach here — the
// route answers the first, an SSE-built chip neither — so this is the ONE place that reads the hour.
const _startedAt = (s, fallback) => {
  if (s && typeof s.started_at === "number" && s.started_at > 0) return s.started_at * 1000;
  if (s && typeof s.age_s === "number" && s.age_s >= 0) return Date.now() - s.age_s * 1000;
  return fallback;
};
// A live row answers to TWO ids: its durable `id` (the board, V2-728) and the per-process `session` id every SSE
// `task` event carries. Keyed on one only, the chip an event made and the chip a reconcile made were two chips for
// one task — the bar said «4» over a list of one, and a task's `end` cleared only one of its twins (demo
// 2026-10-22). The session id comes first: it is what the events that follow will name.
const _idsOf = (s) => [s && s.session, s && s.id].filter(v => v !== undefined && v !== null && v !== "").map(String);
export const reconcileTasks = (sessions) => {
  const rows = (sessions || []).filter(_isLive);
  const live = new Map();
  for (const s of rows) for (const k of _idsOf(s)) if (!live.has(k)) live.set(k, s);
  setTasks(xs => {
    // preserve/update the live ones; mark done (→ clear) those no longer in the truth — and ONE chip per row: twins
    // left by an earlier reconcile (one per id) collapse onto the first, the one the events name. A chip whose
    // session is gone still answers to its ROW while that row lives (a baton passed, the next round not born yet).
    const ids = new Set(xs.map(t => String(t.id)));
    const rowOf = (t) => live.get(String(t.id)) || (t.row ? live.get(String(t.row)) : undefined);
    const seen = new Set();
    const kept = xs.filter(t => {
      if (t.done) return true;
      const s = rowOf(t);
      if (!s) return false;
      const first = _idsOf(s).find(k => ids.has(k));      // the chip the events name, when it exists
      if (seen.has(s) || (first !== undefined && String(t.id) !== first)) return false;
      seen.add(s);
      return true;
    }).map(t => {
      const s = t.done ? live.get(String(t.id)) : rowOf(t);
      // The server is the one that knows the settled NAME (`title`, V2-530) and the real start (`age_s`) —
      // a chip created from an SSE event mid-flight only knows when IT first heard of the task.
      // Precedence: the server's settled NAME → the name this side already holds → the brief as last resort.
      // `s.goal` before `t.title` would let a server row that has not named the errand yet CLOBBER the name the
      // 🏷️ event already delivered — caught by the mounted test before it shipped.
      // …and the chip is named as the row's events name it NOW: the id of the session that carries the row, which
      // after a baton is not the one this chip was born with. The baton is in hand once that session exists.
      const id = t.done ? t.id : _idsOf(s || {})[0] || t.id;
      const relayed = !!t.relayed && !(s && s.session && String(s.session) !== String(t.id)) || undefined;
      return s ? { ...t, id, row: s.id ?? t.row, relayed, title: s.title || t.title || s.goal, note: s.phase || s.note || t.note,
                   startedAt: _startedAt(s, t.startedAt), internal: s.visible === false,
                   waiting: (s.waiting_on === "user" || (s.state === "waiting" && s.waiting_for !== "reply")), reply: s.waiting_for === "reply", paused: !!s.paused,
                   scheduled: !!s.scheduled } : t;   // INI-090 S1 — a timed task's fire, not something he just asked for
    });
    const known = new Set(kept.map(t => String(t.id)));
    const added = [];
    let i = kept.filter(t => !t.done).length;
    for (const s of rows) {
      const ids = _idsOf(s);
      if (!ids.length || ids.some(k => known.has(k))) continue;
      const id = ids[0];
      known.add(id);
      added.push({ id, row: s.id, title: s.title || s.goal || "", note: s.phase || s.note || "", done: false,
                   startedAt: _startedAt(s, Date.now()), internal: s.visible === false,
                   side: (i++ % 2 === 0) ? "l" : "r", delay: 0, hue: 0,
                   waiting: (s.waiting_on === "user" || (s.state === "waiting" && s.waiting_for !== "reply")), reply: s.waiting_for === "reply", paused: !!s.paused,
                   scheduled: !!s.scheduled });
    }
    return [...kept, ...added];
  });
};
export const fetchTasks = async () => {
  try {
    // V2-728 — the route answers `tasks` (a durable row per commission) where it used to answer `sessions`
    // (a RAM projection plus errand rows synthesised beside it). The chips still want only what is LIVE, so
    // this asks for that scope and nothing else; the other three feed the ChatWall's own sub-tabs below.
    const r = await fetch("/api/tasks?scope=live", { cache: "no-cache" });
    const d = await r.json();
    reconcileTasks(d.tasks || []);
  } catch (_) {}
};

// V2-822 — THE number of running processes, ONE reading for every screen that shows it (the desktop's bar and the
// phone's dock): his commissions that are alive, never the engine's internal ones and never a chip settling after
// its end. The chips come from the engine's live board (`/api/tasks?scope=live`, the same rows the processes panel
// lists) and move with its SSE `task` events; `reconcileTasksSoon` re-reads that board when a process starts or
// ends, so an event-built chip (which cannot know whether its task is internal) never inflates the count.
export const liveProcesses = () => (tasks() || []).filter(x => !x.done && !x.internal);
export const liveProcessCount = () => liveProcesses().length;
let _reconcileTimer = null;
export const reconcileTasksSoon = () => { clearTimeout(_reconcileTimer); _reconcileTimer = setTimeout(fetchTasks, 400); };

// V2-822 — a running process MOVED (a line, a declared plan, a step done, the page its browser is on). Bumped by
// every SSE `task` event that names one; the processes panel's entries re-read their ONE record when it moves
// (components/ProcessEntry.js). A counter, not data: the record lives on the server and is never copied here.
export const [processRev, setProcessRev] = createSignal(0);
export const bumpProcess = () => setProcessRev(n => n + 1);
