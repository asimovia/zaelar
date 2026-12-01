// js/voicenote.js — Recording a voice note in the composer (V2-955 M4b), the way the apps he uses do it: a TAP on the
// microphone records LOCKED (send ends it, the bin throws it away); HOLDING it records while held and sends on release,
// and sliding up while holding locks it. The pill shows the red dot, the elapsed time in bold, a live waveform and the
// lock — the state is in words too («Grabando», «Bloqueada»), never colour alone.
//
// The agent's ear and mouth are held for the whole recording (`ctx.voiceHold`, through `recorder.record`) and given
// back on every way it ends: sent, discarded, failed, the card gone from the page, the page hidden, or the cap.
import { S, _sendNote, tt } from "./state.js";
import { el } from "./dom.js";
import { icon } from "./glyph.js";
import { MAX_MS, record } from "./recorder.js";

const TAP_MS = 350, LOCK_PX = 60, BARS = 28;

// The lock's state in a shape (an open arrow, a padlock) and in words — its own on a wide pill, its name on a phone.
function mark(spot, ic, words, on){
  spot.replaceChildren(icon(ic), el("span", null, words)); spot.title = words; spot.setAttribute("aria-label", words);
  spot.classList.toggle("on", on);
}

function clock(ms){ const t = Math.floor(ms / 1000); return Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0"); }

export async function voiceNote({ctx, key, wrap, pill, att, send, route, sync, go, startedBy}){
  if(send.dataset.rec) return;
  send.dataset.rec = "1";
  const t0 = startedBy ? startedBy.timeStamp : performance.now(), y0 = startedBy ? startedBy.clientY : null;   // the press timed by the EVENTS' own times, never by when a busy page handled them (a late-handled tap read as a hold sent the note)
  let rec = null, locked = false, finished = false, holding = true, sendOnReady = false, lockSpot = null;
  const lock = () => {
    if(locked) return;
    locked = true;
    if(lockSpot) mark(lockSpot, "lock", tt("rec_locked", null, "Bloqueada"), true);
  };
  const onSend = () => finish(true);
  const up = e => {
    holding = false;
    window.removeEventListener("pointerup", up); window.removeEventListener("pointermove", move);
    if(e.timeStamp - t0 < TAP_MS || (y0 != null && y0 - e.clientY > LOCK_PX)) lock();
    else if(rec) finish(true);
    else sendOnReady = true;
    setTimeout(() => send.addEventListener("click", onSend), 0);   // after the click this release itself makes
  };
  const move = e => { if(holding && y0 != null && y0 - e.clientY > LOCK_PX) lock(); };
  window.addEventListener("pointerup", up); window.addEventListener("pointermove", move);
  try{
    rec = await record(() => ctx.voiceHold("voice-note"));
  }catch(_){
    window.removeEventListener("pointerup", up); window.removeEventListener("pointermove", move);
    send.removeEventListener("click", onSend);
    delete send.dataset.rec;
    _sendNote[key] = tt("no_mic", null, "No hay micrófono disponible."); S.repaint();
    return;
  }
  const was = Array.from(pill.childNodes);
  const live = el("div", "mxrec"); live.setAttribute("role", "status"); live.setAttribute("aria-live", "polite");
  live.appendChild(el("span", "dot"));
  live.appendChild(el("span", "lbl", tt("recording", null, "Grabando")));
  const time = live.appendChild(el("b", "tm", "0:00"));
  const wave = live.appendChild(document.createElement("canvas")); wave.className = "wave"; wave.width = 2 * 120; wave.height = 2 * 24;
  lockSpot = live.appendChild(el("span", "lk"));
  mark(lockSpot, "up", tt("rec_slide_lock", null, "Desliza para bloquear"), false);
  if(locked) { locked = false; lock(); }
  pill.replaceChildren(live);
  const bin = att.btn.cloneNode(false); bin.textContent = ""; bin.appendChild(icon("trash"));
  bin.title = tt("discard", null, "Descartar"); bin.setAttribute("aria-label", bin.title);
  att.btn.replaceWith(bin);
  send.classList.remove("mic"); send.textContent = ""; send.appendChild(icon("send"));
  send.title = tt("send_note", null, "Enviar nota de voz"); send.setAttribute("aria-label", send.title); send.disabled = false;
  const levels = [], g = wave.getContext && wave.getContext("2d");
  const draw = () => {
    levels.push(rec.level()); if(levels.length > BARS) levels.shift();
    if(!g) return;
    g.clearRect(0, 0, wave.width, wave.height);
    g.fillStyle = getComputedStyle(wave).color;
    levels.forEach((v, i) => { const h = Math.max(4, v * wave.height); g.fillRect(i * (wave.width / BARS), (wave.height - h) / 2, wave.width / BARS - 3, h); });
  };
  const tick = setInterval(() => {
    const ms = Date.now() - rec.started;
    time.textContent = clock(ms); draw();
    if(!wrap.isConnected) cancel();               // the card left the page: the agent gets its ear back
    else if(ms >= MAX_MS) finish(true);
  }, 100);
  const hidden = () => cancel();
  window.addEventListener("pagehide", hidden);
  const restore = () => {
    clearInterval(tick); window.removeEventListener("pagehide", hidden); send.removeEventListener("click", onSend);
    window.removeEventListener("pointerup", up); window.removeEventListener("pointermove", move);
    if(bin.isConnected) bin.replaceWith(att.btn);
    pill.replaceChildren(...was); delete send.dataset.rec; sync();
  };
  const cancel = () => { if(finished) return; finished = true; rec.cancel(); restore(); };
  async function finish(sendIt){
    if(finished) return;
    finished = true;
    let file = null;
    try{ file = await rec.stop(); } finally { restore(); }
    if(!sendIt || !file) return;
    let answer = null;
    const n = await att.add([file], {voice_note: route.chat.platform, onResult: r => { answer = r; }});
    if(!n) return;
    go({});                                          // the send clears the composer's last note; this one is about it
    if(answer && answer.voice_note === false){
      _sendNote[key] = tt("voice_as_audio", null, "No se ha podido convertir en nota de voz: saldrá como archivo de audio.");
      S.repaint();
    }
  }
  bin.onclick = cancel;
  if(sendOnReady) finish(true);
}
