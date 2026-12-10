// youtube widget — «GUARDAR EN…», THE ONE SHEET (V2-952 final design, 2026-12-10): where a video goes — the queue next
// or at its end, then each list of his own with a check (a tap adds or takes it out), then «＋ New list» (a name, and
// the video goes into it). It opens at the foot of the CARD over a scrim inside it — never fixed to the page, never
// above z-index 5 — from the `hb-yt-saveto` event {videoId} any button of the card dispatches (`saveBtn`, the watch
// page's action). A queue choice, a tap on the scrim or Escape closes it and gives the focus back to its opener.
// Escape is heard on the card itself, so a card that goes away leaves no listener behind.
import { el, svgEl, tt } from "./shared.js";
import * as I from "/frontend/app/lib/icons.js";

const call = (ctx, n, p) => (ctx && ctx.action ? ctx.action(n, p || {}) : null);
const mine = (data) => (Array.isArray(data.lists_index) ? data.lists_index : []).filter((L) => L && (L.origin || "mine") === "mine");
const holds = (data, id, vid) => {
  const L = (Array.isArray(data.lists) ? data.lists : []).find((x) => x && x.id === id);
  return !!(L && (L.items || []).some((it) => it && it.videoId === vid));
};

// «Next in the queue»: the queue's own `add` puts it at the end, then its `move` brings it right after the one
// playing — no single action does both. A video already queued is moved the same way.
async function addNext(ctx, data, vid){
  const r = await call(ctx, "add", {url: "https://www.youtube.com/watch?v=" + encodeURIComponent(vid)});
  const head = Number(data.pos != null ? data.pos : -1) + 2;              // 1-based slot after the current row
  if(r && r.position && Number(r.position) !== head) call(ctx, "move", {item: String(r.position), to: String(head)});
}

function opt(cls, icon, label, run){
  const b = el("button", "hb-yt-sheeti " + cls);
  b.type = "button";
  b.append(svgEl(icon), el("span", "hb-yt-sheetl", label));
  b.addEventListener("click", (e) => { e.stopPropagation(); run(b); });
  return b;
}

// The lists part, repainted when the store answers (a check he gave, a list the voice made).
function paintLists(box, root, ctx, data, vid){
  box.textContent = "";
  mine(data).forEach((L) => {
    const on = holds(data, L.id, vid);
    const b = opt("hb-yt-sheetlist", I.LIBRARY_ICON, L.name || "", () => {
      const now = b.getAttribute("aria-checked") !== "true";
      b.setAttribute("aria-checked", now ? "true" : "false");              // his tap shows at once; the store follows
      call(ctx, now ? "add_to_list" : "remove_from_list", {list: L.id, videoId: vid});
    });
    b.dataset.list = L.id;
    b.setAttribute("role", "menuitemcheckbox");
    b.setAttribute("aria-checked", on ? "true" : "false");
    b.appendChild(el("span", "hb-yt-ck"));                                // the check, drawn by CSS
    box.appendChild(b);
  });
}

function newListRow(root, ctx, vid){
  const wrap = el("div", "hb-yt-sheetnew");
  const open = opt("hb-yt-sheetadd", I.PLUS_ICON, tt("new_list_plain", null, "Nueva lista"), () => {
    open.hidden = true; form.hidden = false; inp.focus();
  });
  const form = el("form", "hb-yt-sheetform");
  form.hidden = true;
  const inp = el("input", "hb-yt-addinp");
  inp.setAttribute("aria-label", tt("new_list_name_label", null, "Nombre de la lista"));
  const ok = el("button", "hb-btn hb-btn--sm hb-btn--primary", tt("save", null, "Guardar"));
  ok.type = "submit";
  form.append(inp, ok);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = (inp.value || "").trim();
    if(!name) return;
    closeSheet(root, true);
    const r = await call(ctx, "create_list", {name});
    call(ctx, "add_to_list", {list: (r && r.id) || name, videoId: vid});
  });
  wrap.append(open, form);
  return wrap;
}

export function openSaveTo(root, ctx, vid, opener){
  closeSheet(root);
  if(!vid) return null;
  const data = root._hbYtData || {};
  const scrim = el("div", "hb-yt-scrim");
  const sheet = el("div", "hb-yt-sheet");
  sheet.setAttribute("role", "menu");
  const title = tt("save_to", null, "Guardar en…");
  sheet.setAttribute("aria-label", title);
  sheet.append(el("div", "hb-yt-sheeth", ""), el("div", "hb-yt-sheett", title));
  const queue = (fn) => () => { closeSheet(root, true); fn(); };
  sheet.append(
    opt("hb-yt-sheetq", I.QUEUE_ADD_ICON, tt("save_queue_next", null, "Cola · a continuación"), queue(() => addNext(ctx, data, vid))),
    opt("hb-yt-sheetq", I.QUEUE_ICON, tt("save_queue_end", null, "Cola · al final"),
        queue(() => call(ctx, "add", {url: "https://www.youtube.com/watch?v=" + encodeURIComponent(vid)}))));
  sheet.querySelectorAll(".hb-yt-sheetq")[0].dataset.opt = "next";
  sheet.querySelectorAll(".hb-yt-sheetq")[1].dataset.opt = "end";
  const lists = el("div", "hb-yt-sheetlists");
  paintLists(lists, root, ctx, data, vid);
  sheet.append(lists, newListRow(root, ctx, vid));
  scrim.addEventListener("click", (e) => { e.stopPropagation(); closeSheet(root, true); });
  const esc = (e) => { if(e.key === "Escape"){ e.stopPropagation(); closeSheet(root, true); } };
  root.addEventListener("keydown", esc);
  root.append(scrim, sheet);
  root._hbYtSheet = {scrim, sheet, esc, opener, vid, lists, ctx};
  const first = sheet.querySelector(".hb-yt-sheeti");
  if(first) first.focus({preventScroll: true});
  return sheet;
}

// Per render: an open sheet's checks follow the store (the lists it shows are his, as they are now).
export function paintSheet(root, data){
  const s = root && root._hbYtSheet;
  if(s && s.lists.isConnected) paintLists(s.lists, root, s.ctx, data, s.vid);
}

// `back` = he closed it (a choice, the scrim, Escape): the focus returns to its opener, if it is still there.
export function closeSheet(root, back){
  const s = root && root._hbYtSheet;
  if(!s) return;
  root.removeEventListener("keydown", s.esc);
  s.scrim.remove(); s.sheet.remove();
  root._hbYtSheet = null;
  if(back && s.opener && s.opener.isConnected && s.opener.focus) s.opener.focus({preventScroll: true});
}

// The card hears «save this video» once, from any of its buttons (the event bubbles to the root).
export function listenSaveTo(root, ctx){
  if(root._hbYtSaveTo) root.removeEventListener("hb-yt-saveto", root._hbYtSaveTo);
  root._hbYtSaveTo = (e) => openSaveTo(root, ctx, e.detail && e.detail.videoId, e.target !== root ? e.target : null);
  root.addEventListener("hb-yt-saveto", root._hbYtSaveTo);
}

// The «Save to…» icon a found row carries at its end: it says which video, as the card's event.
export function saveBtn(vid, cls){
  const label = tt("save_to", null, "Guardar en…");
  const b = el("button", "hb-yt-mract " + (cls || ""));
  b.type = "button";
  b.setAttribute("aria-label", label); b.dataset.hbTip = label;
  b.appendChild(svgEl(I.LIST_ADD_ICON));
  b.addEventListener("click", (e) => { e.stopPropagation(); if(vid) b.dispatchEvent(new CustomEvent("hb-yt-saveto", {bubbles: true, detail: {videoId: vid}})); });
  return b;
}
