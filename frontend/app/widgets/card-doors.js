// card-doors.js — The card's `ctx.upload` and `ctx.voiceHold`, ONE implementation for every host (desktop card,
// desktop rail, phone deck). `upload(file)` is unchanged; `upload(file, {onProgress, signal, voice_note})` reports its
// progress (0..1), can be cancelled, and asks the door to turn a recording into the platform's voice-note format —
// only when asked, and only for a card whose manifest allows it (`widgets/uploads.py`). The card never touches the
// network itself.
import { hold } from "../services/voice-hold.js?v=1";
import { taskCancel } from "../services/api.js?v=2";

export function uploadTo(id, file, opts = {}) {
  return new Promise((resolve) => {
    const fd = new FormData();
    fd.append("file", file);
    if (opts.voice_note) fd.append("voice_note", String(opts.voice_note));
    const x = new XMLHttpRequest();
    x.open("POST", `/widgets/${id}/upload`);
    if (typeof opts.onProgress === "function" && x.upload) {
      x.upload.onprogress = (e) => { if (e.lengthComputable) { try { opts.onProgress(e.loaded / e.total); } catch (_) {} } };
    }
    x.onload = () => { try { resolve(JSON.parse(x.responseText)); } catch (_) { resolve({ error: "upload failed" }); } };
    x.onerror = () => resolve({ error: "upload failed" });
    x.onabort = () => resolve({ error: "cancelled", cancelled: true });
    if (opts.signal) {
      if (opts.signal.aborted) { resolve({ error: "cancelled", cancelled: true }); return; }
      opts.signal.addEventListener("abort", () => x.abort(), { once: true });
    }
    x.send(fd);
  });
}

/** Hold the agent's ear and mouth while a card records (`services/voice-hold.js`); returns its release. */
export function voiceHold(reason) { return hold("card:" + String(reason || "")); }

/** End one of this card's tasks for later (its `_later` rows) through the board's one cancel door — its clock goes
 *  with it. Resolves `{ok, state}`. */
export async function cancelLater(id) {
  try { return await taskCancel(id); } catch (_) { return { ok: false }; }
}
