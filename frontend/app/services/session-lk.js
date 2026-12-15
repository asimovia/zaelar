// ============================================================================
// session-lk.js — the voice session ENGINE on LiveKit.
//
// Drop-in replacement for session.js: SAME export surface (components import it
// unchanged), but the transport is a LiveKit Room instead of a raw RTCPeer-
// Connection. LiveKit owns streaming, turn-taking, VAD and barge-in server-side,
// so the browser no longer runs Silero VAD or Web-Speech STT.
//
// What stays identical:
//   • The reactive store contract (same signals: started/conn/latency/micLevel/…).
//   • SSE (openSSE) for EVERY backend→UI event (widgets, bot_speech, transcript,
//     alerts) — the agent worker is EMBEDDED in the web-server process, so
//     voice.observer.emit reaches the same /events stream as before.
//   • The mic analyser / orb visualiser: we still getUserMedia the mic locally
//     (for the analyser) AND publish that same track to LiveKit.
//   • Camera capture is DISABLED (2026-08-28, operator): mic-only. The old local-preview code is kept
//     commented in start()/toggleCam() for an eventual re-enable.
//
// Loaded instead of session.js when the backend runs the LiveKit engine
// (main.js picks the engine from /api/livekit).
// ============================================================================
import { Room, RoomEvent, LocalAudioTrack, ConnectionState } from "../../vendor/livekit-client.esm.js";
import * as store from "../core/store.js?v=2";
import * as audio from "./audio.js?v=2";
import * as api from "./api.js?v=2";
import * as vol from "./volume.js?v=1";

let _capSeen = false;   // V2-752: the audio-synced caption channel has been heard from this session
import * as mic from "./mic.js?v=1";
import { publishMic, wireOpen, sentLevel, republishMic } from "./mic-wire.js?v=1";   // 2026-11-18: born in the switch's state · the reality probe
import { openSSE } from "./sse.js?v=6";
import { asleep } from "./presence.js?v=1";   // V2-872: a sleeping tab retries nothing
import { startVisualizer } from "./visualizer.js?v=2";
import { SpeakerID } from "../lib/speaker-id.js?v=2";
import * as vlock from "./voice-lock.js?v=1";   // V2-651 F1: «Stick to my voice»
import * as wake from "./wakeword.js?v=1";
import { createEffect, createSignal } from "../core/reactive.js?v=2";   // T-18: ?v=1 was a 2nd instance, blind to the store
import { t } from "../core/i18n.js?v=1";
import { createOutbox } from "./outbox.js?v=1";
import { heardAloud, clearWall } from "./wall-bridge.js?v=1";   // the wall hears what sounds
import * as health from "./device-health.js?v=1";
import { createVoiceHeal } from "./voice-heal.js?v=1";   // V2-970: a dead capture is repaired until it works
import { MIC_MODES as _MIC_MODES, defaultMicMode, captureConstraints } from "./mic-profile.js?v=1";
import * as micDenial from "./mic-denial.js?v=1";
import * as arrival from "./voice-arrival.js?v=2";   // V2-873: «ready» only with the agent in the room
import { noCredit } from "../core/account-link.js?v=3";   // INI-089: out of credit, no voice session is asked for
import { createMicDevice, inputAttributes, declaredAec } from "./mic-device.js?v=1";   // 2026-11-11: a closed mic hands the device back
import { createMicRecover } from "./mic-recover.js?v=1";   // V2-910: the red mic's tap

let room = null, stream = null, videoEl = null, botAudioEl = null;
// Does the browser cancel our own voice on this mic? Its track's own setting — undefined before a mic exists.
function micAec() {
  try { const tr = stream && stream.getAudioTracks()[0]; const v = tr && tr.getSettings().echoCancellation; return typeof v === "boolean" ? declaredAec(v, _nativeRoute) : undefined; }
  catch (_) { return undefined; }
}
let started = false, starting = false;
// HIS INTENTION to have the voice (voz a tope V3): set by `start()`, cleared only by HIS `stop()`; a room that fell is
// torn down by `_down()`, which keeps it, so the reconnection policy brings the room back.
let _want = false;

// SESSION GENERATION. Bumped by every `stop()`, invalidating any `start()` still in flight.
//
// Born from a real failure (operator, 2026-08-14): `start()` has SIX `await`s between asking for the mic and using
// it (permission, device enumeration, camera, token, connect), and during that stretch the session can be torn
// down from outside — ⏻ in another tab, the SSE `run` event, the server reconciliation, the energy fuse. `stop()`
// sets `stream = null`, so the `start()` still running reached `audio.initMic(stream)` holding `null` and blew up
// with "parameter 1 is not of type 'MediaStream'": an error naming neither the stop nor ⏻, and which on top of
// that left the JUST-OPENED mic running (`stop()` had already gone by, with `stream` still empty).
//
// The counter is the cheap way for a `start()` to know it is no longer the current one. `started/starting` cannot
// do it: `stop()` sets them false, which is indistinguishable from "I have not finished coming up yet".
let _gen = 0;
let micDeviceId = localStorage.getItem("zaelar_mic") || null;
const audit = { silent: false };

// ── Mic CAPTURE mode (signal conditioning BEFORE STT) ─────────────────────────────────────────────────────
// The transcriber (Whisper) is not the bottleneck in a noisy place: what fails is the SIGNAL that reaches it.
// Chrome applies its own APM (echoCancellation/noiseSuppression) when requesting getUserMedia — its classic NS is
// weak against non-stationary noise (music) and, on macOS, FIGHTS the system's "Voice Isolation" (which is ML,
// much stronger, the same kind of cleanup SuperWhisper performs). Three modes:
//   • isolate → echoCancellation ONLY. Turns on macOS's voice-processing audio unit (where the system's Voice
//               Isolation hooks in) WITHOUT Chrome's NS on top → let macOS take control. DEFAULT on a desktop Mac.
//   • full    → the browser's complete APM (EC+NS+AGC). DEFAULT on phones/tablets and on Windows/Linux.
//   • raw     → no processing (diagnostics / external mic with its own DSP).
// The platform choice and the constraints live in `mic-profile.js` (V2-812 T-08): the old Mac check matched
// iPhone/iPad too, so the phone opened with echo cancellation only. `voiceIsolation` is asked only where
// `getSupportedConstraints()` reports it — never blind (Chrome ignores it, which created a false sense of isolation).
function micMode() {
  const sp = new URLSearchParams(location.search);
  if (sp.get("raw") === "1") return "raw";
  if (sp.get("aec") === "1" || sp.get("isolate") === "1") return "isolate";
  if (sp.get("full") === "1") return "full";
  const saved = localStorage.getItem("zaelar_micmode");
  if (saved && _MIC_MODES[saved]) return saved;
  return defaultMicMode(navigator);   // desktop Mac: let OS Voice Isolation take control; phones: full
}

// ---- ONE LIVE VOICE SESSION PER MACHINE (2026-07-12): prevents two open mics (two tabs/browsers)
// from disrupting the event pipeline. The server is the arbiter (localhost = same computer). `SID` is unique
// PER TAB (sessionStorage: survives a reload of THIS tab, different in another). If another live tab holds the lock
// at startup, we do NOT open the mic: we show the warning and retry automatically every 3s (when the other tab
// closes, the lock is released and this tab enters on its own). While alive, we heartbeat every 4s to retain the lock. ----
const SID = (() => {
  let s = sessionStorage.getItem("zaelar_sid");
  if (!s) { s = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(36).slice(2)); sessionStorage.setItem("zaelar_sid", s); }
  return s;
})();
// This tab's lock identity, readable from outside. Added for the mobile shell (V2-124), whose «bring the voice
// here» has to name WHO is taking it — and the only honest answer is this tab's own SID, not a fresh one. Exported
// as a function rather than the const so nothing outside can reassign the identity we heartbeat with.
export function sessionId() { return SID; }

// ── SPEAKER ID (V2-651, INI-078 item 4) ──────────────────────────────────────────────────────────────────────
// The whole cost lives HERE, in the browser (operator directive): we tap the mic analyser the visualiser already
// owns, embed each speech segment (lib/speaker-id.js), LOG the verdict to observability and hand it to «Stick to my
// voice» (voice-lock.js). Entirely best-effort: it can never break the session.
let _spk = null, _spkRaf = 0;
// The model (5 MB, ~100 ms/s of speech) runs ONLY where read: calibrating, training, or the lock with a threshold.
function _speakerShadowOn() {
  try { return !!vlock.calibLabel() || (vlock.voiceLock() && vlock.threshold() != null); } catch (_) { return false; }
}
function _startSpeakerShadow(force = false) {
  if (_spk || !(force || _speakerShadowOn())) return;
  try {
    _spk = new SpeakerID(
      () => audio.micAnalyser(),
      () => { const c = audio.context(); return (c && c.sampleRate) || 48000; },
      { // never fingerprint the agent's own voice coming back through the mic (it would poison enrollment)
        suppressed: () => { try { return !!store.botSpeaking(); } catch (_) { return false; } },
        // V2-651 F1: the first voice enrolled on this device is kept (a reload does not enrol whoever speaks next),
        // and the enrolment is what «Stick to my voice» filters against.
        profiles: (() => { const p = vlock.loadProfile(); return p ? { operator: p } : {}; })(),
        operatorThreshold: () => vlock.threshold(),   // read per verdict: a re-learned voice has none → «unsure»
        isEnrollable: () => vlock.enrollAllowed() && (!_train || _train.ready),   // never the TV (`tv`/`both`), nor what he said before a training was ready
        onModel: (m) => api.clientLog(m.ok ? "🎙️ speaker: modelo" : "⚠️ speaker: modelo", { shadow: true, text: m.ok
          ? `${m.model} · ${(m.bytes / 1e6).toFixed(1)} MB · cargado en ${Math.round(m.loadMs)} ms` : String(m.error) }),
        onState: (st) => {
          if (_train) { if (st && st.enrolling) _train.onProgress(st.count, st.need);
                        else if (st && st.enrolled && _spk) _endTrain({ ok: true, profile: _spk.profiles.operator }); return; }
          if (st && st.enrolled && _spk) vlock.saveProfile(_spk.profiles.operator);
        },
        onUtterance: (v) => {
          const calib = vlock.calibLabel();
          // only while the switch is on (+ distance, logged); under a calibration label the label is the verdict
          vlock.verdict(vlock.labelUnderCalibration(v.label, calib), v.opDist ? v.opDist.mean : null);
          try {
            const f = v.features || {};
            // `cos` (the cosine to his voice) is the number the threshold is chosen from, per `calib` label
            api.clientLog("🎙️ speaker", {
              text: `verdict=${v.label} cos=${v.opScore != null ? v.opScore.toFixed(3) : "—"} dur=${(f.dur || 0).toFixed(1)}s`
                    + ` ms=${Math.round(f.ms || 0)}` + (calib ? ` calib=${calib}` : ""),
              verdict: v.label, cos: v.opScore ?? null, matched: v.matched ?? null, gap: v.gap ?? null,
              dur: +(f.dur || 0).toFixed(2), ms: Math.round(f.ms || 0), rms: +(f.rms || 0).toFixed(3),
              calib, shadow: true,
            });
          } catch (_) {}
        } },
    );
    const loop = () => { if (!_spk) return; try { _spk.tick(); } catch (_) {} _spkRaf = requestAnimationFrame(loop); };
    _spkRaf = requestAnimationFrame(loop);
    // ARMED — say so, once. Without this line a shadow that never logs is UNDIAGNOSABLE: a stale browser tab
    // (the module is cached per page load), a constructor that threw, and thresholds that never open a segment
    // all look identical from the log — namely, like nothing. Measured 2026-09-10: real voice sessions with the
    // mic open produced ZERO verdicts and there was no way to tell which of the three it was.
    // With this: no «armado» row  → the tab is running old code (or arming failed, which now says so).
    //            «armado» and no verdicts → the segmenter never opened on this mic (see `peak` below).
    api.clientLog("🎙️ speaker: armado", { text: "sombra de identificación de voz activa", shadow: true });
    // One-shot LEVEL CHECK ~25s in: the loudest frame actually seen. This is the number that says whether the
    // segmenter's start floor (0.02 rms) is right for THIS operator's mic and distance — which is precisely the
    // kind of thing F0 exists to measure instead of assume.
    clearTimeout(_spkLevelT);
    _spkLevelT = setTimeout(() => {
      try {
        if (!_spk) return;
        const peak = _spk.peakRms();
        api.clientLog("🎙️ speaker: nivel", {
          text: `pico rms=${peak.toFixed(3)} · umbral de inicio=${_spk.startFloor().toFixed(3)}`
                + (peak < _spk.startFloor() ? " — NUNCA se abre un segmento con este micro" : ""),
          peak_rms: +peak.toFixed(4), start_floor: _spk.startFloor(), shadow: true,
        });
      } catch (_) {}
    }, 25000);
  } catch (e) {
    _spk = null;
    // A silent failure here is how a module is born DEAD and nobody notices for weeks.
    try { api.clientLog("⚠️ speaker: no arrancó", { text: String((e && e.message) || e), shadow: true }); } catch (_) {}
  }
}
let _spkLevelT = 0;
// «Train my voice» (Settings): the next segments enrol a new voice — a CANDIDATE the page keeps only on «Save»
// (`vlock.keepTrained`); its `restore` puts the old voice back on «Cancel», a timeout or a stop. While it trains the
// agent is paused: the tap is parked toward the voice process (`_sendTap`), so what he reads never reaches the brain,
// while the local analyser the fingerprint reads keeps hearing him.
let _train = null;
function _endTrain(r) {
  const tr = _train; if (!tr) return;
  _train = null; clearTimeout(tr.timer);
  _sendTap();
  const old = tr.old;
  const restore = () => { if (!_spk) return; _spk.reset(); if (old) _spk.profiles.operator = old; };
  if (!r.ok) restore();
  tr.resolve(r.ok ? { ...r, restore } : r);
  if (_spk && !_speakerShadowOn()) _stopSpeakerShadow();   // nothing reads a verdict: the model stops (the next start
                                                             // loads whichever voice is kept by then)
}
vlock.useTrainer(({ timeoutMs = 120000, onProgress = () => {}, bindCancel = () => {} } = {}) => {
  if (!started) return Promise.resolve({ ok: false, why: "no_session" });
  _startSpeakerShadow(true);
  if (!_spk) return Promise.resolve({ ok: false, why: "no_session" });
  const old = _spk.profiles.operator || null;
  _spk.reset();
  return new Promise((resolve) => {
    const tr = _train = { resolve, onProgress, old, ready: false, t0: performance.now(),
      timer: setTimeout(() => _endTrain({ ok: false, why: "timeout" }), timeoutMs) };
    bindCancel(() => _endTrain({ ok: false, why: "stopped" }));
    _sendTap();
    onProgress(0, 0);   // need 0 = getting ready: the page says «one moment» and asks for no sentence yet
    _spk.ready().then(() => {
      if (_train !== tr || !_spk) return;
      tr.ready = true; _spk.reset();   // nothing said while it got ready is learned
      try { api.clientLog("🎙️ speaker: ready", { text: `ready to train in ${Math.round(performance.now() - tr.t0)} ms`,
        ready_ms: Math.round(performance.now() - tr.t0), start_floor: +_spk.startFloor().toFixed(4), shadow: true }); } catch (_) {}
      onProgress(0, _spk.minEnroll);
    });
  });
});
vlock.useForget(() => { _endTrain({ ok: false, why: "stopped" }); if (_spk) _spk.reset(); });
function _stopSpeakerShadow() {
  _endTrain({ ok: false, why: "stopped" });
  if (_spkRaf) { try { cancelAnimationFrame(_spkRaf); } catch (_) {} _spkRaf = 0; }
  clearTimeout(_spkLevelT); _spkLevelT = 0;
  if (_spk) { try { _spk.stop(); } catch (_) {} }
  _spk = null;
}

let _hb = null, _blockedRetry = null;
function _startHeartbeat() {
  if (_hb) return;
  _hb = setInterval(() => { if (asleep()) return;
    api.sessionHeartbeat(SID, mic.beat(), micAec()).then((r) => {   // V2-654: the beat re-asserts the mic switch, free
      if (r && r.ok === false && started) _lostVoice("heartbeat");   // another tab is alive → yield, not two mics
    });
    _sendTap();   // V2-831 T-18: and the tap's park, so a lost packet or a fresh agent session self-corrects
    vlock.sync();  // V2-651 F1: and «Stick to my voice», for the same reason
  }, 4000);
}
// We lost the voice: yield it, say WHO has it — the remote-control blue, not «stalled» amber (operator, demo
// 2026-09-28: his tab watched the demo driver take the voice and read as a fallen agent) — and wait for it back
// exactly as a tab that STARTS with the voice held elsewhere does: `start()` is refused, keeps the blue, retries.
function _lostVoice(how) {
  console.warn(`session lock lost (${how}) — another surface took the voice; closing this one.`);
  stop();
  store.setMicBlocked({ show: true, msg: t("voice.session_active_other_tab") });
  store.setRemoteHeld(true);
  _standDown("lost");
  _armRetry();
}
// V2-792 — THE SCREEN THAT LOSES THE VOICE STANDS DOWN AT ONCE. The server announces every change of hands on the
// event stream, naming the new holder's tab; waiting for this tab's next heartbeat left two microphones open for up
// to 4 s — «si activo el micro del ordenador se tiene que bloquear inmediatamente el del móvil».
try {
  document.addEventListener("hb:voice-held", (e) => {
    const sid = e && e.detail && e.detail.sid;
    if (sid && sid !== SID && (started || starting)) _lostVoice("handover");
  });
} catch (_) {}

// ONE VOICE, CLAIMED BY HAND (operator, 2026-10-24). Mic and speaker belong to ONE surface at a time: a person
// listens on one channel. Opening the mic or the speaker on a surface by hand, or loading the phone, takes the
// voice there; every other surface turns its own mic and speaker off and waits for a hand to bring it back. What
// plays inside a card (a video) is not the voice and is untouched. The engine obeys only the holder's mic
// (server/voice_api.py), so a surface muting itself cannot silence the one that took over.
let _claimNext = false;
function _standDown(why) {
  mic.setMuted(true, "voice-elsewhere");
  store.setBotMuted(true);
  applyBotMute();
  api.uiState("voice:elsewhere", { reason: why });
}
/** Take the voice on the next start() instead of asking for it: the phone's boot. */
export function claimOnNextStart() { _claimNext = true; }
/** Take the voice HERE now: take the lock if another surface has it, then bring this one up. */
export async function claimVoice(reason = "hand") {
  if (started) return true;                       // a started surface already holds the lock (it beats for it)
  const r = await api.sessionSteal(SID, mic.muted(), micAec());
  if (!r || r.ok === false) return false;
  if (_blockedRetry) { clearTimeout(_blockedRetry); _blockedRetry = null; }
  store.setMicBlocked({ show: false, msg: "" }); store.setRemoteHeld(false);
  api.uiEvent("voice:claim", { reason });
  if (!starting) start();
  return true;
}
/** The mic, opened by hand: the voice comes here first, then the mic opens. */
export async function openMicHere(reason = "orb") {
  await claimVoice(reason);
  mic.setMuted(false, reason);
}
/** The speaker, opened by hand: same rule as the mic. */
export async function openSpeakerHere(reason = "orb") {
  await claimVoice(reason);
  if (store.botMuted()) toggleBotMute();
}
// THE RETRY TAKES THE VOICE BACK ONLY WHEN THIS SURFACE COULD USE IT: visible, with its microphone open. A desktop
// tab with its mic muted retook the lock every time the phone's beat paused (the phone hides for a permission prompt
// or a sheet), its own beat then closed the engine's mic, and the phone the operator was talking to never heard him
// (2026-10-24). A muted or hidden surface keeps waiting; opening its mic or coming to the front lets it in.
function _armRetry() {
  if (_blockedRetry) clearTimeout(_blockedRetry);
  _blockedRetry = setTimeout(() => {
    _blockedRetry = null;
    if (document.visibilityState === "hidden" || store.micMuted() || asleep()) { _armRetry(); return; }
    start();
  }, 3000);
}
function _stopHeartbeat() { if (_hb) { clearInterval(_hb); _hb = null; } }
// Release the lock when closing the tab (sendBeacon survives unload) → another tab can enter immediately.
try { window.addEventListener("pagehide", () => { api.sessionRelease(SID); api.obsSessionEnd("tab_closed"); }); } catch (_) {}

// ---- boot overlay: only the VERY FIRST boot blocks the UI; later reconnects (mic swap, auto-reconnect, voice
// picker) never re-lock it. A safety timeout unblocks even if the agent's "ready" signal never arrives — a
// stuck boot must never lock the UI out for good. ----
let _everBooted = false, _bootTimer = null;
function _unblockBoot(ready = true) {
  clearTimeout(_bootTimer); _bootTimer = null;
  _everBooted = true;
  if (ready) store.setBootPhase("listo");   // last cluster lights up → the splash implodes into the orb (boot-anim.js)
  store.setBootReady(true);                 // V2-873: unblocked without «listo» when no agent came — never a false ready
}
// V2-873 — a room is only good with the AGENT in it (`services/voice-arrival.js`): a worker still registering is
// waited for (503 `voice_starting`), and a room no agent joined is left and asked for again; both bounded.
const _startingRetry = arrival.boundedRetry(arrival.STARTING_TRIES, arrival.STARTING_EVERY_MS);
const _agentRetry = arrival.boundedRetry(arrival.AGENT_TRIES, 1000);
let _agentWatch = null;
function _noAgent(retry) {
  store.setConnState(t("voice.agent_starting"));
  if (retry.arm(() => { if (!asleep()) start(); })) return;   // a tab asleep by then must not wake the host
  // 2026-11-16 — past the bound the person is TOLD, on the mic itself (red, slashed, a tap asks for a new room),
  // never left to a caption only the desktop draws. The engine counts the unserved rooms on its own side.
  health.setCondition("mic", "no_agent", true, `${retry.tries} rooms without the agent`);
  store.setMicBlocked({ show: true, msg: t("voice.agent_unavailable") });
  try { api.clientLog("🤖 agent unavailable", { text: `${retry.tries} rooms, no agent`, state: "agent_unavailable" }); } catch (_) {}
  if (!_everBooted) _unblockBoot(false);
}
// Advance the boot phase ONLY during the very first boot (later reconnects never touch the splash). Ignores
// out-of-order/unknown phases so a late backend milestone can't rewind the animation.
function _bootPhase(p) {
  if (_everBooted) return;
  const cur = store.BOOT_PHASES.indexOf(store.bootPhase());
  const nxt = store.BOOT_PHASES.indexOf(p);
  if (nxt > cur) store.setBootPhase(p);
}

// injected by components/main on mount (same as session.js)
export function attachVideo(el) { videoEl = el; }
export function attachBotAudio(el) {
  botAudioEl = el;
  health.watchBotElement(el);   // V2-788: pause/ended/error/stalled/waiting → the speaker's health
  // ICON↔AUDIO PARITY — SELF-CORRECTING INVARIANT (hydration bug 2026-07-17): the vendor LiveKit `attachToElement`
  // sets `element.muted = false` on EVERY attach — including INTERNAL RE-ATTACHES when replacing the
  // mediaStreamTrack (the agent's new track after startup / reconnection), which run WITHOUT passing through our
  // TrackSubscribed and WITHOUT firing 'playing' (the same MediaStream is reused → no reload). Result: icon
  // "muted" (localStorage) but the voice PLAYING after a refresh. Since any muted/volume change fires
  // 'volumechange', we reassert the signal state there (recursion guard: only writes if it differs) + volume=0
  // backstop (the vendor never touches volume on this path) + IMMEDIATE HYDRATION of persisted state on mount.
  const enforce = () => vol.enforce(el);   // muted ⇒ volume 0, else his level for this screen (services/volume.js)
  try {
    el.addEventListener("volumechange", enforce);   // cualquier des-mute externo (vendor/startAudio) se revierte al instante
    el.addEventListener("playing", enforce);
    vol.bind(el);                                   // hydration NOW, then every change of his level or the 🔊
  } catch (_) {}
}
// ── AUDIO PLAYBACK UNLOCK (V2-573) ───────────────────────────────────────────────────────────────────────────
// Measured cause of «no puedo oír la voz en el móvil»: EVERY mobile browser refuses to start playing a remote
// audio track until the page has had a user gesture, and this shell connects the session at LOAD time
// (mobile/app/main.js calls `ensureVoice()` before anyone has touched the screen — deliberately, so the agent is
// live the instant the app opens). The `play()` call in TrackSubscribed then rejects, which was handled with an
// alert — but a rejected `play()` is only HALF of it: LiveKit keeps its own audio element/context per room and
// exposes `room.canPlaybackAudio` + `room.startAudio()` for exactly this, and `startAudio()` was never called
// anywhere in this codebase. So the recovery depended on the operator finding a banner, and the SDK's own
// blocked state was never cleared.
//
// `unlockAudio()` is idempotent and safe to call on every pointerdown: with playback already allowed it is a
// no-op. It must run INSIDE the gesture's call stack — awaiting anything first spends the user-activation.
export async function unlockAudio() {
  let ok = true;
  audio.resumeContext();   // first, before any await: the voice's gain (iOS) plays only in a running context
  try {
    if (room && room.canPlaybackAudio === false && typeof room.startAudio === "function") {
      await room.startAudio();
    }
  } catch (_) { ok = false; }
  try {
    if (botAudioEl && botAudioEl.paused && botAudioEl.play) await botAudioEl.play();
  } catch (_) { ok = false; }
  const blocked = !!(room && room.canPlaybackAudio === false) || !ok;
  store.setAudioBlocked(blocked);
  if (!blocked) store.hideAlert();
  return !blocked;
}

// Voice starts ACTIVE by default (active icon, playing). After an agent reset it returns to this state.
export function unmuteVoice() {
  store.setBotMuted(false);
  try { localStorage.setItem("hb_bot_muted", "0"); } catch (_) {}
  applyBotMute();
}
export function getStream() { return stream; }
export function getDc() { return null; }         // no raw data channel; kept for interface compat
export function getGate() { return null; }       // speaker-gate is server-side now
export function getAudit() { return audit; }
export function isActive() { return started; }

// ---- mic / camera toggles ----
// V2-654: the TRANSPORT half only — state, icon, storage and engine belong to `services/mic.js`, which installs
// this via `mic.useTransport()`. The PROMISE of `setMicrophoneEnabled` is caught (a sync catch never saw its
// rejection: a silent icon/mic divergence), and the track's synchronous `enabled` is what makes the wire quiet.
//
// V2-749 — the wake-word PARK is a second axis («is anybody going to read this audio?»), neither the switch nor
// the attention mode: it never writes `mic.setMuted`, is never persisted, and meets the switch only here, where
// a closed microphone keeps its veto. V2-831 T-18: a parked (muted) track still yields frames at the agent and a
// cloud STT bills each one, so the park is also TOLD to the engine (`zaelar-tap` → `voice/mic_input.py`, which
// closes the session's audio input) on every change and every heartbeat — a lost packet or a fresh agent session
// (born unparked, against deafness) heals within one beat. The mute needs no packet: `POST /api/mic` carries it.
let _tapParked = false;
// THE MIC OPENS WHEN THE PIPELINE IS READY, NOT WHEN THE ROOM IS: the track is published CLOSED and stays so until the
// agent raises `ready` on the boot channel (STT, TTS and manager live; the ready word sounds at that instant), or a
// pipeline says it is NOT ready (`ready` with `ok:false`) or says nothing for far too long. There is no timer that opens
// it: a mic that hears nothing is worse than a mic that waits. A third veto beside the switch and the park, never
// persisted, never drawn as his mute. Typed lines wait with it (`_outbox` hold) and go out the instant it opens.
let _waitReady = false, _readyTimer = null, _notReadyShown = false, _ownCaption = false;
const READY_SILENCE_MS = 45000;   // no signal at all (the engine's own net answers at 12 s): an error with a retry, never an open mic
const _micHeld = () => _tapParked || _waitReady;
// Not ready is a mic CONDITION (`device-health`, as `no_agent`): every surface paints it from `store.micHealth()`.
const _setNotReady = (on, why) => health.setCondition("mic", "not_ready", on, why);
const [_connectingSig, _setConnectingSig] = createSignal(false);
export function micConnecting() { return _connectingSig(); }   // reactive: «connecting» until the pipeline says ready
function _micReady(by) {
  if (!_waitReady) return;
  clearTimeout(_readyTimer); _readyTimer = null;
  if (_notReadyShown) { store.hideAlert(); if (_ownCaption) store.setMicBlocked({ show: false, msg: "" }); _ownCaption = false; }   // a late `ok:true` clears the error
  _waitReady = false; _setConnectingSig(false); _notReadyShown = false; _setNotReady(false, "ready");
  try { api.clientLog("🎙️ mic opened on ready", { text: by, state: "ready_" + by }); } catch (_) {}
  _applyMicTransport(mic.muted());
  _drainOutbox();   // what he typed while it connected goes now
}
// The pipeline never got ready: say so plainly, keep the mic CLOSED, offer the retry. Idempotent (a rejoin repeats it).
function _micNotReady(why) {
  if (!_waitReady || _notReadyShown) return;
  _notReadyShown = true; clearTimeout(_readyTimer); _readyTimer = null; _setConnectingSig(false); _setNotReady(true, why);
  if (!store.micBlocked().show) { store.setMicBlocked({ show: true, msg: t("voice.alert_not_ready") }); _ownCaption = true; }   // on the orb itself; a real mic block keeps its own caption
  _drainOutbox();   // an error is not a hold: his lines go over HTTP now (the engine takes them as text)
  try { api.clientLog("🎙️ pipeline not ready", { text: why, state: "not_ready_" + why }); } catch (_) {}
  if (!_everBooted) _unblockBoot(false);
  store.showAlert(t("voice.alert_not_ready"), () => { _notReadyShown = false; reconnect(); });
}
function _holdMicUntilReady() {
  _waitReady = true; _setConnectingSig(true); clearTimeout(_readyTimer);
  _notReadyShown = false;
  _readyTimer = setTimeout(() => _micNotReady("silence"), READY_SILENCE_MS);
}
const [_parkedSig, _setParkedSig] = createSignal(false);
// 2026-11-11 — his CLOSED mic releases the device (the red dot goes out); opening it reacquires it (`mic-device.js`).
const _micDevice = createMicDevice({
  acquire: () => navigator.mediaDevices.getUserMedia({ audio: streamKey ? JSON.parse(streamKey) : true }),
  adopt: async (fresh) => {
    const tr = fresh.getAudioTracks()[0];
    if (tr) tr.enabled = !_micHeld();
    const pub = room && room.localParticipant ? [...room.localParticipant.audioTrackPublications.values()][0] : null;
    if (pub && pub.track && tr) await pub.track.replaceTrack(tr, true);
    stream = fresh;
    audio.rebindMic(fresh);
    health.watchMicTrack(tr);
    mic.readWire();   // the icon follows the wire: the reopened capture is what makes it open
    _declareInput();  // R11.1: a new capture may be a new input
  },
  // 2026-11-18 — a revive is PROVED on the wire, republished, or the session restarts (`mic-device.js` VERIFY_MS).
  current: () => stream,
  probe: async () => { const tr = stream && stream.getAudioTracks()[0]; return tr ? { ended: tr.readyState === "ended", muted: tr.muted, wired: room && room.state === ConnectionState.Connected ? wireOpen(room) : null, level: tr.enabled ? await _capLevel() : null } : null; },
  republish: async () => { await republishMic({ room, track: stream && stream.getAudioTracks()[0], closed: mic.muted() || _micHeld(), wrap: (tr) => new LocalAudioTrack(tr) }); mic.readWire(); },
  restart: async () => { try { stream.getTracks().forEach((tr) => tr.stop()); } catch (_) {} await _down(); return start(); },
  // voz a tope V3: the smallest repair first — the context resumed and the live track enabled again, in place
  soften: async () => {
    try { audio.resumeContext(); } catch (_) {}
    const tr = stream && !stream.__silent && stream.getAudioTracks()[0];
    if (!tr || tr.readyState === "ended" || tr.muted) return false;
    tr.enabled = !_micHeld();
    return true;
  },
  roomUp: () => !!room && room.state === ConnectionState.Connected,
  log: (what, e) => {
    _heal.door(what); if (e && what === "reopen_failed") health.micCaptureResult(e);   // its step: the heal's row; a refused retake: the mic's health
    try { api.clientLog("🎙️ mic " + what, { text: e ? String(e.name || e) : what, state: what }); } catch (_) {}
  },
});
// V2-970: the capture's own peak, else the sender's level — iOS gives no sender level and a null was believed (4 min of silence).
const _capLevel = async () => { const p = audio.micPeak(); return p != null ? p : (room ? sentLevel(room) : null); };
// 2026-11-16 — the SYSTEM lost the capture track (`device-health.onMicLost`): take the device again (`voice-heal.js`).
// voz a tope V3 (session 910ebe59): a chat-only session born of a TRANSIENT refusal (`__transient`: iOS answers
// NotReadableError while its audio is interrupted) is a mic not taken YET — revived like a lost one, the real capture
// replacing the silent track in the same room. A permanent denial keeps the chat-only session until his gesture.
function _reviveMic(why, opts) {
  if (!started || !stream || (stream.__silent && !stream.__transient) || mic.muted()) return Promise.resolve(false);
  const g = _gen, silent = !!stream.__silent;
  _pauseCapture(true);   // never with his mic closed: the guard above returned first
  return _micDevice.revive(() => g !== _gen || mic.muted(), opts).finally(() => _pauseCapture(false)).then((ok) => {
    try { api.clientLog(ok ? (silent ? "🎙️ real mic taken" : "🎙️ mic revived") : "🎙️ mic not revived", { text: String(why), state: ok ? "revived" : "revive_failed" }); } catch (_) {}
    if (ok && silent) { health.micCaptureResult(null); store.setMicBlocked({ show: false, msg: "" }); }
    return ok;
  });
}
// ONE door brings the capture back, whatever killed it — a lock, a call, a route, a transient refusal (V2-970).
const _TRANSIENT_MIC = new Set(["NotReadableError", "AbortError"]);
const _heal = createVoiceHeal({
  open: () => started && !!stream && !mic.muted() && !_micHeld() && (!stream.__silent || !!stream.__transient),
  track: () => stream.getAudioTracks()[0], owed: () => !!stream.__transient, level: _capLevel,
  wire: () => (room && room.state === ConnectionState.Connected ? wireOpen(room) : null),
  revive: (why) => _reviveMic(why, { force: true }), recover: (why) => recoverMic(why),
});
try { navigator.mediaDevices.addEventListener("devicechange", () => { _heal.poke("devicechange"); _declareInput(); }); } catch (_) {}
// R11.1 — this device's input, declared on its participant (`mic-device.inputAttributes`) so the engine can say how each
// turn was heard: when the mic is published, on a new capture, and on every route change (the phone app's bridge).
let _nativeRoute = null;
function _declareInput() {
  const a = inputAttributes(stream && !stream.__silent && stream.getAudioTracks()[0], _nativeRoute);
  if (!a || !room || !room.localParticipant || room.state !== ConnectionState.Connected) return false;
  try { Promise.resolve(room.localParticipant.setAttributes(a)).catch(() => {}); } catch (_) { return false; }
  return true;
}
try {
  const nb = window.ZaelarNative && window.ZaelarNative.audio;
  if (nb) {
    Promise.resolve(nb.route()).then((r) => { if (r) { _nativeRoute = r; _declareInput(); } }).catch(() => {});
    nb.onRouteChange((r) => { _nativeRoute = r; _declareInput(); });
  }
} catch (_) {}
// V2-910 — the red mic's tap (`mic-recover.js`): this engine hands in what it owns.
export const recoverMic = createMicRecover({
  started: () => started, start: () => start(), stop: () => stop(), revive: (why, o) => _reviveMic(why, o),
  resetRetries: () => { _agentRetry.reset(); _startingRetry.reset(); },
});
function _applyMicTransport(want) {
  const off = want || _micHeld();
  if (want) _micDevice.release(stream);
  else if (_micDevice.released() && (started || starting)) { const g = _gen; _micDevice.reacquire(() => g !== _gen || mic.muted()); }
  if (stream) stream.getAudioTracks().forEach(t => t.enabled = !off);
  if (room && room.localParticipant && (started || starting)) {   // no session: LiveKit would open a capture of its own
    try { Promise.resolve(room.localParticipant.setMicrophoneEnabled(!off)).catch(() => {}).then(() => mic.readWire()); } catch (_) {}
  }
}
let _capturePaused = false;   // R5: his capture is being revived — the ear waits for it (the state every beat re-sends)
const _sendTap = () => _publish("zaelar-tap", { parked: _tapParked || !!_train || vol.voiceHeld(), capture: _capturePaused ? "paused" : "ok" });   // training pauses the agent too, and so does a card's recording
createEffect(() => { vol.voiceHeld(); _sendTap(); });
// INI-089 — FREE MODE follows the credit: running out closes the voice here (the engine closed its side), and the
// credit coming back opens it again unless ⏻ is off. Only the transition acts, never the steady state.
let _freeWas = false;
createEffect(() => {
  const free = noCredit(store.energy());
  if (free === _freeWas) return;
  _freeWas = free;
  if (free) { if (started || starting) stop().catch(() => {}); }
  else if (!store.powerOff()) start().catch(() => {});
});   // V2-955 M4b: a card's recording parks the ear at once, not at the next beat
const _pauseCapture = (on) => { if (_capturePaused !== on) { _capturePaused = on; _sendTap(); } };
export function setTapParked(parked) {   // park/unpark WITHOUT touching the switch, same transport; no-op when unchanged
  const next = !!parked;
  if (next === _tapParked) return _tapParked;
  _tapParked = next;
  _setParkedSig(next);
  _applyMicTransport(mic.muted());
  _sendTap();
  try { api.clientLog(next ? "🔇 grifo aparcado (modo palabra)" : "🔊 grifo abierto", { state: next ? "parked" : "open" }); } catch (_) {}
  return _tapParked;
}
export function tapParked() { _parkedSig(); return _tapParked; }   // reactive: the Orb greys mic+speaker (T-18)
export function applyMic() { mic.applyNow("session"); }
export function applyCam() { if (stream) stream.getVideoTracks().forEach(t => t.enabled = !store.camOff()); }
export function toggleMic() { mic.toggle("orb"); }
export function applyBotMute() {
  if (!botAudioEl) return;
  vol.enforce(botAudioEl);   // muted + volume 0 (the backstop, even if the vendor unmutes the element), else his level
}
export function toggleBotMute() {
  const next = !store.botMuted(); store.setBotMuted(next); localStorage.setItem("hb_bot_muted", next ? "1" : "0");
  applyBotMute();
  // THE ICON RULES (V2-087). Previously there were TWO switches for one thing: this one (local <audio> mute) and
  // the server's synthesis, which governed ONLY `chatOpen`. With chat open, you could press 🔊, the icon would turn
  // ON, the «with voice» notice would appear… and nothing would play because the server still did not synthesize. The
  // icon LIED and seemed stuck. Now the server follows the icon: open chat still mutes by default (saving
  // latencia y coste de TTS), pero el operador puede recuperar la voz con un clic sin cerrar el chat.
  setVoiceOutput(!next);
  store.setVoiceFlash({ text: next ? t("voice.flash_muted") : t("voice.flash_voice_on"), show: true });
  clearTimeout(toggleBotMute._t); toggleBotMute._t = setTimeout(() => store.setVoiceFlash(f => ({ ...f, show: false })), 1600);
}
export async function toggleCam() {
  const next = !store.camOff(); store.setCamOff(next); localStorage.setItem("hb_cam_off", next ? "1" : "0");
  // CAMERA CAPTURE DISABLED (operator, 2026-08-28) — see the note in start(). The toggle still records the
  // preference (so a future re-enable honors it) but never opens the device.
  // if (!next && stream && stream.getVideoTracks().length === 0) {
  //   try {
  //     const vs = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, facingMode: "user" } });
  //     vs.getVideoTracks().forEach(t => stream.addTrack(t)); if (videoEl) videoEl.srcObject = stream;
  //   } catch (e) { console.warn("camera unavailable:", e); }
  // }
  applyCam();
}

// Fill the two capture selects wherever they currently live. They used to sit in the desktop's bottom-left
// diagnostic line, which existed permanently, so `start()` could populate them once and forget. Since V2-542
// they live in ⚙ → Voz, which is BUILT WHEN OPENED — so the panel has to be able to ask for them to be filled,
// and `start()` keeps asking too (the panel may be open while the session reconnects).
export async function mountMicPickers() {
  await populateMicPicker();
  populateMicModePicker();
}

async function populateMicPicker() {
  try {
    const devs = await navigator.mediaDevices.enumerateDevices();
    const ins = devs.filter(d => d.kind === "audioinput");
    const sel = document.getElementById("micsel"); if (!sel) return; sel.innerHTML = "";
    const cur = stream && stream.getAudioTracks()[0] && stream.getAudioTracks()[0].getSettings().deviceId;
    ins.forEach(d => { const o = document.createElement("option"); o.value = d.deviceId; o.textContent = d.label || t("voice.mic_fallback", { id: d.deviceId.slice(0, 6) }); if (d.deviceId === (micDeviceId || cur)) o.selected = true; sel.appendChild(o); });
    sel.onchange = () => { micDeviceId = sel.value || null; localStorage.setItem("zaelar_mic", micDeviceId || ""); store.setConnState(t("voice.conn_switching_mic")); stop(); setTimeout(start, 350); };
  } catch (e) { console.warn("enumerateDevices failed:", e); }
}

// Selector de modo de captura (junto al de micro). Cambiar reconecta (aplica al abrir getUserMedia).
function populateMicModePicker() {
  const sel = document.getElementById("micmode"); if (!sel) return;
  const cur = micMode();
  const opts = [
    ["isolate", t("voice.micmode_isolate")],
    ["full", t("voice.micmode_full")],
    ["raw", t("voice.micmode_raw")],
  ];
  sel.innerHTML = "";
  opts.forEach(([v, label]) => { const o = document.createElement("option"); o.value = v; o.textContent = label; if (v === cur) o.selected = true; sel.appendChild(o); });
  // No `style.display` any more: these selects used to live hidden in the desktop's diagnostic line and had to
  // unhide themselves. In ⚙ → Voz they are ordinary rows, and forcing a display here would only be a leftover
  // instruction pretending to reveal something that was never covered.
  sel.onchange = () => {
    localStorage.setItem("zaelar_micmode", sel.value);
    store.setConnState(t("voice.conn_switching_capture")); stop(); setTimeout(start, 350);
  };
}

// Clean exit from a `start()` that has already been invalidated. Releases whatever this startup opened, and leaves.
//
// WHAT IT DELIBERATELY DOES **NOT** DO: touch `started`/`starting`. The one who invalidated us was `stop()`, which
// already left them as it should; and by the time we get here there may be ANOTHER `start()` under way — the
// `stop(); setTimeout(start, 350)` pattern of a mic swap or a reconnect — whose flags we would trample. Fixing one
// race cannot consist of opening the next.
// ── THE WARM MICROPHONE (2026-10-26) ────────────────────────────────────────────────────────────────────────
// Every `start()` used to call getUserMedia and every `stop()` killed the track — and `room.disconnect()` killed it
// too (LiveKit stops local tracks by default). A phone runs that pair all the time: the automatic reconnect after the
// screen locks (`stop(); setTimeout(start, 500)`), the voice taken back from another screen, ⏻ off and on. On an iPhone
// home-screen app each fresh getUserMedia may show the permission sheet again — the operator: «cada vez que entro en el
// agente me pide el permiso del micrófono… se lo quisiera dar una vez y ya».
// So a stopped session PARKS its stream for `_WARM_MS` instead of closing it, and the next start() with the same
// constraints takes it back: same device, no new request, no sheet. Nothing reuses it after that window: the browser's
// recording indicator never outlives a stopped agent by more than a few seconds, and leaving the page releases it now.
const _WARM_MS = 4000;
let _warm = null, _warmKey = "", _warmT = null, streamKey = "";
function _releaseWarm() {
  clearTimeout(_warmT); _warmT = null;
  if (_warm) { try { _warm.getTracks().forEach((tr) => tr.stop()); } catch (_) {} _warm = null; }
}
function _parkMic(s, key) {
  _releaseWarm();
  // A chat-only session's silent stream is never taken back: the next start asks for the mic again.
  if (s && s.__silent) { try { s.getTracks().forEach((tr) => tr.stop()); } catch (_) {} return; }
  if (!s || !s.getAudioTracks().some((tr) => tr.readyState === "live")) return;
  _warm = s; _warmKey = key; _warmT = setTimeout(_releaseWarm, _WARM_MS);
}
function _takeWarm(key) {
  const s = _warm;
  if (s && _warmKey === key && s.getAudioTracks().some((tr) => tr.readyState === "live")) {
    clearTimeout(_warmT); _warmT = null; _warm = null;
    return s;
  }
  _releaseWarm();
  return null;
}
try { window.addEventListener("pagehide", _releaseWarm); } catch (_) {}

// Measurement, not behaviour: right before a REAL request, record whether the browser is about to show its permission
// sheet (`prompt`) or already holds the grant (`granted`). On a phone that is the only way to count the sheets the
// operator sees, and to tell which path asked (a reload, a reconnect, ⏻) without guessing.
function _logMicPermission() {
  try {
    if (!navigator.permissions || !navigator.permissions.query) return;
    navigator.permissions.query({ name: "microphone" }).then((st) => {
      api.clientLog("🎙️ mic request", { text: `permission before getUserMedia: ${st.state}`, state: st.state,
        standalone: !!(window.matchMedia && matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true });
    }).catch(() => {});
  } catch (_) {}
}

function _abortedStartup(gen, captured) {
  try { if (captured) captured.getTracks().forEach(tr => tr.stop()); } catch (_) {}
  // Visible, not silent: if this shows up often, something is stopping the session behind the operator's back.
  console.warn(`session.start: aborted mid-startup — the session was stopped while coming up (gen ${gen} ≠ ${_gen})`);
  try { api.clientLog("⏹️ startup aborted", { text: `the session was stopped while coming up (gen ${gen}≠${_gen})`, state: "aborted" }); } catch (_) {}
}

export async function start() {
  if (started || starting) return;
  if (store.mediaHeld()) return;   // held by media: EVERY road that restarts the voice comes here; only its tap lifts it
  // INI-089 — out of credit there is no voice to open (the engine answers `no_credit`); every road comes here, so the
  // boot veil lifts and nothing is asked of the microphone. The effect below brings the voice back with the credit.
  if (noCredit(store.energy())) { if (!_everBooted) _unblockBoot(false); return; }
  _want = true;
  // Another tab holds the session and the 3 s retry below is armed: only that timer retries. main.js's
  // `ensureVoice` effect re-runs the moment `starting` drops, so without this line a tab that lost the lock
  // (another window stole it) re-asked ~140 times a second instead of every 3 s (measured 2026-09-27).
  if (_blockedRetry) return;
  // The browser refused the mic (denied, no device, a policy): asking again before the person acts is a loop.
  if (micDenial.waitingForGesture()) return;
  const gen = _gen;   // see the SESSION GENERATION note above: if it bumps, this startup is no longer the current one
  _installHealth();   // V2-788: once per page — permission, devicechange, the silence detector, gesture recovery
  starting = true; store.setStarting(true); store.setConnState(t("voice.conn_requesting"));
  audit.silent = false; store.setMicBlocked({ show: false, msg: "" });

  // ⏻ GATE against the SERVER'S TRUTH (V2-092 gap, 2026-08-15). `store.powerOff()` is a LOCAL mirror
  // (localStorage) that starts at `false` on any tab/profile that never clicked ⏻ ITSELF — a fresh window
  // reaches here just the same while the engine is stopped elsewhere. Without this gate, the mic is already
  // requested and `api.obsSessionStart()` (below) already opens a real observability session BEFORE main.js's
  // async reconciliation (which runs in parallel, not before) finds out the server is stopped and tears it
  // down — that's the ghost session the flow viewer used to show. Asking the server's truth HERE, before touching
  // anything, makes "stopped" mean nothing happens, not "something happens and gets undone afterwards".
  try {
    // Stamp BEFORE asking, and drop the reply if the operator commanded ⏻ meanwhile — the same rule main.js's
    // seeding has followed since 2026-08-14, never applied here (2026-08-31). This reply is a snapshot of the
    // moment it was REQUESTED: a ⏻ ON that reaches the server while this request is in flight makes it history,
    // and obeying history here tears down the startup the operator just asked for and leaves ⏻ stuck amber. The
    // ordering in Orb.js now makes that race rare; this makes it harmless — the command can also arrive from
    // ANOTHER tab, which no ordering here can prevent.
    // V2-627 adds the OTHER half of the same rule: a snapshot is also history when the operator's ⏻ ON is
    // still IN FLIGHT. `powerCmdAt` only catches a command that arrives after we asked; the press that starts
    // the agent stamps itself BEFORE, so this reply — taken while `POST /api/run/start` was still travelling —
    // would report the state the operator is in the middle of changing, and tearing the startup down here is
    // what made him press ⏻ twice. main.js keeps other roads out of this window; this keeps the window honest
    // even for a start that got in.
    const askedAt = Date.now();
    const rs = await api.runState();
    if (store.powerCmdAt() > askedAt || store.powerOnPending()) { /* the operator's command wins: this is history */ }
    else if (rs && rs.running === false) {
      // The abort used to be SILENT — the operator saw the ⏻ shade and go dark with nothing anywhere to say
      // why, and it took reading his observability log to find it. It is a legitimate outcome (a fresh tab
      // over a stopped agent), so it is not an error; but it is a DECISION, and a decision nobody can see is
      // the one that costs a session to diagnose.
      console.warn("[zaelar] voice startup refused: the server says the agent is STOPPED (⏻ off)");
      api.uiEvent("voice:refused", { reason: "server_stopped", src: "frontend" });
      store.setPowerOff(true); mic.setMuted(true, "server-stopped"); store.setBotMuted(true);   // V2-654: the door
      _want = false;
      starting = false; store.setStarting(false); store.setConnState("—");
      if (!_everBooted) _unblockBoot();   // don't leave the UI stuck on the splash: there's nothing to wait for
      return;
    }
  } catch (_) { /* server truth unknown (not responding yet) — continue with local state, as always */ }

  // SINGLE-SESSION GATE: before touching the mic, request to be the only live session. If another tab/browser has it,
  // tiene, NO abrimos el micro (evita dos micros); avisamos y reintentamos solos hasta que la otra se cierre.
  const claim = _claimNext; _claimNext = false;
  // The lock carries this screen's mic switch (2026-11-18): the engine keeps the STT closed until the holder declares it.
  const acq = claim ? await api.sessionSteal(SID, mic.muted(), micAec()) : await api.sessionAcquire(SID, mic.muted(), micAec());
  if (acq && acq.ok === false) {
    starting = false; store.setStarting(false); started = false; store.setStarted(false); store.setConnState("—");
    store.setMicBlocked({ show: true, msg: t("voice.session_open_other_tab") });
    store.setRemoteHeld(true);
    _standDown("held");
    _armRetry();
    if (!_everBooted) _unblockBoot();   // do not leave the UI trapped on the splash while blocked
    return;
  }
  if (_blockedRetry) { clearTimeout(_blockedRetry); _blockedRetry = null; }
  if (!_everBooted) {
    clearTimeout(_bootTimer);
    // 60s: generous on purpose. A cold boot pays the brain's briefing fetch (≤15s) PLUS the fast layer's own
    // first-turn latency on a LOCAL Ollama model (measured 4-36s depending on how warm it is) — bailing early
    // would unblock the UI before zaelar actually greets you, which reads as more broken, not less.
    // V2-873: past it, «ready» only if the agent IS in the room; otherwise the arrival watch keeps asking (bounded).
    _bootTimer = setTimeout(function safety() {
      if (arrival.agentPresent(room)) { _unblockBoot(); return; }
      _bootTimer = setTimeout(safety, 60000);
    }, 60000);
  }
  try {
    // Local mic capture (for the analyser + to publish). The mode determines signal conditioning (see above).
    const mode = micMode();
    const ad = { ...captureConstraints(mode, navigator), channelCount: 1 };
    if (micDeviceId) ad.deviceId = { ideal: micDeviceId };
    const key = JSON.stringify(ad);
    const warm = _takeWarm(key);
    if (!warm) _logMicPermission();
    let captured = warm;
    if (!captured) {
      try { captured = await navigator.mediaDevices.getUserMedia({ audio: ad }); }
      catch (err) {
        // A refused mic (denied, no device, a policy) is no reason to have no session: without one the engine takes
        // no typed line either. The session comes up CHAT-ONLY on a silent track — he types, the agent answers — and
        // the mic says why it is off. With no audio context the refusal stands, and the catch below gates it.
        if (!micDenial.isRefusal(err) && !_TRANSIENT_MIC.has(err && err.name)) throw err;
        try { captured = micDenial.silentStream(); } catch (_) { throw err; }
        captured.__transient = _TRANSIENT_MIC.has(err.name);   // the real mic is asked for again (`_heal`)
        health.micCaptureResult(err);
        store.setMicBlocked({ show: true, msg: err.name === "NotAllowedError" ? t("voice.mic_denied") : t("voice.mic_in_use") });
        try { api.clientLog("🎙️ chat-only session", { text: `mic refused (${err.name}): session without a mic`, state: "chat_only" }); } catch (_) {}
      }
    }
    if (warm) { try { api.clientLog("🎙️ mic reused", { text: "warm stream taken back — no new permission request" }); } catch (_) {} }
    // An open mic is a RESOURCE, not a value: if the session was stopped while the browser asked for permission,
    // it has to be closed here and now. `stop()` already went by — when it ran, `stream` was still null — and
    // nobody else will do it: the operator would be left with the browser's red dot lit over a stopped agent.
    if (gen !== _gen) return _abortedStartup(gen, captured);
    stream = captured; streamKey = key; _micDevice.reset();
    if (mic.muted()) captured.getAudioTracks().forEach((tr) => { tr.enabled = false; });   // closed from the first frame
    if (!captured.__silent) health.micCaptureResult(null);
    health.watchMicTrack(captured.getAudioTracks()[0]);
    _bootPhase("voz");   // mic granted — the voice link is coming up (frontend-known milestone)
    await populateMicPicker();
    populateMicModePicker();
    // CAMERA CAPTURE DISABLED (operator, 2026-08-28): the session is mic-only for now. The CameraUnit surface
    // was already hidden (2026-08-09), yet this best-effort acquisition still ran on every start() and made the
    // browser ask for camera permission on each boot — most jarring on the phone shell. Kept commented, NOT
    // deleted: re-enabling is uncommenting this block and the matching one in toggleCam().
    // if (!store.camOff()) {
    //   try { const vs = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, facingMode: "user" } }); vs.getVideoTracks().forEach(t => stream.addTrack(t)); }
    //   catch (e) { console.warn("camera unavailable (audio continues):", e); }
    // }
    // After enumerating devices and (maybe) asking for the camera, two more `await`s have gone by. Here `stop()`
    // would have closed the mic and set `stream = null`, so carrying on means `initMic(null)` — the original error.
    if (gen !== _gen) return _abortedStartup(gen, null);
    if (videoEl) videoEl.srcObject = stream;
    started = true; store.setStarted(true); store.setRemoteHeld(false);
    api.obsSessionStart("voice");   // opens (or reattaches) the work session grouping events — see api.js
    audio.initMic(stream);   // AudioContext + mic analyser → orb visualiser + mic-level meter keep working
    _startSpeakerShadow();   // V2-651 F0: fingerprint each speech segment in the browser, log-only (shadow)
    health.watchAudioContext(audio.context());   // V2-788: suspended/interrupted → the speaker's health

    // --- LiveKit room ---
    const tk = await api.lkToken();
    const { token, url, ok } = tk;
    if (arrival.tokenVerdict(tk) === "starting") {
      // V2-873 — the engine's worker is still registering: a room now would never get its agent. Release what this
      // start opened and ask again, bounded; never the ⏻-off path below.
      started = false; store.setStarted(false); api.obsSessionEnd("voice_starting");
      try { stream.getTracks().forEach((tr) => tr.stop()); } catch (_) {}
      starting = false; store.setStarting(false);
      return _noAgent(_startingRetry);
    }
    _startingRetry.reset();
    if (arrival.tokenVerdict(tk) === "no_credit") {
      // INI-089 — out of credit is not ⏻: release what this start opened and leave the switch where it is.
      started = false; store.setStarted(false); _want = false; api.obsSessionEnd("no_credit");
      try { stream.getTracks().forEach((tr) => tr.stop()); } catch (_) {}
      starting = false; store.setStarting(false); store.setConnState("—");
      if (!_everBooted) _unblockBoot(false);
      return;
    }
    // Backstop for the gate above: if the server stopped right in this gap (between the initial check and
    // here), `/api/token` says so with a 409 instead of a JWT. Undo what's ALREADY open (mic + observability
    // session) instead of carrying `token: undefined` forward into a LiveKit room that will never connect.
    if (!ok) {
      started = false; store.setStarted(false); _want = false;
      store.setPowerOff(true); mic.setMuted(true, "server-stopped"); store.setBotMuted(true);   // V2-654: the door
      api.obsSessionEnd("engine_stopped");
      try { stream.getTracks().forEach((tr) => tr.stop()); } catch (_) {}
      starting = false; store.setStarting(false); store.setConnState("—");
      if (!_everBooted) _unblockBoot();
      return;
    }
    if (gen !== _gen) return _abortedStartup(gen, null);   // do not build a room for a session that no longer exists
    room = new Room({ adaptiveStream: false, dynacast: false });
    const _r = room;
    room.on(RoomEvent.TrackSubscribed, (track) => {
      // INSTRUMENTATION (2026-07-23, "nothing plays" with no apparent server-side cause): the server confirms TTS
      // (TTSMetrics with audio>0) but the operator hears nothing — we need to see EXACTLY where it breaks in the
      // navegador, en el mismo stream de observabilidad (kind="client", /debug + timeline). No condiciona nada,
      // it only reports — best-effort, and can never break real playback.
      try {
        api.clientLog("🔈 TrackSubscribed", {
          text: `kind=${track.kind} hasEl=${!!botAudioEl}`,
          state: track.kind,
        });
      } catch (_) {}
      if (track.kind !== "audio" || !botAudioEl) return;
      health.watchRemoteTrack(track.mediaStreamTrack);   // V2-788: remote mute/unmute/ended → the speaker's health
      try { track.attach(botAudioEl); } catch (e) {
        try { api.clientLog("⚠️ track.attach() threw", { text: String((e && e.message) || e) }); } catch (_) {}
      }
      applyBotMute();   // el attach del vendor SIEMPRE des-mutea (attachToElement) → re-asertar muted+volume
      try {
        api.clientLog("🔈 bot audio: estado tras attach", {
          text: `muted=${botAudioEl.muted} volume=${botAudioEl.volume} paused=${botAudioEl.paused} `
              + `readyState=${botAudioEl.readyState} hasSrcObject=${!!botAudioEl.srcObject}`,
          muted: botAudioEl.muted, state: localStorage.getItem("hb_bot_muted"),
        });
      } catch (_) {}
      if (botAudioEl.play) botAudioEl.play().then(() => {
        store.hideAlert();
        try {
          api.clientLog("🔈 play() OK", {
            text: `muted=${botAudioEl.muted} volume=${botAudioEl.volume} paused=${botAudioEl.paused}`,
          });
        } catch (_) {}
      }).catch((e) => {
        // THIS is where a browser autoplay policy (Chrome requires a user gesture) silently blocks sound
        // for the operator — WITHOUT this there was no way to see it from the server.
        try { api.clientLog("⚠️ play() RECHAZADO (posible bloqueo de autoplay)", { text: String((e && e.name) || e) + ": " + String((e && e.message) || "") }); } catch (_) {}
        // V2-573: the banner is no longer the ONLY way out. The signal makes the block visible on the orb, and the
        // banner's action now goes through the full unlock (`room.startAudio()` first) rather than a bare
        // `play()` that a suspended LiveKit audio context rejects again.
        store.setAudioBlocked(true);
        store.showAlert(t("voice.alert_tap_audio"), () => { unlockAudio(); });
      });
      try { audio.attachBot(new MediaStream([track.mediaStreamTrack]), vol.routesOut()); } catch (_) {}   // iOS: out by the gain
    });
    // V2-573 — THE SDK'S OWN VERDICT ON WHETHER SOUND CAN COME OUT. `play()` rejecting is one symptom; this is
    // the state, and it also fires when playback is RESTORED, which is what lets the orb stop shouting on its
    // own. Without this listener the shell could only learn about a block from a track that happened to arrive.
    room.on(RoomEvent.AudioPlaybackStatusChanged, () => {
      const blocked = room.canPlaybackAudio === false;
      store.setAudioBlocked(blocked);
      try { api.clientLog(blocked ? "🔇 audio BLOQUEADO por el navegador" : "🔈 audio desbloqueado",
                          { text: `canPlaybackAudio=${room.canPlaybackAudio}` }); } catch (_) {}
      if (blocked) store.showAlert(t("voice.alert_tap_audio"), () => { unlockAudio(); });
      else store.hideAlert();
    });
    room.on(RoomEvent.ConnectionStateChanged, (st) => {
      if (st === ConnectionState.Connected) {
        store.setConnState(t("voice.conn_connected"), true); store.hideAlert();
        _rec.connected();                                // the link is back: the backoff starts again from its first step
        // RECONCILE the canvas: the server may have restarted while the page was open → its `open_widgets`
        // became empty/stale while the screen kept showing widgets, and NOBODY pushed them again until the
        // next canvas change → the brain "did not know" what the operator had in front of them (or thought they had
        // abierto algo que no). El frontend es AUTORITATIVO: al (re)conectar re-reporta su set REAL de abiertos.
        try { window.__zaelarDesktop && window.__zaelarDesktop._reportOpen(); } catch (_) {}
        // RECONCILE voice synthesis (bug 2026-07-23): setVoiceOutput() travels over a "fire-and-forget" datum
        // SIN ack — si el mensaje se perdió en una reconexión a medias, el server podía quedar con audio_enabled
        // en False (modo chat) PARA SIEMPRE aunque el chat ya estuviera cerrado en el cliente ("no suena ni
        // subtitula" con el chat cerrado). Al (re)conectar, el cliente es AUTORITATIVO: re-afirma el estado REAL
        // desired — the same pattern as the canvas reconciliation above.
        // V2-087: la verdad es el ICONO (`botMuted`), no `chatOpen`. Antes esto reconciliaba contra el chat, así
        // que una reconexión DESHACÍA el «quiero oírte con el chat abierto» que el operador acabara de pedir.
        setVoiceOutput(!store.botMuted());
        _drainOutbox();          // lines typed while nothing could take them go now
      }
      else if (st === ConnectionState.Reconnecting) store.setConnState(t("voice.conn_reconnecting"));
      else if (st === ConnectionState.Disconnected) { store.setConnState("—"); if (started) store.setBotSpeaking(false); }
      else store.setConnState(String(st));
    });
    room.on(RoomEvent.Disconnected, () => { if (room === _r && started) autoReconnect("disconnected"); });
    room.on(RoomEvent.ParticipantConnected, (p) => {
      if (!arrival.agentPresent(room)) return;
      if (_agentWatch) { _agentWatch(); _agentWatch = null; }
      _agentRetry.reset();
      health.setCondition("mic", "no_agent", false, "agent joined");
      try { api.clientLog("🤖 agent in the room", { text: String((p && p.identity) || ""), state: "agent_joined" }); } catch (_) {}
      _publish("zaelar-ready", {});   // ask for the barrier: a `ready` raised before this screen joined is not lost
    });
    // voz a tope V3 (session 25e4c7d0): the agent leaving a room still `Connected` left the page deaf until the lock
    // expired. An empty room is an empty room however it got empty: the bounded way out of a room no agent joined.
    room.on(RoomEvent.ParticipantDisconnected, (p) => _agentLeft(_r, p));
    // Debug-bus contract messages (topic "vl2", voice/engine/pipeline/instrument.py). During the FIRST boot the
    // agent reports ordered milestones — {type:"boot", phase:"memoria"|"reflejo"} as each subsystem comes online —
    // and finally {type:"ready"} = init done (voice live + memory composed + warm), emitted BEFORE zaelar greets.
    room.on(RoomEvent.DataReceived, (payload, _participant, _kind, topic) => {
      if (topic !== "vl2") return;
      try {
        const m = JSON.parse(new TextDecoder().decode(payload));
        if (m.type === "ready") {
          if (m.ok === false) _micNotReady("engine_timeout");
          else { _micReady("ready"); if (!_everBooted) _unblockBoot(); }
        }
        else if (m.type === "boot" && m.phase && !_everBooted) _bootPhase(m.phase);
      } catch (_) {}
    });
    // AUDIO-SYNCED CAPTIONS: LiveKit forwards the agent's transcription incrementally, paced to its audio playout
    // (TextSynchronizer). Each segment carries a cumulative `text` + `final`. We feed the AGENT's (remote) segments
    // to the live caption overlay — the operator's own STT (local participant) is handled via SSE, not here.
    room.on(RoomEvent.TranscriptionReceived, (segments, participant) => {
      if (participant && participant.isLocal) return;
      // V2-752 — SAY ONCE, TO THE ENGINE, THAT THIS CHANNEL IS ALIVE. Auditing session fce3eff3 the chat wall
      // behaved exactly as it would with the crawl disabled, and there was no way to tell «no captions arrived»
      // from «captions arrived and the wall ignored them» — a whole fix was planned around a guess. One line
      // per session, the first segment only, so the next audit reads it instead of guessing.
      if (!_capSeen) { _capSeen = true; api.clientLog("📝 subtítulos sincronizados VIVOS", { text: "TranscriptionReceived" }); }
      for (const s of (segments || [])) { store.pushCaptionSeg(s.id, s.text, s.final); heardAloud(s.text); }
    });

    store.setConnState(t("voice.conn_connecting"));
    _holdMicUntilReady();   // published closed below; only `ready` opens it
    await room.connect(url, token);
    // Connecting to the room is the longest `await` of all. If we were invalidated during it, `stream` is null and
    // this very line would blow up just like the `initMic` one — and we would leave a connected room behind as well.
    if (gen !== _gen) { try { await room.disconnect(); } catch (_) {} return _abortedStartup(gen, null); }
    // Publish the mic track we already captured (so the analyser and the published audio are the SAME track).
    // FAIL CLOSED (2026-11-18, session af04be1f): the track is published ALREADY in the switch's state — disabled and
    // muted before `publishTrack`, never «published open, then muted by the transport below». That order left a
    // window on every reconnect, engine restart and device switch in which a closed mic sent audio.
    const micTrack = stream.getAudioTracks()[0];
    await publishMic({ track: micTrack, closed: mic.muted() || _micHeld(),
                       wrap: (tr) => new LocalAudioTrack(tr), publish: (lt) => room.localParticipant.publishTrack(lt) });
    _publish("zaelar-ready", {});   // the agent may already be ready: ask, never wait for a push that went out before we joined
    _declareInput();   // R11.1: which mic, at what rate, through which route
    // V2-654: registering APPLIES — a track that was just published must be born in the state the icon already
    // shows. This is the reconnect hole: the mute survived in localStorage and on screen, the new publication
    // came up open, and nothing re-asserted it. The probe is what the icon draws: the room's own publication.
    mic.useTransport(_applyMicTransport, () => wireOpen(room));
    vlock.useTransport(_publish, () => { if (started) _startSpeakerShadow(); });   // V2-651 F1: registering re-asserts the switch
    _armWakeEar();
    applyCam();
    openSSE(window.__zaelarDesktop);   // backend→UI events (widgets, bot_speech, transcript, alerts) — same as before
    _startHeartbeat();                 // keep the single-session lock while alive
    starting = false; store.setStarting(false);
    if (_agentWatch) _agentWatch();
    _agentWatch = arrival.watchAgent(room, () => {
      _agentWatch = null;
      if (room !== _r) return;          // a newer room is already up
      try { api.clientLog("🤖 no agent in the room", { text: "a new room is asked for", state: "agent_missing" }); } catch (_) {}
      _down().then(() => _noAgent(_agentRetry));
    });
  } catch (err) {
    starting = false; store.setStarting(false); started = false; store.setStarted(false); store.setConnState("error"); console.error(err);
    const n = err && err.name;
    micDenial.noteCaptureError(err);
    if (["NotReadableError", "NotAllowedError", "OverconstrainedError", "NotFoundError", "SecurityError"].includes(n)) {
      health.micCaptureResult(err);   // V2-788: the capture failure is the mic's health, not only a caption
    }
    if (n === "NotReadableError" || n === "NotAllowedError" || n === "OverconstrainedError") {
      store.setMicBlocked({ show: true, msg: n === "NotAllowedError" ? t("voice.mic_denied") : t("voice.mic_in_use") });
    }
    if (!_everBooted) _unblockBoot();   // a failed boot must never leave the UI locked — let the user retry
    try { await _down(); } catch (_) {}
    // a start that failed on the way (network, token, room) is the policy's to retry; a refused mic waits for his gesture
    if (!micDenial.isRefusal(err) && n !== "NotReadableError" && n !== "OverconstrainedError") _rec.schedule();
  }
}

// The agent left room `r` while the page is still in it: no agent remains → a new room, bounded (`_noAgent`).
function _agentLeft(r, p) {
  if (room !== r || !started || !arrival.isAgent(p) || arrival.agentPresent(r) || asleep()) return;
  try { api.clientLog("🤖 agent left the room", { text: String((p && p.identity) || ""), state: "agent_left" }); } catch (_) {}
  _down().then(() => _noAgent(_agentRetry));
}

// RESILIENT AUTO-RECONNECT, one policy for both shells (`voice-arrival.js::createReconnect`, voz a tope V3): a room
// that reached `Disconnected` while he wants the voice is asked for again with backoff (~40 s, a network switch); while
// LiveKit is `Reconnecting` it is LiveKit's to heal (it retries at once on `online`). Keyed to `_want`, never `started`.
const _rec = arrival.createReconnect({
  want: () => _want && !_blockedRetry && !asleep(),
  start: () => start(),
  onExhausted: () => store.showAlert(t("voice.alert_lost_network"), () => { _rec.now(300); }),
});
function autoReconnect(why) {
  if (!_want) return;
  try { api.clientLog("📶 room dropped", { text: String(why), state: "reconnect", tries: _rec.tries }); } catch (_) {}
  store.setConnState(t("voice.conn_reconnecting"));
  _down();
  _rec.schedule();
}
// The network is back, or the page is shown again (bfcache, a `freeze` where LiveKit closed the room): now.
function _resumeVoice(why) {
  if (!_want || started || starting || asleep()) return;
  try { api.clientLog("📶 voice resumes", { text: String(why), state: "resume" }); } catch (_) {}
  store.setConnState(t("voice.conn_reconnecting"));
  _rec.now(why === "online" ? 500 : 0);
}
try {
  window.addEventListener("online", () => _resumeVoice("online"));
  window.addEventListener("pageshow", () => { _resumeVoice("pageshow"); _heal.poke("pageshow"); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { _resumeVoice("visible"); _heal.poke("visible"); } });
} catch (_) {}

// ── V2-749 · THE CHEAP EAR, AND WHEN THE TAP IS ALLOWED TO CLOSE ───────────────────────────────────────
//
// One effect, reading facts that already exist rather than inventing a state to keep in step:
//   mode        → a wake-word mode is the only one where being cold means «say my name»; `always` has no
//                 word to wait for and `ptt` has a button, so neither may ever park.
//   attentionHit→ the SAME signal the orb paints its colour from (store.pulseAttentionHit, fed by the
//                 engine's own verdicts with their `window_s`). Using it means the audio and the orb can
//                 never disagree: while the ring says «te escucho», the tap is open, full stop.
//   mic.muted   → his hand. A closed microphone is already silent; parking on top of it would only make
//                 the un-mute race the effect.
//   wake.armed  → the recogniser's `onstart` actually fired. Without this the tap could close over an ear
//                 that is not listening, which is the one failure worse than the bill (see wakeword.js).
//
// Nothing here is persisted and nothing here writes the switch: a reload with the spotter unavailable comes
// up exactly as the engine behaved before this existed.
let _wakeWired = false;
function _armWakeEar() {
  // Re-INSTALL on every start, and create the effect once. Measured 2026-09-22: session `b41925f6` was a
  // reconnect in the same tab, `_wakeWired` was already true, and no `grifo aparcado` was ever logged —
  // the mode silently fell back to paying for everything, and the only reason it LOOKED fine is that the
  // paid STT was running. A feature that degrades into the old behaviour without saying so is the one
  // shape of failure nobody reports.
  wake.install({
    // Speech-recognition locale = the instance language (bare "es" maps to Spain Spanish); English when unknown.
    getLang: () => { const l = String((store.lang && store.lang()) || "en"); return l === "es" ? "es-ES" : l; },
    getNames: () => wake.wakeNames(store.assistantName && store.assistantName()),
    onSpot: (spot) => {
      // The SPOT (an interim) is the one that has to be instant: open the tap and light the ring before
      // anything travels, so what he says next reaches the good STT and he can SEE that he was heard.
      // «si dicen Johnny cuatro veces después de darle el botón de Start y no funciona se van a
      // preocupar» — the ring is the answer to that, and it costs nothing to be early.
      // The FINAL is a backstop the engine may well discard; it must not touch the tap, or a late packet
      // would re-open a tap the window has already closed.
      // `parked` travels with the spot: the words before the name are only worth sending when the paid STT
      // was NOT hearing them. With the tap open it already has them, and the browser's ear — which keeps
      // listening while OUR voice plays — would hand over our own reply as his (V2-802 T-08).
      const parked = tapParked();
      if (spot.phase !== "final") { setTapParked(false); store.pulseAttentionHit(8); }
      sendWake({ ...spot, parked });
    },
    // `armed` is NOT a signal — it flips inside the recogniser's own callbacks, which no effect is
    // subscribed to. So the arming pushes the decision instead of waiting to be read: the same function
    // the effect calls, so the two can never reach different conclusions.
    onArmed: (ok, why) => {
      // The ear's own state, in the timeline. Without this line the only evidence it ever ran is whether
      // the tap happened to park, which is exactly how the reconnect above went unnoticed.
      try { api.clientLog(ok ? "👂 oído local armado" : "👂 oído local caído",
                          { state: ok ? "armed" : "down", raw: String(why || "") }); } catch (_) {}
      _applyPark();
    },
    log: (m) => { try { api.clientLog(m, {}); } catch (_) {} },
  });
  if (_wakeWired) { _applyEar(); return; }    // a reconnect: the effect exists, the recogniser does not
  _wakeWired = true;
  createEffect(() => {
    store.attentionMode(); store.agentLive(); store.micMuted();
    store.attentionHit();                       // read INSIDE the effect: this is what re-runs it
    _applyEar();
  });
}
// The ONE place that decides whether the ear runs and whether the tap is closed. Called by the effect and
// by every `start()` — a reconnect must not depend on an effect happening to re-fire, which is exactly how
// session `b41925f6` came up with no ear and nobody noticed.
function _applyEar() {
  if (_wakeMode() && store.agentLive() && !store.micMuted()) wake.start(); else wake.stop();
  _applyPark();
}
function _wakeMode() { return store.attentionMode() === "smart" || store.attentionMode() === "wakeword"; }
function _applyPark() {
  setTapParked(_wakeMode() && store.agentLive() && !store.attentionHit() && !store.micMuted() && wake.armed());
}

// V2-788 — device health. Recovery re-runs the existing unlock (startAudio + re-play) and resumes the analyser
// context, from inside the gesture; the silence detector reads the RECEIVED remote audio's energy.
function _installHealth() {
  health.onMicLost((why) => _heal.poke(why));
  health.install({
    recover: () => { const c = audio.context(); if (c && c.state === "suspended" && c.resume) c.resume().catch(() => {}); return unlockAudio(); },
    level: () => audio.level(audio.botAnalyser()),
    ctxState: () => { const c = audio.context(); return c ? c.state : "closed"; },
  });
}

/** HIS stop (⏻, a hand, the voice taken elsewhere): the intention goes with it, and so does any pending reconnect. */
export async function stop() {
  _want = false;
  _rec.cancel();
  return _down();
}
// The session's teardown. A room that fell, an empty room, a mic swap: the intention stays (see `_want`).
async function _down() {
  _gen++;   // invalidates any `start()` in flight — see the SESSION GENERATION note above
  // V2-749 — a stopped session never leaves the tap parked. A park that outlives its session is an agent
  // that comes back deaf, and from the outside that looks like a broken microphone, not like a bug.
  wake.stop();
  _tapParked = false; _setParkedSig(false);   // not through the transport: a reacquire mid-teardown leaked a capture (measured)
  _waitReady = false; _notReadyShown = false; _setNotReady(false, "stop"); _setConnectingSig(false); clearTimeout(_readyTimer); _readyTimer = null;   // the next start holds the mic again
  const a = botAudioEl;
  try { if (a) { a.pause(); a.srcObject = null; a.removeAttribute("src"); a.load(); } } catch (_) {}
  _stopHeartbeat();   // stop renewing the lock; the server TTL releases it, or `pagehide` does when the tab closes
  _stopSpeakerShadow();   // V2-651 F0: the analyser is about to be closed below — drop the fingerprint loop first
  started = false; starting = false; store.setStarted(false); store.setStarting(false);
  // `false`: do NOT let LiveKit stop the local tracks — the mic is parked warm below, not killed (see _WARM_MS).
  try { if (room) await room.disconnect(false); } catch (_) {} room = null;
// NOTE: the /events stream is NOT closed here. Since 2026-08-09 `main.js` opens it at startup and its lifetime is the
// APPLICATION's, not the voice session's: widget events arrive through it (a worker pushing
// results one by one), and must keep rendering with voice stopped. Closing it here left the screen
  // congelada en dos casos reales y silenciosos — el operador que para la voz, y el navegador que DENIEGA el
// mic (start() fails → passes through here → goodbye to the stream that main.js had just opened).
  if (stream) { _parkMic(stream, streamKey); stream = null; }
  // SOLTAR EL AUDIO DE VERDAD (2026-08-10): antes solo se dejaba caer el analizador del BOT (`dropBot`) y el del
// MIC survived `stop()` with its AudioContext open — hence the visualizer had to be gated by
// `agentLive()` to avoid continuing to publish the level of a stopped mic. Now the entire graph is closed, so
// «stopped» means stopped in reality, not just in the icon; observability also records proof of it.
  store.setBotSpeaking(false); audio.reset("session_stop");
  health.clearSession();   // V2-788: a stopped session is not a broken device
  store.setConnState("—"); store.setLatency("— ms");
}

export async function reset() { await stop(); try { await api.reset(); } catch (_) {} }

// Bug real 2026-07-23 (reporte del operador con captura): resetHard/resetFull hacían `await stop()` ANTES de pedir
// el reset al server — `stop()` cierra la conexión SSE de sse.js (la que enruta "widget close" → desktop.closeAll()),
// así que cuando el server difundía el cierre YA no había nadie escuchando en ese canal. El panel de observabilidad
// SÍ mostraba "close mensajeria"/"close cluster-registro" porque debugbus.js mantiene su PROPIA conexión SSE
// independiente (para poder depurar incluso sin sesión de voz) — pero esa conexión solo alimenta el log, nunca
// llama a desktop. Resultado: nada se cerraba en pantalla, el localStorage `hb_desktop` (que solo `closeAll()`
// limpia) seguía intacto → un refresh restauraba los mismos widgets. Fix: limpiar escritorio + log EN EL CLIENTE,
// de forma optimista y determinista, en vez de depender de un viaje de ida y vuelta por un canal que vamos a matar.
function _clearCanvasAndLog() {
  try { window.__zaelarDesktop && window.__zaelarDesktop.closeAll({ by: "reset" }); } catch (_) {}
  try { store.newSession(); } catch (_) {}
  try { clearWall(); } catch (_) {}
  // A reset also puts the FURNITURE back where it was born (operator, 2026-09-07: «cuando se hace un reset,
  // quiero que el orbe vuelva a su posición inicial»). The canvas is cleared right here, deterministically —
  // the orb's dragged position is the same kind of client-side state, so it rides the same path. Announced as
  // an event because the position (inline styles + `hb_pos_orb`) is owned by Orb.js, not by this module.
  try { document.dispatchEvent(new CustomEvent("hb:canvas-reset")); } catch (_) {}
}

// Un reset deja el sistema LISTO PARA EMPEZAR — y eso incluye la voz (fix 2026-08-12).
//
// REAL measured failure: the operator pressed Reset at 13:21:46 and voice did not return until 13:22:49 — **61 seconds**
// con el ⏻ parpadeando en ámbar. No era un arranque lento: no había ningún arranque. `stop()` tumba la sesión y
// NADIE la levantaba; el único que re-arma es `ensureVoice()` de main.js, que solo corre al cargar la página y en
// cada `pointerdown` — y el clic que dispara el reset llega ANTES del `stop()`, así que ese re-armado se desperdicia.
// La voz se quedaba esperando el SIGUIENTE clic del operador, que tardó un minuto en llegar. El comentario de
// `ensureVoice` presumía de «re-arms after Reset»: no era verdad por este camino.
//
// It is re-armed here, which is also the right place: we are still within the user's gesture (they just pressed the
// confirmar), así que el navegador concede micro/audio sin pelear — que es la razón por la que ese re-armado cuelga
// de `pointerdown` y no de un temporizador.
async function _rearmVoiceAfterReset() {
  if (store.powerOff()) return;              // ⏻ DELIBERATELY OFF: a reset does not disobey the operator
  await new Promise(r => setTimeout(r, 450));  // deja cerrar la Room anterior (mismo settle que reconnect())
  try { await start(); } catch (_) {}
}

// HARD reset (botón Reset, tras confirmación): para la voz, dispara el /reset/hard del server (congela el trabajo
// en curso en la memoria de estado + registra la orden en corto + MATA los procesos de fondo) y limpia los blobs
// de actividad del canvas en el cliente.
export async function resetHard() {
  _clearCanvasAndLog();
  await stop();
  try { await api.resetHard(); } catch (_) {}
  try { store.setTasks([]); } catch (_) {}          // fuera las "nubes" de actividad de fondo del canvas
  unmuteVoice();   // tras un RESET del agente, la voz arranca ACTIVA (icono activo) por defecto
  await _rearmVoiceAfterReset();
}
// Reset CON CHECKBOXES (V2-063, diálogo del botón Reset): opts = {wipeMemory, wipeCredentials}. Si CUALQUIERA es
// true el server SE REINICIA SOLO (SQLite/perfiles en uso) — no hay sesión a la que volver hasta que responda de
// nuevo, así que en vez de re-`start()` (como resetHard) esperamos con un overlay y recargamos la página entera
// cuando vuelva: más simple y robusto que intentar resucitar la Room de LiveKit a medio camino de un reinicio.
export async function resetFull({ wipeMemory = false, wipeCredentials = false,
                                 wipeProfile = false, wipeFiles = false } = {}) {
  _clearCanvasAndLog();
  await stop();
  let res = {};
  try {
    res = await api.resetFull({ wipe_memory: wipeMemory, wipe_credentials: wipeCredentials,
                                wipe_profile: wipeProfile, wipe_files: wipeFiles });
  } catch (_) {}
  if (!res || !res.restarting) {
    // El caso NORMAL del botón Reset (sin borrar memoria ni credenciales): el server sigue vivo, así que la voz
    // vuelve YA. Sin esto el reset dejaba el agente en `stalled` — el ámbar parpadeante — hasta el siguiente clic.
    try { store.setTasks([]); } catch (_) {}
    unmuteVoice();
    await _rearmVoiceAfterReset();
    return;
  }
  store.setRestarting(true);
  const deadline = Date.now() + 45000;      // reinicio típico ~8-10s; generoso por si el arranque va lento
  (async function poll() {
    while (Date.now() < deadline) {
      await new Promise(r => setTimeout(r, 1500));
      try {
        const r = await fetch("/api/status", { cache: "no-store" });
        if (r.ok) { location.reload(); return; }
      } catch (_) { /* server still down — keep waiting */ }
    }
    store.setRestarting(false);   // se acabó la paciencia: deja que el operador recargue a mano
  })();
}
export function toggle() { (started || starting) ? stop() : start(); }
export async function reconnect() {
  if (!started && !starting) return start();
  await stop();
  await new Promise(r => setTimeout(r, 450));
  return start();
}

// ---- text channel ----
// 2026-07-24 the first of these: a line sent while the room was not Connected was dropped and the wall showed it
// as sent; an in-memory queue fixed that one moment, and died with the next reload (2026-11-08). The data channel
// never says whether anything received a line, so typed text no longer rides it at all: the outbox below sends
// over HTTP and keeps each line until the engine answers that it has it.
// THE OUTBOX (operator, 2026-11-08) — every typed line is kept until the engine has it; see `outbox.js`.
const _outbox = createOutbox({ storage: localStorage, hold: () => _waitReady && !_notReadyShown, send: (t, cid) => api.chatText(t, cid), onNoSession: arrival.noSession(
  () => ({ started, starting, watching: !!_agentWatch, agent: arrival.agentPresent(room) }), () => start(), () => reconnect(), api.clientLog) });
const _drainOutbox = () => _outbox.drain();
if (_outbox.size()) _outbox.later(1500);           // a reload with his lines still undelivered

export function sendText(text, cid) {          // `cid`: the line's id on his wall, the engine's for it too
  return _outbox.add(text, cid);
}

// V2-749 — the sentence the cheap ear heard, on its own topic. `text` carries the wake word, so the engine's
// gate rules it directed by itself; `before` is what he said in the seconds ahead of the name and is fed to
// `attention.note_preroll()` so the turn behind it arrives whole.
export function sendWake(spot) {
  if (!room || room.state !== ConnectionState.Connected) return false;
  const text = ((spot && spot.text) || "").trim();
  const before = ((spot && spot.before) || "").trim();
  const phase = (spot && spot.phase) || "final";
  const parked = !(spot && spot.parked === false);   // unknown → parked: the old contract
  if (!text && !before) return false;      // a spot carries `before`, a final carries `text`
  try {
    const payload = new TextEncoder().encode(JSON.stringify(
      { t: "zaelar-wake", phase, text, before, parked }));
    room.localParticipant.publishData(payload, { reliable: true, topic: "zaelar-wake" });
    return true;
  } catch (_) { return false; }
}

// The 🔊 icon → server voice SYNTHESIS on/off (zaelar-voice): off = no TTS at all; replies still reach the ChatWall.
export function setVoiceOutput(enabled) { return _publish("zaelar-voice", { audio: enabled !== false }); }
// One data-channel write: `{t: topic, ...body}`, reliable. False = not connected, or not sent.
function _publish(topic, body) {
  if (!room || room.state !== ConnectionState.Connected) return false;
  try {
    room.localParticipant.publishData(new TextEncoder().encode(JSON.stringify({ t: topic, ...body })), { reliable: true, topic });
    return true;
  } catch (_) { return false; }
}

// ---- voice picker: the catalog of the current provider, and the next voice of it ----
export async function loadVoices() { const d = await api.voices(); store.setVoices(d.voices || []); store.setVoiceIdx(d.current || 0); }
function flashVoice() {
  const v = store.voices(); if (!v.length) return;
  store.setVoiceFlash({ text: "🗣 " + v[store.voiceIdx()], show: true });
  clearTimeout(flashVoice._t); flashVoice._t = setTimeout(() => store.setVoiceFlash(f => ({ ...f, show: false })), 1800);
}
export async function cycleVoice() {   // the next voice, saved by its ID through the one writer (POST /api/settings)
  const d = await api.voices(), ids = d.ids || [], next = (Math.max(0, ids.indexOf(d.voice)) + 1) % (ids.length || 1);
  const r = ids.length ? await api.saveSettings({ assistant_voice: ids[next] }).catch(() => null) : null;
  if (!r || !r.ok) return;   // the server re-points the live voice; it asks for a reconnect only when it could not
  store.setVoices(d.voices || []); store.setVoiceIdx(next); flashVoice();
  if (r.needs_reconnect && started) await reconnect();
}

// ---- speaker-gate is server-side now: these are no-ops kept for interface compatibility ----
export function setGate(on) { store.setGateOn(on !== false); return "voice filter is server-side on the LiveKit engine"; }
export function retrain() {}
export function setOrb(s) { const v = s === "friendly" ? "friendly" : "pro"; store.setOrbStyle(v); localStorage.setItem("zaelar_orb", v); return "orb: " + v; }

export function startVisuals({ orbCanvas, vizCanvas, barEl }) {
  startVisualizer({ orbCanvas, vizCanvas, barEl, getStream, getGate, audit });
}
