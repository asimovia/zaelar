// ============================================================================
// audio.js — Web Audio analysers + level math. Owns the AudioContext and the two
// AnalyserNodes (mic = person's voice, bot = zaelar's voice). The visualizer and
// the speaker-gate read these; the session service drives init/attach/reset.
//
// LIFECYCLE OBSERVABILITY (2026-08-10). This module is the ONLY owner of the analysers,
// so it is the only place where “attached” and “released” are truth rather than an
// assumption. The log used to record the bot track attach (🔈 TrackSubscribed) but
// NEVER its release, while for the mic it only showed the icon turning off—intent,
// not reality: a zombie speaker or an analyser surviving `stop()` left no trace.
// Emit ONLY on transitions (attach/release are discrete session operations, not render)
// and best-effort.
// ============================================================================
import * as api from "./api.js?v=2";

let ac = null, micAn = null, micSrc = null, micStr = null, botAn = null, botStr = null;
// The agent's voice OUT through a gain (where the page cannot set an element's volume — iOS WebKit): source → gain →
// speakers. `null` while nothing is routed; then the <audio> element is the only way out and plays as before.
// `outWanted` remembers the ask, so a rebuilt context routes the same way.
let outSrc = null, outGain = null, outLevel = 1, outWanted = false;
let _outHook = null;
/** Who hears when the way out changes — the gain route appearing or going, or its context starting or stopping
 *  (services/volume.js re-holds the element: silent iff the voice really leaves through the gain). */
export function onBotOutChange(fn) { _outHook = fn; }
const _outChanged = () => { try { if (_outHook) _outHook(); } catch (_) {} };
const _ctxListeners = new Set();
/** Who watches every NEW context (a session start, a rebuild): device-health keeps judging the live one. */
export function onContext(fn) { _ctxListeners.add(fn); if (ac) { try { fn(ac); } catch (_) {} } return () => _ctxListeners.delete(fn); }
const _botListeners = new Set();
// V2-928 — the agent's face listens to the same stream (observe only): it subscribes here instead of re-wiring LiveKit.
export function onBotStream(fn) { _botListeners.add(fn); if (botStr) fn(botStr); return () => _botListeners.delete(fn); }
const _tellBot = (s) => { botStr = s; for (const fn of _botListeners) { try { fn(s); } catch (_) {} } };

export function context() { return ac; }
export function micAnalyser() { return micAn; }
export function botAnalyser() { return botAn; }

// Create the AudioContext + the mic analyser from the live stream. fftSize 2048 → enough for pitch (speaker gate).
export function initMic(stream) {
  // Without this, a null `stream` — the session was stopped mid-startup — surfaced as "Failed to execute
  // 'createMediaStreamSource': parameter 1 is not of type 'MediaStream'": a browser message that mentions neither
  // the session, nor ⏻, nor the stop, and that cost an operator a whole session read backwards. The error is still
  // thrown (there is no continuing from here), but it now says what actually happened.
  if (!(stream instanceof MediaStream)) {
    throw new Error("audio.initMic: no MediaStream — the voice session was stopped while starting up "
                    + `(received: ${stream === null ? "null" : typeof stream})`);
  }
  // A `start()` without a previous `stop()` (reconnection) left the previous AudioContext ALIVE and hanging:
  // Chrome caps pages at ~6, so a few reconnections made `new AudioContext()` throw → the mic meter and orb stayed
  // dead for the rest of the tab's lifetime. Close the previous one before opening another.
  if (ac) reset("reinit");
  const ctx = ac = new (window.AudioContext || window.webkitAudioContext)();
  micStr = stream;
  micAn = ac.createAnalyser(); micAn.fftSize = 2048;
  micSrc = ac.createMediaStreamSource(stream); micSrc.connect(micAn);
  // 2026-11-24 (V2 «the voice always has an output») — the way out depends on this context RUNNING, so every change of
  // its state re-holds the element (an interrupted context un-mutes it at once).
  try { ctx.addEventListener("statechange", () => { if (ac === ctx) _outChanged(); }); } catch (_) {}
  api.uiState("mic:analyser", { state: "open", reason: "session_start" });
  for (const fn of _ctxListeners) { try { fn(ctx); } catch (_) {} }
  return { ac, micAn };
}

// A microphone reopened after the operator closed it (`mic-device.js`): the same analyser listens to the new capture,
// and the AudioContext — with the bot's analyser on it — stays. Without a context yet, the full init.
// 2026-11-18: the previous capture's source is disconnected first — stacked sources let the orb move on a capture the
// sender was not using, so the screen said «heard» over a deaf wire (iOS, b154).
export function rebindMic(stream) {
  if (!ac || !micAn) return initMic(stream);
  try { if (micSrc) micSrc.disconnect(); } catch (_) {}
  micSrc = null; micStr = stream;
  try { micSrc = ac.createMediaStreamSource(stream); micSrc.connect(micAn); } catch (_) {}
  return { ac, micAn };
}

// Attach the bot's returning audio to its own analyser (drives the orb). Best-effort.
// `routeOut`: the voice also LEAVES through this context's gain instead of the element (volume.js decides where that
// is needed). One source feeds both the analyser and the gain, and a new track replaces the previous route — two live
// routes would be the voice twice.
export function attachBot(stream, routeOut = false) {
  _unrouteOut();
  outWanted = !!routeOut;
  try {
    const src = ac.createMediaStreamSource(stream);
    botAn = ac.createAnalyser(); botAn.fftSize = 512; src.connect(botAn);
    if (routeOut) {
      outGain = ac.createGain(); outGain.gain.value = _bypass ? 0 : outLevel;
      src.connect(outGain); outGain.connect(ac.destination); outSrc = src;
    }
    api.uiState("audio:out", { state: "attached", route: outGain ? "gain" : "element" });
  } catch (_) { _unrouteOut(); }
  _tellBot(stream);
  _outChanged();
}

/** Is the voice leaving through the gain right now? (false ⇒ the element is the way out).
 *  2026-11-24 (V2, D1a): a gain in a context that does not RUN plays nothing — iOS leaves it `interrupted` after a
 *  route change, a call or Siri, and it never came back without a tap (measured, iOS 18.7). Routed therefore means the
 *  gain AND a running context; otherwise the element carries the voice at the system volume until the context runs. */
export function botOutRouted() { return !_bypass && !!outGain && !!ac && ac.state === "running"; }
// In the phone app the voice leaves through the ELEMENT (WebKit's voice path), never this gain: while the voice listens
// iOS lowers and raises any other audio — the gain's output included — on its own, and the operator's rule is that the
// volume is never ours and never drops by itself (2026-11-28). Set once by services/native-audio.js.
let _bypass = false;
export function bypassGain(on) {
  if (_bypass === !!on) return;
  _bypass = !!on;
  if (outGain) { try { outGain.gain.value = _bypass ? 0 : outLevel; } catch (_) {} }
  _outChanged();
}

/** The gain's level, 0–1. Kept even with nothing routed, so the next route starts at it. */
export function setBotGain(v) {
  outLevel = Math.max(0, Math.min(1, Number(v) || 0));
  if (outGain) { try { outGain.gain.value = _bypass ? 0 : outLevel; } catch (_) {} }
}

function _unrouteOut() {
  const had = !!outGain;
  try { if (outSrc) outSrc.disconnect(); } catch (_) {}
  try { if (outGain) outGain.disconnect(); } catch (_) {}
  outSrc = null; outGain = null;
  return had;
}

/** Resume a context that is not running: one the page opened before any touch (`suspended`) or one the OS
 *  interrupted (`interrupted`, Safari/iOS). Called in the unlock gesture and on every event that allows it. */
export function resumeContext() {
  try {
    if (ac && (ac.state === "suspended" || ac.state === "interrupted") && ac.resume) return ac.resume().catch(() => {});
  } catch (_) {}
  return Promise.resolve();
}

// REVIVE (2026-11-24, V2). Every event that allows it — an interruption ending, the audio ROUTE changing, the page
// back in front — resumes the context; if it still is not running `REBUILD_MS` later, the context is REBUILT on the
// same tracks: on iOS an interrupted context never came back without a tap, while a NEW one starts running with none
// (measured in the app, iOS 18.7). Meanwhile the element carries the voice (botOutRouted). One rebuild check per context.
export const REBUILD_MS = 500;
// R1: entering an interruption revives too, so during a long one (a call) a rebuilt context that is interrupted again
// would rebuild every half second. At most `REBUILD_MAX` rebuilds per `REBUILD_WINDOW_MS`; past it only the resume is
// tried, and the element keeps carrying the voice.
export const REBUILD_MAX = 3, REBUILD_WINDOW_MS = 60000;
let _revivePending = null, _rebuilds = [];
export function revive(why = "", { setT = setTimeout } = {}) {
  if (!ac || ac.state === "running" || ac.state === "closed" || !micStr) return false;
  resumeContext();
  if (_revivePending && _revivePending.ctx === ac) return true;   // its rebuild check is already counting
  const ctx = ac, mine = { ctx };
  _revivePending = mine;
  setT(() => {
    if (_revivePending !== mine) return;   // a reset or a newer revive took over
    _revivePending = null;
    if (ac !== ctx || ctx.state === "running" || ctx.state === "closed") return;
    if (!outWanted) return;   // only where the voice leaves through this context (iOS); elsewhere it is the orb's
    const t = Date.now();
    _rebuilds = _rebuilds.filter((at) => t - at < REBUILD_WINDOW_MS);
    if (_rebuilds.length >= REBUILD_MAX) return;
    _rebuilds.push(t);
    rebuild(why);
  }, REBUILD_MS);
  return true;
}
/** A fresh context on the SAME tracks (mic, bot, the same way out): what `start()` does, without a new session. */
export function rebuild(why = "") {
  const m = micStr, b = botStr, r = outWanted, was = ac ? ac.state : "none";
  if (!m) return false;
  reset("rebuild");
  try { initMic(m); } catch (_) { return false; }
  if (b) attachBot(b, r);
  try { api.clientLog("🔈 audio context rebuilt", { text: `${why} · was ${was} · now ${ac ? ac.state : "none"}`, state: ac ? ac.state : "none" }); } catch (_) {}
  return true;
}

// Truly RELEASE: besides forgetting the nodes, CLOSE the AudioContext (releasing the browser's audio graph).
// `reason` says why, distinguishing a normal close from a reconnection.
export function reset(reason = "stop") {
  const had = { mic: !!micAn, bot: !!botAn };
  const old = ac;
  const routed = _unrouteOut();
  _revivePending = null;
  botAn = null; micAn = null; micSrc = null; micStr = null; ac = null; if (had.bot) _tellBot(null);
  if (routed) _outChanged();
  try { if (old && old.state !== "closed" && old.close) old.close(); } catch (_) {}
  if (had.bot) api.uiState("audio:out", { state: "released" });
  if (had.mic) api.uiState("mic:analyser", { state: "closed", reason });
}
export function dropBot() {
  if (!botAn) return;                                    // already released: no transition to record
  const routed = _unrouteOut();
  botAn = null; _tellBot(null);
  if (routed) _outChanged();
  api.uiState("audio:out", { state: "released" });
}

// Average frequency magnitude (0..1) — used for orb/spectrum intensity.
export function level(an) {
  if (!an) return 0;
  const b = new Uint8Array(an.frequencyBinCount); an.getByteFrequencyData(b);
  let s = 0; for (let i = 0; i < b.length; i++) s += b[i]; return s / b.length / 255;
}

/** The capture's peak over one frame, or null while the context does not run (an idle analyser reads zeros). Exact 0 is
 *  digital silence: a live microphone always carries a noise floor (V2-970, the voice heal's dead-air test). */
export function micPeak() {
  if (!micAn || !ac || ac.state !== "running" || !micAn.getFloatTimeDomainData) return null;
  const b = new Float32Array(micAn.fftSize); micAn.getFloatTimeDomainData(b);
  let m = 0; for (let i = 0; i < b.length; i++) m = Math.max(m, Math.abs(b[i])); return m;
}

// True time-domain RMS of the mic (0..1-ish) — the on-screen "are you actually being heard" meter.
export function micRMS() {
  if (!micAn) return 0;
  const b = new Uint8Array(micAn.fftSize); micAn.getByteTimeDomainData(b);
  let s = 0; for (let i = 0; i < b.length; i++) { const v = (b[i] - 128) / 128; s += v * v; } return Math.sqrt(s / b.length);
}
