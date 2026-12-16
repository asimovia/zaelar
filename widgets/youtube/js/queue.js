// youtube widget — THE QUEUE (Cola, V2-952 final design 2026-12-10): two faces under one destination, chosen by a
// segmented control at the top — «A continuación · N» (face `cola`) and «Reproducidos» (face `historial`, so `show_tab`
// and the voice still reach it by its own id). Up next: the autoplay switch and «empty the queue» (two taps), the row
// that plays pinned and tinted, then what comes after it — draggable by the grip (one `move` per drop), the picture
// plays it NOW at the head, the trash takes it out. Played: what he played, by day; a tap plays it, the icon queues it,
// «clear history» at the foot (two taps). Every row is the one row (row.js); the header never says «Lista».
import { Y } from "./state.js";
import { unchanged } from "./watched.js";
import { el, queuePayload, emptyState, svgEl, tt } from "./shared.js";
import { mediaRow, dragRows } from "./row.js";
import { byDay, stamp, watchOf } from "./watched.js";
import { QUEUE_ADD_ICON, TRASH_ICON } from "/frontend/app/lib/icons.js";

const call = (ctx, n, p) => (ctx && ctx.action ? ctx.action(n, p || {}) : null);

// A control that acts only on its second tap within 4 s (what it removes cannot be undone).
function twoTaps(btn, label, again, run){
  const say = (t) => { btn.setAttribute("aria-label", t); btn.dataset.hbTip = t; const s = btn.querySelector("span"); if(s) s.textContent = t; };
  say(label);
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    if(btn.dataset.armed){ delete btn.dataset.armed; say(label); return run(); }
    btn.dataset.armed = "1"; say(again);
    setTimeout(() => { if(btn.dataset.armed){ delete btn.dataset.armed; say(label); } }, 4000);
  });
  return btn;
}

function segmented(root, played, n){
  const seg = el("div", "hb-yt-seg");
  seg.setAttribute("role", "tablist");
  [["cola", tt("queue_up_next_n", {n}, "A continuación · {n}")], ["historial", tt("queue_played", null, "Reproducidos")]]
    .forEach(([face, label]) => {
      const on = (face === "historial") === played;
      const b = el("button", on ? "on" : "", label);
      b.type = "button"; b.dataset.face = face;
      b.setAttribute("role", "tab"); b.setAttribute("aria-selected", on ? "true" : "false");
      b.addEventListener("click", () => { if(!on && root._hbYtSelectTab) root._hbYtSelectTab(face); });
      seg.appendChild(b);
    });
  return seg;
}

function autoplaySwitch(data, ctx){
  const on = data.autoplay !== false, word = tt("autoplay", null, "Reproducción automática");
  const sw = el("button", "hb-yt-switch hb-yt-qauto" + (on ? " on" : ""));
  sw.type = "button";
  sw.setAttribute("role", "switch"); sw.setAttribute("aria-checked", on ? "true" : "false");
  sw.setAttribute("aria-label", word);
  sw.append(el("span", "hb-yt-swtrack"), el("span", "hb-yt-swlabel", tt("autoplay_short", null, "Autoplay")));
  sw.addEventListener("click", () => call(ctx, "set_preference", {key: "autoplay", value: on ? "off" : "on"}));
  return sw;
}

// Play row `qi` (0-based in the queue) NOW: it goes to the head of what comes next, then plays. No single action does
// both, so it is the queue's own `move` (only when it is not already there) and then `play_item` — both by its id.
export async function playNow(root, ctx, data, qi){
  const pos = Number(data.pos != null ? data.pos : -1), head = pos + 1;
  const videoId = ((data.list || [])[qi] || {}).videoId;
  if(qi !== head) await call(ctx, "move", {videoId, to: String(head + 1)});
  call(ctx, "play_item", {videoId});
  if(root._hbYtSelectTab) root._hbYtSelectTab("player");
}

function paintUpNext(root, box, data, ctx){
  const lst = Array.isArray(data.list) ? data.list : [];
  const pos = Number(data.pos != null ? data.pos : -1);
  const tools = el("div", "hb-yt-qtools");
  tools.appendChild(autoplaySwitch(data, ctx));
  if(lst.length){
    const clr = el("button", "hb-yt-mract hb-yt-qclear");
    clr.type = "button";
    clr.appendChild(svgEl(TRASH_ICON));
    tools.appendChild(twoTaps(clr, tt("clear_queue", null, "Vaciar la cola"), tt("clear_queue_again", null, "Toca otra vez para vaciarla"),
                              () => call(ctx, "clear_list", {})));
  }
  // The voice's display-only filter (`filter_list`): a chip says it and clears it; a filtered view is not reordered.
  const filt = String(data.list_filter || "").trim().toLowerCase();
  if(filt){
    const chip = el("button", "hb-yt-chip", tt("filter_chip", {q: filt}, "filtro: «{q}» ✕"));
    chip.type = "button"; chip.title = tt("clear_filter", null, "Quitar el filtro");
    chip.addEventListener("click", () => call(ctx, "filter_list", {q: ""}));
    tools.appendChild(chip);
  }
  box.appendChild(tools);
  if(data.adding) box.appendChild(el("div", "hb-yt-note", tt("searching_q", {q: data.adding}, "Buscando «{q}»…")));
  const cur = pos >= 0 && pos < lst.length ? lst[pos] : (data.videoId ? {videoId: data.videoId, title: data.title, channel: data.channel} : null);
  if(cur) box.appendChild(mediaRow(cur, {now: true, w: watchOf(data, cur.videoId),
    play: () => { if(root._hbYtSelectTab) root._hbYtSelectTab("player"); }}));
  const next = el("div", "hb-yt-qnext");
  lst.forEach((it, qi) => {
    if(qi <= pos || (filt && ((it.title || "") + " " + (it.channel || "")).toLowerCase().indexOf(filt) < 0)) return;
    next.appendChild(mediaRow(it, {grip: !filt, w: watchOf(data, it.videoId), play: () => playNow(root, ctx, data, qi),
      act: {icon: TRASH_ICON, label: tt("remove_from_queue", null, "Quitar de la cola"), cls: "risk",
            run: () => call(ctx, "remove", {videoId: it.videoId})}}));
  });
  // ONE `move` per drop: the dragged row's id and its destination `to`, 1-based in the queue.
  dragRows(next, (a, b) => call(ctx, "move", {videoId: (lst[pos + 1 + a] || {}).videoId, to: String(pos + 2 + b)}));
  box.appendChild(next);
  if(filt && !next.childNodes.length) box.appendChild(el("div", "hb-yt-note", tt("list_no_match", null, "Nada en la lista casa con el filtro.")));
  else if(!next.childNodes.length && !data.adding){
    box.appendChild(emptyState(tt("queue_empty", null, "La cola está vacía."), [
      {id: "search", label: tt("search_something", null, "Buscar algo"), run: () => { if(root._hbYtFocusSearch) root._hbYtFocusSearch(); }},
      {id: "paste", label: tt("paste_link", null, "Pegar un enlace"), run: () => { const i = root.querySelector(".hb-yt-addrow input"); if(i) i.focus(); }}]));
  }
}

function paintPlayed(root, box, data, ctx){
  const view = data.history_query || data.history_view?.length ? data.history_view : data.history;
  const rows = (Array.isArray(view) ? view : []).filter((h) => h && h.videoId);
  if(!rows.length){
    box.appendChild(emptyState(tt("history_empty", null, "Aquí aparecerán los vídeos que veas."), [
      {id: "home", label: tt("tab_home", null, "Inicio"), run: () => { if(root._hbYtSelectTab) root._hbYtSelectTab("inicio"); }}]));
    return;
  }
  const wide = root.clientWidth >= 600;
  byDay(rows, "played_at", wide).forEach((g) => {
    box.appendChild(el("h3", "hb-yt-dayh", g.label));
    g.rows.forEach((h) => box.appendChild(mediaRow(h, {w: watchOf(data, h.videoId),
      meta: [h.channel, stamp(h.played_at, wide)].filter(Boolean).join(" · "),
      play: () => { call(ctx, "load", {videoId: h.videoId, title: h.title || ""}); if(root._hbYtSelectTab) root._hbYtSelectTab("player"); },
      act: {icon: QUEUE_ADD_ICON, label: tt("add_to_queue", null, "Añadir a la cola"), run: () => call(ctx, "add", queuePayload(h.videoId))}})));
  });
  const clr = el("button", "hb-btn hb-btn--sm hb-yt-hclear");
  clr.type = "button";
  clr.append(svgEl(TRASH_ICON), el("span", "", ""));
  box.appendChild(twoTaps(clr, tt("clear_history_btn", null, "Borrar historial"), tt("clear_history_again", null, "Toca otra vez para borrarlo"),
                          () => call(ctx, "clear_history", {})));
}

// Per render: the face the bar's Cola stands for — up next or played, by the face on screen.
export function paintQueue(root, E, data, ctx){
  if(!E.listBox) return;
  Y.repaintQueue = () => paintQueue(root, root._hbYtEls || E, root._hbYtData || data, ctx);
  if(unchanged(E.listBox, data, [Y.tab === "historial", data.history_query, data.history_view, data.history, data.pos, data.list,
      data.title, data.channel, data.videoId, data.list_filter, data.autoplay, data.adding])) return;
  E.listBox.textContent = "";
  const played = Y.tab === "historial";
  const lst = Array.isArray(data.list) ? data.list : [];
  const pos = Number(data.pos != null ? data.pos : -1);
  E.listBox.appendChild(segmented(root, played, Math.max(0, lst.length - (pos + 1))));
  (played ? paintPlayed : paintUpNext)(root, E.listBox, data, ctx);
}
