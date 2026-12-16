// youtube widget — CANALES: his subscriptions as rows and a channel's own page (V2-952 final design, 2026-12-10).
// Two levels only: the index and one channel's page; a channel's playlist opens as a read-only list page
// (listpage.js). The Canales icon always goes back to the index — the top tabs are the way up, never a crumb chain.
import { Y } from "./state.js";
import { unchanged } from "./watched.js";
import { el, emptyState, iconBtn, thumbUrl, tt } from "./shared.js";
import { listPage, onDestTap } from "./listpage.js";
import { saveBtn } from "./sheet.js";
import * as I from "/frontend/app/lib/icons.js";

// ── SUBSCRIPTIONS: cards and the channel page (2026-09-29) ─────────────────────────────────────────────────
export const DAY = 86400;

export function hl(ctx){ const l = String((ctx && ctx.lang) || document.documentElement.lang || "en"); return l.slice(0, 2); }
export function fmtNum(n, ctx){
  try{ return new Intl.NumberFormat(hl(ctx), {notation: "compact", maximumFractionDigits: 1}).format(n); }
  catch(_){ return String(n); }
}
export function relAge(ts, ctx){
  if(!ts) return "";
  const d = Math.max(0, Date.now() / 1000 - Number(ts));
  const steps = [[60, "second", 1], [3600, "minute", 60], [DAY, "hour", 3600], [7 * DAY, "day", DAY],
                 [30 * DAY, "week", 7 * DAY], [365 * DAY, "month", 30 * DAY], [Infinity, "year", 365 * DAY]];
  const [, unit, div] = steps.find((x) => d < x[0]);
  try{ return new Intl.RelativeTimeFormat(hl(ctx), {numeric: "auto"}).format(-Math.round(d / div), unit); }
  catch(_){ return ""; }
}
export function initial(name){ return String(name || "?").trim().slice(0, 1).toUpperCase() || "?"; }
export function avatar(url, name, big){
  if(url){
    const i = document.createElement("img");
    i.className = "hb-yt-av" + (big ? " lg" : ""); i.alt = ""; i.loading = "lazy"; i.referrerPolicy = "no-referrer";
    i.src = url;
    return i;
  }
  return el("span", "hb-yt-av" + (big ? " lg" : ""), initial(name));
}
export function statsLine(m, ctx){
  const bits = [];
  if(m.subscribers) bits.push(tt("ch_subs", {n: fmtNum(m.subscribers, ctx)}, "{n} suscriptores"));
  if(m.videos) bits.push(tt("ch_videos", {n: fmtNum(m.videos, ctx)}, "{n} vídeos"));
  return bits.join(" · ");
}

// One action that re-reads the card afterwards: the loader goes up BEFORE the request and comes down when
// the answer is back, whatever it says — the store save that follows repaints the content itself.
export async function chAct(root, ctx, name, payload, busy){
  if(!ctx || !ctx.action) return null;
  Y.chBusy = busy || "";
  if(busy) repaintSubs(root, ctx);
  let r = null;
  try{ r = await ctx.action(name, Object.assign({hl: hl(ctx)}, payload || {})); }catch(_){ r = null; }
  Y.chBusy = "";
  repaintSubs(root, ctx);
  return r;
}
export function repaintSubs(root, ctx){
  const E = root._hbYtEls || {};
  if(E.subsBox) renderSubs(E.subsBox, root, root._hbYtData || {}, ctx);
}

// The «Siguiendo / Seguir» pill — the watch page's own (`hb-yt-follow`, `.on` = he follows). Unfollowing leaves a
// line with «Deshacer» for a few seconds: the row is gone at once, and one tap brings it back.
function followPill(root, ctx, name, id, on){
  const b = el("button", "hb-yt-follow" + (on ? " on" : ""), on ? tt("following", null, "Siguiendo") : tt("follow", null, "Seguir"));
  b.type = "button";
  b.addEventListener("click", (e) => {
    e.stopPropagation();
    if(!ctx || !ctx.action) return;
    if(!on){ ctx.action("follow_channel", {channel: name, channel_id: id || ""}); return; }
    ctx.action("unfollow_channel", id ? {channel: name, channel_id: id} : {channel: name});
    Y.chUndo = {name, id: id || "", until: Date.now() + 8000};
    repaintSubs(root, ctx);
    setTimeout(() => repaintSubs(root, ctx), 8100);
  });
  return b;
}

function undoLine(box, root, ctx){
  const u = Y.chUndo;
  if(!u || Date.now() > u.until){ Y.chUndo = null; return; }
  const line = el("div", "hb-yt-undo");
  line.appendChild(el("span", "", tt("unfollowed", {name: u.name}, "Has dejado de seguir {name}")));
  const b = el("button", "hb-yt-undob", tt("undo", null, "Deshacer"));
  b.type = "button";
  b.addEventListener("click", () => {
    Y.chUndo = null;
    if(ctx && ctx.action) ctx.action("follow_channel", {channel: u.name, channel_id: u.id});
    repaintSubs(root, ctx);
  });
  line.appendChild(b);
  box.appendChild(line);
}

// The Canales icon: on a channel's page, it closes it and the index shows at once (the stored page is ignored
// until the store says it closed, or another channel opens).
function armIndex(root, ctx){
  onDestTap(root, "subs", () => {
    const pg = (root._hbYtData || {}).channel_page || {};
    if(!pg.id) return;
    Y.chHidden = pg.id + ":" + (pg.rev || 0);
    repaintSubs(root, ctx);
    chAct(root, ctx, "close_channel", {}, "");
  });
}
const openCh = (root, ctx, c) => {
  Y.chHidden = "";
  chAct(root, ctx, "open_channel", c.id ? {channel: c.name, channel_id: c.id} : {channel: c.name}, "refresh");
};

export function renderSubs(box, root, data, ctx){
  if(unchanged(box, data, [data.channel_cards || data.channels, data.channel_page, Y.chBusy, Y.chHidden,
      Y.chUndo && Y.chUndo.until > Date.now() ? Y.chUndo : null])) return;
  box.textContent = "";
  armIndex(root, ctx);
  const pg = data.channel_page || {};
  if(!pg.id) Y.chHidden = "";
  if(pg.id && pg.id + ":" + (pg.rev || 0) !== Y.chHidden){ renderChannelPage(box, root, pg, data, ctx); return; }
  Y.chEntered = "";                                   // he left the page: walking in again refreshes it again
  // `channel_cards` is view_data's enriched view; a snapshot without it (an older engine) still has the names.
  const cards = Array.isArray(data.channel_cards) ? data.channel_cards
    : (Array.isArray(data.channels) ? data.channels : []).filter((c) => c && c.name)
        .map((c) => ({name: String(c.name), tried: true}));
  const head = el("div", "hb-yt-sechead");
  head.title = tt("subs_ours", null, "Las acciones de seguimiento solo afectan a Zaelar");
  head.appendChild(el("span", "hb-yt-sect", tt("subs_yours_n", {n: cards.length}, "Tus suscripciones · {n}")));
  const rf = iconBtn("hb-yt-chrefresh", I.REFRESH_ICON, tt("ch_sync", null, "Actualizar los datos de los canales"),
                     () => { Y.chSyncAsked = Date.now(); if(ctx && ctx.action) ctx.action("sync_channels", {hl: hl(ctx), force: true}); });
  head.appendChild(rf);
  box.appendChild(head);
  undoLine(box, root, ctx);
  if(!cards.length){
    // V2-885 — the sentence AND the two ways in: connect the account, or find a channel by searching.
    box.appendChild(emptyState(tt("subs_none", null,
      "No sigues a nadie todavía. Con un vídeo puesto, di «sigue a este canal» y guardo al autor — sin tocar ninguna cuenta."), [
      {id: "connect", label: tt("connect_account", null, "Conectar la cuenta"),
       run: () => { const p = root.querySelector(".hb-yt-plug"); if(p) p.click(); }},
      {id: "search", label: tt("search_channels", null, "Buscar canales"),
       run: () => { if(root._hbYtFocusSearch) root._hbYtFocusSearch(); }}]));
    return;
  }
  // Card facts are fetched once, lazily, for the channels that do not have them yet (bounded server-side).
  if(cards.some((c) => !c.tried && (!c.resolved || !c.videos)) && ctx && ctx.action && Date.now() - Y.chSyncAsked > 60000){
    Y.chSyncAsked = Date.now();
    try{ ctx.action("sync_channels", {hl: hl(ctx)}); }catch(_){}
  }
  const list = el("div", "hb-yt-chrows");
  cards.forEach((c) => {
    const row = el("div", "hb-yt-crow");
    row.tabIndex = 0;
    row.setAttribute("role", "button");
    row.title = tt("open_channel", {name: c.name}, "Abrir el canal {name}");
    const info = el("div", "hb-yt-chinfo");
    info.appendChild(el("div", "hb-yt-chname", c.name));
    const st = statsLine(c, ctx);
    info.appendChild(el("div", "hb-yt-chstats",
      c.account ? ["YouTube", st].filter(Boolean).join(" · ") : st || (c.tried ? tt("ch_no_facts", null, "Sin datos del canal") : tt("ch_loading", null, "Buscando datos del canal…"))));
    row.append(avatar(c.avatar, c.name), info, followPill(root, ctx, c.name, c.id, true));
    row.addEventListener("click", () => openCh(root, ctx, c));
    row.addEventListener("keydown", (e) => { if(e.target === row && (e.key === "Enter" || e.key === " ")){ e.preventDefault(); openCh(root, ctx, c); } });
    list.appendChild(row);
  });
  box.appendChild(list);
}

export function sectionLabel(t){
  switch(t){
    case "videos":    return tt("ch_tab_videos", null, "Vídeos");
    case "streams":   return tt("ch_tab_live", null, "Directos");
    case "shorts":    return tt("ch_tab_shorts", null, "Shorts");
    case "playlists": return tt("ch_tab_playlists", null, "Listas");
    default:          return t;
  }
}

// The status under the head: the loader while we look for what is new, then «N nuevos · when» and ↻.
function statusLine(root, pg, ctx){
  const status = el("div", "hb-yt-chstatus");
  if(Y.chBusy === "refresh"){
    status.append(el("span", "hb-yt-spin"), el("span", "", tt("ch_refreshing", null, "Buscando últimos vídeos del canal…")));
  } else if(pg.refreshed_at){
    const n = (pg.new_ids || []).length;
    status.appendChild(el("span", "", n ? tt("ch_new_n", {n}, "{n} nuevos") + " · " + relAge(pg.refreshed_at, ctx)
                                        : tt("ch_updated", {when: relAge(pg.refreshed_at, ctx)}, "Actualizado {when}")));
    status.appendChild(iconBtn("hb-yt-sbtn", I.REFRESH_ICON, tt("ch_refresh", null, "Buscar vídeos nuevos"),
                               () => chAct(root, ctx, "refresh_channel", {}, "refresh")));
  }
  return status;
}

// One video of the grid: the picture (tap = play; only its duration and freshness on it — no button over a
// picture), then the title on two lines and its age, with ONE «Guardar en…» at the text's end.
function tile(root, ctx, it, shorts){
  const t = el("div", "hb-yt-tile");
  t.tabIndex = 0;
  t.setAttribute("role", "button");
  const th = el("div", "hb-yt-thumb");
  const img = document.createElement("img");
  img.loading = "lazy"; img.alt = "";
  const url = it.kind === "playlist" ? (it.thumb || "")
    : thumbUrl(it.id, shorts);
  if(url) img.src = url;
  th.appendChild(img);
  const age = it.ts ? Date.now() / 1000 - Number(it.ts) : Infinity;
  if(it.live) th.appendChild(el("span", "hb-yt-flag live", tt("flag_live", null, "EN DIRECTO")));
  else if(age < DAY) th.appendChild(el("span", "hb-yt-flag d1", tt("flag_24h", null, "24 h")));
  else if(age < 3 * DAY) th.appendChild(el("span", "hb-yt-flag d3", tt("flag_72h", null, "72 h")));
  if(it.duration) th.appendChild(el("span", "hb-yt-dur", it.duration));
  if(it.kind === "playlist" && it.count) th.appendChild(el("span", "hb-yt-dur", tt("n_videos", {n: it.count}, "{n} vídeos")));
  const meta = el("div", "hb-yt-gmeta");
  const tx = el("div", "hb-yt-gtx");
  tx.appendChild(el("div", "hb-yt-tilet", it.title || "—"));
  if(it.ts) tx.appendChild(el("div", "hb-yt-tilem", relAge(it.ts, ctx)));
  meta.appendChild(tx);
  if(it.kind !== "playlist") meta.appendChild(saveBtn(it.id, "hb-yt-gsave"));
  t.append(th, meta);
  const playTile = () => {
    if(it.kind === "playlist"){ chAct(root, ctx, "channel_playlist", {playlist: it.id, title: it.title}, "tab"); return; }
    if(ctx && ctx.action) ctx.action("load", {videoId: it.id, title: it.title || ""});
    if(root._hbYtSelectTab) root._hbYtSelectTab("player");
  };
  t.addEventListener("click", playTile);
  t.addEventListener("keydown", (e) => { if(e.key === "Enter" && e.target === t){ e.preventDefault(); playTile(); } });
  return t;
}

// A channel's playlist: the list page, read-only — its rows play, and each can be saved to one of HIS lists.
function channelPlaylist(box, root, pg, ctx){
  const m = pg.meta || {};
  listPage(box, root, ctx, {
    back: {label: (m.title || pg.name || tt("tab_subs_short", null, "Canales")),
           run: () => chAct(root, ctx, "channel_playlist", {playlist: ""}, "")},
    title: pg.playlist.title || pg.name, sub: m.title || pg.name, mine: false,
    rows: (Array.isArray(pg.items) ? pg.items : []).filter((it) => it.kind !== "playlist")
      .map((it) => ({videoId: it.id, title: it.title, channel: m.title || pg.name, duration: it.duration})),
    loading: Y.chBusy === "tab" || !pg.loaded,
    onRow: (r) => { if(ctx && ctx.action) ctx.action("load", {videoId: r.videoId, title: r.title || ""});
                    if(root._hbYtSelectTab) root._hbYtSelectTab("player"); }});
}

export function renderChannelPage(box, root, pg, data, ctx){
  // Walking in = ONE refresh for what is new, with its loader up («Buscando últimos vídeos del canal»).
  // Keyed on the channel id, so a click, a voice «ábreme el canal de X» and a reload all get exactly one.
  if(Y.chEntered !== pg.id && !Y.chBusy){
    Y.chEntered = pg.id;
    setTimeout(() => chAct(root, ctx, "refresh_channel", {}, "refresh"), 0);
    Y.chBusy = "refresh";
  }
  if(pg.playlist){ channelPlaylist(box, root, pg, ctx); return; }
  const m = pg.meta || {};
  const wrap = el("div", "hb-yt-chpage");
  const back = iconBtn("hb-yt-crumb", I.CHEVRON_LEFT_ICON, tt("tab_subs_short", null, "Canales"), () => chAct(root, ctx, "close_channel", {}, ""));
  back.appendChild(el("span", "", tt("tab_subs_short", null, "Canales")));
  wrap.appendChild(back);
  const head = el("div", "hb-yt-chhead");
  const info = el("div", "hb-yt-chinfo");
  info.appendChild(el("div", "hb-yt-chname", m.title || pg.name));
  const sub = statsLine(m, ctx) || m.handle || "";
  if(sub) info.appendChild(el("div", "hb-yt-chhandle", sub));
  const cards = Array.isArray(data.channel_cards) ? data.channel_cards : [];
  const followed = cards.some((c) => c.id ? c.id === pg.id : c.name === pg.name);
  head.append(avatar(m.avatar, pg.name || m.title), info, followPill(root, ctx, pg.name || m.title, pg.id, followed));
  wrap.append(head, statusLine(root, pg, ctx));
  const tabs = el("div", "hb-yt-subtabs");
  (pg.tabs || []).forEach((t) => {
    const b = el("button", "hb-yt-subtab" + (t === pg.tab ? " on" : ""), sectionLabel(t));
    b.type = "button"; b.dataset.section = t;
    b.addEventListener("click", () => { if(t !== pg.tab) chAct(root, ctx, "channel_tab", {tab: t}, "tab"); });
    tabs.appendChild(b);
  });
  wrap.appendChild(tabs);
  const items = Array.isArray(pg.items) ? pg.items : [];
  if(Y.chBusy === "tab" || (!items.length && (Y.chBusy === "refresh" || !pg.loaded))){
    const msg = el("div", "hb-yt-chmsg");
    msg.append(el("span", "hb-yt-spin"), el("span", "", Y.chBusy === "refresh" ? tt("ch_refreshing", null, "Buscando últimos vídeos del canal…")
                                                                               : tt("ch_loading_more", null, "cargando…")));
    wrap.appendChild(msg);
  } else if(!items.length){
    wrap.appendChild(el("div", "hb-yt-chmsg", tt("ch_empty", null, "El canal no tiene nada en esta sección.")));
  } else {
    const shorts = pg.tab === "shorts";
    const grid = el("div", "hb-yt-vgrid" + (shorts ? " shorts" : ""));
    items.forEach((it) => grid.appendChild(tile(root, ctx, it, shorts)));
    wrap.appendChild(grid);
    if(pg.has_more){
      const more = el("button", "hb-btn hb-btn--sm hb-btn--secondary hb-yt-more", Y.chBusy === "more"
        ? tt("ch_loading_more", null, "cargando…") : tt("ch_more", null, "Cargar más"));
      more.type = "button"; more.disabled = Y.chBusy === "more";
      more.addEventListener("click", () => chAct(root, ctx, "channel_more", {}, "more"));
      wrap.appendChild(more);
    }
  }
  box.appendChild(wrap);
}
