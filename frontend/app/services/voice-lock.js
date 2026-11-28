// voice-lock.js — «Stick to my voice» (V2-651 F1): the switch, the enrolled voice, and the wire to the voice process.
//
// The speaker fingerprint (lib/speaker-id.js) enrols the first voice it hears on this device and judges every later
// speech segment against it. Until this switch it only MEASURED (shadow). With the switch ON, each verdict travels to
// the voice process (`zaelar-speaker`), whose ear drops a turn no segment of which was judged his (voice/voice_lock.py)
// — a TV, a person across the room never reaches the brain. Default ON (the operator, 2026-11-21: «only the operator»);
// a turn with no verdict still enters until a classifier is measured (voice/voice_lock.py).
//
// Kept per DEVICE (localStorage), like the camera switch and the captions: the enrolled voice is a fingerprint of
// this microphone in this room, so it means nothing on another screen. With no voice enrolled the switch filters
// nothing, and the button says so.
import { createSignal } from "../core/reactive.js?v=2";
import { isProfile } from "../lib/speaker-id.js?v=2";

const KEY = "hb_voice_lock";
const PROFILE_KEY = "zaelar_spk_profile";

const _get = (k) => { try { return localStorage.getItem(k); } catch (_) { return null; } };
const _set = (k, v) => { try { localStorage.setItem(k, v); } catch (_) {} };

/** The profile of the enrolled voice, or null. Survives a reload: «the first voice enrolled at first start». */
export function loadProfile() {
  try {
    const p = JSON.parse(_get(PROFILE_KEY) || "null");
    return isProfile(p) ? p : null;      // a voice kept by the old acoustic fingerprint is learned again
  } catch (_) { return null; }
}
export function saveProfile(p) {
  if (!p) return;
  _forgetThreshold();                    // a threshold was measured against the voice it replaces: void now
  const kept = { ...p, learned_at: p.learned_at || Date.now() };
  _set(PROFILE_KEY, JSON.stringify(kept)); setEnrolledRaw(true); setLearnedAt(kept.learned_at); sync();
}

const [on, setOnRaw] = createSignal(_get(KEY) !== "0");          // no record = never touched = ON
const [enrolled, setEnrolledRaw] = createSignal(!!loadProfile());
// When the kept voice was learned (ms), 0 = not learned or learned before the date was kept.
const [learnedAt, setLearnedAt] = createSignal((loadProfile() || {}).learned_at || 0);
export { on as voiceLock, enrolled as voiceEnrolled, learnedAt as voiceLearnedAt };

// «TRAIN MY VOICE» (Settings › Voice recognition, the ONLY place to re-learn it). The session registers the trainer,
// which owns the microphone's analyser: it sets the kept voice aside and enrols afresh from what he says now, with the
// agent PAUSED (the session parks its tap toward the voice process while it trains: nothing he reads reaches the brain).
// A completed enrolment is only a CANDIDATE: it replaces the kept voice when he presses «Save» (`keepTrained`), and
// «Cancel» or an enrolment that never completes puts the old voice back. While it runs nothing is enrolled, so «Stick
// to my voice» filters nothing (the voice process hears `enrolled: false`).
const [training, setTraining] = createSignal(null);      // null | {count, need}
const [pending, setPending] = createSignal(null);        // null | {profile, restore, was}: learned, not yet saved
export { training as voiceTraining, pending as voicePending };
let _trainer = null, _cancel = null;
export function useTrainer(fn) { _trainer = fn; }
/** Train afresh. Resolves {ok, why}: why = "no_session" (the agent is not listening here) | "timeout" | "stopped". */
export async function train({ timeoutMs = 120000 } = {}) {
  if (!_trainer) return { ok: false, why: "no_session" };
  if (training()) return { ok: false, why: "busy" };
  if (pending()) discardTrained();
  setTraining({ count: 0, need: 0 });
  const was = enrolled();
  setEnrolledRaw(false); sync();
  let r;
  try {
    r = await _trainer({ timeoutMs, onProgress: (count, need) => setTraining({ count, need }),
                         bindCancel: (fn) => { _cancel = fn; } });
  } catch (e) { r = { ok: false, why: String((e && e.message) || e) }; }
  _cancel = null;
  setTraining(null);
  if (r && r.ok && r.profile) setPending({ profile: r.profile, restore: r.restore || null, was });
  else { setEnrolledRaw(was && !!loadProfile()); sync(); }
  import("./api.js?v=2").then((api) => api.uiEvent("voice:train", { ok: !!(r && r.ok), why: (r && r.why) || "" }))
    .catch(() => {});
  return r && r.ok ? { ok: true } : { ok: false, why: (r && r.why) || "failed" };
}
/** Stop a training under way: it ends as «stopped» and the old voice stays. */
export function cancelTraining() { if (_cancel) { try { _cancel(); } catch (_) {} } }
/** «Save your new voice»: the learned voice replaces the kept one (and voids the old threshold, `saveProfile`). */
export function keepTrained() {
  const p = pending(); if (!p) return false;
  setPending(null);
  saveProfile({ ...p.profile, learned_at: Date.now() });
  import("./api.js?v=2").then((api) => api.uiEvent("voice:train:saved", {})).catch(() => {});
  return true;
}
/** «Cancel»: the learned voice is dropped and the kept one comes back, here and in the session's fingerprint. */
export function discardTrained() {
  const p = pending(); if (!p) return false;
  setPending(null);
  if (p.restore) { try { p.restore(); } catch (_) {} }
  setEnrolledRaw(p.was && !!loadProfile()); sync();
  return true;
}

// «RESET THE OPERATOR'S VOICE» (Settings): the kept voice is forgotten here and in the session's fingerprint, which then
// learns it again from the next sentences he says — the same as a first install. Until then nothing is filtered.
let _forget = null;
export function useForget(fn) { _forget = fn; }
export function forgetVoice() {
  cancelTraining(); setPending(null);
  try { localStorage.removeItem(PROFILE_KEY); } catch (_) {}
  _forgetThreshold();
  setEnrolledRaw(false); setLearnedAt(0);
  if (_forget) { try { _forget(); } catch (_) {} }
  sync();
  import("./api.js?v=2").then((api) => api.uiEvent("voice:forget", {})).catch(() => {});
}

// The voice process hears the switch through one door the session registers (its data-channel publisher), and
// `ensure` starts the fingerprint if it was not running (it can be killed for the shadow; the switch needs it).
let _publish = null, _ensure = null;
export function useTransport(publish, ensure = null) { _publish = publish; _ensure = ensure; sync(); }
/** Re-assert the switch to the voice process (on connect and on every heartbeat, so a lost packet self-corrects). */
export function sync() {
  if (on() && _ensure) { try { _ensure(); } catch (_) {} }
  if (_publish) { try { _publish("zaelar-voicelock", { on: on(), enrolled: enrolled() }); } catch (_) {} }
}
// THE THRESHOLD (INI-078 item 4): the cosine to his voice above which a segment is his. Kept per DEVICE, like the
// voice itself (it is a property of this mic in this room), and set by opening the app once with `?spk_thr=0.42`
// (`?spk_thr=off` forgets it) — the number `python -m voice.voice_lock calibrate` reads from his labelled sessions.
// With none, every verdict is «unsure» and is not sent: the ear admits every turn (fail-open). It belongs to the voice
// it was measured against, so learning or forgetting the voice forgets it too (`saveProfile`, `forgetVoice`).
const THR_KEY = "zaelar_spk_threshold";
function _forgetThreshold() { try { localStorage.removeItem(THR_KEY); } catch (_) {} }
const _param = (k) => { try { return new URLSearchParams(location.search).get(k); } catch (_) { return null; } };
(() => {
  const v = _param("spk_thr");
  if (v === "off") _forgetThreshold();
  else if (v != null && Number.isFinite(parseFloat(v))) _set(THR_KEY, String(parseFloat(v)));
})();
export function threshold() {
  const v = parseFloat(_get(THR_KEY));
  return Number.isFinite(v) ? v : null;
}
// THE CALIBRATION LABEL: `?spk_calib=alone|tv|both` names what this page hears while he records a labelled session
// (him alone · a TV alone · both). Read from the URL only — a new tab without it records nothing labelled. The label
// is the truth for that session, so it is also the verdict sent: alone → his, tv → another voice (the TV never
// reaches the brain while it is measured), both → none (every turn passes, as today).
const CALIB = ["alone", "tv", "both"];
export function calibLabel() { const v = _param("spk_calib"); return CALIB.includes(v) ? v : null; }
/** Only a session of HIS voice may learn it: under `tv` or `both` the first segments would enrol the TV. */
export const enrollAllowed = (calib = calibLabel()) => !calib || calib === "alone";
/** The lock button waits (grey): on with no voice learned, or under a calibration label, whose verdict is the label. */
export const lockWaits = () => on() && (!enrolled() || !!calibLabel());
export function labelUnderCalibration(label, calib = calibLabel()) {
  if (!calib || label === "enroll") return label;
  return calib === "alone" ? "operator" : calib === "tv" ? "other" : "unsure";
}

/** One segment's verdict, sent only while the switch is on, with its distance to his voice (for the log only).
 *  `enroll` segments carry no verdict, and neither do `unsure` ones (no calibrated threshold yet). */
export function verdict(label, dist = null) {
  if (!on() || !_publish || !label || label === "enroll" || label === "unsure") return false;
  try { return _publish("zaelar-speaker", { label, dist }) !== false; } catch (_) { return false; }
}

export function setVoiceLock(v, by = "ui") {
  const next = !!v;
  if (next === on()) return next;
  setOnRaw(next); _set(KEY, next ? "1" : "0"); sync();
  import("./api.js?v=2").then((api) => api.uiEvent("voice:lock:" + (next ? "on" : "off"), { by, enrolled: enrolled() }))
    .catch(() => {});
  return next;
}
export const toggleVoiceLock = (by = "ui") => setVoiceLock(!on(), by);
/** Settings ▸ Voice recognition, where his voice is trained. */
export function openVoiceIdSettings() {
  import("../core/store.js?v=2").then(s => { s.setConfigInitialTab("settings"); s.setConfigInitialSection("voiceid"); s.setConfigOpen(true); })
    .catch(() => {});
}
/** «Only my voice» with no voice learned does nothing visible, so its press EXPLAINS instead: the tooltip's reason as an
 *  alert («your voice is not trained»), whose button opens the section that trains it. Trained, it opens that section.
 *  The orb's 🔒 and the voice (`controls` voice_id) are its two callers. */
export async function explainVoiceLock(by = "ui") {
  if (enrolled()) { openVoiceIdSettings(); return "settings"; }
  const [s, i18n] = await Promise.all([import("../core/store.js?v=2"), import("../core/i18n.js?v=1")]);
  s.showAlert(i18n.t("orb.voice_lock_untrained_why"), openVoiceIdSettings,
              { title: i18n.t("orb.voice_lock_untrained"), action: i18n.t("orb.voice_lock_train"), tone: "info" });
  import("./api.js?v=2").then((api) => api.uiEvent("voice:lock:explain", { by })).catch(() => {});
  return "explained";
}
/** The phone dock's tap (voz a tope R3). Measured: on with no voice learned, a whole session filtered nothing
 *  (`no_enrollment`, no verdicts) while the button read «on». So on without a voice TEACHES it — the same training the
 *  Settings wizard runs, kept at once (his tap was the ask, and the dock shows each sentence to read) — and a tap
 *  during it stops it. Resolves what it did: "off" · "on" · "learned" · "cancel" · "train_<why>". */
export async function pressVoiceLock(by = "ui") {
  if (training()) { cancelTraining(); return "cancel"; }
  if (on() && enrolled()) { setVoiceLock(false, by); return "off"; }
  setVoiceLock(true, by);
  if (enrolled()) return "on";
  const r = await train();
  if (!r.ok) return "train_" + r.why;
  keepTrained();
  return "learned";
}

/** The tooltip's key: what the switch does NOW — off · on and filtering · on but nothing to filter against yet. */
const CALIB_KEY = { alone: "orb.voice_lock_calib_alone", tv: "orb.voice_lock_calib_tv", both: "orb.voice_lock_calib_both" };
export const lockTitleKey = ({ teaches = false } = {}) => (teaches && training() ? "orb.voice_lock_training"
  : !on() ? "orb.voice_lock_off" : calibLabel() ? CALIB_KEY[calibLabel()]
  : enrolled() ? "orb.voice_lock_on" : teaches ? "orb.voice_lock_learn" : "orb.voice_lock_unenrolled");
