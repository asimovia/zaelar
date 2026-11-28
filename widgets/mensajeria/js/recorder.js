// js/recorder.js — A voice note, recorded in the composer (V2-955 M4): the microphone the browser gives, nothing else.
// The clip leaves as a file like any other; the card's upload door turns it into the OGG/Opus a voice note needs.
export function canRecord(){
  return typeof window !== "undefined" && typeof window.MediaRecorder === "function" && !!(navigator.mediaDevices
    && navigator.mediaDevices.getUserMedia);
}

const TYPES = ["audio/ogg;codecs=opus", "audio/webm;codecs=opus", "audio/mp4", "audio/webm"];

// Start recording; resolves to a controller {stop() → File | null, cancel(), started}. Rejects without a microphone.
export async function record(){
  const stream = await navigator.mediaDevices.getUserMedia({audio: true});
  const type = TYPES.find(t => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t)) || "";
  const rec = new MediaRecorder(stream, type ? {mimeType: type} : undefined);
  const parts = [];
  rec.ondataavailable = e => { if(e.data && e.data.size) parts.push(e.data); };
  const done = new Promise(r => { rec.onstop = r; });
  rec.start(250);
  const release = () => stream.getTracks().forEach(t => t.stop());
  return {
    started: Date.now(),
    async stop(){
      if(rec.state !== "inactive") rec.stop();
      await done; release();
      if(!parts.length) return null;
      const mime = (rec.mimeType || type || "audio/webm").split(";")[0];
      const ext = mime.includes("ogg") ? "ogg" : mime.includes("mp4") ? "m4a" : "weba";
      return new File(parts, "nota-de-voz." + ext, {type: mime});
    },
    cancel(){ try{ if(rec.state !== "inactive") rec.stop(); }catch(_){} release(); },
  };
}
