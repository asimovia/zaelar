// js/inbox.js — The ONE inbox (V2-955 M3): the house view band and the conversations of every chat platform, one row
// per person. The views and the brand marks are FILTERS and they are the declared act the voice takes
// (`show_view {platform, kind}`): a tap paints at once and says it to the card. Rows are keyed by conversation, so a
// push rebuilds only the rows that changed.
import { S, PLAT, selectPlatform, tt } from "./state.js";
import { el } from "./dom.js";
import { brand, icon } from "./glyph.js";
import { fmtWhen, displayBody } from "./media.js";
import { criteriaBar, newForm } from "./chats.js";
import { newChatPane } from "./newchat.js";

export const CHAT_PLATFORMS = ["whatsapp", "telegram"];
const KINDS = () => [["all", tt("kind_all", null, "Todos")], ["for_you", tt("kind_for_you", null, "Para ti")], ["unread", tt("kind_unread", null, "No leídos")],
                     ["group", tt("kind_group", null, "Grupos")], ["channel", tt("kind_channel", null, "Canales")]];
const COLOURS = ["#7c4dff", "#e8890c", "#0f9d76", "#d6336c", "#1c7ed6", "#9c36b5", "#1098ad", "#5c677d"];

export function avatar(name, photo, kind){
  const a = el("span", "mxav");
  const n = String(name || "?").trim();
  let h = 0; for(const ch of n) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  a.style.background = COLOURS[h % COLOURS.length];
  if(photo && /^(\/widgets\/|data:image\/)/.test(String(photo))){
    const img = document.createElement("img"); img.src = photo; img.alt = ""; a.appendChild(img);
  } else if(kind === "group" || kind === "channel"){
    a.appendChild(icon(kind === "group" ? "users" : "mega"));
  } else {
    a.textContent = n.split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join("").toUpperCase() || "?";
  }
  return a;
}

export function kindOf(){ return S.inboxKind || "all"; }

export function matches(c, kind, q, platform){
  if(platform && !(c.platforms || []).includes(platform)) return false;
  if(kind === "unread" && !c.unread) return false;
  if(kind === "for_you" && !(c.forMe || c.urgent)) return false;
  if((kind === "group" || kind === "channel") && c.kind !== kind) return false;
  if(q){
    const hay = (c.name + " " + ((c.last || {}).preview || "")).toLowerCase();
    if(!hay.includes(q.toLowerCase())) return false;
  }
  return true;
}

// The one band (the house header standard): the views and, pinned on the right, the brand marks, the plug and ⋯. On
// one pane (a phone) the views get their own full-width row under it, so «Para ti» and «No leídos» are never hidden
// behind the pinned icons; a wide card keeps them in the one band.
export function band(data, ctx, paint, two){
  const b = el("div", "mxband" + (two ? "" : " stacked"));
  const tabs = el("div", "mxtabs");
  if(two) b.appendChild(tabs);
  const s = el("button", "mxtab ic" + (S.searchOpen ? " on" : ""));
  s.title = tt("search", null, "Buscar"); s.setAttribute("aria-label", s.title); s.appendChild(icon("search"));
  s.onclick = () => { S.searchOpen = !S.searchOpen; if(!S.searchOpen) S.inboxQuery = ""; paint(); };
  tabs.appendChild(s);
  const inbox = data.inbox || [];
  const plats = CHAT_PLATFORMS.filter(p => ((data.platforms || {})[p] || {}).status === "connected");
  // A chat kind is a view only where a connected platform DECLARES it (`abilities.kinds`), never by its name.
  const has = new Set(plats.flatMap(p => (((data.abilities || {})[p] || {}).kinds) || []));
  for(const [k, label] of KINDS()){
    if((k === "group" || k === "channel") && !has.has(k)) continue;
    const t = el("button", "mxtab" + (kindOf() === k ? " on" : ""), label);
    if(k === "unread"){
      const n = inbox.filter(c => matches(c, "unread", "", S.platFilter)).length;
      if(n) t.appendChild(el("span", "n", String(n)));
    }
    t.onclick = () => { S.inboxKind = k; ctx.top && ctx.top(); paint(); ctx.action("show_view", {platform: S.platFilter || "all", kind: k}); };
    tabs.appendChild(t);
  }
  const right = b.appendChild(el("div", "mxright"));
  for(const p of CHAT_PLATFORMS){
    const on = plats.includes(p), sel = S.platFilter === p;
    const m = el("button", "mxmark" + (sel ? " sel" : "") + (on ? "" : " off"));
    m.dataset.plat = p;
    m.title = (PLAT[p] || {}).label || p; m.setAttribute("aria-label", m.title); m.setAttribute("aria-pressed", String(sel));
    m.appendChild(brand(p));
    if(on && inbox.some(c => (c.platforms || []).includes(p) && c.unread)) m.appendChild(el("span", "dot"));
    m.onclick = () => {
      if(!on){ ctx.openConnector && ctx.openConnector(p); return; }
      selectPlatform(sel ? null : p); paint(); ctx.action("show_view", {platform: sel ? "all" : p, kind: kindOf()});
    };
    right.appendChild(m);
  }
  if(((data.platforms || {}).email || {}).status === "connected"){
    const m = el("button", "mxmark"); m.dataset.plat = "email"; m.title = tt("mail_section", null, "Correo"); m.appendChild(icon("mail"));
    // Until mail is its own card (V2-955 M2) its section lives behind this mark: it carries today's count of the
    // mail addressed to him, so nothing of his mail goes unseen while it is off the chats' list.
    const mine = (data.items || []).filter(it => it.platform === "email" && it.highlight).length;
    if(mine){ m.appendChild(el("span", "mxcount", String(mine))); m.setAttribute("aria-label", m.title + " · " + mine); }
    m.onclick = () => { selectPlatform("email"); ctx.top && ctx.top(); ctx.action("show_view", {platform: "email"}); paint(); };
    right.appendChild(m);
  }
  if(two){
    const pen = el("button", "mxmark"); pen.title = tt("new_chat", null, "Nuevo chat"); pen.setAttribute("aria-label", pen.title);
    pen.appendChild(icon("pen")); pen.onclick = () => ctx.action("show_view", {new: "chat"});
    right.appendChild(pen);
  }
  const more = el("button", "mxmark"); more.title = tt("more", null, "Más"); more.setAttribute("aria-label", more.title);
  more.appendChild(icon("more"));
  more.onclick = () => { S.settingsOpen = !S.settingsOpen; paint(); };
  const plug = el("button", "mxmark"); plug.title = tt("connectors", null, "Conectores"); plug.setAttribute("aria-label", plug.title);
  plug.appendChild(icon("plug")); plug.onclick = () => ctx.openConnector && ctx.openConnector(S.platFilter || "");
  right.append(plug, more);
  if(two) return b;
  const wrap = el("div", "mxtop");
  const lead = b.insertBefore(el("div", "mxlead"), right);
  lead.appendChild(s);                          // the search stays on the first row, the views go to their own
  wrap.append(b, tabs);
  tabs.classList.add("row");
  return wrap;
}

// A preview's media placeholder («Mamá: [image received]») said as what it is, wherever it sits in the line.
const MEDIA_ICON = {image: "img", video: "img", audio: "mic", ptt: "mic", document: "file"};
const _noGlyph = s => String(s || "").replace(/^[^\p{L}\p{N}]+/u, "");
function previewText(text, mediaType){
  const t = String(text || "");
  const m = t.match(/^(.*?)\[(image|video|audio|ptt|document) received\]\s*$/);
  if(m) return {before: m[1], media: m[2], text: _noGlyph(displayBody("[" + m[2] + " received]"))};
  if(!t.trim() && mediaType) return {before: "", media: mediaType, text: _noGlyph(displayBody("", mediaType))};
  return {before: "", media: "", text: displayBody(t, mediaType)};
}

// When a row last moved, the way a chat list says it: the time today, «ayer» yesterday, the date before that.
function rowWhen(ts){
  const t = Number(ts || 0);
  if(!t) return "";
  const d = new Date(t * 1000), now = new Date(), y = new Date(now); y.setDate(now.getDate() - 1);
  if(d.toDateString() === now.toDateString()) return d.toLocaleTimeString(S.LANG, {hour: "2-digit", minute: "2-digit"});
  if(d.toDateString() === y.toDateString()) return tt("yesterday_lc", null, "ayer");
  return d.toLocaleDateString(S.LANG, {day: "numeric", month: "short"});
}

function rowSig(c, sel){ return JSON.stringify([c.name, c.ts, c.unread, c.last, c.muted, c.platforms, c.draft, c.failed, sel]); }

function row(c, ctx, open, sel){
  const r = el("button", "mxrow" + (sel ? " sel" : ""));
  r.dataset.rowKey = c.key;
  r.appendChild(avatar(c.name, c.photo, c.kind));
  const body = r.appendChild(el("div", "mxrb"));
  const l1 = body.appendChild(el("div", "mxr1"));
  l1.appendChild(el("b", null, c.name || "?"));
  const t = l1.appendChild(el("time", c.unread ? "u" : null, rowWhen(c.ts)));
  t.title = new Date((c.ts || 0) * 1000).toLocaleString(S.LANG);
  const l2 = body.appendChild(el("div", "mxr2"));
  const last = c.last || {};
  if(last.platform) l2.appendChild(brand(last.platform));
  const p = l2.appendChild(el("p"));
  if(c.draft){ p.appendChild(el("span", "mxdraft", tt("draft_prefix", null, "Borrador: "))); p.appendChild(document.createTextNode(c.draft)); }
  else if(c.failed){ p.appendChild(el("span", "mxfail", tt("not_sent", null, "No enviado") + " · ")); p.appendChild(document.createTextNode(last.preview || "")); }
  else {
    const pv = previewText(last.preview, last.mediaType);
    if(last.fromMe) p.appendChild(document.createTextNode(tt("you_prefix", null, "Tú: ")));
    if(pv.media){ const ic = icon(MEDIA_ICON[pv.media] || "file"); ic.style.verticalAlign = "-3px"; p.append(pv.before, ic, " "); }
    p.appendChild(document.createTextNode(pv.text));
  }
  if(c.muted){ const m = l2.appendChild(icon("bellOff")); m.style.color = "var(--hb-muted-2)"; }
  if(c.unread) l2.appendChild(el("span", "mxbd", String(c.unread)));
  r.onclick = () => c.draftKey ? ctx.action("open_draft", {key: c.draftKey}) : open(c);
  return r;
}

// The list pane: the band, the search when it is open, and the rows (reused by key when they did not change).
export function listPane(pane, data, ctx, open, paint, selKey){
  if(data.new_chat){            // «Nuevo chat»: his contacts take the list's place (`newchat.js`)
    pane._rows = new Map();
    return newChatPane(pane, data, ctx, () => { S.newChat = true; S.newMode = "group"; });
  }
  const keep = pane._rows || new Map();
  pane.textContent = "";
  if(S.searchOpen){
    const s = pane.appendChild(el("label", "mxsearch"));
    s.appendChild(icon("search"));
    const q = s.appendChild(document.createElement("input"));
    q.placeholder = tt("search_chats", null, "Buscar chats y mensajes"); q.value = S.inboxQuery || ""; q.dataset.keep = "inbox:q";
    q.oninput = () => { S.inboxQuery = q.value; paint(); };
  }
  const p = S.platFilter || CHAT_PLATFORMS.find(x => ((data.platforms || {})[x] || {}).status === "connected") || "";
  if(S.newChat && p){
    const tabs = pane.appendChild(el("div", "mxtabs")); tabs.style.padding = "8px 12px 0";
    for(const [mode, key, fb] of [["chat", "new_chat", "Nuevo chat"], ["group", "new_group", "Nuevo grupo"]]){
      const t = tabs.appendChild(el("button", "mxtab" + ((S.newMode || "chat") === mode ? " on" : ""), tt(key, null, fb)));
      t.setAttribute("aria-label", t.textContent); t.onclick = () => { S.newMode = mode; paint(); };
    }
    pane.appendChild(newForm(p, S.newMode || "chat", ctx, () => { S.newChat = false; S.newMode = null; paint(); }, ((data.abilities || {})[p] || {}).group));
  }
  // His activity window for this platform (`show_view {window_h}`), a chip with ✕ over the SAME list.
  const crit = S.platFilter ? (data.lens_criteria || {})[S.platFilter] : null;
  if(crit) pane.appendChild(criteriaBar(S.platFilter, crit, ctx));
  const list = pane.appendChild(el("div", "mxrows"));
  list.dataset.scrollKey = "inbox";
  const since = crit ? Date.now() / 1000 - Number(crit.window_h || 0) * 3600 : 0;
  const rows = (data.inbox || []).filter(c => matches(c, kindOf(), S.inboxQuery || "", S.platFilter) && (c.ts || 0) >= since);
  const next = new Map();
  for(const c of rows){
    const sel = c.key === selKey, sig = rowSig(c, sel), hit = keep.get(c.key);
    const r = hit && hit.sig === sig ? hit.el : row(c, ctx, open, sel);
    next.set(c.key, {sig, el: r});
    list.appendChild(r);
  }
  pane._rows = next;
  const lists = S.platFilter ? [S.platFilter] : CHAT_PLATFORMS;
  const loading = lists.some(x => ((data.chat_list || {})[x] || {}).loading);
  if(!rows.length) list.appendChild(el("div", "mxnone", loading ? tt("loading_chats", null, "Cargando conversaciones…")
    : crit ? tt("no_activity", null, "Sin conversaciones guardadas con actividad en ese período")
    : (data.inbox || []).length ? tt("nothing_here", null, "Nada en esta vista") : tt("no_chats_yet", null, "Todavía no hay conversaciones")));
  // Older chats the platforms still have: «Cargar más», the declared act (`chats_more`) — the filtered platform, or
  // every chat platform at once on the one list (each pages its own; the server shows none out of order).
  if(lists.some(x => ((data.chat_list || {})[x] || {}).more)){
    const m = list.appendChild(el("button", "mxolder mxmore"));
    m.append(icon("down"), document.createTextNode(tt("load_more_chats", null, "Cargar más")));
    m.onclick = () => { m.disabled = true; ctx.action("chats_more", {platform: S.platFilter || "all"}); };
  }
  const fab = el("button", "mxfab"); fab.title = tt("new_chat", null, "Nuevo chat"); fab.setAttribute("aria-label", fab.title);
  fab.appendChild(icon("pen")); fab.onclick = () => ctx.action("show_view", {new: "chat"});
  pane.appendChild(fab);
}
