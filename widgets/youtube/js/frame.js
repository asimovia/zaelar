// youtube widget — the player's frame: the element a render needs (our <video>, the YouTube embed, the «searching» or
// empty face), and ONE live embed per card: a new video on a mounted embed is loaded INTO it (`swapVideo`), never a
// new iframe. A new iframe has no gesture of his: on a phone it starts muted and its unmute can pause it, so the next
// video of a queue would not play on its own. The card rebuilds the frame only when the KIND changes.
import { Y } from "./state.js";
import { el, halted, tt } from "./shared.js";
import { reportState } from "./report.js";
import { resumeAt, watchOf } from "./watched.js";
import { post, heard, ownControls, startListening, applyState, applySound, applyCaptions, start } from "./player.js";

// Whether this render's video can go into the mounted embed: both embeds, the new one not searching, the embed
// already taking commands (a load posted before the player is ready would be lost — that case rebuilds, as before),
// and the embed has STARTED once: one mounted paused that never played (a card restored after a reload) refuses a
// scripted start on a phone, so it is rebuilt — a fresh embed starts on its own, muted (V2-968 C6).
export function canSwap(st, iframe, key, loading){
  return !!(st && iframe && iframe._hbReady && iframe._hbPlayed && iframe.isConnected && !loading && !st.loading
            && st.key !== key && st.key.length > 2 && st.key.slice(0, 2) === "y:" && key.slice(0, 2) === "y:" && key.length > 2);
}

// The new video, in the same player: loaded (it plays) or cued (paused, or the agent stopped). A load is a START
// (`start`, player.js: muted until the new video says it plays, then the ordered sound — an unmuted embed on a phone
// never started it, V2-968 C6); a cue only re-asserts the order's sound. Captions are re-asserted either way.
export function swapVideo(iframe, data, ctx, id){
  Y.pstate = ""; Y.ytLoaded = ""; Y.tcur = 0; Y.tdur = 0;           // the new video has said nothing yet
  Y.swapTo = id; Y.swapAt = Date.now();                              // its old video's words are dropped (player.js)
  const at = resumeAt(watchOf(data, id));                            // V2-952: a half-watched video goes on
  const args = [{videoId: id, startSeconds: at || 0}];
  iframe.title = data.title || "YouTube";
  if(!data.paused && !halted(ctx)) start(iframe, "loadVideoById", args, data);
  else { post(iframe, "cueVideoById", args); applySound(iframe, data); }
  applyCaptions(iframe, data);
}

// The player element for the video being built: a <video> for our own streams, the YouTube embed otherwise,
// or the «searching» / placeholder face (moved out of render(), refactor2710-12 T-03).
export function buildFrame(data, ctx, loading, isStream, src, id){
  const frame = el("div", "hb-yt-frame");
  Y.pstate = ""; Y.pmuted = null; Y.pvol = null; Y.ytLoaded = ""; Y.swapTo = ""; Y.soundOnStart = null;   // a new player has said nothing yet (INI-042 #53)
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
    video.muted = !!data.muted;
    const at = resumeAt(watchOf(data, id));
    if(at) video.addEventListener("loadedmetadata", () => { video.currentTime = at; }, {once: true});
    // Our own routes only — never an arbitrary origin (the mensajeria boundary, V2-620).
    if(src.startsWith("/api/library/") || src.startsWith("/api/torrent/")) video.src = src;
    if(!data.paused && !halted(ctx)){ try{ video.play().catch(function(){}); }catch(_){} }
    const listen = (event, fn) => video.addEventListener(event, () => { if(video === Y.plNow) fn(); });
    listen("ended", () => { if(!halted(ctx)) ctx.action("ended", {videoId: id || src}); });
    // Report identity even when metadata arrives while paused.
    const sound = () => ({muted: !!video.muted, volume: Math.round((video.volume || 0) * 100)});
    const said = () => heard({pstate: video.error ? "error" : video.ended ? "ended" : video.paused ? "paused"
                              : video.readyState < 3 ? "buffering" : "playing", pmuted: !!video.muted,
                              pvol: Math.round((video.volume || 0) * 100)});
    listen("loadedmetadata", () => reportState({playing: !video.paused && !video.ended, ...(id ? {playing_id: id} : {}), ...sound()}));
    listen("playing", () => reportState({playing: true, ...(id ? {playing_id: id} : {})}));
    listen("error", () => reportState({playing: false}));
    listen("pause", () => reportState({playing: false}));
    listen("volumechange", () => reportState(sound()));
    ["loadedmetadata", "playing", "pause", "waiting", "ended", "error", "volumechange"].forEach((ev) => listen(ev, said));
    const clock = () => { Y.tcur = video.currentTime || 0; Y.tdur = isFinite(video.duration) ? video.duration : 0; if(Y.onTime) Y.onTime(); };
    ["timeupdate", "durationchange", "seeked"].forEach((ev) => listen(ev, clock));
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
      setTimeout(function(){ applyState(iframe, d0, c0); iframe._hbReady = true; }, 700);   // now it takes commands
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
