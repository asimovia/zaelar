// youtube widget — THE CALM FEED (V2-952): Inicio = the uploads of the channels he follows, newest first, cut into days;
// Para ti = the same from the channels his channels feature; Historial = what he played, by day. No algorithm: the
// order is the upload time (the play time for the history) and nothing else. Every list wears what he watched
// (watched.js) and obeys the hide-watched preference; the rows are painted a page at a time as he scrolls.
//
// The rows come from the store (`feed`, `related_feed`, `history`), which `refresh_feed` keeps fresh in bounded steps
// the card asks for itself while the store says `feed_stale` — he never has to ask for the feed.
import { Y } from "./state.js";
import { el, emptyState, iconBtn, tt } from "./shared.js";
import { avatar, chAct, fmtNum } from "./channel.js";
import { feedItem, itemSheet, skeleton } from "./feed.js";
import { ago, byDay, hidesWatched, isWatched, shownRows, stamp, watchOf } from "./watched.js";
import * as I from "/frontend/app/lib/icons.js";

const PAGE = 30;
const act = (ctx, n, p) => (ctx && ctx.action ? ctx.action(n, p || {}) : null);
const go = (root, tab) => { if(root._hbYtSelectTab) root._hbYtSelectTab(tab); };

// The card keeps its own feed fresh: one bounded step after another while the store answers `pending`.
export function driveRefresh(data, ctx, force){
  if(Y.feedBusy || !ctx || !ctx.action) return;
  if(!force && (!data.feed_stale || Date.now() - Y.feedAsked < 60000)) return;
  if(!(data.channels || []).length && !(data.account_channels || []).length) return;
  Y.feedBusy = true; Y.feedAsked = Date.now();
  if(Y.repaintHome) Y.repaintHome();
  let n = 0;
  const step = async () => {
    let r = null;
    try{ r = await ctx.action("refresh_feed", force && !n ? {force: true} : {}); }catch(_){ r = null; }
    n++;
    if(r && r.pending > 0 && n < 12) return step();
    Y.feedBusy = false;
    if(Y.repaintHome) Y.repaintHome();
  };
  step();
}

// The line over every list: the hide-watched switch, when the list was last read, and ↻.
function toolbar(root, data, ctx, withStatus){
  const bar = el("div", "hb-yt-ftools");
  const on = hidesWatched(data);
  const sw = el("button", "hb-yt-switch" + (on ? " on" : ""));
  sw.type = "button";
  sw.setAttribute("role", "switch");
  sw.setAttribute("aria-checked", on ? "true" : "false");
  sw.append(el("span", "hb-yt-swtrack"), el("span", "hb-yt-swlabel", tt("hide_watched", null, "Ocultar vistos")));
  sw.addEventListener("click", () => act(ctx, "set_preference", {key: "hide_watched", value: on ? "off" : "on"}));
  bar.appendChild(sw);
  if(withStatus){
    const st = el("span", "hb-yt-fstatus", Y.feedBusy ? tt("feed_loading", null, "Buscando vídeos nuevos…")
      : data.feed_at ? ago(data.feed_at) : "");
    if(Y.feedBusy) st.classList.add("busy");
    else if(data.feed_at) st.title = tt("feed_updated", {when: ago(data.feed_at)}, "Actualizado {when}");
    bar.appendChild(st);
    const rf = iconBtn("hb-yt-frefresh", I.REFRESH_ICON, tt("refresh_hint", null, "Traer los vídeos recientes de tus suscripciones"),
                       () => driveRefresh(data, ctx, true));
    rf.disabled = !!Y.feedBusy;
    bar.appendChild(rf);
  }
  return bar;
}

function faces(data){
  const m = {};
  [].concat(data.feed_channels || [], data.related_channels || [], data.channel_cards || [])
    .forEach((c) => { if(c && c.id && !m[c.id]) m[c.id] = c; if(c && c.name && !m["n:" + c.name]) m["n:" + c.name] = c; });
  return m;
}

// The rows of one list cut into days, a page at a time; the sentinel at the foot paints the next page.
function dayFeed(home, root, data, ctx, rows, o){
  const F = faces(data);
  const shown = rows.slice(0, Y.feedN[o.id] || PAGE);
  const wide = root.clientWidth >= 600;
  byDay(shown, o.key, wide).forEach((g) => {
    const sec = el("section", "hb-yt-day");
    sec.appendChild(el("h3", "hb-yt-dayh", g.label));
    const list = el("div", "hb-yt-feed hb-yt-dgrid");
    g.rows.forEach((it) => {
      const w = watchOf(data, it.videoId);
      const play = () => { act(ctx, "load", {videoId: it.videoId, title: it.title || ""}); go(root, "player"); };
      const queue = () => act(ctx, "add", {url: "https://www.youtube.com/watch?v=" + encodeURIComponent(it.videoId || "")});
      const sheet = itemSheet(root, data, ctx, it, play, queue);
      sheet.splice(2, 0, {id: "watched", label: isWatched(w) ? tt("mark_unwatched", null, "Marcar como no visto") : tt("mark_watched", null, "Marcar como visto"),
                          run: () => act(ctx, "mark_watched", {videoId: it.videoId, on: !isWatched(w)})});
      const c = F[it.channel_id] || F["n:" + (it.channel || "")] || {};   // a history row knows the channel by name
      // the time first: in a chronological feed it is the fact that matters most, then the views
      const meta = [it.channel, stamp(it[o.key], wide),
                    it.views ? tt("n_views", {n: fmtNum(it.views, ctx)}, "{n} visualizaciones") : ""].filter(Boolean).join(" · ");
      list.appendChild(feedItem(root, it, 0, {play, sheet, w, meta, face: avatar(c.avatar, it.channel || c.name || "")}));
    });
    sec.appendChild(list);
    home.appendChild(sec);
  });
  if(rows.length > shown.length){
    const more = el("div", "hb-yt-fmore");
    more.appendChild(skeleton(1));
    home.appendChild(more);
    const grow = () => { Y.feedN[o.id] = shown.length + PAGE; if(Y.repaintHome) Y.repaintHome(); };
    try{ const io = new IntersectionObserver((es) => { if(es.some((e) => e.isIntersecting)){ io.disconnect(); grow(); } }); io.observe(more); }
    catch(_){ more.addEventListener("click", grow); }
  }
}

// Nothing left once the watched are hidden: he is up to date, and one tap shows them again.
function upToDate(home, ctx){
  home.appendChild(emptyState(tt("all_watched", null, "Estás al día: ya has visto todo lo nuevo."), [
    {id: "show_watched", label: tt("show_watched", null, "Mostrar vistos"),
     run: () => act(ctx, "set_preference", {key: "hide_watched", value: "off"})}]));
}

// INICIO — his channels as faces (a tap keeps the feed to that channel), the toolbar, the days.
export function paintSubsFeed(home, root, data, ctx){
  driveRefresh(data, ctx, false);
  const chans = Array.isArray(data.feed_channels) ? data.feed_channels : [];
  if(!chans.length && !(data.channels || []).length){
    home.appendChild(emptyState(tt("feed_empty", null, "Sigue canales y aquí tendrás sus vídeos nuevos, del más reciente al más antiguo."), [
      {id: "search", label: tt("search_open", null, "Buscar vídeos"), run: () => { if(root._hbYtFocusSearch) root._hbYtFocusSearch(); }},
      {id: "connect", label: tt("connect_account", null, "Conectar la cuenta"), run: () => { const p = root.querySelector(".hb-yt-plug"); if(p) p.click(); }}]));
    return;
  }
  const only = chans.some((c) => c.id === data.feed_channel) ? data.feed_channel : "";   // the store's (`filter_feed`)
  const strip = el("div", "hb-yt-chstrip");
  strip.dataset.hpan = "";
  const pick = (id) => { Y.feedN.inicio = PAGE; act(ctx, "filter_feed", {channel_id: id}); };
  const all = el("button", "hb-yt-chall" + (only ? "" : " on"), tt("all", null, "Todos"));
  all.type = "button"; all.addEventListener("click", () => pick(""));
  strip.appendChild(all);
  chans.forEach((c) => {
    const b = el("button", "hb-yt-chpick" + (only === c.id ? " on" : ""));
    b.type = "button"; b.title = c.name;
    b.append(avatar(c.avatar, c.name, true), el("span", "hb-yt-chpname", c.name));
    b.addEventListener("click", () => pick(only === c.id ? "" : c.id));
    strip.appendChild(b);
  });
  home.appendChild(strip);
  if(only){
    const c = chans.find((x) => x.id === only) || {};
    const h = el("div", "hb-yt-chfocus");
    h.appendChild(el("span", "hb-yt-chfname", c.name || ""));
    const open = el("button", "hb-yt-seeall", tt("see_channel", null, "Ver canal"));
    open.type = "button";
    open.addEventListener("click", () => { go(root, "subs"); chAct(root, ctx, "open_channel", {channel: c.name}, "refresh"); });
    h.appendChild(open);
    home.appendChild(h);
  }
  home.appendChild(toolbar(root, data, ctx, true));
  const rows = (Array.isArray(data.feed) ? data.feed : []).filter((r) => !only || r.channel_id === only);
  const show = shownRows(data, rows);
  if(!rows.length){ if(Y.feedBusy || data.feed_stale) home.appendChild(skeleton(3)); else home.appendChild(el("div", "hb-yt-note", tt("feed_none", null, "Tus canales no han subido nada en las últimas semanas."))); return; }
  if(!show.length) return upToDate(home, ctx);
  dayFeed(home, root, data, ctx, show, {id: "inicio", key: "ts"});
}

// PARA TI — the channels his channels feature (follow · not interested), then their uploads by day.
export function paintForYou(home, root, data, ctx){
  driveRefresh(data, ctx, false);
  const rel = Array.isArray(data.related_channels) ? data.related_channels : [];
  if(!rel.length){
    if(Y.feedBusy) home.appendChild(skeleton(3));
    else home.appendChild(emptyState(tt("foryou_empty", null, "Cuando sigas algunos canales, aquí verás vídeos de canales parecidos."), [
      {id: "home", label: tt("tab_home", null, "Inicio"), run: () => go(root, "inicio")}]));
    return;
  }
  home.appendChild(el("h3", "hb-yt-shelft", tt("related_title", null, "Canales que quizá te gusten")));
  const strip = el("div", "hb-yt-relstrip");
  strip.dataset.hpan = "";
  rel.forEach((c) => {
    const card = el("div", "hb-yt-relcard");
    const x = iconBtn("hb-yt-reldis", I.CLOSE_ICON, tt("not_interested", null, "No me interesa"), () => act(ctx, "dismiss_related", {id: c.id}));
    card.append(x, avatar(c.avatar, c.name, true), el("div", "hb-yt-relname", c.name));
    const why = (c.by || []).slice(0, 1)[0];
    card.appendChild(el("div", "hb-yt-relwhy", why ? tt("because_follow", {name: why}, "Porque sigues a {name}")
      : (c.subscribers ? tt("ch_subs", {n: fmtNum(c.subscribers, ctx)}, "{n} suscriptores") : "")));
    const f = el("button", "hb-btn hb-btn--sm hb-btn--primary hb-yt-relfollow", tt("follow", null, "Seguir"));
    f.type = "button";
    f.addEventListener("click", () => act(ctx, "follow_channel", {channel: c.name, channel_id: c.id}));
    card.appendChild(f);
    strip.appendChild(card);
  });
  home.appendChild(strip);
  home.appendChild(toolbar(root, data, ctx, false));
  const rows = Array.isArray(data.related_feed) ? data.related_feed : [];
  const show = shownRows(data, rows);
  if(!rows.length) return home.appendChild(Y.feedBusy ? skeleton(2) : el("div", "hb-yt-note", tt("foryou_none", null, "Estos canales no han subido nada en las últimas semanas.")));
  if(!show.length) return upToDate(home, ctx);
  dayFeed(home, root, data, ctx, show, {id: "parati", key: "ts"});
}

// HISTORIAL — what he played, by the day he played it, with how far he got.
export function paintHistory(home, root, data, ctx){
  const rows = (Array.isArray(data.history) ? data.history : []).filter((h) => h && h.videoId);
  if(!rows.length){
    home.appendChild(emptyState(tt("history_empty", null, "Aquí aparecerán los vídeos que veas."), [
      {id: "home", label: tt("tab_home", null, "Inicio"), run: () => go(root, "inicio")}]));
    return;
  }
  // Nearly everything here is watched: the hide-watched preference is not applied, and so not offered, on this face.
  // What it offers is «clear history», which cannot be undone: the first tap only asks for a second one (4 s).
  const bar = el("div", "hb-yt-ftools");
  const label = () => tt("clear_history_btn", null, "Borrar historial");
  const clr = el("button", "hb-btn hb-btn--sm hb-yt-hclear", label());
  clr.type = "button";
  clr.addEventListener("click", () => {
    if(clr.dataset.armed) return act(ctx, "clear_history", {});
    clr.dataset.armed = "1"; clr.textContent = tt("clear_history_again", null, "Toca otra vez para borrarlo");
    setTimeout(() => { delete clr.dataset.armed; clr.textContent = label(); }, 4000);
  });
  bar.appendChild(clr);
  home.appendChild(bar);
  dayFeed(home, root, data, ctx, rows, {id: "historial", key: "played_at"});
}
