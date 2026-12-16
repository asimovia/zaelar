// youtube widget — WHAT HE HAS WATCHED (V2-952): the watched state of a row, its progress bar and «Watched» badge, the
// hide-watched preference every list obeys, the player's position reported back, and the day a row belongs to.
//
// The state is the store's `watch` (videoId → {p: seconds, d: length, w: when it became watched, 0 = not}): ours,
// because the YouTube API has no watch history and we are the ones playing the video. 95 % played, or his «Mark as
// watched», makes it watched; a half-watched video keeps its bar and resumes where he left it (player.js `start=`).
import { Y } from "./state.js";
import { el, tt } from "./shared.js";

export function watchOf(data, vid){ const w = data && data.watch; return (w && vid && w[vid]) || null; }
export function isWatched(w){ return !!(w && w.w); }
export function fraction(w){ return !w ? 0 : w.w ? 1 : (w.d > 0 ? Math.min(1, (w.p || 0) / w.d) : 0); }
export function hidesWatched(data){ return !!(data && data.prefs && data.prefs.hide_watched); }
// The rows a list shows: all of them, or — with the preference on — the pending and the half-watched.
export function shownRows(data, rows){
  return hidesWatched(data) ? rows.filter((r) => !isWatched(watchOf(data, r && r.videoId))) : rows;
}
// Where a half-watched video resumes: never in its first or last seconds, never once it is watched.
export function resumeAt(w){ return w && !w.w && w.p > 15 && (!w.d || w.p < w.d - 20) ? Math.floor(w.p) : 0; }

// The picture of a row wears what he watched of it: the red bar along its foot, and «Watched» once it is.
export function decorate(item, pic, w){
  const f = fraction(w);
  item._watch = f + ":" + isWatched(w);
  if(f >= 0.02){
    const bar = el("div", "hb-yt-wbar");
    const fill = el("div", "hb-yt-wfill");
    fill.style.width = (f * 100).toFixed(1) + "%";
    bar.appendChild(fill);
    pic.appendChild(bar);
  }
  if(isWatched(w)){
    item.classList.add("hb-yt-watched");
    pic.appendChild(el("span", "hb-yt-wbadge", tt("watched_badge", null, "Visto")));
  }
}

// The player's clock, reported to the store: every 15 s of play, and once when it crosses 95 %. `Y.onTime` calls it.
export function reportProgress(){
  const R = Y.prog;
  if(!R || !R.vid || !R.ctx || !R.ctx.action || !(Y.tdur > 0)) return;
  if(Y.pstate !== "playing" && Y.pstate !== "ended") return;     // only what PLAYED counts, never a drag of the bar
  const done = Y.tcur / Y.tdur >= 0.95;
  if(Math.abs(Y.tcur - R.sent) < 15 && !(done && !R.done)) return;
  R.sent = Y.tcur; R.done = R.done || done;
  try{ R.ctx.action("player_progress", {videoId: R.vid, pos: Math.round(Y.tcur), dur: Math.round(Y.tdur)}); }catch(_){}
}
export function armProgress(ctx, vid){
  if(!Y.prog || Y.prog.vid !== vid) Y.prog = {vid: vid, sent: -99, done: false, ctx: ctx};
  else Y.prog.ctx = ctx;                                 // the same video: keep where it was last said
}

// ── days ────────────────────────────────────────────────────────────────────────────────────────────────────
const DAY = 86400000;
function midnight(t){ const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); }
// «Today» · «Yesterday» · the weekday this week · then the date — the YouTube app's own section heads.
export function dayLabel(ts){
  const t = Number(ts) * 1000, days = Math.round((midnight(Date.now()) - midnight(t)) / DAY);
  if(days <= 0) return tt("day_today", null, "Hoy");
  if(days === 1) return tt("day_yesterday", null, "Ayer");
  const lang = Y.lang || undefined;
  try{
    const o = days < 7 ? {weekday: "long"} : {weekday: "long", day: "numeric", month: "long"};
    if(new Date(t).getFullYear() !== new Date().getFullYear()) o.year = "numeric";
    const s = new Intl.DateTimeFormat(lang, o).format(new Date(t));
    return s.charAt(0).toUpperCase() + s.slice(1);
  }catch(_){ return new Date(t).toDateString(); }
}
// «3 h ago» in his language (the platform's own relative format), for the meta line.
export function ago(ts){
  const s = Math.max(0, Date.now() / 1000 - Number(ts || 0));
  const [n, u] = s < 3600 ? [Math.max(1, Math.round(s / 60)), "minute"] : s < 86400 ? [Math.round(s / 3600), "hour"]
    : s < 7 * 86400 ? [Math.round(s / 86400), "day"] : s < 30 * 86400 ? [Math.round(s / 604800), "week"]
    : s < 365 * 86400 ? [Math.round(s / 2592000), "month"] : [Math.round(s / 31536000), "year"];
  try{ return new Intl.RelativeTimeFormat(Y.lang || undefined, {numeric: "auto"}).format(-n, u); }catch(_){ return ""; }
}
// A wide card's coarser section: «Today», «Yesterday», then «This week», «Last week», then the month — a grid of
// cards with one video per day would be a page of holes.
export function weekLabel(ts){
  const t = Number(ts) * 1000, days = Math.round((midnight(Date.now()) - midnight(t)) / DAY);
  if(days <= 1) return dayLabel(ts);
  if(days < 7) return tt("week_this", null, "Esta semana");
  if(days < 14) return tt("week_last", null, "La semana pasada");
  try{
    const s = new Intl.DateTimeFormat(Y.lang || undefined, {month: "long", year: "numeric"}).format(new Date(t));
    return s.charAt(0).toUpperCase() + s.slice(1);
  }catch(_){ return ""; }
}
// The time a row's meta line says, cut by the SAME local day as its section head, so the two never contradict
// («Ayer» over «hace 1 hora» at 00:30 read as a lie): under «Hoy» how long ago; under one day, its clock time; under a
// wide card's week or month, how long ago (the head does not name the day).
export function stamp(ts, wide){
  const t = Number(ts) * 1000, days = Math.round((midnight(Date.now()) - midnight(t)) / DAY);
  if(days <= 0) return ago(ts);
  if(wide && days > 1){                                // the CALENDAR days, the same cut as the head («anteayer», «hace 4 días»)
    if(days >= 30) return ago(ts);
    try{ return new Intl.RelativeTimeFormat(Y.lang || undefined, {numeric: "auto"}).format(-days, "day"); }catch(_){ return ""; }
  }
  try{ return new Intl.DateTimeFormat(Y.lang || undefined, {hour: "2-digit", minute: "2-digit"}).format(new Date(t)); }
  catch(_){ return ""; }
}
// Rows (newest first) cut into sections: [{label, rows}] — by day, or by `weekLabel` on a wide card.
export function byDay(rows, key, wide){
  const out = [];
  rows.forEach((r) => {
    const label = (wide ? weekLabel : dayLabel)(r[key || "ts"]);
    if(!out.length || out[out.length - 1].label !== label) out.push({label, rows: []});
    out[out.length - 1].rows.push(r);
  });
  return out;
}

// Keep controls, image nodes and pointer capture alive through unrelated store updates.
export function unchanged(box, data, parts){
  const sig = JSON.stringify([Y.lang, ...parts]);
  if(box._sig !== sig){ box._sig = sig; return false; }
  for(const row of box.querySelectorAll("[data-video]")){
    const w = watchOf(data, row.dataset.video), key = fraction(w) + ":" + isWatched(w);
    if(key === row._watch) continue;
    const pic = row.querySelector(".hb-yt-ithumb,.hb-yt-mrpic");
    if(!pic) continue;
    row.querySelectorAll(".hb-yt-wbar,.hb-yt-wbadge").forEach((el) => el.remove());
    row.classList.remove("hb-yt-watched");
    decorate(row, pic, w);
  }
  return true;
}
