// youtube widget — the Inicio face: EITHER a search's results OR the subscriptions feed (V2-885, V2-952 faces.js).
//
// Operator, 2026-11-11: «si estoy buscando, lo PRIMERO que se ve son los resultados… sin búsqueda, una pantalla de
// introducción como un catálogo de Netflix — lo visto hace poco, mis canales favoritos… En ningún caso tiene sentido
// buscar y que la línea siguiente sea un recuadro diciéndome qué suena ahora». What plays lives in the mini-player at
// the card's foot (mini.js), so Inicio never repeats it. Text + <img> elements only; the thumbs come from YouTube's
// public CDN, never a fetch from our JS.
import { Y } from "./state.js";
import { unchanged } from "./watched.js";
import { el, tt } from "./shared.js";
import { feedItem, skeleton } from "./feed.js";
import { paintForYou, paintSubsFeed } from "./faces.js";
import { watchOf } from "./watched.js";
import { putAway } from "./search.js";

// The search box left Inicio (2026-11-17): the bar's 🔍 is the one door (search.js). Inicio is the results or the
// catalogue, rebuilt per render, then the blocked-channels line and the connect screens (V2-597).
export function buildHome(body){
  const home = el("div", "hb-yt-home");
  const blockedLine = el("div", "hb-yt-blocked", "");
  const conn = el("div", "hb-yt-conn");
  body.append(home, blockedLine, conn);
  return {home, blockedLine, conn};
}

// The band of a search: ONE column of feed items, numbered for the voice; skeletons while the search is in flight.
function paintResults(home, root, data, ctx, res){
  if(data.adding){ home.appendChild(skeleton(4)); return; }
  const goPlayer = () => { if(root._hbYtSelectTab) root._hbYtSelectTab("player"); };
  const act = (n, p) => { if(ctx && ctx.action) ctx.action(n, p || {}); };
  const feed = el("div", "hb-yt-feed");
  res.forEach((it, i) => {
    const play = () => { act("play_result", {videoId: it.videoId}); goPlayer(); };
    feed.appendChild(feedItem(root, it, i + 1, {play, w: watchOf(data, it.videoId)}));
  });
  home.appendChild(feed);
}

export function paintHome(root, E, data, ctx){
  if(!E.home) return;
  const related = Y.tab === "parati", rows = related ? data.related_feed : data.feed;
  const hide = data.prefs?.hide_watched;
  if(unchanged(E.home, data, [related, Y.feedN, Y.feedBusy, data.feed_stale, data.feed_at, data.feed_channel,
      data.search_results, data.adding, putAway(data), data.feed_channels, data.related_channels, data.channel_cards,
      data.channels, data.platforms, rows, hide, hide && (rows || []).map(r => !!watchOf(data, r.videoId)?.w)])) return;
  E.home._observer?.disconnect();
  E.home.textContent = "";
  const res = Array.isArray(data.search_results) ? data.search_results : [];
  // A live search IS Inicio: its results come first and alone; the catalogue returns when the bar's ← clears it
  // (a search that found nothing leaves the previous band in the store, so «no results» is never a state here).
  // V2-952 — the two feed faces share this container: Inicio is the subscriptions feed (or a live search), Para ti
  // the related channels (what he played is the queue's «Reproducidos», queue.js). The repainter is kept so a page or
  // a filter repaints only this. A search put away by the bar's ← (`Y.fieldOff`) leaves the feed; 🔍 brings it back.
  Y.repaintHome = () => paintHome(root, root._hbYtEls || E, root._hbYtData || data, ctx);
  if(Y.tab === "parati") return paintForYou(E.home, root, data, ctx);
  if(!putAway(data) && (res.length || data.adding)) paintResults(E.home, root, data, ctx, res);
  else paintSubsFeed(E.home, root, data, ctx);
}
