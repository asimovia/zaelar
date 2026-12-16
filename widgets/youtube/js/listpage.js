// youtube widget — LISTAS: the index of his lists and ONE list's page (V2-952 final design, 2026-12-10). A list is a
// collection, never the queue: its page shows its videos, and only «Reproducir» / «Aleatorio» hand them to the queue.
// The face stays `listas` (the voice's `show_tab`, `open_list` → goto «listas»): the page is what that face shows while
// the store has a list open (`list_open`), as a channel's page is what «subs» shows. His own list («mía») is edited
// here — its name inline, its rows dragged by the grip or removed; an imported list is read-only and each row can only
// be saved to one of his. The same page draws a channel's playlist, read-only (channel.js).
import { Y } from "./state.js";
import { unchanged } from "./watched.js";
import { el, emptyState, iconBtn, svgEl, tt } from "./shared.js";
import { mediaRow, dragRows } from "./row.js";
import { ago } from "./watched.js";
import * as I from "/frontend/app/lib/icons.js";

const call = (ctx, n, p) => (ctx && ctx.action ? ctx.action(n, p || {}) : null);
const toPlayer = (root) => { if(root._hbYtSelectTab) root._hbYtSelectTab("player"); };
const originLabel = (o) => o === "imported" ? tt("origin_imported", null, "importada")
  : o === "channel" ? tt("origin_channel", null, "de un canal") : tt("origin_mine", null, "mía");
const nVideos = (n) => tt("n_videos", {n}, "{n} vídeos");

// A destination icon tapped while its face shows a page: the caller goes back to the index (the top tabs are the way
// up). Armed once per bar button — the bar is rebuilt with the card, and its new buttons are armed again.
export function onDestTap(root, tid, fn){
  const b = root._hbYtTabBtns && root._hbYtTabBtns[tid];
  if(!b || b._hbYtUp) return;
  b._hbYtUp = true;
  b.addEventListener("click", fn);
}

// «Guardar en…» as a row's one action: it says which video, as the card's event (sheet.js listens).
function saveAct(vid){
  return {icon: I.LIST_ADD_ICON, label: tt("save_to", null, "Guardar en…"), cls: "hb-yt-lsave",
          run: (b) => b.dispatchEvent(new CustomEvent("hb-yt-saveto", {bubbles: true, detail: {videoId: vid}}))};
}

// A button that asks for a second tap within 4 s before it acts (a list cannot be undeleted).
function twoTap(cls, label, again, run){
  const b = iconBtn(cls, I.TRASH_ICON, label, () => {
    if(b.dataset.armed) return run();
    b.dataset.armed = "1"; b.title = again; b.setAttribute("aria-label", again);
    setTimeout(() => { delete b.dataset.armed; b.title = label; b.setAttribute("aria-label", label); }, 4000);
  });
  return b;
}

function pill(cls, icon, label, run){
  const b = el("button", "hb-yt-lpill " + cls);
  b.type = "button";
  b.append(svgEl(icon), el("span", "", label));
  b.addEventListener("click", run);
  return b;
}

// An inline name field: Enter (or leaving it with a change) sends `done(name)`; Escape gives up.
function nameField(cls, value, label, done, cancel){
  const inp = el("input", "hb-yt-lname " + cls);
  inp.value = value || ""; inp.setAttribute("aria-label", label); inp.maxLength = 80;
  let over = false;
  const finish = (ok) => { if(over) return; over = true; const v = inp.value.trim(); if(ok && v) done(v); else cancel(); };
  inp.addEventListener("keydown", (e) => {
    if(e.key === "Enter"){ e.preventDefault(); finish(true); }
    if(e.key === "Escape"){ e.preventDefault(); e.stopPropagation(); finish(false); }
  });
  inp.addEventListener("blur", () => finish(inp.value.trim() !== (value || "")));
  return inp;
}

// THE PAGE — `m` = {back: {label, run}, title, sub, mine, rows: [{videoId, title, channel, duration}], loading?,
// onRow(row), onRename?(name), onPlay?(shuffle), onDelete?(), onMove?(from, to) 1-based, onRemove?(row)}.
export function listPage(box, root, ctx, m){
  const wrap = el("div", "hb-yt-lpage");
  const back = iconBtn("hb-yt-crumb", I.CHEVRON_LEFT_ICON, m.back.label, m.back.run);
  back.appendChild(el("span", "", m.back.label));
  const head = el("div", "hb-yt-lhead");
  if(m.mine && m.onRename && Y.lsRename){
    head.appendChild(nameField("title", m.title, tt("rename_list", null, "Cambiar el nombre"),
      (v) => { Y.lsRename = false; m.onRename(v); }, () => { Y.lsRename = false; repaintLists(root, ctx); }));
  } else {
    const t = el(m.mine && m.onRename ? "button" : "div", "hb-yt-ltitle", m.title || "—");
    if(m.mine && m.onRename){
      t.type = "button"; t.title = tt("rename_list", null, "Cambiar el nombre");
      t.appendChild(svgEl(I.EDIT_ICON));
      t.addEventListener("click", () => { Y.lsRename = true; repaintLists(root, ctx); const f = box.querySelector(".hb-yt-lname"); if(f){ f.focus(); f.select(); } });
    }
    head.appendChild(t);
  }
  head.appendChild(el("div", "hb-yt-lsub", m.sub || ""));
  wrap.append(back, head);
  if(m.onPlay){
    const btns = el("div", "hb-yt-lbtns");
    btns.append(pill("primary", I.PLAY_ICON, tt("play", null, "Reproducir"), () => m.onPlay(false)),
                pill("ghost", I.SHUFFLE_ICON, tt("shuffle", null, "Aleatorio"), () => m.onPlay(true)));
    if(m.onDelete) btns.appendChild(twoTap("hb-yt-ldel", tt("delete_list", null, "Borrar la lista"),
                                           tt("delete_list_again", null, "Toca otra vez para borrarla"), m.onDelete));
    wrap.appendChild(btns);
  }
  const list = el("div", "hb-yt-lrows");
  m.rows.forEach((r) => list.appendChild(mediaRow(r, {play: () => m.onRow(r), grip: !!(m.mine && m.onMove),
    act: m.mine && m.onRemove ? {icon: I.TRASH_ICON, label: tt("remove_from_list", null, "Quitar de la lista"), cls: "hb-yt-lrm",
                                 run: () => m.onRemove(r)} : saveAct(r.videoId)})));
  if(m.mine && m.onMove) dragRows(list, (from, to) => m.onMove(from + 1, to + 1));
  wrap.appendChild(list);
  if(!m.rows.length) wrap.appendChild(m.loading ? el("div", "hb-yt-chmsg", tt("ch_loading_more", null, "cargando…"))
    : el("div", "hb-yt-note", tt("list_empty", null, "Esta lista está vacía: guarda vídeos en ella con «Guardar en…».")));
  box.appendChild(wrap);
}

// The «＋ Nueva lista» row: a dashed button that becomes the name field in place; an empty list is allowed.
function newRow(box, root, ctx){
  if(Y.lsNew){
    box.appendChild(nameField("new", "", tt("new_list_name_label", null, "Nombre de la lista"),
      (v) => { Y.lsNew = false; call(ctx, "create_list", {name: v}); repaintLists(root, ctx); },
      () => { Y.lsNew = false; repaintLists(root, ctx); }));
    return;
  }
  const b = el("button", "hb-yt-lnew");
  b.type = "button";
  b.append(svgEl(I.PLUS_ICON), el("span", "", tt("new_list_btn", null, "Nueva lista")));
  b.addEventListener("click", () => { Y.lsNew = true; repaintLists(root, ctx); const f = box.querySelector(".hb-yt-lname"); if(f) f.focus(); });
  box.appendChild(b);
}

function indexRow(root, ctx, L){
  const row = el("div", "hb-yt-crow hb-yt-lrow");
  row.tabIndex = 0; row.setAttribute("role", "button");
  const mos = el("span", "hb-yt-mos");
  if(L.thumb){ const img = document.createElement("img"); img.loading = "lazy"; img.alt = ""; img.src = L.thumb; mos.appendChild(img); }
  mos.appendChild(el("span", "hb-yt-moscount", String(L.count || 0)));
  const info = el("div", "hb-yt-chinfo");
  info.append(el("div", "hb-yt-chname", L.name || "—"), el("div", "hb-yt-chstats", nVideos(L.count || 0) + " · " + originLabel(L.origin)));
  row.append(mos, info);
  const openList = () => { Y.lsHidden = ""; call(ctx, "open_list", {list: L.id}); };
  row.addEventListener("click", openList);
  row.addEventListener("keydown", (e) => { if(e.key === "Enter" || e.key === " "){ e.preventDefault(); openList(); } });
  return row;
}

function openPage(box, root, ctx, L){
  const mine = (L.origin || "mine") === "mine";
  const items = (Array.isArray(L.items) ? L.items : []).filter((it) => it && it.videoId);
  const sub = [nVideos(items.length), originLabel(L.origin)];
  if(L.updated) sub.push(tt("list_updated", {when: ago(L.updated)}, "actualizada {when}"));
  const id = L.id;
  listPage(box, root, ctx, {
    back: {label: tt("tab_lists", null, "Listas"), run: () => { Y.lsHidden = id; repaintLists(root, ctx); call(ctx, "close_list", {}); }},
    title: L.name, sub: sub.join(" · "), mine, rows: items,
    onRow: (r) => { call(ctx, "load", {videoId: r.videoId, title: r.title || ""}); toPlayer(root); },
    onPlay: items.length ? (shuffle) => { call(ctx, "play_list", shuffle ? {list: id, shuffle: true} : {list: id}); toPlayer(root); } : null,
    onDelete: () => call(ctx, "delete_list", {list: id}),
    onRename: mine ? (name) => call(ctx, "rename_list", {list: id, name}) : null,
    onMove: mine ? (from, to) => call(ctx, "move_in_list", {list: id, videoId: (items[from - 1] || {}).videoId, to}) : null,
    onRemove: mine ? (r) => call(ctx, "remove_from_list", {list: id, videoId: r.videoId}) : null});
}

export function repaintLists(root, ctx){
  const E = root._hbYtEls || {};
  if(E.listsBox) paintListsFace(root, E, root._hbYtData || {}, ctx, true);
}

// The Listas face: the open list's page, else the index. A repaint never eats what he is typing in its field.
export function paintListsFace(root, E, data, ctx, force){
  const box = E.listsBox;
  if(!box) return;
  const a = document.activeElement;
  if(!force && a && a.tagName === "INPUT" && box.contains(a)) return;
  if(force) box._sig = null;
  if(unchanged(box, data, [data.list_open, data.lists_index, Y.lsHidden, Y.lsNew, Y.lsRename])) return;
  box.textContent = "";
  onDestTap(root, "listas", () => {
    const L = (root._hbYtData || {}).list_open || {};
    if(!L.id) return;
    Y.lsHidden = L.id; Y.lsRename = false;
    repaintLists(root, ctx);
    call(ctx, "close_list", {});
  });
  const L = data.list_open || {};
  if(!L.id) Y.lsHidden = "";
  if(L.id && L.id !== Y.lsHidden) return openPage(box, root, ctx, L);
  Y.lsRename = false;
  const idx = Array.isArray(data.lists_index) ? data.lists_index : [];
  newRow(box, root, ctx);
  if(!idx.length && !Y.lsNew){
    box.appendChild(emptyState(tt("lists_none", null, "No hay listas."), [
      {id: "search", label: tt("search_open", null, "Buscar vídeos"), run: () => { if(root._hbYtFocusSearch) root._hbYtFocusSearch(); }}]));
    return;
  }
  const rows = el("div", "hb-yt-chrows");
  idx.forEach((x) => rows.appendChild(indexRow(root, ctx, x)));
  box.appendChild(rows);
}
