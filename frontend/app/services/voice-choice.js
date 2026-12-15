// voice-choice.js — the ONE door a surface takes to change the agent's voice: the picker (components/VoicePicker.js)
// and the voice command («try a female voice», self-controls.js) both save `assistant_voice` through the one writer
// (`POST /api/settings`). The server re-points the live voice; it asks for a reconnect only when it could not.
import * as api from "./api.js?v=2";

/** Save `id` as the agent's voice. Resolves true once saved, so the next thing it says uses it. */
export async function chooseVoice(id) {
  const r = id ? await api.saveSettings({ assistant_voice: id }).catch(() => null) : null;
  if (!r || !r.ok) return false;
  const session = await import("./session.js?v=3");
  try { await session.loadVoices(); } catch (_) {}   // the ☰ row's subtitle reads the catalog's current voice
  if (r.needs_reconnect && session.isActive()) await session.reconnect();
  return true;
}
