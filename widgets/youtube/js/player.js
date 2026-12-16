// youtube widget — the player funnel: the IFrame API listener, post(), state/command application (the frame: frame.js).
// Part of the client split out of widget.js (refactor2710-12 T-03); widget.js stays the entry with render().
import { Y } from "./state.js";
import { halted } from "./shared.js";
import { reportState } from "./report.js";

export const _SOUND_GRACE_MS = 1500;
const SWAP_MS = 4000;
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
    if(Y.plNow === near && !Y.keepSilent) post(Y.plNow, "unMute", []);   // never a level: the video plays at its own volume (operator 2026-11-28)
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
    if(Y.plNow && !cur) return;
    if(cur && ev.source && ev.source !== window && ev.source !== cur) return;
    // ONE embed across videos (frame.js `swapVideo`): until it delivers the video loaded into it, what it says is the
    // old video's (its `ended` too) and is dropped; its refusal is the new one's. Bounded: a word after SWAP_MS passes.
    if(Y.swapTo){
      const got = d.event === "infoDelivery" && d.info && d.info.videoData && d.info.videoData.video_id;
      if(got === Y.swapTo || Date.now() - Y.swapAt > SWAP_MS) Y.swapTo = "";
      else if(d.event !== "onError") return;
    }
    if(d.event === "onStateChange" && Number(d.info) === 0 && Y.ytEnded) Y.ytEnded();   // 0 = ENDED
    // V2-873 — what the PLAYER plays, reported from its own state (1 playing · 2 paused · 0 ended), with the id it
    // last delivered: the end states read this, never the order sent («Hecho» over a video that never changed).
    if(d.event === "infoDelivery" && d.info && d.info.videoData && d.info.videoData.video_id) Y.ytLoaded = String(d.info.videoData.video_id);
    const st = d.event === "onStateChange" ? Number(d.info) : (d.event === "infoDelivery" && d.info && "playerState" in d.info ? Number(d.info.playerState) : NaN);
    if(_STATES[st]) heard({pstate: _STATES[st]});
    if((st === 1 || st === 2 || st === 0) && Y.ytState) Y.ytState(st === 1, Y.ytLoaded || "");
    if(st === 1 && Y.plNow) Y.plNow._hbPlayed = true;              // this embed has started once (frame.js canSwap)
    if(st === 1 && Y.soundOnStart){ const o = Y.soundOnStart; Y.soundOnStart = null; applySound(Y.plNow, o); }   // see start()
    // onError codes: 2 bad id · 5 HTML5 error · 100 removed · 101/150 embedding disabled by the owner.
    // Without this, "This video is unavailable" on screen coexisted with a declared state that said
    // playing — and /widgets/producing, the brain and the judge all believed the declared state (V2-401).
    if(d.event === "onError"){ heard({pstate: "error"}); reportState({playing: false}); if(Y.ytError) Y.ytError(d.info); }
    // V2-604 — the definition of the video. The results page does not publish it (measured: only 4K carries
    // a badge at all), so the player is the ONLY honest source, and this is the only moment it exists. Read
    // from the `infoDelivery` the player already sends because we asked to listen; reported ONCE per video,
    // because that stream repeats several times a second and each report is a store write.
    // It names its video (the one delivered with it, else the one the embed last delivered); with none it waits — an
    // anonymous report named no row and was refused (V2-968 C6).
    if(d.event === "infoDelivery" && d.info && d.info.availableQualityLevels && Y.ytQuality){
      const vid = String(d.info.videoData && d.info.videoData.video_id || Y.ytLoaded || "");
      if(vid && vid !== Y.qSeen){ Y.qSeen = vid; Y.ytQuality(d.info.availableQualityLevels, vid); }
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
  applySound(iframe, data);
  // Captions re-asserted HERE, not only in applyCmd, or the choice silently drops on the next `load` (V2-590).
  applyCaptions(iframe, data);
  // With the agent stopped, ALWAYS pause, whatever saved state says: this is the last line of defense in case the
  // store kept `paused:false` from before stop (or from an older engine version).
  if(data.paused || halted(ctx)){ applySound(iframe, data); post(iframe, "pauseVideo", []); }
  else { if(playingNow()) applySound(iframe, data); start(iframe, "playVideo", [], data); }
}

// V2-968 C6 — THE way a video is started by an order (voice, the agent, a button of the card): a start with no touch
// of his INSIDE the embed is allowed only muted (the embed on a phone refuses a scripted start with sound, silently —
// measured: `muted:false`, `playing:false` for ever), so a player that is not playing yet is muted, started, and given
// its ordered sound (`applySound`) only when it says it plays. A player already playing just gets the order; our own
// <video> is started as it is.
export function start(target, func, args, data){
  const embed = !!(target && target.contentWindow && String(target.tagName || "").toLowerCase() !== "video");
  if(!embed || playingNow()){ Y.soundOnStart = null; post(target, func, args); return; }
  post(target, "mute", []);
  Y.soundOnStart = data && !data.muted ? data : null;
  post(target, func, args);
}

// The ordered sound: muted, held silent while the page has had no gesture (V2-791, see holdSilent), else sound —
// never a level: the phone's buttons are the only volume (operator 2026-11-28).
export function applySound(iframe, data){
  if(data.muted || holdSilent(iframe, data)) post(iframe, "mute", []);
  else post(iframe, "unMute", []);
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
  if(c === "play") start(iframe, "playVideo", [], data);
  else if(c === "pause") post(iframe, "pauseVideo", []);
  else if(c === "mute") post(iframe, "mute", []);
  // V2-791 — a voice order is no gesture: on a page that has had none, the block is REPORTED (holdSilent) rather
  // than the store left claiming a sound the player cannot have; the next gesture on the page completes it.
  else if(c === "unmute" || c === "volume_up" || c === "set_volume") applySound(iframe, data);
  else if(c === "captions_on" || c === "captions_off"){ applyCaptions(iframe, data); }
  else if(c === "restart"){ post(iframe, "seekTo", [0, true]); start(iframe, "playVideo", [], data); }
  // A queue jump normally lands as a NEW videoId (loaded into the embed); when the target is the SAME video (a list
  // with the current one repeated after a manual load) nothing rebuilds — treat it as a restart.
  else if(c === "next" || c === "previous" || c === "play_item"){
    post(iframe, "seekTo", [0, true]); start(iframe, "playVideo", [], data);
  }
}


export function bindReporters(data, ctx, id, PL){
  const vol0 = Number(data.volume != null ? data.volume : 70);
  // The queue advances because the player told us the video ended — refreshed every render so the callback
  // always carries the CURRENT ctx. Gated on halted: a stopped agent starts no playback (V2-092).
  // It names the video that ENDED — the one the player delivered, else the card's — so a repeated end is one end.
  Y.ytEnded = () => { if(ctx && ctx.action && !halted(ctx)) ctx.action("ended", {videoId: Y.ytLoaded || id || ""}); };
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
  Y.keepSilent = data.muted || halted(ctx);
  if(Y.keepSilent) Y.soundOnStart = null;
  Y.plNow = PL;
  Y.armUnlock = () => { if(!data.muted && data.videoId && !halted(ctx)) armSoundUnlock(vol0, PL); };   // facts call it too
  if(Y.facts.indexOf("audio_blocked") >= 0) Y.armUnlock();
}
