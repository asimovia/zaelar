// voice-hold.js — A card holds the agent's EAR and MOUTH for a moment (V2-955 M4b). The agent listens on the same
// microphone a card records a voice note with: while he records «dile a Rowan que llego tarde», those words must not
// reach the agent as an order, and the agent must not speak into the recording.
//
// No new mute state. A hold is one more reason for two doors that already exist:
//   · the EAR — the tap park (`session-lk.js` `_sendTap` → `zaelar-tap {parked}` → `voice/mic_input.set_parked`, so
//     `feeds_stt()` is false), the door «Train my voice» already parks;
//   · the MOUTH — the voice element's volume (`volume.js` `enforce`), zero while held; his 🔊 switch is never written.
// Nothing is persisted. A hold releases itself after `maxMs` (the recording's cap plus a margin), so a page that
// stalls mid-recording never leaves the agent deaf; a closed tab ends its session, and the next session starts
// unparked (`mic_input.use_input`). A line the agent says while held is not heard, and the chat column still shows it.
import { createSignal } from "../core/reactive.js?v=2";

const _holds = new Map();
let _n = 0;
const [held, setHeld] = createSignal(false);
export { held };

/** Hold the ear and the mouth; returns `release()` (idempotent). With no voice session it holds nothing that
 *  matters, and still returns its release. */
export function hold(reason = "card", maxMs = 16 * 60 * 1000) {
  const id = ++_n;
  let done = false;
  const release = () => {
    if (done) return;
    done = true;
    clearTimeout((_holds.get(id) || {}).timer);
    _holds.delete(id);
    setHeld(_holds.size > 0);
  };
  _holds.set(id, { reason: String(reason), timer: setTimeout(release, maxMs) });
  setHeld(true);
  return release;
}

/** Who holds it now (for the trace). */
export function holders() { return Array.from(_holds.values(), (h) => h.reason); }
