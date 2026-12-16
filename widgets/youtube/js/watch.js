// youtube widget — THE WATCH PAGE (2026-11-17, the YouTube app's own; V2-952 final design 2026-12-10): under the video a
// thin seek bar with its times, the controls, the title over the channel row (its face · name · «age · views» · Seguir),
// ONE row of six action ICONS that fits without scrolling, and «A continuación» with its autoplay switch — what the
// queue plays next. The seek bar reads the PLAYER's own clock (the embed's `infoDelivery`, our <video>'s
// timeupdate: Y.tcur/Y.tdur, player.js) and a tap or a drag seeks through the one funnel (`post`) — his hand on the
// player, no server action, exactly like the embed's own scrubber. While his finger drags it the bar shows the drag
// (`Y.seekDrag`), never the clock the player keeps sending under it; and a stopped agent moves no player (V2-092).
import { Y } from "./state.js";
import { el, queuePayload, fmtTime, halted, tt, svgEl, ICON_CC, ICON_REPEAT, ICON_EYE, ICON_SAVE_TO, ICON_QUEUE_ADD, ICON_BAN }
  from "./shared.js";
import { avatar, chAct } from "./channel.js";
import { post } from "./player.js";
import { mediaRow } from "./row.js";
import { playNow } from "./queue.js";
import { watchOf } from "./watched.js";

const PCT = () => (Y.tdur > 0 ? Math.max(0, Math.min(1, Y.tcur / Y.tdur)) : 0);

export function buildSeek(root, ctx){
  const box = el("div", "hb-yt-seek");
  const track = el("div", "hb-yt-strack");
  track.setAttribute("role", "slider");
  track.tabIndex = 0;
  const fill = el("div", "hb-yt-sfill");
  const knob = el("div", "hb-yt-sknob");
  track.append(fill, knob);
  const time = el("div", "hb-yt-stime", "");
  box.append(track, time);
  const pl = () => { const E = root._hbYtEls || {}; return E.video || E.iframe; };
  const at = (e) => { const r = track.getBoundingClientRect(); return Math.max(0, Math.min(1, (e.clientX - r.left) / (r.width || 1))); };
  const seek = (f) => {
    if(!(Y.tdur > 0) || halted(ctx)) return;
    Y.tcur = Math.round(f * Y.tdur);                    // the second the player is sent to is the one the bar says
    post(pl(), "seekTo", [Y.tcur, true]);
    paintClock(root);
  };
  track.addEventListener("pointerdown", (e) => {
    if(!(Y.tdur > 0) || halted(ctx)) return;
    e.stopPropagation();
    Y.seekDrag = at(e);
    try{ track.setPointerCapture(e.pointerId); }catch(_){}
    paintClock(root);
  });
  track.addEventListener("pointermove", (e) => { if(Y.seekDrag >= 0){ Y.seekDrag = at(e); paintClock(root); } });
  const end = () => { if(Y.seekDrag >= 0){ const f = Y.seekDrag; Y.seekDrag = -1; seek(f); } };
  track.addEventListener("pointerup", end);
  track.addEventListener("pointercancel", () => { Y.seekDrag = -1; paintClock(root); });
  track.addEventListener("keydown", (e) => {
    const step = e.key === "ArrowRight" ? 5 : e.key === "ArrowLeft" ? -5 : 0;
    if(step && Y.tdur > 0){ e.preventDefault(); seek(Math.max(0, Math.min(Y.tdur, Y.tcur + step)) / Y.tdur); }
  });
  return {box, track, fill, knob, time};
}

// The clock, painted on the seek bar and on the mini-player's progress line — his drag first, while there is one.
export function paintClock(root){
  const E = root._hbYtEls || {};
  const p = Y.seekDrag >= 0 ? Y.seekDrag : PCT();
  const S = E.seek;
  if(S){
    S.fill.style.width = (p * 100).toFixed(2) + "%";
    S.knob.style.left = (p * 100).toFixed(2) + "%";
    S.time.textContent = Y.tdur > 0 ? fmtTime(p * Y.tdur) + " / " + fmtTime(Y.tdur) : "";
    S.track.setAttribute("aria-label", tt("seek_label", null, "Posición del vídeo"));
    S.track.setAttribute("aria-valuemin", "0");
    S.track.setAttribute("aria-valuemax", String(Math.round(Y.tdur || 0)));
    S.track.setAttribute("aria-valuenow", String(Math.round(p * (Y.tdur || 0))));
    S.box.classList.toggle("off", !(Y.tdur > 0));
  }
  if(E.mini && E.mini.prog) E.mini.prog.style.width = (p * 100).toFixed(2) + "%";
}

// The title (two lines), then the channel row: its face, its name over «age · views», and Seguir — a 32px pill.
// `meta` keeps its class (controls.js paints the words into its two lines); the face is painted per render.
export function buildInfo(){
  const tline = el("div", "hb-yt-tline");
  const title = el("div", "hb-yt-title", "");
  const by = el("div", "hb-yt-by");
  by.dataset.strip = "";                                // ONE row: the shell wraps no strip (phone)
  const face = el("span", "hb-yt-wface");
  const meta = el("button", "hb-yt-meta");
  meta.type = "button";
  meta.append(el("span", "hb-yt-mchan", ""), el("span", "hb-yt-msub", ""));
  const follow = el("button", "hb-yt-follow");
  follow.type = "button";
  by.append(face, meta, follow);
  tline.append(title, by);
  return {tline, title, meta, follow};
}

// The six actions under the title, ICONS in one row that fits (V2-952): captions, repeat, watched, save to…, add to
// the queue, block the channel. Each one is named by `aria-label` and the house tooltip; a state is said by the tint.
const ACTS = [["captions", ICON_CC], ["repeat", ICON_REPEAT], ["watched", ICON_EYE], ["saveto", ICON_SAVE_TO],
              ["queue", ICON_QUEUE_ADD], ["block", ICON_BAN]];
function actLabel(id, on){
  switch(id){
    case "captions": return tt("captions", null, "Subtítulos");
    case "repeat":   return tt("repeat", null, "Repetir");
    case "watched":  return on ? tt("mark_unwatched", null, "Marcar como no visto") : tt("mark_watched", null, "Marcar como visto");
    case "saveto":   return tt("save_to", null, "Guardar en…");
    case "queue":    return tt("add_to_queue", null, "Añadir a la cola");
    default:         return tt("block_channel", null, "Bloquear el canal");
  }
}
// «Save to…» is the sheet a later step builds: the button says which video, as a DOM event, and does nothing else.
function saveTo(root, vid){
  if(vid) root.dispatchEvent(new CustomEvent("hb-yt-saveto", {bubbles: true, detail: {videoId: vid}}));
}

export function buildChips(root, ctx){
  const row = el("div", "hb-yt-wchips");
  row.dataset.strip = "";
  const act = (n, p) => { if(ctx && ctx.action) ctx.action(n, p || {}); };
  const D = () => root._hbYtData || {};
  const run = {
    captions: () => act(D().captions ? "captions_off" : "captions_on"),
    repeat: () => act("restart"),                     // the one repeat the store has today: this video from 0:00
    // V2-952 — «Mark as watched»: his word on it, at any point of the video (95 % played does the same by itself).
    watched: () => { const d = D(), w = (d.watch || {})[d.videoId]; act("mark_watched", {videoId: d.videoId || "", on: !(w && w.w)}); },
    saveto: () => saveTo(root, D().videoId),
    queue: () => { const v = D().videoId; if(v) act("add", queuePayload(v)); },
    block: () => act("block_channel", {}),
  };
  ACTS.forEach(([id, icon]) => {
    const b = el("button", "hb-yt-wchip");
    b.type = "button"; b.dataset.chip = id;
    b.appendChild(svgEl(icon));
    b.addEventListener("click", run[id]);
    row.appendChild(b);
  });
  const cc = row.firstChild;
  const upnext = el("div", "hb-yt-upnext");
  return {row, cc, upnext};
}

// The actions' names and states, read on every paint (V2-694: a language switch re-renders, never rebuilds).
function paintChips(row, data){
  const w = (data.watch || {})[data.videoId];
  const on = {captions: !!data.captions, repeat: !!data.repeat, watched: !!(w && w.w)};
  row.querySelectorAll(".hb-yt-wchip").forEach((b) => {
    const id = b.dataset.chip, label = actLabel(id, on[id]);
    b.setAttribute("aria-label", label); b.dataset.hbTip = label;
    b.classList.toggle("on", !!on[id]);
    if(id in on) b.setAttribute("aria-pressed", on[id] ? "true" : "false");
    if(id === "saveto" || id === "queue") b.disabled = !data.videoId;
  });
}

// The channel row: the face from what we know of the channel, the name, «age · views» and Seguir.
function paintBy(root, E, data, ctx){
  const ch = String(data.channel || "");
  const same = c => c && (data.channel_id && c.id ? c.id === data.channel_id : c.name === ch);
  const known = [].concat(data.channel_cards || [], data.feed_channels || [], data.related_channels || [], data.channels || []).find(same) || {};
  const identity = data.channel_id ? {channel: ch, channel_id: data.channel_id} : {channel: ch};
  E.meta.disabled = !ch;
  E.meta.onclick = () => { root._hbYtSelectTab("subs"); chAct(root, ctx, "open_channel", identity, "refresh"); };
  const face = E.follow && E.follow.parentNode.querySelector(".hb-yt-wface");
  if(face){
    const key = (known.avatar || "") + "|" + ch;
    if(face.dataset.key !== key){ face.dataset.key = key; face.textContent = ""; if(ch) face.appendChild(avatar(known.avatar, ch)); }
    face.hidden = !ch;
  }
  if(!E.follow) return;
  const on = (data.channel_cards || data.channels || []).some(same);
  E.follow.textContent = on ? tt("following", null, "Siguiendo") : tt("follow", null, "Seguir");
  E.follow.classList.toggle("on", on);
  E.follow.hidden = !ch;
  E.follow.onclick = () => { if(ctx && ctx.action) ctx.action(on ? "unfollow_channel" : "follow_channel", identity); };
}

// «A continuación» with the autoplay switch: the preference the store keeps (on unless he turned it off).
function autoplayOn(data){
  const p = data.prefs && data.prefs.autoplay;
  const v = p != null ? p : (data.autoplay != null ? data.autoplay : true);
  return !(v === false || v === "off" || v === 0 || v === "0");
}
function upHead(data, ctx){
  const head = el("div", "hb-yt-unhead");
  head.dataset.strip = "";
  head.appendChild(el("span", "hb-yt-unlabel", tt("up_next", null, "A continuación")));
  const on = autoplayOn(data), word = tt("autoplay", null, "Reproducción automática");
  const sw = el("button", "hb-yt-switch hb-yt-autoplay" + (on ? " on" : ""));
  sw.type = "button";
  sw.setAttribute("role", "switch");
  sw.setAttribute("aria-checked", on ? "true" : "false");
  sw.setAttribute("aria-label", word); sw.dataset.hbTip = word;
  sw.append(el("span", "hb-yt-swlabel", tt("autoplay_short", null, "Autoplay")), el("span", "hb-yt-swtrack"));
  sw.addEventListener("click", () => { if(ctx && ctx.action) ctx.action("set_preference", {key: "autoplay", value: on ? "off" : "on"}); });
  head.appendChild(sw);
  return head;
}
// What comes next is the queue's own row (row.js): the picture plays it NOW at the head, «Save to…» at its end.
function upRow(root, it, i, ctx, data){
  return mediaRow(it, {w: watchOf(data, it.videoId), play: () => playNow(root, ctx, data, i),
    act: it.videoId ? {icon: ICON_SAVE_TO, label: tt("save_to", null, "Guardar en…"), run: () => saveTo(root, it.videoId)} : null});
}

// Per render: the channel row, the actions' states, and what plays next (the queue after the current row).
export function paintWatch(root, E, data, ctx){
  paintBy(root, E, data, ctx);
  if(E.cc) paintChips(E.cc.parentNode, data);
  if(!E.upnext) return;
  const lst = Array.isArray(data.list) ? data.list : [];
  const pos = Number(data.pos != null ? data.pos : -1);
  const next = lst.map((it, i) => [it, i]).filter(([, i]) => i > pos).slice(0, 12);
  const sig = tt("up_next", null, "A continuación") + "|" + autoplayOn(data) + "|" +
    next.map(([it, i]) => i + ":" + (it.videoId || it.url || "") + ":" + (it.title || "")).join("|");
  if(E.upnext.dataset.sig === sig) return;
  E.upnext.dataset.sig = sig;
  E.upnext.textContent = "";
  E.upnext.hidden = !next.length;
  if(!next.length) return;
  E.upnext.appendChild(upHead(data, ctx));
  next.forEach(([it, i]) => E.upnext.appendChild(upRow(root, it, i, ctx, data)));
}
