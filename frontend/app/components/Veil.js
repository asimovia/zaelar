// Veil — the ONE veil for «this screen cannot use the agent» (V2-881). Both shells; CSS in `core/shared-surfaces.css`.
//
// There were two: DormantVeil (the engine asleep, the voice on another screen) and PowerVeil (the agent stopped, or in
// transit). Measured by the operator (2026-11-11): with the agent asleep he pressed ⏻ — the sleep veil lifted and the
// power veil appeared saying «the agent is stopped», and he had to press ⏻ again. Now ONE face at a time, by priority:
//
//   · pausing / off  — the agent is stopping or stopped by him (`store.agentState`). Stopped wins over asleep.
//   · sleep          — the tab or the engine went to sleep (services/presence.js); moving the mouse wakes it too.
//   · connecting     — the stream he was using is being reopened: a loader, nothing to press.
//   · starting       — the agent is coming up again after the first boot (the first boot has the loader).
//   · moved          — the voice is held by another screen (`store.remoteHeld`); «continue here with text» lifts it,
//                      because chat and the observer still work on a screen without the voice (V2-792).
//
// And ONE press activates everything on the screen where it was pressed (`activateHere`): it wakes the engine
// (`presence.reactivate` — the stream reopens with `wake=1`, which a hosted edge reads as a person), waits for the
// stream to answer, switches the agent on (`power.setPower`, the one power door) and brings the voice here
// (`session.claimVoice`). In that order: a power command sent to a sleeping engine is lost, and a voice claimed
// before the agent runs is refused (power.js).
import { h } from "../core/dom.js?v=2";
import { createSignal, createEffect } from "../core/reactive.js?v=2";
import * as store from "../core/store.js?v=2";
import * as session from "../services/session.js?v=3";
import { reactivate } from "../services/presence.js?v=1";
import { setPower } from "../services/power.js?v=1";
import { t } from "../core/i18n.js?v=1";
import * as wake from "../services/wakeword.js?v=1";

/** Which face the veil shows, or "" when the screen is free. Pure: exported for the test. */
export function veilFace(state, dormant, remoteHeld, bootReady, movedDismissed) {
  if (state === "pausing" || state === "off") return state;
  if (dormant && dormant.face === "sleep") return "sleep";
  if (dormant && dormant.face === "connecting") return "connecting";
  if (state === "starting" && bootReady) return "starting";
  if (remoteHeld && !movedDismissed) return "moved";
  return "";
}

/** Resolves once the engine is awake: the stream answered and presence.js lifted the sleep face. */
const awake = () => new Promise((resolve) => {
  let stop = null, done = false;
  stop = createEffect(() => {
    if (done || store.dormant().face === "sleep") return;
    done = true; resolve(); if (stop) stop();
  });
  if (done) stop();
});

let _busy = false;
/** The one gesture: wake the engine, switch the agent on, bring the voice here. Exported for the test. A wake by moving
 *  the mouse (`takeVoice` false) never takes the voice from another screen that holds it: that is the "moved" face. */
export async function activateHere(where = "veil", takeVoice = true) {
  if (_busy) return;
  _busy = true;
  try {
    reactivate();
    await awake();
    await setPower(false, where);
    if (session.claimVoice && (takeVoice || !store.remoteHeld())) await session.claimVoice(where);
  } finally { _busy = false; }
}

const MARK = { sleep: "☾", moved: "⇄", off: "⏻" };
const TITLE = { off: "veil.off_title", pausing: "veil.pausing", starting: "veil.starting", connecting: "veil.connecting",
                sleep: "dormant.sleeping", moved: "dormant.moved_title" };
const SUB = { off: "veil.off_sub", sleep: "dormant.sleep_hint", moved: "dormant.moved_sub" };
const BTN = { off: "veil.on_btn", sleep: "dormant.reactivate", moved: "dormant.use_here" };

// While the engine sleeps, the browser's own recogniser (services/wakeword.js — free, no engine, no stream) listens for
// the assistant's NAME only; plain speech does nothing (`offer` ignores a sentence without it). Hearing it runs the SAME
// `activateHere` as a click. Independent of the wake-word setting: the engine is off, so there is nothing else to hear.
// Where the browser has no recogniser (`wake.supported()` false) or the microphone is refused, the click is the only way.
let _sleepEar = false;
export function sleepEar(on) {
  if (on && !_sleepEar) {
    wake.install({
      getLang: () => { const l = String((store.lang && store.lang()) || "en"); return l === "es" ? "es-ES" : l; },
      getNames: () => wake.wakeNames(store.assistantName && store.assistantName()),
      onSpot: () => { activateHere("wakeword"); },
      onArmed: () => {}, log: () => {},
    });
    _sleepEar = true; wake.start();
  } else if (!on && _sleepEar) { _sleepEar = false; wake.stop(); }
}

// A sleeping screen also wakes when he moves the mouse over it (operator, 2026-11-19). Real movement only: a browser
// re-sends a still pointer's position when the layout changes under it (the veil itself appearing), which is nobody.
const MOVE_PX = 24;
let _moveFrom = null, _moveOn = false;
function _onMove(e) {
  if (e.pointerType && e.pointerType !== "mouse") return;
  if (!_moveFrom) { _moveFrom = [e.screenX, e.screenY]; return; }
  if (Math.hypot(e.screenX - _moveFrom[0], e.screenY - _moveFrom[1]) < MOVE_PX) return;
  _moveFrom = null; activateHere("move", false);
}
export function moveWakes(on) {
  if (on === _moveOn) return;
  _moveOn = on; _moveFrom = null;
  if (on) window.addEventListener("pointermove", _onMove, { passive: true });
  else window.removeEventListener("pointermove", _onMove);
}

export function Veil() {
  createEffect(() => { sleepEar(store.dormant().face === "sleep" && store.agentState() !== "off" && !store.micMuted()); });
  const [dismissed, setDismissed] = createSignal(false);
  createEffect(() => { if (!store.remoteHeld()) setDismissed(false); });   // the next change of hands shows it again
  const face = () => veilFace(store.agentState(), store.dormant(), store.remoteHeld(), store.bootReady(), dismissed());
  const waking = () => !!face() && !!store.dormant().waking;
  createEffect(() => { moveWakes(face() === "sleep" && !waking()); });
  const swallow = (e) => { e.stopPropagation(); };
  return h("div", {
    class: () => "zv" + (face() ? " on " + face() : "") + (waking() ? " waking" : ""),
    "aria-hidden": () => (face() ? "false" : "true"),
    role: "alertdialog", "aria-live": "assertive", "aria-labelledby": "zv-title",
    onpointerdown: swallow, onclick: (e) => { e.stopPropagation(); if (face() === "sleep") activateHere("veil"); }, ondblclick: swallow, onwheel: swallow,
  },
    h("div", { class: "zv-box" },
      h("div", { class: "zv-mark", "aria-hidden": "true" }, () => MARK[face()] || ""),
      h("div", { class: "zv-spin", "aria-hidden": "true" }),
      h("div", { class: "zv-zs", "aria-hidden": "true" }, h("span", {}, "Z"), h("span", {}, "Z"), h("span", {}, "Z")),
      h("h2", { class: "zv-title", id: "zv-title" }, () => (TITLE[face()] ? t(TITLE[face()]) : "")),
      h("p", { class: "zv-sub" }, () => (waking() ? t("dormant.waking") : SUB[face()] ? t(SUB[face()]) : "")),
      h("div", { class: "zv-actions" },
        h("button", {
          class: () => "zv-btn primary" + (BTN[face()] ? "" : " hidden"), type: "button", disabled: () => waking(),
          onclick: (e) => { e.stopPropagation(); activateHere("veil"); },
        }, () => (waking() ? t("dormant.waking_btn") : BTN[face()] ? t(BTN[face()]) : "")),
        h("button", {
          class: () => "zv-btn" + (face() === "moved" ? "" : " hidden"), type: "button",
          onclick: (e) => { e.stopPropagation(); setDismissed(true); },
        }, () => t("dormant.keep_text")),
      ),
    ),
  );
}
