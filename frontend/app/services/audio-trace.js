// ============================================================================
// audio-trace.js — the client audio trace: every route change, cut, app state, capture state and repair of the voice's
// audio as ONE row label (`🔈 audio`), each row a `step` of an EPISODE (V2-970).
//
// A cut opens an episode (an OS interruption, the app sent to the background, a repair the capture needed); its rows say
// what happened in order — `route`, `cut`, `app`, `mic`, `spk`, `heal`, `free` (something said the audio is free again:
// the interruption ended, a route came, the page is shown) — and `back` closes it: the capture carries sound again on
// an open wire, with `gap_ms` measured from the first `free`. An episode with no `back` is a voice that never came back.
//
// Every row carries `at` (when it HAPPENED, on the device's clock — a row the phone app kept while the page was frozen
// arrives later with its own time), `seq`, `ep` and `step`, plus a few fields: numbers, booleans and lowercase kinds
// only (`FIELDS`). Never a device's name, a device id, or audio: what is not in `FIELDS` never leaves.
// Volume: rows on transitions only (the callers' rule), at most `MAX_PER_EPISODE` per episode and `MAX_PER_HOUR` per
// hour, each cap said once (`trace_capped`). The rows bypass the per-text dedupe of `api.clientLog` by their `seq`.
// ============================================================================
import * as api from "./api.js?v=2";
import * as store from "../core/store.js?v=2";

export const LABEL = "🔈 audio";
export const MAX_PER_EPISODE = 60;
export const MAX_PER_HOUR = 300;
export const FIELDS = ["state", "reason", "cause", "out", "in", "prev_out", "rate", "channels", "should_resume", "by", "applied",
                       "ready", "muted", "enabled", "wire", "ctx", "level", "problem", "why", "attempt", "door",
                       "result", "ms", "frozen_ms", "gap_ms", "src", "nseq"];
const _KIND = /^[a-z0-9_:.+-]{1,40}$/;   // a kind is a short lowercase token: a name («<person>'s AirPods») never is one

let seq = 0, ep = 0, epRows = 0, open = false, freeAt = 0, byHeal = false, hourAt = 0, hourRows = 0, cappedEp = -1, cappedHour = -1;

/** The value as it may leave: a finite number, a boolean, a lowercase kind — anything else is dropped. */
const clean = (v) => (typeof v === "number" ? (Number.isFinite(v) ? Math.round(v * 1000) / 1000 : undefined)
  : typeof v === "boolean" ? v : typeof v === "string" && _KIND.test(v) ? v : undefined);

/** The level as a bucket, read at a transition: none (unknown) · zero (digital silence) · floor (a room) · voice. */
export const levelBucket = (l) => (l == null ? "none" : l === 0 ? "zero" : l < 0.02 ? "floor" : "voice");

export const episode = () => (open ? ep : 0);
// The step a repair ended on (`mic-device.js` says each of its steps): read once by the heal's row for that repair.
let _door = "";
export const door = (what) => { _door = String(what || ""); };
export const takeDoor = () => { const d = _door; _door = ""; return d || undefined; };
export const openEpisode = (heal = false) => { if (!open) { open = true; ep += 1; epRows = 0; freeAt = 0; byHeal = heal; } return ep; };

function capped(at) {
  if (at - hourAt >= 3600000) { hourAt = at; hourRows = 0; }
  if (hourRows >= MAX_PER_HOUR) { if (cappedHour !== hourAt) { cappedHour = hourAt; post("trace_capped", { why: "hour" }, at); } return true; }
  if (open && epRows >= MAX_PER_EPISODE) { if (cappedEp !== ep) { cappedEp = ep; post("trace_capped", { why: "episode" }, at); } return true; }
  return false;
}

function post(step, f, at) {
  seq += 1;
  const row = { at: Math.round(at), seq, ep: episode(), step };
  for (const k of FIELDS) { const v = clean(f[k]); if (v !== undefined) row[k] = v; }
  const text = `${step} ${f.state || f.result || f.why || f.reason || ""} #${seq}`.replace(/\s+/g, " ");
  try { api.clientLog(LABEL, { text, trace: row }); } catch (_) {}
  return row;
}

/** One row. `cut` began, `app` to the background and a `heal` open an episode; `free` marks its first free moment;
 *  `back` closes it — only after a `free` when a cut or the app opened it (a capture still flowing INSIDE a call is
 *  not back). Returns the row sent, or null when nothing is sent. */
export function trace(step, f = {}, at = Date.now()) {
  if (step === "back" && (!open || (!freeAt && !byHeal))) return null;
  if (step === "heal") openEpisode(true);
  if ((step === "cut" && f.state === "began") || (step === "app" && f.state !== "fg" && f.state !== "resumed")) openEpisode();
  if (capped(at)) { if (step === "back") open = false; return null; }
  hourRows += 1; epRows += 1;
  if (step === "free" && open && !freeAt) freeAt = at;
  if (step === "back") f = { ...f, gap_ms: freeAt ? at - freeAt : undefined };
  const row = post(step, f, at);
  if (step === "back") open = false;
  return row;
}

// ── the page's own life: shown, hidden, frozen (only while the voice is up: a tab switch on a desktop is not news) ──
let _hiddenAt = 0, _installed = false;
const _shown = [];
/** `fn()` runs each time the page is shown again (the phone app's trail is read there). */
export const onShown = (fn) => { _shown.push(fn); };
export function installLifecycle(doc = globalThis.document, win = globalThis.window) {
  if (_installed || !doc || !doc.addEventListener) return;
  _installed = true;
  const live = () => !!store.started();
  const hide = (state) => { if (!_hiddenAt) _hiddenAt = Date.now(); if (live()) trace("app", { state, src: "page" }); };
  const show = (state) => {
    const ms = _hiddenAt ? Date.now() - _hiddenAt : 0;
    _hiddenAt = 0;
    if (live()) { trace("app", { state, frozen_ms: ms, src: "page" }); trace("free", { by: "visible" }); }
    for (const fn of _shown) { try { fn(); } catch (_) {} }
  };
  doc.addEventListener("visibilitychange", () => (doc.visibilityState === "visible" ? show("fg") : hide("bg")));
  doc.addEventListener("freeze", () => hide("frozen"));
  doc.addEventListener("resume", () => show("resumed"));
  if (win && win.addEventListener) win.addEventListener("pageshow", (e) => { if (e && e.persisted) show("resumed"); });
}

/** Test seam: a fresh trace. */
export const _reset = () => { seq = 0; ep = 0; epRows = 0; open = false; freeAt = 0; byHeal = false; hourAt = 0; hourRows = 0; cappedEp = -1; cappedHour = -1; };
