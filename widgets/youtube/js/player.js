// youtube widget — the player funnel: the IFrame API listener, post(), state/command application, the frame.
// Part of the client split out of widget.js (refactor2710-12 T-03); widget.js stays the entry with render().
import { Y } from "./state.js";
import { el, halted, tt } from "./shared.js";
import { reportState } from "./report.js";
import { resumeAt, watchOf } from "./watched.js";

export const _SOUND_GRACE_MS = 1500;
// ONE set of controls (2026-12-02): the card's own seek bar and buttons are the player's only ones wherever the page
// can put the STAGE in full screen — the embed is built with `controls=0`, our <video> without its native bar. Where
// it cannot (an iPhone: only the player's own button goes full screen there) the player keeps ITS controls and the
// card hides its seek bar instead (`.hb-yt-theirs`). Either way he sees one progress bar, never two.
export function ownControls(){
  try{ return !!(document.fullscreenEnabled || document.webkitFullscreenEnabled); }catch(_){ return false; }
}
// The page may give a cross-origin player sound only after a real gesture (sticky user activation). Without one,
// trying to unmute an autoplaying video can pause it — so the card keeps it playing muted and says so instead.
export function pageMayPlaySound(){
  try{ const ua = navigator.userActivation; return !ua || !!ua.hasBeenActive; }catch(_){ return true; }
}
// A real gesture on THIS card unlocks sound: the player is unmuted in that same gesture, once. Never a tap on the orb,
// the mic or anywhere else on the page — that tap is for the voice, and the embed taking the device's audio in that
// gesture is what cut it (voz-a-tope V6.1). `near` is any element of the card (the player); no card, no unlock.
export function armSoundUnlock(vol, near){
  const card = near && near.closest ? near.closest(".hb-yt") : null;
  if(!card || Y.unlockArmed === card) return;   // armed once per card (a new mount arms its own)
  Y.unlockArmed = card;
  const go = () => {
    Y.unlockArmed = false;
    card.removeEventListener("pointerdown", go, true);
    card.removeEventListener("keydown", go, true);
    if(Y.plNow) post(Y.plNow, "unMute", []);   // never a level: the video plays at its own volume (operator 2026-11-28)
  };
  card.addEventListener("pointerdown", go, true);
  card.addEventListener("keydown", go, true);
}
if(typeof window !== "undefined" && !window.__hbYtWidgetBound){
  window.__hbYtWidgetBound = true;
  window.addEventListener("message", (ev) => {
    if(typeof ev.data !== "string" || ev.data.indexOf("\"event\"") < 0) return;
    let d; try{ d = JSON.parse(ev.data); }catch(_){ return; }
    if(d.id !== "hb-youtube") return;
    // a message still queued by a player that was replaced is not the current player's (V2-884 1b)
    const cur = Y.plNow && Y.plNow.contentWindow;
    if(cur && ev.source && ev.source !== window && ev.source !== cur) return;
    if(d.event === "onStateChange" && Number(d.info) === 0 && Y.ytEnded) Y.ytEnded();   // 0 = ENDED
    // V2-873 — what the PLAYER plays, reported from its own state (1 playing · 2 paused · 0 ended), with the id it
    // last delivered: the end states read this, never the order sent («Hecho» over a video that never changed).
    if(d.event === "infoDelivery" && d.info && d.info.videoData && d.info.videoData.video_id) Y.ytLoaded = String(d.info.videoData.video_id);
    const st = d.event === "onStateChange" ? Number(d.info) : (d.event === "infoDelivery" && d.info && "playerState" in d.info ? Number(d.info.playerState) : NaN);
    if(_STATES[st]) heard({pstate: _STATES[st]});
    if((st === 1 || st === 2 || st === 0) && Y.ytState) Y.ytState(st === 1, Y.ytLoaded || "");
    // onError codes: 2 bad id · 5 HTML5 error · 100 removed · 101/150 embedding disabled by the owner.
    // Without this, "This video is unavailable" on screen coexisted with a declared state that said
    // playing — and /widgets/producing, the brain and the judge all believed the declared state (V2-401).
    if(d.event === "onError"){ heard({pstate: "error"}); reportState({playing: false}); if(Y.ytError) Y.ytError(d.info); }
    // V2-604 — the definition of the video. The results page does not publish it (measured: only 4K carries
    // a badge at all), so the player is the ONLY honest source, and this is the only moment it exists. Read
    // from the `infoDelivery` the player already sends because we asked to listen; reported ONCE per video,
    // because that stream repeats several times a second and each report is a store write.
    if(d.event === "infoDelivery" && d.info && d.info.availableQualityLevels && Y.ytQuality){
      const vid = String(d.info.videoData && d.info.videoData.video_id || "");
      const key = vid || "current";
      if(key !== Y.qSeen){ Y.qSeen = key; Y.ytQuality(d.info.availableQualityLevels, vid); }
    }
    // 2026-11-17 — the player's own clock, for the watch page's seek bar and the mini-player's line (watch.js).
    if(d.event === "infoDelivery" && d.info && (typeof d.info.currentTime === "number" || typeof d.info.duration === "number")){
      if(typeof d.info.currentTime === "number") Y.tcur = d.info.currentTime;
      if(typeof d.info.duration === "number" && d.info.duration > 0) Y.tdur = d.info.duration;
      if(Y.onTime) Y.onTime();
    }
    // V2-884 1a — the player's sound and volume as it reports them, on every change (never the order).
    if(d.event === "infoDelivery" && d.info){
      const p = {};
      if(typeof d.info.muted === "boolean") p.muted = d.info.muted;
      if(typeof d.info.volume === "number") p.volume = Math.max(0, Math.min(100, Math.round(d.info.volume)));
      reportState(p);
      heard({pmuted: p.muted, pvol: p.volume});
    }
  });
}
// INI-042 #53 — the player's own word on what it does, kept for the controls; the bars repaint only on a change
// (`infoDelivery` repeats itself several times a second).
const _STATES = {"-1": "unstarted", "0": "ended", "1": "playing", "2": "paused", "3": "buffering", "5": "cued"};
export function heard(p){
  let moved = false;
  for(const k in p){ if(p[k] !== undefined && Y[k] !== p[k]){ Y[k] = p[k]; moved = true; } }
  if(moved && Y.paintControls) Y.paintControls();
}
// What the controls say now: playing (a buffering start counts, as on YouTube) and muted — the player's word, or
// what the frame was BUILT with until it speaks (the embed is built muted), never the order.
export function playingNow(){ return Y.pstate === "playing" || Y.pstate === "buffering"; }
export function mutedNow(data){ return Y.pmuted != null ? Y.pmuted : !!(data && data.muted); }

export function startListening(iframe){
  try{ iframe.contentWindow.postMessage(JSON.stringify({event:"listening", id:"hb-youtube", channel:"widget"}), "*"); }catch(_){}
}

// The ONE funnel every control path goes through (applyState, applyCmd, applyCaptions and the render tail).
// V2-638 — it now speaks to a plain <video> as well as to the YouTube embed, translating the IFrame API's
// vocabulary into media-element operations. Teaching the funnel instead of the five call sites is what keeps
// local/torrent playback from needing a parallel copy of every control (the V2-539 "wire both channels" trap,
// avoided by having only one wire): pause, volume, seek and the queue jump all work unchanged.
export function post(target, func, args){
  try{
    if(!target) return;
    if(String(target.tagName || "").toLowerCase() === "video"){
      const a = args || [];
      if(func === "playVideo"){ const p = target.play(); if(p && p.catch) p.catch(function(){}); }
      else if(func === "pauseVideo") target.pause();
      else if(func === "mute") target.muted = true;
      else if(func === "unMute") target.muted = false;
      else if(func === "seekTo") target.currentTime = Math.max(0, Number(a[0]) || 0);
      // loadModule/unloadModule are captions: a local file carries no track list we can switch, so there is
      // nothing honest to do — silently ignored rather than faked.
      return;
    }
    if(!target.contentWindow) return;
    if(func === "unMute") Y.soundAsked = Date.now();      // V2-791: the grace before a muted report is a verdict
    target.contentWindow.postMessage(JSON.stringify({event:"command", func:func, args:args||[]}), "*");
  }catch(_){}
}

// V2-791 — sound ordered on a page that has had no gesture: unmuting an autoplaying cross-origin player now could
// PAUSE it. It keeps playing muted (the player REPORTS it, and «blocked» is the engine's fact — V2-884 1a), and the
// first gesture anywhere on the page gives it sound. True when it is holding the player silent.
export function holdSilent(iframe, data){
  if(pageMayPlaySound() || !iframe || !iframe.contentWindow) return false;
  armSoundUnlock(Number(data.volume != null ? data.volume : 70), iframe);
  return true;
}

// Reassert desired state in the player (idempotent) — used when loading a new video.
export function applyState(iframe, data, ctx){
  if(data.muted){ post(iframe, "mute", []); }
  else if(holdSilent(iframe, data)){ post(iframe, "mute", []); }      // V2-791: no gesture yet (see holdSilent)
  else post(iframe, "unMute", []);   // never a level: the phone's buttons are the only volume (operator 2026-11-28)
  // Captions re-asserted HERE, not only in applyCmd, or the choice silently drops on the next `load` (V2-590).
  applyCaptions(iframe, data);
  // With the agent stopped, ALWAYS pause, whatever saved state says: this is the last line of defense in case the
  // store kept `paused:false` from before stop (or from an older engine version).
  if(data.paused || halted(ctx)) post(iframe, "pauseVideo", []);
  else post(iframe, "playVideo", []);
}

// Captions on/off (V2-590): both module names are sent — "captions" is the HTML5 player's, "cc" the
// historical one — and the player ignores the one it does not know. No track is picked: the player's own
// default/auto track is what a viewer gets clicking CC, and guessing a language here would override it.
export function applyCaptions(iframe, data){
  if(data.captions){ post(iframe, "loadModule", ["captions"]); post(iframe, "loadModule", ["cc"]); }
  else { post(iframe, "unloadModule", ["captions"]); post(iframe, "unloadModule", ["cc"]); }
}

// Apply the LAST command requested by voice/click (only when cmd_seq advances).
export function applyCmd(iframe, data, ctx){
  const c = data.last_cmd || "";
  // A command that would make the video play is ignored while the agent is stopped. The server already rejects them
  // in the funnel (widgets/producers.py::gate), so this only covers already saved state — but pausing too much never
  // hurts, while playing too much does.
  if(halted(ctx) && (c === "play" || c === "load" || c === "restart" || c === "unmute"
                     || c === "volume_up" || c === "set_volume"
                     || c === "next" || c === "previous" || c === "play_item")){
    post(iframe, "pauseVideo", []);
    return;
  }
  if(c === "play") post(iframe, "playVideo", []);
  else if(c === "pause") post(iframe, "pauseVideo", []);
  else if(c === "mute") post(iframe, "mute", []);
  // V2-791 — a voice order is no gesture: on a page that has had none, the block is REPORTED (holdSilent) rather
  // than the store left claiming a sound the player cannot have; the next gesture on the page completes it.
  else if(c === "unmute" || c === "volume_up" || c === "volume_down" || c === "set_volume"){
    if(data.muted || !holdSilent(iframe, data)) post(iframe, "unMute", []);   // sound on; its level is the device's
  }
  else if(c === "captions_on" || c === "captions_off"){ applyCaptions(iframe, data); }
  else if(c === "restart"){ post(iframe, "seekTo", [0, true]); post(iframe, "playVideo", []); }
  // A queue jump normally lands as a NEW videoId (card rebuild); when the target is the SAME video (a list
  // with the current one repeated after a manual load) nothing rebuilds — treat it as a restart.
  else if(c === "next" || c === "previous" || c === "play_item"){
    post(iframe, "seekTo", [0, true]); post(iframe, "playVideo", []);
  }
}

// The player element for the video being built: a <video> for our own streams, the YouTube embed otherwise,
// or the «searching» / placeholder face (moved out of render(), refactor2710-12 T-03).
export function buildFrame(data, ctx, loading, isStream, src, id){
  const frame = el("div", "hb-yt-frame");
  Y.pstate = ""; Y.pmuted = null; Y.pvol = null;       // a new player has said nothing yet (INI-042 #53)
  let iframe = null;
  let video = null;
  let unmuteHint = null;
  if(loading){
    const box = el("div", "hb-yt-loading");
    box.appendChild(el("div", "hb-yt-spin"));
    box.appendChild(el("div", "", data.loading_query ? tt("searching_q", {q:data.loading_query}, `Buscando «${data.loading_query}»…`) : tt("searching", null, "Buscando…")));
    frame.appendChild(box);
  } else if(isStream){
    // V2-638 — a file we hold (library) or one still arriving (torrent). Same element either way: the
    // difference is only which route serves the bytes, and both answer Range, so seeking works on both.
    // The src is set ONCE here and never re-assigned on a re-render (the V2-124/4.19 rule) — the rebuild
    // key above is what changes it, by rebuilding the card.
    video = document.createElement("video");
    video.className = "hb-yt-video";
    video.controls = !ownControls();
    video.playsInline = true;
    video.preload = "metadata";
    video.title = data.title || "";
    // Our own routes only — never an arbitrary origin (the mensajeria boundary, V2-620).
    if(src.startsWith("/api/library/") || src.startsWith("/api/torrent/")) video.src = src;
    if(!data.paused && !halted(ctx)){ try{ video.play().catch(function(){}); }catch(_){} }
    const c1 = ctx;
    video.addEventListener("ended", function(){ try{ c1.action("ended"); }catch(_){} });
    // V2-884 1b — our own <video> says the embed's fields (it has no video id): all once it can (`loadedmetadata`: a
    // stream left paused speaks too, so its ack comes), then each change.
    const sound = () => ({muted: !!video.muted, volume: Math.round((video.volume || 0) * 100)});
    const said = () => heard({pstate: video.error ? "error" : video.ended ? "ended" : video.paused ? "paused"
                              : video.readyState < 3 ? "buffering" : "playing", pmuted: !!video.muted,
                              pvol: Math.round((video.volume || 0) * 100)});
    video.addEventListener("loadedmetadata", () => reportState({playing: !video.paused && !video.ended, ...sound()}));
    video.addEventListener("playing", () => reportState({playing: true}));
    video.addEventListener("pause", () => reportState({playing: false}));
    video.addEventListener("volumechange", () => reportState(sound()));
    ["loadedmetadata", "playing", "pause", "waiting", "ended", "error", "volumechange"].forEach((ev) => video.addEventListener(ev, said));
    const clock = () => { Y.tcur = video.currentTime || 0; Y.tdur = isFinite(video.duration) ? video.duration : 0; if(Y.onTime) Y.onTime(); };
    ["timeupdate", "durationchange", "seeked"].forEach((ev) => video.addEventListener(ev, clock));
    frame.appendChild(video);
  } else if(id){
    iframe = document.createElement("iframe");
    iframe.title = data.title || "YouTube";
    iframe.allow = "autoplay; encrypted-media; fullscreen; picture-in-picture";
    iframe.setAttribute("allowfullscreen", "");
    // `autoplay` ONLY if the agent is running and the video was not paused. It used to be fixed to 1: when reloading
    // with the agent stopped, the video started BEFORE any pause command arrived (the 700ms below) — the start was
    // audible. Removing it from the `src` itself is the only way to avoid playing EVEN FOR AN INSTANT.
    const auto = (!data.paused && !halted(ctx)) ? 1 : 0;
    // cc_load_policy only when captions are wanted: the param covers the LOAD case robustly (a module
    // loaded before the player is ready can be ignored); the live toggle goes through applyCaptions.
    const cc = data.captions ? "&cc_load_policy=1" : "";
    const at = resumeAt(watchOf(data, id));            // V2-952: a half-watched video goes on where he left it
    // its own bar, keyboard and end-of-video overlays off when the card's are the controls; annotations off always
    const theirs = ownControls() ? "&controls=0&disablekb=1&fs=0" : "&controls=1";
    const params = "enablejsapi=1&rel=0&modestbranding=1&playsinline=1&iv_load_policy=3" + theirs + "&autoplay=" + auto + "&mute=1" + cc + (at ? "&start=" + at : "")
                   + "&origin=" + encodeURIComponent(location.origin)
                   + (ctx && ctx.lang ? "&hl=" + encodeURIComponent(ctx.lang) : "");   // its own labels in his language
    iframe.src = "https://www.youtube.com/embed/" + encodeURIComponent(id) + "?" + params;
    Y.pmuted = true;                                     // built with `mute=1`: silent until the player says otherwise
    const d0 = data, c0 = ctx;
    iframe.addEventListener("load", function(){
      startListening(iframe);
      setTimeout(function(){ applyState(iframe, d0, c0); }, 700);
    });
    frame.appendChild(iframe);
    // The browser requires a real TOUCH to give sound to an autoplay that started muted (voice-requested "unmute"
    // does not count as a user gesture and audio may stay silently blocked). This button is a real click → unlock
    // audio NOW, in the same gesture.
    unmuteHint = el("div", "hb-yt-unmute", "");
    unmuteHint.appendChild(el("span", "", "🔊"));
    unmuteHint.appendChild(el("span", "", tt("tap_unmute", null, "Toca para activar el sonido")));
    frame.appendChild(unmuteHint);
  }
  else {
    // V2-632 — the PLACEHOLDER: with no video the player tab still shows WHERE the video will live
    // (operator: «que se vea que ese es el lugar donde eso se va a representar»).
    const ph = el("div", "hb-yt-empty");
    const inner = el("div", "");
    inner.appendChild(el("div", "hb-yt-empt-ico", "▶"));
    inner.appendChild(el("div", "", tt("no_video_hint", null, "Sin vídeo — di «pon el vídeo de…» o busca desde Inicio.")));
    ph.appendChild(inner);
    frame.appendChild(ph);
  }
  return {frame, iframe, video, unmuteHint};
}

export function bindReporters(data, ctx, id, PL){
  const vol0 = Number(data.volume != null ? data.volume : 70);
  // The queue advances because the player told us the video ended — refreshed every render so the callback
  // always carries the CURRENT ctx. Gated on halted: a stopped agent starts no playback (V2-092).
  Y.ytEnded = () => { if(ctx && ctx.action && !halted(ctx)) ctx.action("ended"); };
  // V2-634: the report names WHICH video failed — the store swaps the current one for the next playable
  // candidate, and a late onError for an already-replaced video must not be attributed to its successor.
  Y.ytError = (code) => { if(ctx && ctx.action) ctx.action("player_error",
      {code: String(code == null ? "unknown" : code), videoId: id || ""}); };
  // V2-884 — whether the embed plays, and WHICH video it delivered: said through the state door (the end states read
  // that report); the reporter says a value once, however often the player repeats it.
  Y.ytState = (playing, vid) => {
    if(!ctx || !data.videoId) return;
    const shown = vid || data.videoId;
    reportState(Object.assign({playing: !!playing}, /^[A-Za-z0-9_-]{1,40}$/.test(shown) ? {playing_id: shown} : {}));
  };
  Y.ytQuality = (levels, vid) => {
    if(ctx && ctx.action) ctx.action("player_quality", {levels: Array.isArray(levels) ? levels : [], videoId: vid || ""});
  };
  // V2-884 — whether the player is silent is REPORTED (`reportState`, above) and «blocked» is the engine's fact; his
  // hand on the player's own control reaches the card through the state door's adoption (1b), never from here.
  // A blocked sound arms the gesture unlock.
  Y.plNow = PL;
  Y.armUnlock = () => { if(!data.muted && data.videoId && !halted(ctx)) armSoundUnlock(vol0, PL); };   // facts call it too
  if(Y.facts.indexOf("audio_blocked") >= 0) Y.armUnlock();
}
