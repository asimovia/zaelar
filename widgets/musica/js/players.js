// musica — the two players that sound IN this page: the hidden YouTube iframe (its clock and its sound report) and
// the local <audio> (refactor2710-12 T-03).
import { playerReport } from "/frontend/app/lib/player-report.js";
import { h, tt } from "./shared.js";

export function ytPost(iframe, func, args){
  try{ if(iframe && iframe.contentWindow)
    iframe.contentWindow.postMessage(JSON.stringify({event:"command", func:func, args:args||[]}), "*"); }catch(_){}
}
// Ensure the player is audible (unmute + set volume): on mount and every command, so "no audio" actually wakes up.
export function ytEnsureAudible(iframe, vol){
  ytPost(iframe, "unMute");
  // never a level: the music plays at its own volume, the device's buttons are the only control (operator 2026-11-28)
}

// YouTube player events (V2-047 F4/F10): `listening` handshake -> onReady/onStateChange(ENDED).
//
// V2-717 — the SAME handshake already delivers the clock. Once `listening` is sent the embed posts
// `infoDelivery` frames carrying `currentTime` and `duration`; nothing extra is asked of it and no network
// call of ours is involved. Kept as a stamped sample (`at`) rather than a running counter so the bar can
// interpolate between frames instead of stepping, and thrown away whenever the video changes — a position
// belonging to the PREVIOUS song, painted for a quarter of a second on the new one, is a lie the eye catches.
export let _ytReady = null, _ytEnded = null;
// V2-812 / V2-884 step 2 — what the page players REALLY do: a phone browser may keep a muted-autoplay start silent
// (refuse the unmute, or never start) until a tap on the page. The embed says it in its own `infoDelivery`
// (`playerState`, `muted`, `volume`, the video it delivered) and our <audio> in its events; both are said through the
// card's one state door with the protocol every card's player shares, and the engine answers the fact
// `audio_blocked`: the tap row and the gesture unlock follow it.
let _el = null, _frameNow = null, _blocked = false, _frameBorn = 0, _frameStarted = false;
const SILENT_MS = 5000;
function _paintFacts(facts){
  const was = _blocked;
  _blocked = facts.indexOf("audio_blocked") >= 0;
  if(was === _blocked || !_el) return;
  if(_blocked) armSoundUnlock(_el, _el._hbData); else disarmSoundUnlock(_el);   // the tap is owed only while it lasts
  if(typeof _el._hbRedraw === "function") _el._hbRedraw();
}
const _P = playerReport({fields: ["playing", "playing_id", "muted", "volume"], forget: ["playing_id", "muted", "volume"],
                         onFacts: _paintFacts, silentMs: SILENT_MS, quiet: () => !!_el && halted(_el._hbCtx)});
const _sound = (a) => ({muted: !!a.muted, volume: Math.round((a.volume || 0) * 100)});
// INI-042 #53 — whether the page player PLAYS, as it says it (never the order): the bar's play face reads it, and a
// change redraws the card. A new player has said nothing yet: it does not play.
export const heard = {playing: false};
function _report(p){
  if("playing" in p && heard.playing !== p.playing){
    heard.playing = p.playing;
    if(_el && typeof _el._hbRedraw === "function") _el._hbRedraw();
  }
  _P.report(p);
}
function _replaced(ctx, waits){ heard.playing = false; _P.replaced(ctx, waits); }
export let _ytRefused = null;                 // per-render reporter: (code) → `player_error`, the player REFUSED the song (V2-873)
export let _ytClock = {vid: "", t: 0, d: 0, at: 0};
export function ytStartListening(iframe){
  try{ iframe.contentWindow.postMessage(JSON.stringify({event:"listening", id:"hb-musica", channel:"widget"}), "*"); }catch(_){}
}
if (typeof window !== "undefined" && !window.__hbMusicaYtBound){
  window.__hbMusicaYtBound = true;
  window.addEventListener("message", (ev) => {
    if (typeof ev.data !== "string" || ev.data.indexOf("\"event\"") < 0) return;
    let d; try{ d = JSON.parse(ev.data); }catch(_){ return; }
    // Only OUR hidden player (the handshake id): the youtube WIDGET's player also emits onStateChange on this
    // same window since V2-366, and without this filter a video ending would advance the MUSIC queue.
    if (d.id !== "hb-musica") return;
    if (d.event === "onReady" && _ytReady) _ytReady();
    else if (d.event === "onStateChange" && Number(d.info) === 0 && _ytEnded) _ytEnded();   // 0 = ENDED
    else if (d.event === "onError" && _ytRefused) _ytRefused(String(d.info));   // 101/150 = embedding refused
    else if (d.event === "infoDelivery" && d.info && typeof d.info === "object"){
      const info = d.info, was = _ytClock.at ? _ytClock.t : null;
      if (typeof info.currentTime === "number"){ _ytClock.t = info.currentTime; _ytClock.at = Date.now(); }
      if (typeof info.duration === "number" && info.duration > 0) _ytClock.d = info.duration;
      // a message still queued by a replaced player is not the current one's
      if (_frameNow && ev.source && ev.source !== window && ev.source !== _frameNow.contentWindow) return;
      const p = {}, st = info.playerState, vid = info.videoData && info.videoData.video_id;
      if (st === 1 || st === 3) _frameStarted = true;
      // A player still loading (-1 unstarted, 5 cued) has not been refused anything: its muted «not yet» is not the
      // browser keeping it silent. Its word counts once it moves, or after `SILENT_MS` (the protocol's silence).
      if ((st === -1 || st === 5) && !_frameStarted && Date.now() - _frameBorn < SILENT_MS) return;
      if (typeof st === "number") p.playing = st === 1 || st === 3;   // 3 = buffering: on its way to sound
      // the song's own clock moving IS the song playing, whatever a stale state says
      if (was !== null && typeof info.currentTime === "number" && info.currentTime - was > 0.2) p.playing = true;
      if (typeof info.muted === "boolean") p.muted = info.muted;
      if (typeof info.volume === "number") p.volume = Math.max(0, Math.min(100, Math.round(info.volume)));
      if (typeof vid === "string" && /^[A-Za-z0-9_-]{1,40}$/.test(vid)) p.playing_id = vid;
      if (Object.keys(p).length) _report(p);
    }
  });
}

// A seek asked by VOICE («adelanta un minuto», «ponla en el minuto dos») arrives as a COMMAND in the store —
// `{n, to, by}` — never as a position, because the position only exists HERE: the hidden iframe and the
// <audio> element live in this page and the server has never held a clock for them. `n` is a counter of its
// own and deliberately NOT `cmd_seq`: riding on cmd_seq would re-apply the last seek on every later pause or
// volume command, which is a song that jumps backwards every time you touch the volume.
export function applyPendingSeek(el, blk, getPos, seekTo){
  const sk = blk && blk.seek;
  const n = sk ? Number(sk.n || 0) : 0;
  if(!n || el._hbSeekN === n) return;
  el._hbSeekN = n;
  const abs = (sk.to !== undefined && sk.to !== null && sk.to !== "");
  const to = abs ? Number(sk.to) : Number(getPos() || 0) + Number(sk.by || 0);
  if(isFinite(to)) seekTo(Math.max(0, to));
}

// Where the YouTube song IS, interpolated from the last sample the embed sent (see `_ytClock`). Returns null
// while the clock says nothing — a player that has not answered yet must draw NO scrubber rather than a bar
// pinned at zero that looks broken.
export function ytPosition(vid, playing){
  if(!vid || _ytClock.vid !== vid || !_ytClock.at) return null;
  const drift = playing ? (Date.now() - _ytClock.at) / 1000 : 0;
  const dur = _ytClock.d || 0;
  const pos = Math.max(0, _ytClock.t + drift);
  return {pos: dur ? Math.min(pos, dur) : pos, dur};
}

// The hidden player lives in a persistent host (`el._ytHost`) that is NOT rebuilt when the view re-renders, so
// reorder/navigation never restarts the song. The iframe is recreated only if videoId changes.
// Is the agent STOPPED? (V2-092): when power is off, music should not play, and especially should not start by
// itself on page reload. The bug was that saved state said "playing" and the iframe was born with `autoplay=1`.
// `ctx.running` is a live canvas getter reflecting server truth (nucleo/runstate.py). Treat it as stopped only when
// explicit; a ctx without the field must not leave the player muted forever.
export function halted(ctx){ return !!(ctx && ctx.running === false); }

// V2-638 — a track that is a FILE we hold plays HERE, in the page, through a plain <audio> against our own
// library route. It shares `_ytHost` with the hidden YouTube iframe because only one of the two can ever be
// mounted (the server clears the yt block when a local track starts), and the same memo guards (`_hbSeq`)
// keep a re-render from restarting the song — the reason the seq exists at all is that asking for the SAME
// file twice must still be two events.
export function syncLocalPlayer(el, data, ctx){
  const loc = data.local || {};
  const host = el._ytHost;
  const stopped = halted(ctx);
  if(!loc.src){
    if(el._hbAudio){ host.textContent = ""; el._hbAudio = null; el._hbLocal = null; el._hbLocSeq = null; _replaced(ctx, false); }
    return false;
  }
  if(el._hbLocal === loc.src && el._hbAudio){        // same file -> only apply the new command
    applyPendingSeek(el, loc, () => el._hbAudio.currentTime,
                     (secs) => { try{ el._hbAudio.currentTime = secs; }catch(_){} });
    if(el._hbLocSeq !== loc.seq){
      el._hbLocSeq = loc.seq;
      if(loc.paused || stopped) el._hbAudio.pause();
      else { try{ el._hbAudio.currentTime = 0; }catch(_){} const q = el._hbAudio.play(); if(q && q.catch) q.catch(function(){}); }
    }
    return true;
  }
  host.textContent = "";
  el._hbFrame = null; el._hbVid = null; el._hbSeq = null;   // the iframe, if any, is gone with the innerHTML
  el._hbSeekN = Number((loc.seek || {}).n || 0);            // a seek asked of the PREVIOUS file is not asked here
  const a = document.createElement("audio");
  a.className = "hb-mus2-audio-el";
  a.preload = "metadata";
  // Our own library route only — never an arbitrary origin (the V2-620 boundary).
  if(String(loc.src).startsWith("/api/library/")) a.src = loc.src;
  if(!(loc.paused || stopped)){ const q = a.play(); if(q && q.catch) q.catch(function(){}); }
  a.addEventListener("ended", function(){ try{ ctx.action("ended"); }catch(_){} });
  // V2-884 step 2 — our <audio> says what the embed says (it has no song id): all once it can, then each change
  _frameNow = null; _replaced(ctx);
  a.addEventListener("loadedmetadata", () => _report({playing: !a.paused && !a.ended, ..._sound(a)}));
  a.addEventListener("playing", () => _report({playing: true}));
  a.addEventListener("pause", () => _report({playing: false}));
  a.addEventListener("volumechange", () => _report(_sound(a)));
  host.appendChild(a);
  el._hbAudio = a; el._hbLocal = loc.src; el._hbLocSeq = loc.seq;
  return true;
}

// V2-873 — the player REFUSED the song (IFrame API onError): reported once per song, with the song it was about. Its
// sound is not reported here: the embed's own `infoDelivery` says it through the state door (above).
export function bindSoundReport(el, data, ctx){
  const yt = data.yt || {};
  _ytRefused = (code) => {
    const vid = el._hbVid || yt.videoId;
    if(!ctx || !ctx.action || !vid || el._hbRefused === vid + "|" + code) return;
    el._hbRefused = vid + "|" + code;
    try{ const q = ctx.action("player_error", {code: code, videoId: vid}); if(q && q.catch) q.catch(() => {}); }catch(_){}
  };
}

// A TAP is the only thing a phone browser accepts as permission to sound: the player is unmuted and started inside
// that same gesture. A tap on THIS card does it while the block lasts (the row below names it) — never one on the
// orb, the mic or anywhere else on the page: that tap is for the voice, and the embed taking the device's audio in
// that gesture is what cut it (voz-a-tope V6.1).
export function unlockSound(el, data){
  const yt = data.yt || {};
  if(!el._hbFrame) return;
  ytEnsureAudible(el._hbFrame, yt.volume);
  if(!yt.paused) ytPost(el._hbFrame, "playVideo");     // a tap gives sound, never a start the order paused
}
export function armSoundUnlock(el, data){
  if(el._hbUnlockGo || typeof document === "undefined") return;
  el._hbUnlockGo = () => { disarmSoundUnlock(el); unlockSound(el, el._hbData || data); };
  el.addEventListener("pointerdown", el._hbUnlockGo, true);
}
export function disarmSoundUnlock(el){
  if(el._hbUnlockGo) el.removeEventListener("pointerdown", el._hbUnlockGo, true);
  el._hbUnlockGo = null;
}
export function soundRow(el, data){
  const yt = data.yt || {};
  if(data.mode !== "youtube" || !_blocked || yt.paused || yt.muted) return null;   // the engine's fact, from the report
  const b = h("button", "hb-mus2-tapsound", "🔈 " + tt("tap_sound", null, "Toca aquí para que suene en esta pantalla"));
  b.onclick = () => unlockSound(el, data);
  return b;
}

export function syncYtPlayer(el, data, ctx){
  const yt = data.yt || {};
  const host = el._ytHost;
  const stopped = halted(ctx);
  el._hbData = data; _el = el;
  if(ctx !== _P.state.ctx) _blocked = false;        // a new mount: none of the old one's facts
  // the ack of a new revision, once the current player has spoken (`/frontend/app/lib/player-report.js`)
  _P.rendered(ctx, data._rev, !!(yt.videoId || (data.local || {}).src));
  bindSoundReport(el, data, ctx);
  if(_blocked && !yt.paused && !stopped) armSoundUnlock(el, data);
  // A local file and a YouTube track can never sound at once: if one is mounted the other releases.
  if(syncLocalPlayer(el, data, ctx)) return;
  if(!yt.videoId){                                   // nothing playing through YouTube -> release the frame
    if(el._hbFrame){ host.textContent = ""; el._hbFrame = null; el._hbVid = null; el._hbSeq = null; _frameNow = null;
                     _replaced(ctx, false); }
    return;
  }
  if(el._hbVid === yt.videoId && el._hbFrame){       // same video -> only apply the new command
    applyPendingSeek(el, yt, () => { const p = ytPosition(yt.videoId, !yt.paused); return p ? p.pos : 0; },
                     (secs) => { ytPost(el._hbFrame, "seekTo", [secs, true]);
                                 _ytClock.t = secs; _ytClock.at = Date.now(); });
    if(el._hbSeq !== yt.cmd_seq){
      el._hbSeq = yt.cmd_seq;
      if(yt.paused || stopped){ ytPost(el._hbFrame, "pauseVideo"); }
      else { ytEnsureAudible(el._hbFrame, yt.volume); ytPost(el._hbFrame, "playVideo"); }
    }
    return;
  }
  // New video -> hidden iframe. Guaranteed start: mute=1 because muted autoplay is always allowed, then unmute
  // immediately through the API because the page already has operator interaction. With the agent stopped,
  // `autoplay` is disabled in the `src` itself; any later pause would arrive too late and the start would be heard.
  host.textContent = "";
  _ytClock = {vid: yt.videoId, t: 0, d: 0, at: 0};   // a new song, a new clock — never the old song's seconds
  // A seek asked of the PREVIOUS song never reaches this one: the provider drops it when it loads a new
  // video (`_bump(yt, "load")`). So a command still standing here arrived AFTER the load — «pon X y ponla en
  // el minuto dos» in one breath — and is applied once the player answers, not discarded.
  const frame = document.createElement("iframe");
  frame.className = "hb-mus2-frame";
  frame.allow = "autoplay";
  frame.src = "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(yt.videoId)
            + "?enablejsapi=1&autoplay=" + ((yt.paused || stopped) ? 0 : 1)
            + "&mute=1&controls=0&playsinline=1&rel=0";
  frame.addEventListener("load", () => ytStartListening(frame));
  host.appendChild(frame);
  el._hbFrame = frame; el._hbVid = yt.videoId; el._hbSeq = yt.cmd_seq;
  _frameNow = frame; _frameBorn = Date.now(); _frameStarted = false;
  _replaced(ctx);                                  // a new song's player: the old one's word does not stand
  el._hbSeekN = 0;
  const wake = () => {
    if(halted(ctx)){ ytPost(frame, "pauseVideo"); return; }   // re-read because `wake` runs in timeouts up to 2.6s
    ytEnsureAudible(frame, yt.volume); if(!yt.paused) ytPost(frame, "playVideo");
    applyPendingSeek(el, yt, () => { const p = ytPosition(yt.videoId, true); return p ? p.pos : 0; },
                     (secs) => { ytPost(frame, "seekTo", [secs, true]); _ytClock.t = secs; _ytClock.at = Date.now(); });
  };
  _ytReady = wake;                                   // real onReady is the exact moment; timeouts back it up
  _ytEnded = () => { try{ ctx.action("ended"); }catch(_){} };   // F4: on end -> advance queue on the server
  setTimeout(wake, 1200); setTimeout(wake, 2600);
  // A player that never says a word is silent too (2026-11-02: a phone held the embed back without one frame) — said by
  // the shared protocol (`silentMs`).
}
