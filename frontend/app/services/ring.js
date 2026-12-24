// The sound of an alarm (V2-981): three short notes, on every screen that is open, at the level he left the agent's voice.
import * as audio from "./audio.js?v=2";
import { out } from "./volume.js?v=1";

const NOTES = [880, 1175, 880];
const EACH_S = 0.28;
let own = null;

export function ring() {
  const level = out();
  if (!level) return false;
  try {
    const ac = audio.context() || (own = own || new AudioContext());
    ac.resume?.();
    NOTES.forEach((hz, i) => {
      const at = ac.currentTime + 0.05 + i * EACH_S, tone = ac.createOscillator(), gain = ac.createGain();
      tone.frequency.value = hz;
      gain.gain.setValueAtTime(0, at);
      gain.gain.linearRampToValueAtTime(0.35 * level, at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, at + EACH_S);
      tone.connect(gain).connect(ac.destination);
      tone.start(at);
      tone.stop(at + EACH_S);
    });
    return true;
  } catch (e) { console.warn("ring:", e?.message || e); return false; }
}
