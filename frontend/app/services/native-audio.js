// native-audio.js — what the phone app says about the voice's audio (`window.ZaelarNative.audio`, the app's own glue in
// mobile-app/www/in-app.js; absent in a browser). An interruption that ends (a call, Siri, the media services reset)
// and a ROUTE change (AirPods in or out, the car, the speaker) revive the context the iOS voice gain plays in
// (`audio.revive`: resume, else rebuild), so the agent is heard again without a tap; every route change and interruption
// is a row of the client audio trace (`audio-trace.js`). The level is never the app's: it stays services/volume.js's.
// A route row says the output and input as port TYPES (`bt_a2dp` vs `bt_hfp`, `car`, `wired`…) and the sample rate —
// never what the device is called — and the route is read again each time the mic opens or closes (WebKit may
// reconfigure the session while it captures). The app keeps its own rows while the page is frozen (a lock is exactly
// that window); the page reads them once when it is shown again (`trail`), each with the time it happened.
import * as audio from "./audio.js?v=2";
import * as store from "../core/store.js?v=2";
import { createEffect } from "../core/reactive.js?v=2";
import { trace, onShown, installLifecycle } from "./audio-trace.js?v=1";

const MIC_SETTLE_MS = 1500;   // WebKit reconfigures the session after the capture starts or stops

// The app's rows by their own sequence: one already seen (live, then again in the trail) is never sent twice.
let _nseq = 0;
const _fresh = (e) => { const n = Number(e && e.nseq) || 0; if (n && n <= _nseq) return false; if (n) _nseq = n; return true; };
const _at = (e) => (e && Number(e.at)) || Date.now();
// Rows only while the voice is up (the page's own life is gated the same way): a phone moved or rerouted with no
// session is not an episode of the voice; the voice's own open and close reads are its edges, always said.
const _live = (reason) => !!store.started() || reason === "mic_open" || reason === "mic_closed";
function logRoute(r, reason) {
  if (!r || !_live(reason)) return;
  trace("route", { reason, out: r.out || r.output, in: r.in || r.input, prev_out: r.prev_out, rate: r.sampleRate, channels: r.outputChannels,
                   state: r.speakerForced ? "speaker_forced" : undefined, applied: r.applied, by: r.by, nseq: r.nseq, src: "app" }, _at(r));
  if (reason === "device_added" || reason === "device_removed") trace("free", { by: "route" }, _at(r));
}
function onCut(e) {
  if (_live()) trace("cut", { state: e.phase, cause: e.cause || e.reason, should_resume: e.shouldResume, nseq: e.nseq, src: "app" }, _at(e));
  _began = e.phase === "began";
  if (e.phase === "ended" || e.phase === "reset") { if (_live()) trace("free", { by: "cut_" + e.phase }, _at(e)); audio.revive("interruption_" + e.phase); }
}
function onRoute(r) {
  logRoute(r, r.reason);
  audio.revive("route:" + (r.reason || r.output || ""));   // 2026-11-24: nobody resumed after a route change (V2)
}
const onApp = (e) => _live() && trace("app", { state: e.state, nseq: e.nseq, src: "app" }, _at(e));
const _ON = { route: onRoute, cut: onCut, app: onApp };

let _watching = false;
// V2-970: the OS holds the audio (an interruption began and has not ended) — the voice heal waits for its end, bounded.
let _began = false;
export const osInterrupted = () => _began;

/** Start listening once, if this page runs inside the app. Returns whether it did. */
export function watch() {
  const bridge = typeof window !== "undefined" && window.ZaelarNative && window.ZaelarNative.audio;
  if (_watching) return false;
  _watching = true;
  let micOpen = null, timer;
  createEffect(() => {
    const open = !!(store.started() || store.starting()) && !store.micMuted();
    if (open === micOpen) return;
    micOpen = open;
    clearTimeout(timer);
    // WebKit can manage a separate session from its native host. Neither receives writes from route callbacks.
    const session = globalThis.navigator?.audioSession;
    if (session) {
      try { session.type = open ? "play-and-record" : "playback"; }
      catch { trace("route", { reason: "unsupported", src: "page" }); }
    }
    const reason = open ? "mic_open" : "mic_closed";
    if (!bridge?.route) { if (!bridge) trace("route", { reason, src: "page" }); return; }
    const request = bridge.setCapture?.(open);
    timer = setTimeout(async () => {
      const result = await request;
      const r = await bridge.route();
      if (r && open === micOpen) logRoute({ ...r, applied: result?.applied }, reason);
    }, MIC_SETTLE_MS);
  });
  if (!bridge) return false;
  // Inside the app the agent's voice always leaves through the element, never our gain: no level of ours, the phone's
  // buttons are the only volume, and nothing of ours can make it rise or fall (operator 2026-11-28).
  audio.bypassGain(true);
  bridge.onInterruption((e) => { if (_fresh(e)) onCut(e); });
  bridge.onRouteChange((r) => { if (_fresh(r)) onRoute(r); });
  if (typeof bridge.onApp === "function") bridge.onApp((e) => { if (_fresh(e)) onApp(e); });
  installLifecycle();
  // A frozen page hears nothing: what the app kept meanwhile is read once, in order, when the page is shown again.
  if (typeof bridge.trail === "function") onShown(() => Promise.resolve(bridge.trail(_nseq)).then((t) => {
    for (const e of (t && t.events) || []) if (_ON[e.step] && _fresh(e)) _ON[e.step](e);
  }, () => {}));
  return true;
}
