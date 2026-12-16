// youtube widget — THE BAR: four destinations as icons, the platform icons and the plug, then the search (V2-885).
// selectTab is still the ONE transition between faces (V2-626).
//
// V2-952 final design (2026-12-10, the operator approved the mock): Inicio · Canales · Listas · Cola as ICONS, the
// search at the right, nothing that scrolls sideways — a bar that fits at every width. Each icon carries its name as
// `aria-label` and as the house tooltip (`data-hb-tip`, lib/toolbar.js tips()); the name shows BESIDE the icon only on
// a card of 600px and more (style_phone.js), and the house bar's step 1 drops it again where it would cut. The face
// ids are unchanged (`show_tab`, the voice): a destination is lit for every face it owns (shared.js _DESTS). The
// player is not a destination: an item or the mini-player opens it, and on a narrow card its bar is ⌄ (back to where
// he was) and the search. It is the HOUSE bar (V2-882): lead = the destinations · tray = the platform icons and the
// plug (a desk card's; on the phone they are not controls) · the search pinned right in its own column.
import { Y } from "./state.js";
import { reportState } from "./report.js";
import { ICON_PLUG, ICON_SEARCH, ICON_DOWN, ICON_HOME, ICON_CHANNELS, ICON_LISTS, ICON_QUEUE, svgEl, el, _DESTS, destOf,
  tabLabel, applyTabClass, iconBtn, tt } from "./shared.js";
import { renderConn } from "./conn.js";
import { buildSearch, paintSearchMode } from "./search.js";
import { closeSheet, listenSaveTo } from "./sheet.js";
import { bar, tips } from "/frontend/app/lib/toolbar.js";

const ICONS = {inicio: ICON_HOME, subs: ICON_CHANNELS, listas: ICON_LISTS, cola: ICON_QUEUE};

// One destination: the icon, its name (seen only where there is room), and the queue's count as a badge.
function destBtn(tid, go){
  const b = el("button", "hb-yt-tab");
  b.type = "button";
  b.dataset.tab = tid;
  b.setAttribute("role", "tab");
  b.append(svgEl(ICONS[tid]), el("span", "hb-yt-tlab hb-bar-label", ""));
  if(tid === "cola") b.appendChild(el("span", "hb-yt-badge", ""));
  b.addEventListener("click", () => go(tid));
  return b;
}

// Viewport state belongs to this mount. Anchor a reading position to a video across feed insertions.
export function remember(root){
  const body = root._hbYtEls?.body;
  if(!body || !body._page || !body.clientHeight) return;
  const top = body.scrollTop, spot = {top};
  if(top > 0 && ["inicio", "parati"].includes(Y.tab)){
    const edge = body.getBoundingClientRect().top;
    for(const row of body.querySelectorAll(".hb-yt-home [data-video]")){
      const rect = row.getBoundingClientRect();
      if(rect.bottom > edge){ spot.id = row.dataset.video; spot.offset = rect.top - edge; break; }
    }
  }
  (root._positions ||= new Map()).set(body._page, spot);
  if(root._positions.size > 32) root._positions.delete(root._positions.keys().next().value);
}

export function restore(root){
  const body = root._hbYtEls?.body, d = root._hbYtData || {};
  if(!body) return;
  const pg = d.channel_page || {}, list = d.list_open || {};
  const sub = Y.tab === "subs" && pg.id && !Y.chHidden ? [pg.id, pg.tab, pg.playlist?.id] :
    Y.tab === "listas" && !Y.lsHidden ? list.id : Y.tab === "player" ? d.videoId :
    Y.tab === "inicio" ? [d.feed_channel, Y.fieldOff ? "" : d.search_query] : "";
  body._page = JSON.stringify([Y.tab, sub]);
  const spot = root._positions?.get(body._page);
  let top = spot?.top || 0;
  if(spot?.id){
    const row = body.querySelector('.hb-yt-home [data-video="' + CSS.escape(spot.id) + '"]');
    if(row) top = body.scrollTop + row.getBoundingClientRect().top - body.getBoundingClientRect().top - spot.offset;
  }
  if(Math.abs(body.scrollTop - top) > 1) body.scrollTop = top;
}

export function buildNav(root, ctx){
  const nav = el("div", "hb-yt-nav");
  const tabsBox = el("div", "hb-yt-tabs hb-bar-lead");
  tabsBox.setAttribute("role", "tablist");
  nav.appendChild(tabsBox);
  const tabBtns = {};
  const selectTab = (tid) => {
    remember(root);
    if(tid !== Y.tab && Y.tab && Y.tab !== "player") Y.prev = Y.tab;   // where the watch page's ⌄ goes back to
    Y.tab = tid;
    Y.screen = null; Y.connErr = ""; Y.searching = false;  // choosing a tab is ONE transition (V2-626)
    closeSheet(root);
    applyTabClass(root);
    if(Y.repaintHome && (tid === "inicio" || tid === "parati")) Y.repaintHome();   // V2-952: one container, two faces
    if(Y.repaintQueue && (tid === "cola" || tid === "historial")) Y.repaintQueue();   // and the queue's two
    paintTabs();
    paintSearchMode(root);
    const cb = root.querySelector(".hb-yt-plug"); if(cb) cb.classList.remove("on");
    root.classList.remove("hb-yt-connmode");
    const connBox = root._hbYtEls && root._hbYtEls.conn; if(connBox) connBox.textContent = "";
    restore(root);
    reportState({screen: tid});                            // V2-884 1a: the face he sees, the moment it changes
  };
  // The lit state has ONE painter: the destination that owns the face on screen wears .on; while the connectors
  // screen is open no face is on screen, so none is lit. Every destination stays a way OUT (operator, 2026-10-26).
  const paintTabs = () => {
    const lit = Y.screen ? "" : destOf(Y.tab);
    Object.keys(tabBtns).forEach((k) => {
      tabBtns[k].classList.toggle("on", k === lit);
      tabBtns[k].setAttribute("aria-selected", k === lit ? "true" : "false");
    });
  };
  _DESTS.forEach(([tid]) => { tabBtns[tid] = destBtn(tid, selectTab); tabsBox.appendChild(tabBtns[tid]); });
  // RIGHT cluster: the platform icons and the plug, a --sp-6 gap, then the search pinned to the right edge.
  const tray = el("div", "hb-bar-tray");
  const right = el("div", "hb-yt-navright hb-bar-aux");
  const dots = el("div", "hb-yt-dots");
  right.appendChild(dots);
  const connBtn = el("button", "hb-yt-plug");
  connBtn.appendChild(svgEl(ICON_PLUG));
  connBtn.title = tt("sources_title", null, "Fuentes de vídeo / conectores");
  connBtn.setAttribute("aria-label", tt("connectors", null, "Conectores"));
  connBtn.addEventListener("click", () => {
    if(Y.screen){ selectTab(Y.tab); return; }              // toggle off → back to the active tab
    Y.screen = {view: "shelf"}; Y.connErr = "";
    connBtn.classList.add("on");
    paintTabs(); paintSearchMode(root);
    renderConn(root._hbYtEls || {}, root, root._hbYtData || {}, ctx);
  });
  right.appendChild(connBtn);
  // The search is a DOOR, not a second field: the bar becomes the field, on Inicio, focused.
  const S = buildSearch(root, ctx, selectTab);
  const focusSearch = () => {
    if(Y.tab !== "inicio" || Y.screen) selectTab("inicio");
    if(Y.fieldOff){ Y.fieldOff = ""; if(Y.repaintHome) Y.repaintHome(); }   // the results he put away come back
    Y.searching = true;
    paintSearchMode(root);
    S.inp.focus(); if(S.inp.select) S.inp.select();
  };
  const findBtn = iconBtn("hb-yt-find", ICON_SEARCH, tt("search_open", null, "Buscar vídeos"), focusSearch);
  const down = iconBtn("hb-yt-down", ICON_DOWN, tt("minimize", null, "Minimizar el reproductor"),
                       () => selectTab(Y.prev && Y.prev !== "player" ? Y.prev : "inicio"));
  tray.appendChild(right);
  nav.prepend(down);
  nav.append(tray, findBtn, S.form);
  root.appendChild(bar(nav, {more: tt("more_tabs", null, "Más secciones")}));
  if(!root._hbYtTips){ root._hbYtTips = true; tips(root); }   // ONE tooltip box per card, drawn inside it
  listenSaveTo(root, ctx);                                // «Save to…», from any button of the card (sheet.js)
  root._hbYtSelectTab = selectTab;
  root._hbYtTabBtns = tabBtns;
  root._hbYtPaintTabs = paintTabs;
  root._hbYtFocusSearch = focusSearch;
  return {dots, sInp: S.inp, sClr: S.clr, recent: S.recent};
}

// Per render: every name re-read from the bundle (V2-694), and the Cola icon wears the queue's count.
export function paintNav(root, data){
  if(!root._hbYtTabBtns) return;
  const nQ = Array.isArray(data.list) ? data.list.length : 0;
  Object.keys(root._hbYtTabBtns).forEach((k) => {
    const b = root._hbYtTabBtns[k], lab = tabLabel(k);
    b.setAttribute("aria-label", (k === "cola" && nQ) ? lab + " · " + nQ : lab);
    b.dataset.hbTip = lab;
    b.querySelector(".hb-yt-tlab").textContent = lab;
    const n = b.querySelector(".hb-yt-badge");
    if(n){ n.textContent = nQ ? String(nQ) : ""; n.hidden = !nQ; }
  });
  if(root._hbYtPaintTabs) root._hbYtPaintTabs();
  [[".hb-yt-find", tt("search_open", null, "Buscar vídeos")], [".hb-yt-down", tt("minimize", null, "Minimizar el reproductor")]]
    .forEach(([s, label]) => { const b = root.querySelector(s); if(b){ b.title = label; b.setAttribute("aria-label", label); } });
  paintSearchMode(root);                                  // and fits the bar: the field, when it is open
}
