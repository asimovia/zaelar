// native-audio.js — what the phone app says about the voice's audio (`window.ZaelarNative.audio`, the app's own glue in
// mobile-app/www/in-app.js; absent in a browser). An interruption that ends (a call, Siri, the media services reset)
// and a ROUTE change (AirPods in or out, the car, the speaker) revive the context the iOS voice gain plays in
// (`audio.revive`: resume, else rebuild), so the agent is heard again without a tap; every route change and interruption
// is recorded for the session's trace. The level is never the app's: it stays services/volume.js's.
// The record names the real port (`BluetoothA2DPOutput` vs `BluetoothHFP`), the sample rate and the input, and the
// route is read again each time the mic opens or closes (WebKit may reconfigure the session while it captures).
import * as audio from "./audio.js?v=2";
import * as api from "./api.js?v=2";
import * as store from "../core/store.js?v=2";
import { createEffect, createSignal } from "../core/reactive.js?v=2";

// The phone's sound leaves through a Bluetooth device or a car (the app's own word for the route's output).
export const [externalOut, setExternalOut] = createSignal(false);
const _follow = (r) => { if (r && r.output) setExternalOut(r.output === "bluetooth" || r.output === "car"); };

const MIC_SETTLE_MS = 800;   // WebKit reconfigures the session after the capture starts or stops

function logRoute(r, reason) {
  if (!r) return;
  const port = r.outputPort ? ` ${r.outputPort} ${r.sampleRate ? Math.round(r.sampleRate) + "Hz" : ""}`.trimEnd() : "";
  const inp = r.inputPort ? ` in:${r.inputPort}` : "";
  const outs = Array.isArray(r.outputs) ? ` outs:${r.outputs.join("+")}` : "";
  const avail = Array.isArray(r.availableInputs) ? ` avail:${r.availableInputs.join("+")}` : "";
  const ask = reason === "speaker_asked" ? ` asked:${r.asked} by:${r.by} applied:${r.applied}${r.refusedBecause ? " refused:" + r.refusedBecause : ""}` : "";
  const forced = r.speakerForced ? " forced" : "";
  try { api.clientLog("🔈 audio route", { text: `${r.output} ${r.name || ""} (${reason || ""})${port}${inp}${outs}${avail}${forced}${ask}`, state: r.output }); } catch (_) {}
}

let _watching = false;
// V2-970: the OS holds the audio (an interruption began and has not ended) — the voice heal waits for its end, bounded.
let _began = false;
export const osInterrupted = () => _began;

/** Start listening once, if this page runs inside the app. Returns whether it did. */
export function watch() {
  const bridge = typeof window !== "undefined" && window.ZaelarNative && window.ZaelarNative.audio;
  if (!bridge || _watching) return false;
  _watching = true;
  // Inside the app the agent's voice always leaves through the element, never our gain: no level of ours, the phone's
  // buttons are the only volume, and nothing of ours can make it rise or fall (operator 2026-11-28).
  audio.bypassGain(true);
  bridge.onInterruption((e) => {
    try { api.clientLog("🔈 audio interrupted", { text: `${e.phase} ${e.reason || ""}`.trim(), state: e.phase }); } catch (_) {}
    _began = e.phase === "began";
    if (e.phase === "ended" || e.phase === "reset") audio.revive("interruption_" + e.phase);
  });
  bridge.onRouteChange((r) => {
    _follow(r);
    logRoute(r, r.reason);
    audio.revive("route:" + (r.reason || r.output || ""));   // 2026-11-24: nobody resumed after a route change (V2)
  });
  if (typeof bridge.route !== "function") return true;
  Promise.resolve(bridge.route()).then(_follow, () => {});
  let micOpen = null;   // a closed mic releases the device (mic-device.js): open = a live session with the mic on
  createEffect(() => {
    const open = !!store.started() && !store.micMuted();
    if (open === micOpen) return;
    micOpen = open;
    setTimeout(() => { Promise.resolve(bridge.route()).then((r) => { _follow(r); logRoute(r, open ? "mic_open" : "mic_closed"); }, () => {}); }, MIC_SETTLE_MS);
  });
  return true;
}
