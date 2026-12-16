// ============================================================================
// TaskAsk.js — the task's question on screen (V2-851 F1c).
//
// A question a task parked for him is drawn in TWO places, from ONE list (core/asks.js):
//   · on the chat wall, as a line of its own in the conversation, one per waiting task;
//   · on that task's entry in the processes panel (`AskSlot`, mounted by ProcessEntry), both shells.
// Each line names the task it belongs to, so two waiting tasks are never one ambiguous question. He answers
// with a button when the question declared its `options` (a consent question: its yes and its no, and nothing else),
// and with a field only when it declared `reply: "text"` or has no options at all.
//
// Once he answered (a button, a typed line or his voice: the engine's `ask_resolved`), the card closes in BOTH
// places: on the wall its place is taken by the receipt line the engine writes into the conversation, and on the
// task's entry by the same receipt («Has confirmado con un sí» / «Has dicho que no») while the task goes on.
//
// Every card put, changed, closed or turned into its receipt is reported once to the observability (`ui_box`), with
// where it was drawn — so what the screen SHOWED can be read next to what the engine said.
//
// Nodes are cached per question state and reconciled in place: a wall that repaints while he types keeps the
// field, its text and its focus. What he typed survives a repaint too (`_drafts`, by ask_id).
// ============================================================================

import { h } from "../core/dom.js?v=2";
import { createEffect } from "../core/reactive.js?v=2";
import * as store from "../core/store.js?v=2";
import * as asks from "../core/asks.js?v=1";
import { t } from "../core/i18n.js?v=1";
import * as api from "../services/api.js?v=2";

const _nodes = new Map();     // state key → node
const _drafts = new Map();    // ask_id → what he has typed so far
let _slotsWatched = false;

function titleOf(a) {
  if (a.title) return a.title;
  const rows = ((store.taskRows() || {}).live || []).concat(store.tasks() || []);
  const row = rows.find(r => String(r.id) === a.task_id || String(r.session || "") === a.task_id);
  return (row && (row.title || row.goal)) || t("chat.askTaskFallback");
}

function send(a, text, input) {
  const body = String(text || "").trim();
  if (!body) { if (input) input.focus(); return; }
  _drafts.delete(a.ask_id);
  asks.answer(a.task_id, a.ask_id, body);
}

// The receipt that takes a card's place on the task's entry once he answered it.
function receiptNode(a, where) {
  const title = titleOf(a);
  return h("div", { class: "tq tq--" + where + " tq--done", "data-task": a.task_id, "data-ask": a.ask_id,
                    "data-source": "ask", "data-answered": a.answered, role: "status", "aria-label": t("chat.askOf", { title }) },
    h("div", { class: "tq-task" }, t("chat.askOf", { title })),
    h("div", { class: "tq-receipt" }, t(({ yes: "chat.askSaidYes", no: "chat.askSaidNo", answered: "chat.askAnswered", expired: "chat.askExpired", superseded: "chat.askReplaced" })[a.answered] || "chat.askClosed")));
}

function askNode(a, where) {
  if (a.answered) return receiptNode(a, where);
  const title = titleOf(a);
  const box = h("div", { class: "tq tq--" + where, "data-task": a.task_id, "data-ask": a.ask_id, "data-source": "ask",
                         role: "group", "aria-label": t("chat.askOf", { title }) });
  box.appendChild(h("div", { class: "tq-task" }, t("chat.askOf", { title }),
    h("button", { type: "button", class: "hb-iconbtn tq-close", "aria-label": t("chat.askDismiss"),
                  title: t("chat.askDismiss"), disabled: a.busy,
                  onClick: () => asks.dismiss(a.task_id, a.ask_id) }, "✕")));
  if (a.among.length) {
    const names = a.among.map(id => titleOf({ task_id: id, title: "" })).join(" · ");
    box.appendChild(h("div", { class: "tq-among" }, t("chat.askAmong", { titles: names })));
  }
  box.appendChild(h("div", { class: "tq-text" }, a.text));
  if (a.sent) {
    box.appendChild(h("div", { class: "tq-sent" }, t("chat.askSent", { text: a.sent })));
    return box;
  }
  if (a.options.length) {
    box.appendChild(h("div", { class: "tq-opts" }, ...a.options.map(o =>
      h("button", { type: "button", class: "hb-btn hb-btn--secondary hb-btn--sm tq-opt", disabled: a.busy,
                    onClick: () => send(a, o, null) }, o))));
  }
  if (a.options.length && a.reply !== "text") {           // a yes/no question is answered by its two buttons alone
    if (a.error) box.appendChild(h("div", { class: "tq-err", role: "alert" }, t("chat.askFailed")));
    return box;
  }
  const input = h("input", { type: "text", class: "hb-input tq-input", placeholder: t("chat.askPlaceholder"),
                             "aria-label": t("chat.askPlaceholder"), disabled: a.busy });
  input.value = _drafts.get(a.ask_id) || "";
  input.addEventListener("input", () => _drafts.set(a.ask_id, input.value));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); e.stopPropagation(); send(a, input.value, input); }
  });
  box.appendChild(h("div", { class: "tq-form" }, input,
    h("button", { type: "button", class: "hb-btn hb-btn--primary hb-btn--sm tq-send", disabled: a.busy,
                  onClick: () => send(a, input.value, input) }, t("chat.askSend"))));
  if (a.error) box.appendChild(h("div", { class: "tq-err", role: "alert" }, t("chat.askFailed")));
  return box;
}

function nodeFor(a, where) {
  const key = [where, a.task_id, a.ask_id, a.answered, a.sent ? 1 : 0, a.error ? 1 : 0, a.busy ? 1 : 0, titleOf(a),
               store.lang()].join("|");
  if (!_nodes.has(key)) _nodes.set(key, askNode(a, where));
  return _nodes.get(key);
}

// What the screen drew, once per change, to the observability (`ui_box`, a state transition of the client). `op`:
// put · change (the task's card now asks something else) · receipt (he answered: the card became its receipt) · close.
function report(op, n, where) {
  try {
    api.uiEvent("ask:" + op, { kind: "ui_box", src: "frontend", where, op, task: n.dataset.task, ask: n.dataset.ask,
                               outcome: n.dataset.answered || "",
                               text: (n.querySelector(".tq-receipt, .tq-text") || {}).textContent || "" });
  } catch (_) { /* reporting never breaks the screen */ }
}

// Reconcile `box` to exactly `want`, in order, moving nothing that is already in place.
function paint(box, list, where) {
  const want = list.map(a => nodeFor(a, where));
  const gone = [...box.children].filter(n => !want.includes(n));
  gone.forEach(n => n.remove());
  want.forEach((n, i) => { if (box.children[i] !== n) box.insertBefore(n, box.children[i] || null); });
  // A node is cached per STATE (busy, sent, error…): only a change of question or of answer is a change of the box.
  const was = (n) => gone.find(g => g.dataset.task === n.dataset.task);
  for (const n of want) {
    if (n._told) continue;
    n._told = true;
    const g = was(n);
    if (g && g.dataset.ask === n.dataset.ask && (g.dataset.answered || "") === (n.dataset.answered || "")) continue;
    report(n.dataset.answered ? "receipt" : (g && g.dataset.ask !== n.dataset.ask ? "change" : "put"), n, where);
  }
  for (const g of gone) if (!want.some(n => n.dataset.task === g.dataset.task)) report("close", g, where);
}

function _prune() {
  const live = new Set(asks.openAsks().map(a => a.ask_id));
  for (const [k, n] of _nodes) if (!live.has(n.dataset.ask) || !n.isConnected) _nodes.delete(k);
}

// Only the id is stored for a live question. A restored box needs a fresh row before accepting input.
export function questionLine(data) {
  const live = asks.openAsks().find(a => a.ask_id === data.ask_id);
  return askNode(live || { ...data, answered: data.answered || "closed" }, "wall");
}

export function followQuestions(bridge) {
  asks.ensureAsks();
  let last = new Map();
  createEffect(() => {
    const next = new Map(asks.openAsks().map(a => [a.ask_id, a]));
    for (const [id, a] of new Map([...last, ...next])) {
      const current = next.get(id);
      if (current === last.get(id) && current) continue;
      const data = { ask_id: id, task_id: a.task_id, title: a.title,
                     answered: a.answered || (current ? "" : "closed") };
      if (!last.has(id) || (!last.get(id).answered && (!current || a.answered))) {
        report(last.has(id) ? "close" : "put", askNode(last.get(id) || a, "wall"), "wall");
      }
      bridge.write("asks", { op: "replace", id: "ask:" + id, role: "box", kind: "ask", data,
                             text: a.text, at: a.since * 1000 });
    }
    last = next;
  });
}

// A slot is keyed by the row id or, under a live chip, by the process's session id — the question matches either.
function _paintSlot(slot) {
  const k = slot.dataset.task;
  paint(slot, asks.openAsks().filter(a => a.task_id === k || (a.session && a.session === k)), "entry");
}

/** The question of ONE task, under its entry in the processes panel. Repainted from the shared list. */
export function AskSlot(taskId) {
  asks.ensureAsks();
  const slot = h("div", { class: "tq-slot", "data-task": String(taskId || "") });
  if (!_slotsWatched) {
    _slotsWatched = true;
    createEffect(() => { asks.openAsks(); document.querySelectorAll(".tq-slot[data-task]").forEach(_paintSlot); _prune(); });
  }
  _paintSlot(slot);
  return slot;
}
