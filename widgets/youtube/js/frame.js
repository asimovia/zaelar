// Reuse a playing embed across queue entries to preserve the gesture that allowed phone playback.
import { Y } from "./state.js";
import { el, halted, tt } from "./shared.js";
import { reportState } from "./report.js";
import { resumeAt, watchOf } from "./watched.js";
import { post, heard, ownControls, startListening, applyState, applySound, applyCaptions, start } from "./player.js";

// An embed must accept commands and have played before. A restored idle embed needs a fresh muted start.
export function canSwap(st, iframe, key, loading){
  return !!(st && iframe && iframe._hbReady && iframe._hbPlayed && iframe.isConnected && !loading && !st.loading
            && st.key !== key && st.key.length > 2 && st.key.slice(0, 2) === "y:" && key.slice(0, 2) === "y:" && key.length > 2);
}

// Cue paused orders. Start active orders muted, then restore sound once the new video plays.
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

// A native play request can fail without a media error. Only a policy refusal needs
// a gesture. A later pause, play, or replacement owns the player even if the old promise settles last.
function nativeStart(video, frame){
  const tap = el("button", "hb-yt-unmute hb-yt-start");
  tap.type = "button";
  frame.appendChild(tap);
  let attempt = 0, blocked = false;
  const current = () => video === Y.plNow && video.isConnected && !halted(video._hbCtx);
  video._hbReset = (patch) => {
    attempt++;
    tap.style.display = "none";
    if(blocked) patch = {...patch, start_blocked: false};
    blocked = false;
    if(patch && video === Y.plNow) reportState(patch);
  };
  video._hbStart = async () => {
    const mine = ++attempt;
    try{ await video.play(); }
    catch(error){
      // A synchronous throw on first mount also needs the render to bind its reporter.
      await Promise.resolve();
      if(mine !== attempt || !current() || !error || error.name !== "NotAllowedError" || blocked) return;
      blocked = true;
      tap.textContent = tt("tap_play", null, "Toca para reproducir");
      tap.style.display = "flex";
      heard({pstate: "paused"});
      reportState({playing: false, start_blocked: true});
    }
  };
  tap.onclick = () => { if(current() && blocked) post(video, "playVideo", []); };
}

// Build one native stream, embed, loading indicator or empty view.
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
    // Library and torrent routes support ranges. Assign the source only on rebuild to preserve position.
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
    nativeStart(video, frame);
    const listen = (event, fn) => video.addEventListener(event, () => { if(video === Y.plNow) fn(); });
    listen("ended", () => { if(!halted(ctx)) ctx.action("ended", {videoId: id || src}); });
    // Report identity even when metadata arrives while paused.
    const sound = () => ({muted: !!video.muted, volume: Math.round((video.volume || 0) * 100)});
    const said = () => heard({pstate: video.error ? "error" : video.ended ? "ended" : video.paused ? "paused"
                              : video.readyState < 3 ? "buffering" : "playing", pmuted: !!video.muted,
                              pvol: Math.round((video.volume || 0) * 100)});
    listen("loadedmetadata", () => reportState({playing: !video.paused && !video.ended, ...(id ? {playing_id: id} : {}), ...sound()}));
    listen("playing", () => video._hbReset({playing: true, ...(id ? {playing_id: id} : {})}));
    listen("error", () => video._hbReset({playing: false}));
    // A queued pause event can belong to an earlier command. Only the pause order retires a start.
    listen("pause", () => reportState({playing: false}));
    listen("volumechange", () => reportState(sound()));
    ["loadedmetadata", "playing", "pause", "waiting", "ended", "error", "volumechange"].forEach((ev) => listen(ev, said));
    const clock = () => { Y.tcur = video.currentTime || 0; Y.tdur = isFinite(video.duration) ? video.duration : 0; if(Y.onTime) Y.onTime(); };
    ["timeupdate", "durationchange", "seeked"].forEach((ev) => listen(ev, clock));
    frame.appendChild(video);
    if(!data.paused && !halted(ctx)) post(video, "playVideo", []);
  } else if(id){
    iframe = document.createElement("iframe");
    iframe.title = data.title || "YouTube";
    iframe.allow = "autoplay; encrypted-media; fullscreen; picture-in-picture";
    iframe.setAttribute("allowfullscreen", "");
    // Prevent autoplay at the source. A later pause would allow a burst of audio while stopped.
    const auto = (!data.paused && !halted(ctx)) ? 1 : 0;
    // Set initial captions before the embed can accept commands.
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
    // Use a real gesture to unlock audio for muted autoplay.
    unmuteHint = el("div", "hb-yt-unmute", "");
    unmuteHint.appendChild(el("span", "", "🔊"));
    unmuteHint.appendChild(el("span", "", tt("tap_unmute", null, "Toca para activar el sonido")));
    frame.appendChild(unmuteHint);
  }
  else {
    // Keep the player destination visible before the first video.
    const ph = el("div", "hb-yt-empty");
    const inner = el("div", "");
    inner.appendChild(el("div", "hb-yt-empt-ico", "▶"));
    inner.appendChild(el("div", "", tt("no_video_hint", null, "Sin vídeo — di «pon el vídeo de…» o busca desde Inicio.")));
    ph.appendChild(inner);
    frame.appendChild(ph);
  }
  return {frame, iframe, video, unmuteHint};
}
