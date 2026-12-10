// ui-lock.js — THE SCREEN LOCK of the phone shell (INI-090 S6.5): the screen stays on, touches do nothing, media plays.
//
// Why not the OS lock: behind a locked OS screen the platform and the video players stop playback. While the agent is
// on, `services/screen-awake.js` already keeps the screen lit; this lock only makes the shell DEAF to touch, so a phone
// in a pocket or on a gym bench neither stops the video nor acts on a stray tap. ONE signal, ONE overlay, ONE key:
//   · `uiLocked()` — module state, so a re-render of the dock or of any page never drops it;
//   · `UiLockOverlay` — a transparent layer above every surface that swallows every pointer, touch and key event;
//   · the dock's padlock (DockBar.js) is the only thing above it, and a HOLD of `HOLD_MS` on it locks and unlocks — a
//     short tap does nothing but say so (`holdPress`), so a pocket cannot unlock it by brushing it.
// ⏻ off unlocks (a locked UI exists only while the agent is on): stopping the agent from the voice or from another
// screen never leaves the phone deaf to the touch that would switch it back on.
import { h } from "../../../app/core/dom.js?v=2";
import { createEffect, createSignal } from "../../../app/core/reactive.js?v=2";
import * as store from "../../../app/core/store.js?v=2";
import * as api from "../../../app/services/api.js?v=2";

export const HOLD_MS = 1000;

const [locked, _setLocked] = createSignal(false);
export { locked as uiLocked };

/** Lock or unlock, from `by` (the padlock, ⏻). Locking drops the focus, so an open keyboard closes and a key typed in
 *  a pocket reaches no field. One `ui` event per change. */
export function setUiLocked(v, by = "ui") {
  const next = !!v;
  if (next === locked()) return next;
  if (next && store.powerOff()) return false;   // nothing to keep playing, and ⏻ would unlock it at once
  _setLocked(next);
  if (next) { try { globalThis.document?.activeElement?.blur?.(); } catch (_) {} }
  try { api.uiEvent("mobile:uilock", { state: next ? "locked" : "unlocked", by }); } catch (_) {}
  return next;
}

createEffect(() => { if (store.powerOff() && locked()) setUiLocked(false, "power"); });

/** The press-and-hold of the padlock, as pointer handlers plus the progress it shows. `onShort` hears a press that
 *  ended before `HOLD_MS` (the hint); `onDone` hears the hold that reached it. `progress()` runs 0 → 1 while held,
 *  for the ring that fills around the padlock (the CSS animates it over `--zm-hold`). */
export function holdPress({ ms = HOLD_MS, onDone, onShort } = {}) {
  const [holding, setHolding] = createSignal(false);
  let timer = 0, fired = false;
  const start = (e) => {
    if (e && e.button > 0) return;
    clearTimeout(timer); fired = false; setHolding(true);
    timer = setTimeout(() => { fired = true; setHolding(false); onDone && onDone(); }, ms);
  };
  const end = (cancelled) => {
    if (!holding()) return;
    clearTimeout(timer); setHolding(false);
    if (!fired && !cancelled && onShort) onShort();
  };
  return { holding, ms,
    handlers: { onPointerdown: start, onPointerup: () => end(false), onPointercancel: () => end(true),
                onPointerleave: () => end(true) } };
}

// Every input a finger, a palm or a pocket can produce. Swallowed in the CAPTURE phase at the window as well as by the
// layer, so nothing reaches a widget, an iframe's parent handler or a page beneath — except the padlock itself.
const EVENTS = ["pointerdown", "pointerup", "pointermove", "click", "dblclick", "contextmenu", "touchstart",
                "touchmove", "touchend", "mousedown", "mouseup", "wheel", "keydown", "keyup"];
const isKey = (t) => !!(t && t.closest && t.closest("[data-ctl='uilock']"));
let _guard = false;
function guard() {
  if (_guard || !globalThis.addEventListener) return;
  _guard = true;
  const swallow = (e) => {
    if (!locked() || isKey(e.target)) return;
    e.stopPropagation(); e.stopImmediatePropagation();
    if (e.cancelable) e.preventDefault();
  };
  for (const ev of EVENTS) globalThis.addEventListener(ev, swallow, { capture: true, passive: false });
}

/** The transparent layer above every surface while locked. It is what a touch lands on — an iframe (a video) beneath
 *  it never sees the touch at all, which the window guard alone cannot promise. */
export function UiLockOverlay() {
  guard();
  return h("div", { class: () => "zm-uilock-veil" + (locked() ? " on" : ""), "aria-hidden": () => String(!locked()) });
}
