// js/recorder.js — A voice note, recorded in the composer (V2-955 M4b): the microphone the browser gives, nothing else.
// The agent listens on the same microphone, so the recording holds its ear and mouth (`ctx.voiceHold`, taken BEFORE
// the microphone opens) and gives them back on every way it ends — sent, cancelled, failed, or the card gone. The clip
// leaves as a file like any other; the upload door turns it into the platform's voice-note format when asked.
export function canRecord(){
  return typeof window !== "undefined" && typeof window.MediaRecorder === "function" && !!(navigator.mediaDevices
    && navigator.mediaDevices.getUserMedia);
}

// Ogg first (it IS the voice-note format), then mp4 before webm: when the door cannot convert (no ffmpeg on a
// self-hosted machine, a failure) the original leaves as an audio file, and phones play an .m4a where a .weba may not.
const TYPES = ["audio/ogg;codecs=opus", "audio/mp4", "audio/webm;codecs=opus", "audio/webm"];
export const MAX_MS = 15 * 60 * 1000;      // the door's own cap on a note's length (`widgets/voice_note.py`)

// Start recording. `hold` takes the agent's ear and mouth and returns their release. Resolves to a controller
// {started, level() → 0..1, stop() → File | null, cancel()}; rejects without a microphone, with the hold released.
export async function record(hold){
  const release = typeof hold === "function" ? hold() : null;
  let ended = false, stream = null, ac = null;
  const end = () => {
    if(ended) return;
    ended = true;
    try{ if(stream) stream.getTracks().forEach(t => t.stop()); }catch(_){}
    try{ if(ac && ac.close) ac.close(); }catch(_){}
    if(typeof release === "function") release();
  };
  try{
    stream = await navigator.mediaDevices.getUserMedia({audio: true});
  }catch(e){ end(); throw e; }
  const type = TYPES.find(t => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t)) || "";
  let rec;
  try{ rec = new MediaRecorder(stream, type ? {mimeType: type} : undefined); }catch(e){ end(); throw e; }
  const parts = [];
  rec.ondataavailable = e => { if(e.data && e.data.size) parts.push(e.data); };
  const done = new Promise(r => { rec.onstop = r; });
  let an = null, buf = null;
  try{                                     // the live waveform: a level read from the same stream, if the page can
    const AC = window.AudioContext || window.webkitAudioContext;
    ac = new AC(); an = ac.createAnalyser(); an.fftSize = 256;
    ac.createMediaStreamSource(stream).connect(an); buf = new Uint8Array(an.fftSize);
  }catch(_){ an = null; }
  try{ rec.start(250); }catch(e){ end(); throw e; }
  return {
    started: Date.now(),
    level(){
      if(!an) return 0;
      an.getByteTimeDomainData(buf);
      let peak = 0; for(const v of buf) peak = Math.max(peak, Math.abs(v - 128));
      return Math.min(1, peak / 96);
    },
    async stop(){
      try{ if(rec.state !== "inactive") rec.stop(); await done; } finally { end(); }
      if(!parts.length) return null;
      const mime = (rec.mimeType || type || "audio/webm").split(";")[0];
      const ext = mime.includes("ogg") ? "ogg" : mime.includes("mp4") ? "m4a" : "weba";
      return new File(parts, "voice-note." + ext, {type: mime});
    },
    cancel(){ try{ if(rec.state !== "inactive") rec.stop(); }catch(_){} end(); },
  };
}
