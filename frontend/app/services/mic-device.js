// ============================================================================
// mic-device.js — a CLOSED microphone releases the DEVICE, not only the wire (2026-11-11).
//
// The 🎤 switch (`mic.js`) used to silence the capture track (`enabled = false`) and mute the publication. The wire
// went quiet, but the browser kept the device open: the red recording dot stayed lit over a microphone the operator
// had closed. So closing it now STOPS the capture tracks, which hands the device back, and opening it asks the browser
// for the same device again (permission already given: no sheet) and swaps the new track into the publication.
//
// The wake-word PARK is not this: it never touches the device (a parked mic has to come back without clipping the
// first words after the name). Only the operator's own switch releases.
//
// No imports on purpose: the session engine hands in how to acquire and adopt a stream, and a node test drives it.
// ============================================================================

// REVIVE (2026-11-16). The system can take the device too: iOS ends the capture track when it interrupts the audio
// session, and the page kept publishing a dead track. `revive()` is the same reacquire for a track the SYSTEM lost
// (the mic stays open: he never closed it), bounded — `REVIVE_MAX` tries in `REVIVE_WINDOW_MS` — so a device that
// keeps dying is left red for his tap instead of being asked for in a loop.
export const REVIVE_MAX = 3;
export const REVIVE_WINDOW_MS = 60000;
// 2026-11-18 — A REVIVE IS PROVED, NOT ASSUMED. Measured on iOS (b154): a revive during an audio interruption got a
// track born muted by its source, swapped it into the sender and logged «reopened»; the analyser then heard him while
// the server got 44 chunks of pure silence. So the old tracks are stopped before the device is asked for again, and a
// revived capture must show audio leaving within `VERIFY_MS` (`probe()` → {ended, muted, level}; level = the sender's
// own reading, null where the browser does not say). Not flowing → republished once; still not → the session restarts.
// 2026-11-24 (voz a tope V3) — THE SMALLEST THING THAT BROKE IS WHAT IS REPAIRED. A revive first tries the track in
// place (`soften()`: the audio context resumed, a live unmuted track enabled again) and asks the browser for a new
// capture only when that does not flow; and a capture that still does not flow never restarts the session while the
// room is connected (`roomUp()`): only a room that dropped or that the agent left opens another one. On iOS a fresh
// room per interruption was a fresh page of trouble; a connected room with a red mic waits for his tap instead.
export const VERIFY_MS = 2500;
// V2-970 — the browser's answer is bounded: a getUserMedia that never answers (iOS, measured 2.5 min) held every later
// revive behind it. Past `ACQUIRE_MS` it counts as failed, and a stream that arrives late is closed.
export const ACQUIRE_MS = 10000;
const _close = (s) => { try { s.getTracks().forEach((tr) => tr.stop()); } catch (_) {} };
export const boundedAcquire = (p, ms = ACQUIRE_MS) => new Promise((res, rej) => {
  let late = false;
  const tm = setTimeout(() => { late = true; rej(Object.assign(new Error("no answer from the device"), { name: "AcquireTimeout" })); }, ms);
  Promise.resolve(p).then((s) => { clearTimeout(tm); if (late) _close(s); else res(s); }, (e) => { clearTimeout(tm); rej(e); });
});
export const VERIFY_STEP_MS = 250;

/** `acquire()` → a fresh MediaStream; `adopt(stream)` swaps it into the session; `log(what, err)` is the audit.
 *  `current()` is the stream in use; `probe`/`republish`/`restart` prove and escalate a revive (all optional). */
export function createMicDevice({ acquire, adopt, log = () => {}, now = () => Date.now(), current = () => null,
                                  probe = null, republish = null, restart = null, soften = null, roomUp = () => false,
                                  wait = (ms) => new Promise((r) => setTimeout(r, ms)) }) {
  let generation = 0, released = false, pending = null, reviving = null, revives = [];
  async function flows() {
    for (let t = 0; ; t += VERIFY_STEP_MS) {
      const p = await probe();
      if (!p || p.ended) return false;
      if (!p.muted && p.wired !== false && (p.level == null || p.level > 0)) return true;   // V2-970: the wire carries it
      if (t >= VERIFY_MS) return false;
      await wait(VERIFY_STEP_MS);
    }
  }
  async function proved(isStale) {
    if (!probe) return true;
    const born = await probe();
    if (born && !born.muted && await flows()) return true;
    if (isStale() || !republish) return false;
    log(born && born.muted ? "republish_born_muted" : "republish_silent");
    await republish();
    return flows();
  }
  return {
    released: () => released,
    /** A new capture (a session start) owns the device again. */
    reset() {
      generation++;
      pending = reviving = null;
      released = !!current()?.__placeholder;
    },
    /** Stop the capture tracks: the browser releases the device. A chat-only session's silent stream holds none. */
    release(stream) {
      if (released || !stream || stream.__silent) return false;
      try { stream.getAudioTracks().forEach((tr) => tr.stop()); } catch (_) {}
      released = true;
      log("released");
      return true;
    },
    /** The system lost the track: take the device again (bounded). `force` = his tap, which always gets a try. */
    revive(stale = () => false, { force = false } = {}) {
      if (reviving) return reviving;   // one revive at a time: a second loss while one is being proved is the same loss
      if (pending) return pending;
      const gen = generation, isStale = () => gen !== generation || stale();
      const t = now();
      revives = revives.filter((at) => t - at < REVIVE_WINDOW_MS);
      if (!force && revives.length >= REVIVE_MAX) { log("revive_bounded"); return Promise.resolve(false); }
      revives.push(t);
      reviving = (async () => {
        try {
          // the track in place first: no new capture (on iOS a new capture interrupts the audio session again)
          if (soften && !isStale() && await soften() && (!probe || await flows())) { log("revived_in_place"); return true; }
          if (isStale()) return false;
          const old = current();
          if (old && !old.__silent) { try { old.getAudioTracks().forEach((tr) => tr.stop()); } catch (_) {} }
          released = true;
          log("revive");
          return await this.reacquire(isStale, { prove: true });
        } finally { if (gen === generation) reviving = null; }
      })();
      return reviving;
    },
    /** Ask for the device again and adopt it. `isStale()` is read once the browser answered: a session stopped, or
     *  the mic closed again, meanwhile — the fresh stream is closed at once and the device stays released. */
    reacquire(stale = () => false, { prove = false } = {}) {
      if (!released) return Promise.resolve(false);
      if (pending) return pending;
      const gen = generation, isStale = () => gen !== generation || stale();
      const prev = current();
      pending = (async () => {
        try {
          const fresh = await boundedAcquire(acquire());
          if (isStale()) { try { fresh.getTracks().forEach((tr) => tr.stop()); } catch (_) {} return false; }
          try { await adopt(fresh, isStale); }
          catch (error) { _close(fresh); throw error; }
          if (isStale()) { _close(fresh); return false; }
          released = false;
          // a chat-only session's silent stream, replaced by the real capture in the same room: close it now
          if (prev && prev.__silent) { try { prev.getTracks().forEach((tr) => tr.stop()); } catch (_) {} }
          if (!prove) { log("reacquired"); return true; }
          if (await proved(isStale)) { log("reopened"); return true; }
          if (isStale() || !restart) { log("not_flowing"); return false; }
          if (roomUp()) { log("not_flowing_room_up"); return false; }   // a connected room is never torn down for its mic
          log("restart");
          await restart();
          return true;
        } catch (e) {
          if (!isStale()) log("reopen_failed", e);
          return false;
        } finally {
          if (gen === generation) pending = null;
        }
      })();
      return pending;
    },
  };
}

// R11.1 (voz a tope, 2026-11-24) — THE INPUT A DEVICE DECLARES on its LiveKit participant (`zaelar.mic`, `zaelar.rate`,
// `zaelar.route`: built-in · bluetooth · wired), so the engine can say through which input each turn was heard. The
// route comes from the phone app's audio bridge (its `input`, else its `output`); in a browser only the capture's own
// label can say it. `zaelar.mic` is the input's KIND — the phone app's port type (`bt_hfp`, `mic`, `wired`…), else the
// route — never the capture's label, which is often a person's name (V2-970). All three are always sent — `unknown`
// where nothing says it — so a stale route never lingers.
const ROUTE_OF = { mic: "built-in", speaker: "built-in", earpiece: "built-in", bluetooth: "bluetooth", car: "bluetooth",
                   headphones: "wired", usb: "wired" };
export function inputRoute(native, label = "") {
  const k = native && (native.input && native.input !== "none" ? native.input : native.output);
  if (ROUTE_OF[k]) return ROUTE_OF[k];
  const l = String(label || "").toLowerCase();
  if (/bluetooth|airpods|hands-?free/.test(l)) return "bluetooth";
  if (/usb|headset|wired/.test(l)) return "wired";
  if (/built-?in|internal|iphone|ipad/.test(l)) return "built-in";
  return "unknown";
}
/** The participant attributes for capture `track` (null without one). */
export function inputAttributes(track, native = null) {
  if (!track) return null;
  let rate = 0;
  try { rate = (track.getSettings && track.getSettings().sampleRate) || 0; } catch (_) {}
  const route = inputRoute(native, track.label), port = native && native.in && native.in !== "none" ? native.in : "";
  return { "zaelar.mic": port || route, "zaelar.rate": rate ? String(rate) : "unknown", "zaelar.route": route };
}

// A Bluetooth or car output plays our voice in the room, far from the capture, and the device's echo cancellation
// does not remove it: there the device declares none, whatever the track's own setting says.
export function declaredAec(trackAec, native = null) {
  const out = native && native.output;
  return out === "bluetooth" || out === "car" ? false : trackAec;
}
