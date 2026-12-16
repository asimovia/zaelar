// youtube widget — the pieces every part uses: icons, DOM builders, the i18n helper, the tab ids and labels.
// Part of the client split out of widget.js (refactor2710-12 T-03); widget.js stays the entry with render().
import { Y } from "./state.js";
import * as I from "/frontend/app/lib/icons.js";

// The icon set is the shell's own, imported (V2-952, widgets/ICONS.md §«Media vocabulary»): the video and the music
// widgets wear ONE drawing per purpose, never a local copy that drifts.
export const ICON_PREV = I.PREV_ICON, ICON_NEXT = I.NEXT_ICON, ICON_PLAY = I.PLAY_ICON, ICON_PAUSE = I.PAUSE_ICON,
  ICON_VOL_UP = I.VOLUME_UP_ICON, ICON_MUTED = I.VOLUME_X_ICON, ICON_FULL = I.FULLSCREEN_ICON, ICON_PLUG = I.PLUG_ICON,
  ICON_SEARCH = I.SEARCH_ICON, ICON_CLEAR = I.CLOSE_ICON, ICON_UP = I.CHEVRON_UP_ICON, ICON_DOWN = I.CHEVRON_DOWN_ICON,
  ICON_BACK = I.CHEVRON_LEFT_ICON, ICON_CLOCK = I.CLOCK_ICON, ICON_MORE = I.MORE_ICON, ICON_HOME = I.HOME_ICON,
  ICON_CHANNELS = I.USERS_ICON, ICON_LISTS = I.LIBRARY_ICON, ICON_QUEUE = I.QUEUE_ICON, ICON_CC = I.CAPTIONS_ICON,
  ICON_REPEAT = I.REPEAT_ICON, ICON_EYE = I.EYE_ICON, ICON_SAVE_TO = I.LIST_ADD_ICON, ICON_QUEUE_ADD = I.QUEUE_ADD_ICON,
  ICON_BAN = I.BAN_ICON;

export function thumbUrl(vid, shorts = false){ return vid && vid.length === 11 ? "https://i.ytimg.com/vi/" + encodeURIComponent(vid) + (shorts ? "/hqdefault.jpg" : "/mqdefault.jpg") : ""; }
// Seconds as the player says them: 1:23, 12:45, 1:02:03.
export function fmtTime(s){
  s = Math.max(0, Math.floor(Number(s) || 0));
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = String(s % 60).padStart(2, "0");
  return h ? h + ":" + String(m).padStart(2, "0") + ":" + x : m + ":" + x;
}

export function svgEl(markup){
  const t = document.createElement("template");
  t.innerHTML = markup.trim();
  return t.content.firstElementChild;
}

export function el(tag, cls, text){
  const e = document.createElement(tag);
  if(cls) e.className = cls;
  if(text != null) e.textContent = String(text);
  return e;
}

// Ids only: the LABEL is resolved per paint (`tabLabel`), because a module-level table is built once, at IMPORT
// time, so its text would freeze in whatever language was active the first time this module loaded (V2-694).
export const _TABS = ["inicio", "parati", "historial", "player", "cola", "subs", "listas"];
export function tabLabel(id){
  switch(id){
    case "inicio": return tt("tab_home", null, "Inicio");
    case "parati": return tt("tab_foryou", null, "Para ti");
    case "historial": return tt("tab_history", null, "Historial");
    case "player": return tt("tab_player", null, "Reproductor");
    case "cola":   return tt("tab_queue", null, "Cola");
    case "subs":   return tt("tab_subs_short", null, "Canales");   // V2-952: seven sections share the bar
    case "listas": return tt("tab_lists", null, "Listas");
    default:       return id;
  }
}
// THE BAR's four destinations (V2-952 final design, 2026-12-10): an icon each, and each one lit for the faces it owns —
// the face ids stay what `show_tab` and the voice name; only what the bar SHOWS for them is grouped. The player is not
// a destination: an item or the mini-player opens it.
export const _DESTS = [["inicio", ["inicio", "parati"]], ["subs", ["subs", "channel"]], ["listas", ["listas"]],
                       ["cola", ["cola", "historial"]]];
export function destOf(face){ const d = _DESTS.find(([, f]) => f.indexOf(face) >= 0); return d ? d[0] : ""; }
export function applyTabClass(root){
  _TABS.forEach((id) => root.classList.toggle("hb-yt-t-" + id, Y.tab === id));
}

// An icon-only button: the label is the tooltip AND the accessible name, so a screen reader hears what a hand sees.
export function iconBtn(cls, markup, label, onClick){
  const b = el("button", cls);
  b.type = "button";
  b.appendChild(svgEl(markup));
  b.title = label; b.setAttribute("aria-label", label);
  if(onClick) b.addEventListener("click", (e) => { e.stopPropagation(); onClick(e); });
  return b;
}

// V2-885 — an EMPTY face says one sentence and offers what to do next as buttons (the kit's hb-empty-state):
// a tab that only says «nothing here» leaves him to guess the way out.
export function emptyState(text, options){
  const box = el("div", "hb-empty-state hb-yt-emptystate");
  box.appendChild(el("div", "hb-yt-emptytxt", text));
  const row = el("div", "hb-yt-emptyopts");
  (options || []).forEach((o, i) => {
    const b = el("button", "hb-btn hb-btn--sm " + (i ? "hb-btn--secondary" : "hb-btn--primary"), o.label);
    b.type = "button";
    if(o.id) b.dataset.opt = o.id;
    b.addEventListener("click", (e) => { e.stopPropagation(); o.run(); });
    row.appendChild(b);
  });
  if(row.childNodes.length) box.appendChild(row);
  return box;
}

export function halted(ctx){ return !!(ctx && ctx.running === false); }

// ── i18n seam (V2-613 / V2-694): `ctx.t` for our own chrome, the literal as the FALLBACK ────────────────
// The fallback is, byte for byte, the string that used to be hardcoded here — so a widget rendered outside the
// engine (a render test, a headless DOM stub) shows exactly what it showed before, and only an engine with a
// bundle loaded shows the operator's own language.
export function tt(key, params, fb){
  try{
    if(Y.T){ const s=Y.T("widgets.youtube."+key, params); if(s && s!=="widgets.youtube."+key) return s; }
  }catch(_){}
  let s = fb;
  if(params) for(const k in params) s = s.split("{"+k+"}").join(String(params[k]));
  return s;
}

export function queuePayload(videoId){
  return videoId.length === 11 ? {url: "https://www.youtube.com/watch?v=" + encodeURIComponent(videoId)} : {videoId};
}
