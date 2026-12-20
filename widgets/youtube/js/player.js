// One command path for the native player and the YouTube embed.
import { Y } from "./state.js";
import { halted } from "./shared.js";
import { reportState } from "./report.js";

export const _SOUND_GRACE_MS = 1500;
const SWAP_MS = 4000;
// Use the card's controls only when the stage can enter full screen. Otherwise keep native controls.
export function ownControls(){
  try{ return !!(document.fullscreenEnabled || document.webkitFullscreenEnabled); }catch(_){ return false; }
}
// Unmuting an embed without prior user activation can pause playback.
export function pageMayPlaySound(){
  try{ const ua = navigator.userActivation; return !ua || !!ua.hasBeenActive; }catch(_){ return true; }
}
// Only a gesture on this card may unlock sound. A microphone tap belongs to the voice session.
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
    // Report the player’s actual state with its last delivered id, independent of the order.
    if(d.event === "infoDelivery" && d.info && d.info.videoData && d.info.videoData.video_id) Y.ytLoaded = String(d.info.videoData.video_id);
    const st = d.event === "onStateChange" ? Number(d.info) : (d.event === "infoDelivery" && d.info && "playerState" in d.info ? Number(d.info.playerState) : NaN);
    if(_STATES[st]) heard({pstate: _STATES[st]});
    if((st === 1 || st === 2 || st === 0) && Y.ytState) Y.ytState(st === 1, Y.ytLoaded || "");
    if(st === 1 && Y.plNow) Y.plNow._hbPlayed = true;              // this embed has started once (frame.js canSwap)
    if(st === 1 && Y.soundOnStart){ const o = Y.soundOnStart; Y.soundOnStart = null; applySound(Y.plNow, o); }   // see start()
    // Keep the embed error code so a refused video is never reported as playing.
    if(d.event === "onError"){ heard({pstate: "error"}); reportState({playing: false}); if(Y.ytError) Y.ytError(d.info); }
    // Only the embed knows its quality levels. Report once per identified video to avoid repeated writes.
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
// The embed repeats its state several times per second. Repaint on changes only.
const _STATES = {"-1": "unstarted", "0": "ended", "1": "playing", "2": "paused", "3": "buffering", "5": "cued"};
export function heard(p){
  let moved = false;
  for(const k in p){ if(p[k] !== undefined && Y[k] !== p[k]){ Y[k] = p[k]; moved = true; } }
  if(moved && Y.paintControls) Y.paintControls();
}
// Buffering counts as a start. Until the first report, use the initial mute state.
export function playingNow(){ return Y.pstate === "playing" || Y.pstate === "buffering"; }
export function mutedNow(data){ return Y.pmuted != null ? Y.pmuted : !!(data && data.muted); }

export function startListening(iframe){
  try{ iframe.contentWindow.postMessage(JSON.stringify({event:"listening", id:"hb-youtube", channel:"widget"}), "*"); }catch(_){}
}

// Translate IFrame commands here so native playback, voice, mini-player and queue share the same controls.
export function post(target, func, args){
  try{
    if(!target) return;
    if(String(target.tagName || "").toLowerCase() === "video"){
      const a = args || [];
      if(func === "playVideo") target._hbStart();
      else if(func === "pauseVideo"){
        target._hbReset();
        target.pause();
      }
      else if(func === "mute") target.muted = true;
      else if(func === "unMute") target.muted = false;
      else if(func === "seekTo") target.currentTime = Math.max(0, Number(a[0]) || 0);
      // Native streams have no switchable caption module.
      return;
    }
    if(!target.contentWindow) return;
    if(func === "unMute") Y.soundAsked = Date.now();      // V2-791: the grace before a muted report is a verdict
    target.contentWindow.postMessage(JSON.stringify({event:"command", func:func, args:args||[]}), "*");
  }catch(_){}
}

// Keep the embed playing silently until a gesture on this card can unlock sound.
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
  // A stopped agent overrides any saved playback order.
  if(data.paused || halted(ctx)){ applySound(iframe, data); post(iframe, "pauseVideo", []); }
  else { if(playingNow()) applySound(iframe, data); start(iframe, "playVideo", [], data); }
}

// Start idle embeds muted on mobile. Apply sound after playback is reported. Native streams start directly.
export function start(target, func, args, data){
  const embed = !!(target && target.contentWindow && String(target.tagName || "").toLowerCase() !== "video");
  if(!embed || playingNow()){ Y.soundOnStart = null; post(target, func, args); return; }
  post(target, "mute", []);
  Y.soundOnStart = data && !data.muted ? data : null;
  post(target, func, args);
}

// Only the device controls the volume level.
export function applySound(iframe, data){
  if(data.muted || holdSilent(iframe, data)) post(iframe, "mute", []);
  else post(iframe, "unMute", []);
}

// Try both module names and keep the player's selected caption language.
export function applyCaptions(iframe, data){
  if(data.captions){ post(iframe, "loadModule", ["captions"]); post(iframe, "loadModule", ["cc"]); }
  else { post(iframe, "unloadModule", ["captions"]); post(iframe, "unloadModule", ["cc"]); }
}

// Apply the LAST command requested by voice/click (only when cmd_seq advances).
export function applyCmd(iframe, data, ctx){
  const c = data.last_cmd || "";
  // A stopped session must not restart from a saved command.
  if(halted(ctx) && (c === "play" || c === "load" || c === "restart" || c === "unmute"
                     || c === "volume_up" || c === "set_volume"
                     || c === "next" || c === "previous" || c === "play_item")){
    post(iframe, "pauseVideo", []);
    return;
  }
  if(c === "play") start(iframe, "playVideo", [], data);
  else if(c === "pause") post(iframe, "pauseVideo", []);
  else if(c === "mute") post(iframe, "mute", []);
  // A voice order does not confer browser activation.
  else if(c === "unmute" || c === "volume_up" || c === "set_volume") applySound(iframe, data);
  else if(c === "captions_on" || c === "captions_off"){ applyCaptions(iframe, data); }
  else if(c === "restart"){ post(iframe, "seekTo", [0, true]); start(iframe, "playVideo", [], data); }
  // Consecutive queue entries with the same id reuse the player and need an explicit restart.
  else if(c === "next" || c === "previous" || c === "play_item"){
    post(iframe, "seekTo", [0, true]); start(iframe, "playVideo", [], data);
  }
}


export function bindReporters(data, ctx, id, PL){
  const vol0 = Number(data.volume != null ? data.volume : 70);
  // Refresh callbacks on render. Advance only for the video that ended, while running.
  Y.ytEnded = () => { if(ctx && ctx.action && !halted(ctx)) ctx.action("ended", {videoId: Y.ytLoaded || id || ""}); };
  // Identify failures so a late error cannot replace the next video.
  Y.ytError = (code) => { if(ctx && ctx.action) ctx.action("player_error",
      {code: String(code == null ? "unknown" : code), videoId: id || ""}); };
  // Report the delivered id when known.
  Y.ytState = (playing, vid) => {
    if(!ctx || !data.videoId) return;
    const shown = vid || data.videoId;
    reportState(Object.assign({playing: !!playing}, /^[A-Za-z0-9_-]{1,40}$/.test(shown) ? {playing_id: shown} : {}));
  };
  Y.ytQuality = (levels, vid) => {
    if(ctx && ctx.action) ctx.action("player_quality", {levels: Array.isArray(levels) ? levels : [], videoId: vid || ""});
  };
  // The state door owns sound facts and control adoption. A blocked sound arms the gesture unlock.
  Y.keepSilent = data.muted || halted(ctx);
  if(Y.keepSilent) Y.soundOnStart = null;
  Y.plNow = PL;
  if(PL && PL._hbStart){
    PL._hbCtx = ctx;
    if(data.paused || halted(ctx)) PL._hbReset();
  }
  Y.armUnlock = () => { if(!data.muted && data.videoId && !halted(ctx)) armSoundUnlock(vol0, PL); };   // facts call it too
  if(Y.facts.indexOf("audio_blocked") >= 0) Y.armUnlock();
}
