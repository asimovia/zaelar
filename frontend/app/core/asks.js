// ============================================================================
// asks.js — the open questions of the agent's tasks (V2-851 F1c): state and I/O, no DOM.
//
// A task that needs him to go on parks a DURABLE question on its row (`state:"waiting"`,
// `waiting_for:"user_answer"`, `ask_id`, `ask`). This module is the screen's copy of those questions:
//   · the SSE `ask` event {task_id, ask_id, text, among?, options?} adds or replaces the question of a task;
//   · the SSE `task_state` event {task_id, state} removes it once the row leaves `waiting`;
//   · `GET /api/tasks?scope=live` is the truth after a reload or a refused answer (the row, not RAM);
//   · `POST /api/tasks/{task_id}/answer {ask_id, text}` answers it — 409 means the question is no longer open;
//   · the SSE `ask_resolved` event {task_id, ask_id, outcome: yes · no · superseded} says he ANSWERED it, whichever
//     way (a button, a typed line, his voice): the question stays in the list as `answered`, so the task's entry
//     draws its receipt in place of the card until the task ends (the wall closes it: the engine writes the receipt
//     line into the conversation itself).
//
// A question is identified by its `ask_id`, never by its text: a new question on the same task replaces the old
// one, and an answer always names the question it answers. Quick answers exist only when the question carries
// its own `options` (a consent question carries its yes and its no); a field to type in only when it declares
// `reply: "text"` or has no options at all — nothing here guesses either from the wording. Rendered by
// components/TaskAsk.js.
// ============================================================================

import { createSignal } from "./reactive.js?v=2";

// [{task_id, session, ask_id, text, title, trace, options, reply, among, since, sent, answered, error, busy}] — `session`
// is the per-process id a live chip may be keyed by instead of the row id; `answered` is "yes" | "no" once he did.
export const [openAsks, setOpenAsks] = createSignal([]);

const _str = (v) => (v === undefined || v === null ? "" : String(v));
const _textOf = (a) => (typeof a === "string" ? a : (a && typeof a === "object" ? _str(a.text) : ""));
const _list = (...xs) => {
  for (const x of xs) if (Array.isArray(x) && x.length) return x.map(_str).filter(s => s.trim());
  return [];
};

/** The open question a task row carries, or null when the row is not waiting on his answer. */
export function askOfRow(r) {
  if (!r || r.state !== "waiting" || r.waiting_for !== "user_answer" || !r.ask_id) return null;
  if (r.ask_kind === "clarify") return null;      // V2-886 D1: a clarification is dialogue, said in the chat — no card
  const a = r.ask && typeof r.ask === "object" ? r.ask : {};
  return { task_id: _str(r.id), session: _str(r.session), ask_id: _str(r.ask_id), text: _textOf(r.ask),
           title: _str(r.title || r.goal), trace: _str(r.trace_id),
           options: _list(a.options, r.ask_options), reply: _str(a.reply || r.ask_reply), among: _list(a.among, r.ask_among),
           since: Number(r.waiting_since) || 0, sent: "", answered: "", error: false, busy: false };
}


/** SSE `ask`: the question of one task, added or replacing that task's previous one. */
export function onAsk(d) {
  const task_id = _str(d && d.task_id), ask_id = _str(d && d.ask_id);
  if (!task_id || !ask_id) return;
  if (d.ask_kind === "clarify") return;               // V2-886 D1: only a question that asks his consent is a card
  setOpenAsks(xs => {
    const prev = xs.find(a => a.task_id === task_id);
    if (prev && prev.ask_id === ask_id) return xs;                 // the same question told twice
    const next = { task_id, session: _str(d.session) || (prev ? prev.session : ""), ask_id, text: _str(d.text),
                   title: _str(d.title) || (prev ? prev.title : ""), trace: _str(d.trace) || (prev ? prev.trace : ""),
                   options: _list(d.options), reply: _str(d.reply), among: _list(d.among), since: Date.now() / 1000,
                   sent: "", answered: "", error: false, busy: false };
    return [...xs.filter(a => a.task_id !== task_id), next];
  });
  const cur = openAsks().find(a => a.task_id === task_id);
  if (!cur.title || !cur.session) refreshAsks(false);
}

//: A task still his: an answered question's receipt stays on its entry while the row is in one of these.
const STILL_HIS = new Set(["pending", "queued", "running", "waiting"]);

/** SSE `task_state`: a row that left `waiting` has no open question any more; an answered one keeps its receipt until
 *  the task ends. */
export function onTaskState(d) {
  const task_id = _str(d && d.task_id);
  if (!task_id || d.state === "waiting") return;
  const gone = (a) => a.task_id === task_id && (!a.answered || !STILL_HIS.has(_str(d.state)));
  setOpenAsks(xs => (xs.some(gone) ? xs.filter(a => !gone(a)) : xs));
}

/** SSE `ask_resolved`: he answered it — by a button, a typed line or his voice. A yes or a no closes the card into its
 *  receipt; a superseded question is replaced by the `ask` that follows it. */
export function onResolved(d) {
  const ask_id = _str(d && d.ask_id), outcome = _str(d && d.outcome);
  if (!ask_id || (outcome !== "yes" && outcome !== "no")) return;
  setOpenAsks(xs => (xs.some(a => a.ask_id === ask_id && a.answered !== outcome)
    ? xs.map(a => (a.ask_id === ask_id ? { ...a, answered: outcome, busy: false, error: false } : a)) : xs));
}

/** The questions still waiting for him — what the wall draws (an answered one leaves its line in the conversation). */
export const unanswered = () => openAsks().filter(a => !a.answered);

/** The one entry from sse.js. */
export function route(d) {
  if (d && d.kind === "ask") onAsk(d);
  else if (d && d.kind === "task_state") onTaskState(d);
  else if (d && d.kind === "ask_resolved") onResolved(d);
}

/** Read the open questions from the rows. `replace`: the rows are the truth (a reload, a refused answer);
 *  otherwise only the titles of the questions already shown are filled in. */
export async function refreshAsks(replace = true) {
  let rows;
  try {
    const r = await fetch("/api/tasks?scope=live", { cache: "no-cache" });
    const d = await r.json();
    rows = Array.isArray(d && d.tasks) ? d.tasks : [];
  } catch (_) { return; }
  const fromRows = rows.map(askOfRow).filter(Boolean);
  setOpenAsks(xs => {
    if (!replace) return xs.map(a => {
      const row = rows.find(r => _str(r.id) === a.task_id);
      return !row ? a : { ...a, title: a.title || _str(row.title || row.goal), session: a.session || _str(row.session) };
    });
    // The rows decide WHICH questions are open; what this screen already knows of the same question (that he
    // answered it a moment ago) is kept rather than offered again — and an answered one keeps its receipt while its
    // task is still on the live board.
    const open = fromRows.map(a => {
      const prev = xs.find(p => p.task_id === a.task_id && p.ask_id === a.ask_id);
      return prev ? { ...a, title: a.title || prev.title, sent: prev.sent, answered: prev.answered } : a;
    });
    const live = new Set(rows.filter(r => STILL_HIS.has(_str(r.state))).map(r => _str(r.id)));
    return open.concat(xs.filter(p => p.answered && live.has(p.task_id) && !open.some(a => a.task_id === p.task_id)));
  });
}

let _booted = false;
/** The first surface that shows questions reads them from the rows once — the reload path. */
export function ensureAsks() {
  if (_booted) return;
  _booted = true;
  refreshAsks(true);
}

const _patch = (task_id, ask_id, fields) =>
  setOpenAsks(xs => xs.map(a => (a.task_id === task_id && a.ask_id === ask_id ? { ...a, ...fields } : a)));

/** His ✕ (V2-886 D7): close the question — his no to the task waiting on it. Resolves to the HTTP status. */
export async function dismiss(task_id, ask_id) {
  const cur = openAsks().find(a => a.task_id === task_id && a.ask_id === ask_id);
  if (!cur || cur.busy) return 0;
  _patch(task_id, ask_id, { busy: true, error: false });
  let status = 0;
  try {
    const r = await fetch("/api/tasks/" + encodeURIComponent(task_id) + "/asks/" + encodeURIComponent(ask_id) + "/dismiss",
                          { method: "POST" });
    status = r.status;
  } catch (_) { status = 0; }
  if (status === 200 || status === 409) setOpenAsks(xs => xs.filter(a => a.ask_id !== ask_id));
  else _patch(task_id, ask_id, { busy: false, error: true });
  return status;
}

/** Answer one question from the screen. Resolves to the HTTP status (0 = it never reached the engine). */
export async function answer(task_id, ask_id, text) {
  const body = _str(text).trim();
  const cur = openAsks().find(a => a.task_id === task_id && a.ask_id === ask_id);
  if (!body || !cur || cur.busy || cur.sent) return 0;
  _patch(task_id, ask_id, { busy: true, error: false });
  let status = 0;
  try {
    const r = await fetch("/api/tasks/" + encodeURIComponent(task_id) + "/answer", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ask_id, text: body }),
    });
    status = r.status;
  } catch (_) { status = 0; }
  if (status === 200) _patch(task_id, ask_id, { busy: false, sent: body });
  else if (status === 409) await refreshAsks(true);              // answered elsewhere or expired: the row decides
  else _patch(task_id, ask_id, { busy: false, error: true });
  return status;
}
