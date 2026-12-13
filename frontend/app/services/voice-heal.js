// ============================================================================
// voice-heal.js — while the voice is up, a dead capture is repaired UNTIL IT WORKS (V2-970).
//
// THE CLASS. An interruption of the phone's audio (a lock, a call, a Bluetooth route change, another app taking the
// audio) kills the capture in one of several ways, and every repair was a ONE-SHOT reaction to one event: a track that
// ends or stays muted revived once; a revive that failed, hung, or «proved» itself over silence was never tried again;
// an interruption whose end iOS never delivered left the loss waiting forever. Measured in the car (cloud sessions):
//   · a call — the revive ran during it, its capture was born muted, the republish gave up («not_flowing_room_up») and
//     when the call ended the track unmuted while the engine received NO audio for 63 s, until he killed the app;
//   · a route change with no interruption end — the engine received 4 minutes of pure SILENCE (billed STT chunks, no
//     onset) while the page said «mic revived»: iOS reports no sender level, and a null level counted as flowing.
//
// THE CURE: one standing duty instead of one-shot reactions. Every `TICK_MS` while his mic is open in a live session it
// asks ONE question — is the capture dead? — ended, muted by its source, digital silence (exact zeros: a live mic always
// carries a noise floor), a wire that does not carry it, or a chat-only stream standing in for a mic not taken yet. A
// dead capture is revived (the session's own `revive`), never during an OS interruption unless the interruption
// outlived `INTERRUPTION_CAP_MS` (its end is not always delivered); a failed revive is tried again with backoff, for
// as long as it stays dead. After `TELL_AFTER` failures the screen asks for ONE tap (the tap's recover runs inside the
// gesture), and the mic shows red. Exact zeros are the one ambiguous sign — a noise gate, a hardware mute or an input
// volume of 0 give them on a healthy mic — so once the tap is asked for dead air, the duty stops reviving for it and
// waits for his tap or a non-zero peak. A speaker that cannot sound is woken on the same beat (only while the voice is
// up). No cause has a branch. Every transition it sees — the capture's state, the speaker's, each repair and its result,
// the OS letting go, the capture back — is a row of the client audio trace (`audio-trace.js`); a steady tick, none.
//
// No session internals are imported: the session engine hands in what it owns, and a node test drives it.
// ============================================================================
import * as store from "../core/store.js?v=2";
import { t } from "../core/i18n.js?v=1";
import * as health from "./device-health.js?v=1";
import * as audio from "./audio.js?v=2";
import { osInterrupted } from "./native-audio.js?v=1";
import { trace, episode, levelBucket, door, takeDoor, installLifecycle } from "./audio-trace.js?v=1";

/** The OS holds the audio: the phone app's interruption has not ended, or the context says `interrupted` (Safari). */
const _osHolds = () => { const c = audio.context(); return osInterrupted() || (!!c && c.state === "interrupted"); };

export const TICK_MS = 1000;
export const MUTED_GRACE_MS = 1500;      // iOS mutes a capture for a moment and unmutes it (device-health's grace)
export const DEAD_AIR_MS = 6000;         // exact zeros this long: the capture is gone, whatever its flags say
export const INTERRUPTION_CAP_MS = 30000;
export const BACKOFF_MS = [0, 2000, 4000, 8000, 15000, 30000];
export const TELL_AFTER = 2;
export const SPK_WAKE_MS = 5000;

/** What the capture's state says right now: a reason it is dead (with the grace it needs), null when it flows, or
 *  undefined when nothing can tell (no level read: the context does not run and the sender says nothing). */
export function deadReason({ track, owed, level, wire }) {
  if (owed) return ["transient", 0];
  if (!track || track.readyState === "ended") return ["track_ended", 0];
  if (track.muted) return ["track_muted", MUTED_GRACE_MS];
  if (wire === false) return ["wire_closed", MUTED_GRACE_MS];
  if (level === 0) return ["dead_air", DEAD_AIR_MS];
  return level == null ? undefined : null;
}

/** `{ open, track, owed, level, wire, interrupted, revive, recover }` from the session → `{ tick, poke, stop }`. */
export function createVoiceHeal({ open, track, owed = () => false, level = async () => null, wire = () => null,
                                  interrupted = _osHolds, revive, recover, now = () => Date.now(),
                                  setT = setTimeout, clearT = clearTimeout, wake = health.wake, lifecycle = installLifecycle }) {
  let deadSince = 0, why = "", fails = 0, nextAt = 0, busy = false, told = false, intSince = 0, spkAt = 0, timer = null;
  let was = { mic: "", spk: "", held: false };   // the last state each row said: a row only when it changes
  const ctx = () => { const c = audio.context(); return c ? c.state : "none"; };
  lifecycle();
  const ALERT = "voice_heal";
  const hideMine = () => { const a = store.alert(); if (a && a.from === ALERT) store.hideAlert(); };
  const healthy = (lv, w) => {
    if (episode() && w !== false) trace("back", { level: levelBucket(lv), why, attempt: fails });
    deadSince = 0; fails = 0; nextAt = 0;
    health.setCondition("mic", "dead_air", false, "capture flowing");
    if (told) { told = false; hideMine(); }
  };
  const tell = () => {
    if (told) return;
    told = true;
    health.setCondition("mic", "dead_air", true, why);
    trace("heal", { why, attempt: fails, result: "tap_asked" });
    store.showAlert(t("voice.alert_mic_tap"), () => { told = false; hideMine(); trace("heal", { why, result: "tap" }); recover("heal_tap"); }, { from: ALERT });
  };
  async function tick() {
    const t0 = now(), live = open();
    if (live && !store.spkHealth().ok && t0 - spkAt >= SPK_WAKE_MS) { spkAt = t0; try { wake("heal"); } catch (_) {} }
    if (busy) return;
    if (!live) { deadSince = 0; fails = 0; nextAt = 0; was.mic = ""; return; }
    const sp = store.spkHealth(), sk = sp.ok ? "ok" : sp.reason;
    if (sk !== was.spk) { was.spk = sk; trace("spk", { state: sp.ok ? "ok" : "problem", problem: sp.reason || undefined, ctx: ctx() }); }
    const held = !!interrupted();
    if (was.held && !held) trace("free", { by: "os_released" });
    was.held = held;
    const tr = track(), w = wire(), lv = tr && tr.enabled && !tr.muted ? await level() : null;
    const r = deadReason({ track: tr, owed: owed(), wire: w, level: lv });
    const mk = r === undefined ? "unknown" : r ? r[0] : "flowing";
    if (mk !== was.mic) {
      was.mic = mk;
      trace("mic", { state: mk, ready: tr ? tr.readyState : "none", muted: !!(tr && tr.muted), enabled: !!(tr && tr.enabled),
                     wire: w == null ? undefined : w, ctx: ctx(), level: levelBucket(lv) });
    }
    if (r === undefined) return;   // unknown is not healthy: nothing is cleared, nothing is tried
    if (!r) { healthy(lv, w); return; }
    if (!deadSince || why !== r[0]) { deadSince = deadSince || t0; why = r[0]; }
    if (t0 - deadSince < r[1] || t0 < nextAt) return;
    if (told && why === "dead_air") return;   // zeros may be a gate on a healthy mic: after the ask, his tap or a peak
    if (interrupted()) { intSince = intSince || t0; if (t0 - intSince < INTERRUPTION_CAP_MS) return; } else intSince = 0;
    busy = true;
    let ok = false;
    takeDoor();
    try { ok = !!(await revive("heal_" + why)); } catch (_) {} finally { busy = false; }
    trace("heal", { why, attempt: fails + 1, door: takeDoor(), result: ok ? "ok" : "fail", ms: now() - t0 });
    if (ok) { healthy(null, false); was.mic = ""; return; }   // proved; the next tick reads it and says it is back
    fails += 1;
    nextAt = now() + BACKOFF_MS[Math.min(fails, BACKOFF_MS.length - 1)];
    if (fails >= TELL_AFTER) tell();
  }
  const loop = () => { timer = setT(() => { tick().finally(loop); }, TICK_MS); };
  loop();
  return {
    tick,
    /** A detector says the capture died (or the device may be back): the next tick tries at once. */
    poke(w) { if (!deadSince) { deadSince = now() - DEAD_AIR_MS; why = String(w || "poke"); } nextAt = 0; },
    stop() { if (timer) clearT(timer); timer = null; },
    /** The step a repair ended on (the session's mic device says each), for that repair's row. */
    door,
  };
}
