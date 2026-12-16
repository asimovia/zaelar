// youtube widget — the control bar and the now-playing lines (title, block notice, metadata).
// Part of the client split out of widget.js (refactor2710-12 T-03); widget.js stays the entry with render().
import { ICON_PREV, ICON_NEXT, ICON_PLAY, ICON_PAUSE, ICON_VOL_UP, ICON_MUTED, ICON_FULL, svgEl, el, halted, tt }
  from "./shared.js";
import { post, playingNow, mutedNow, ownControls } from "./player.js";
import { Y } from "./state.js";

export function buildControls(ctx){
  // Click controls (mirror of what can also be requested by voice) - ICON buttons since V2-636, the music widget's
  // bar language. V2-952 final design: prev · play (the red circle) · next, then the sound and full screen at the
  // right — the same five at every width (the volume steps are the voice's and the device's keys).
  const ctrls = el("div", "hb-yt-ctrls");
  ctrls.dataset.strip = "";                             // one row on the phone: the shell never wraps it
  const icbtn = (cls, markup, titleTxt, action) => {
    const b = el("button", "hb-yt-cbtn" + (cls ? " " + cls : ""));
    b.type = "button";
    b.appendChild(svgEl(markup));
    name(b, titleTxt);
    if(action) b.addEventListener("click", () => { if(ctx && ctx.action) ctx.action(action); });
    return b;
  };
  ctrls.appendChild(icbtn("", ICON_PREV, tt("prev", null, "Anterior"), "previous"));
  const playBtn = icbtn("main", ICON_PLAY, tt("play", null, "Play"));  // face + action follow the PLAYER on each paint
  ctrls.appendChild(playBtn);
  ctrls.appendChild(icbtn("", ICON_NEXT, tt("next", null, "Siguiente"), "next"));
  const vol = el("div", "hb-yt-vol", "");                // the level, said only where there is room (style.js)
  ctrls.appendChild(vol);
  const muteBtn = icbtn("snd", ICON_MUTED, tt("mute", null, "Silencio"));  // face/action are set on each render (toggle)
  ctrls.appendChild(muteBtn);
  // Full screen, as YouTube's corner button: the STAGE — the video with the card's seek bar and buttons under it.
  const fsBtn = icbtn("", ICON_FULL, tt("fullscreen", null, "Pantalla completa"));
  ctrls.appendChild(fsBtn);
  const hint = el("div", "hb-yt-hint", tt("voice_hint", null,
    "Por voz: «pon el vídeo de…», «búscame vídeos de…» (salen en Inicio), «reproduce el tercero», «siguiente», «pausa», «sigue a este canal»."));
  return {ctrls, hint, playBtn, muteBtn, vol, fsBtn};
}
// An icon button's name: the accessible name and the house tooltip (`data-hb-tip`), one string.
function name(b, label){ b.setAttribute("aria-label", label); b.dataset.hbTip = label; }

export function paintPlayer(E, data, ctx, id, PL){
  if(E.title) E.title.textContent = data.title || (id ? "YouTube" : tt("no_video", null, "Sin vídeo"));
  if(E.blockMsg){
    const bn = data.blocked_notice || {};
    let msg = "";
    if(bn.kind === "swapped"     /* V2-877: a swap notice belongs to the video it swapped TO, nothing after it */ && !(bn.to && String(data.title || "").startsWith(bn.to))) msg = "";
    else if(bn.kind === "swapped")
      msg = tt("blocked_swapped", {from: bn.from || "", to: bn.to || ""},
               "«{from}» está bloqueado por su propietario para reproducirse aquí — pongo el siguiente: «{to}».");
    else if(bn.kind === "explicit")
      msg = tt("blocked_explicit", {from: bn.from || ""},
               "Su propietario bloquea la reproducción fuera de YouTube — este vídeo solo puede verse allí.");
    else if(bn.kind === "channel_blocked")     // a pasted link from a channel he blocked: it plays, and says so
      msg = tt("blocked_channel_link", {channel: bn.channel || ""},
               "Lo pongo porque lo has pegado tú, aunque es de «{channel}», un canal que tienes bloqueado.");
    else if(bn.kind === "exhausted")
      msg = tt("blocked_exhausted", {from: bn.from || ""},
               "«{from}» está bloqueado por su propietario y no encontré sustituto — dime otra búsqueda.");
    E.blockMsg.textContent = msg;
    E.blockMsg.style.display = msg ? "" : "none";
  }
  if(E.meta){
    // the channel row's words (watch.js builds it): the name, then «age · views» under it
    const ch = E.meta.querySelector(".hb-yt-mchan"), sub = E.meta.querySelector(".hb-yt-msub");
    const date = data.published_on || (data.ts && !data.src ? new Date(data.ts * 1000).toLocaleDateString(Y.lang || undefined,
      {day: "numeric", month: "short", year: "numeric"}) : data.published);
    const age = date && data.latest ? tt("latest_date", {date}, "más reciente · {date}") : date;
    const views = data.views ? tt("n_views", {n: data.views}, "{n} visualizaciones") : "";
    if(ch) ch.textContent = data.channel || "";
    if(sub) sub.textContent = [data.author !== data.channel && data.author, age, views, data.duration].filter(Boolean).join(" · ");
    E.meta.style.display = (data.channel || sub?.textContent) ? "" : "none";
  }
  // INI-042 #53 — every face says what the PLAYER does (its own events, `Y.pstate`/`Y.pmuted`/`Y.pvol`), never what
  // was ordered: a phone that held the start back showed «pause», progress 0 and a live speaker over a silent,
  // still video. A tap acts on the player IN the gesture (a phone starts or sounds an embed only from a real touch)
  // and tells the store, as YouTube's own buttons do; a stopped agent moves no player (V2-092).
  const on = playingNow(), muted = mutedNow(data);
  const act = (n) => { if(ctx && ctx.action) ctx.action(n); };
  const sound = () => { if(!halted(ctx)){ post(PL, "unMute", []); } };
  if(E.playBtn){
    // ONE toggle, like the music bar: face shows what a click will DO (not playing -> play triangle).
    if(E.playBtn._state !== on){ E.playBtn._state = on; E.playBtn.replaceChildren(svgEl(on ? ICON_PAUSE : ICON_PLAY)); }
    name(E.playBtn, on ? tt("pause", null, "Pausa") : tt("play", null, "Play"));
    E.playBtn.classList.toggle("wait", Y.pstate === "buffering");
    E.playBtn.onclick = () => {
      if(on){ post(PL, "pauseVideo", []); act("pause"); return; }
      if(!halted(ctx)) post(PL, "playVideo", []);
      act("play");
    };
  }
  if(E.muteBtn){
    // The speaker says the SOUND as YouTube's does: crossed while the player is silent, plain while it sounds.
    if(E.muteBtn._state !== muted){ E.muteBtn._state = muted; E.muteBtn.replaceChildren(svgEl(muted ? ICON_MUTED : ICON_VOL_UP)); }
    name(E.muteBtn, muted ? tt("sound", null, "Sonido") : tt("mute", null, "Silencio"));
    E.muteBtn.classList.toggle("off", muted);
    E.muteBtn.onclick = () => {
      if(muted){ sound(); act("unmute"); } else { post(PL, "mute", []); act("mute"); }
    };
  }
  if(E.unmuteHint){
    // V2-791 — the one-tap sound: shown while the player is silent and sound was wanted (the autoplay policy's
    // silence, a browser that kept an ordered sound silent: `audio_blocked`) — never over his own mute.
    Y.paintHint = () => { E.unmuteHint.style.display = (data.videoId && !halted(ctx) && !data.muted
      && (mutedNow(data) || Y.facts.indexOf("audio_blocked") >= 0)) ? "flex" : "none"; };
    Y.paintHint();
    E.unmuteHint.onclick = () => { sound(); act("unmute"); };
  }
  if(E.vol) E.vol.textContent = muted || Y.pvol == null ? "—" : Y.pvol + "%";
  if(E.fsBtn){
    // a phone that cannot put an element in full screen (iPhone) keeps the embed's own button; our <video> has its own
    const box = PL && (PL.closest(".hb-yt-stage") || PL.parentNode), go = ownControls() && box && (box.requestFullscreen || box.webkitRequestFullscreen);
    if(box && box.classList) box.classList.toggle("hb-yt-theirs", !ownControls());
    E.fsBtn.style.display = go || (PL && PL.webkitEnterFullscreen) ? "" : "none";
    E.fsBtn.onclick = () => { try{
      const out = document.exitFullscreen || document.webkitExitFullscreen;
      if((document.fullscreenElement || document.webkitFullscreenElement) && out) out.call(document);   // the same button leaves it
      else if(go) go.call(box); else PL.webkitEnterFullscreen(); }catch(_){} };
  }
}
