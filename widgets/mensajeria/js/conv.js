// js/conv.js — An open conversation (V2-955 M3): one person across her platforms, or one group or channel. Day
// separators, the unread divider, bubbles keyed by message id (a push appends what is new and keeps the rest), each
// message with its platform's mark when the person is on more than one, and every act of a message or of the chat in
// a menu — never a row of buttons under each bubble. The acts are the card's declared ones, the same the voice takes.
import { S, PLAT, tt } from "./state.js";
import { el, rowId } from "./dom.js";
import { brand, icon } from "./glyph.js";
import { avatar } from "./inbox.js";
import { linkify, mediaBlock, isBareMediaLabel, displayBody } from "./media.js";
import { carry, composer, dispatch, editAgain } from "./composer.js";
import { bubbles } from "./pending.js";
import { filesPane, membersPane } from "./group.js";
import { infoPane } from "./groupinfo.js";
import { nav, toTab } from "./going.js";

// What each conversation last showed, kept for the next tap on its row: it paints at once from here, the card's
// answer only fills in what is new (V2-955 M3, «a tap never waits for the server»).
export const _seen = {};

const SENDERS = ["#9c36b5", "#1098ad", "#e8890c", "#0f9d76", "#d6336c", "#1c7ed6"];

function sameDay(a, b){ return new Date(a * 1000).toDateString() === new Date(b * 1000).toDateString(); }

function dayLabel(ts){
  const d = new Date(ts * 1000), now = new Date(), y = new Date(now); y.setDate(now.getDate() - 1);
  if(d.toDateString() === now.toDateString()) return tt("today", null, "Hoy");
  if(d.toDateString() === y.toDateString()) return tt("yesterday", null, "Ayer");
  return d.toLocaleDateString(S.LANG, {day: "numeric", month: "long"});
}

function hm(ts){ return ts ? new Date(ts * 1000).toLocaleTimeString(S.LANG, {hour: "2-digit", minute: "2-digit"}) : ""; }

export function closeMenu(pane){ pane.querySelectorAll(".mxdim,.mxpop").forEach(n => n.remove()); }

export function menu(pane, at, items){
  closeMenu(pane);
  const dim = pane.appendChild(el("div", "mxdim")); dim.onclick = () => closeMenu(pane);
  const pop = pane.appendChild(el("div", "mxpop"));
  for(const [ic, label, run, red] of items){
    const b = pop.appendChild(el("button", "mxmi" + (red ? " red" : "")));
    b.append(icon(ic), document.createTextNode(label));
    b.onclick = () => { closeMenu(pane); run(); };
  }
  const box = pane.getBoundingClientRect();
  pop.style.top = Math.max(8, Math.min(at.y - box.top, box.height - pop.offsetHeight - 8)) + "px";
  pop.style.left = Math.max(8, Math.min(at.x - box.left, box.width - pop.offsetWidth - 8)) + "px";
}

function bubble(m, ctx, pane, ctxAll){
  const out = m.dir === "out";
  const b = el("div", "mxb " + (out ? "out" : "in"));
  // His own message wears its platform's colour (V2-616 F4: «que el WhatsApp se parezca al WhatsApp»), so a person's
  // one thread still shows by which platform each reply left.
  if(out && (PLAT[m.platform] || {}).bg) b.style.background = PLAT[m.platform].bg;
  b.dataset.rowKey = String(m.messageId || m.ts);
  if(ctxAll.isGroup && !out && m.from){
    const w = b.appendChild(el("div", "who", m.from));
    let h = 0; for(const ch of m.from) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    w.style.color = SENDERS[h % SENDERS.length];
  }
  const media = mediaBlock(m, hm(m.ts));          // a voice note carries its time on its own player line
  if(media) b.appendChild(media);
  if(!(media && isBareMediaLabel(m.body))){
    const t = b.appendChild(el("div", "tx"));
    linkify(t, displayBody(m.body, m.mediaType));
  }
  if(!(media && media.usedWhen)){
    const meta = b.appendChild(el("div", "m"));
    if(ctxAll.marks && m.platform) meta.appendChild(brand(m.platform));
    meta.appendChild(document.createTextNode(hm(m.ts)));
    if(out) meta.appendChild(icon("check"));
  }
  const open = (x, y) => {
    const ab = (ctxAll.abilities || {})[m.platform] || {};
    const a0 = ctxAll.active || {}, mid = rowId({platform: m.platform || a0.platform, chatId: m.chatId ?? a0.chatId, messageId: m.messageId});
    const items = [["reply", tt("reply", null, "Responder"), () => {
                      S.quote = {platform: m.platform, chatId: m.chatId, from: m.from, body: m.body, id: m.messageId};
                      const a = ctxAll.active;      // a quote leaves by the quoted message's own chat
                      if(m.chatId != null && a && (a.platform !== m.platform || String(a.chatId) !== String(m.chatId))){
                        carry(a, {platform: m.platform, chatId: m.chatId});
                        ctx.action("open", {platform: m.platform, chatId: m.chatId});
                      }
                      ctxAll.repaint(); }],
                   ["copy", tt("copy", null, "Copiar"), () => { try{ navigator.clipboard.writeText(String(m.body || "")); }catch(_){} }]];
    if(m.n != null && m.messageId != null) items.push(["eyeOff", tt("hide_here", null, "Ocultar solo aquí"), () => ctx.action("dismiss", {messageId: mid})]);
    if(out && ab.unsend && m.messageId)
      items.push(["trash", tt("unsend_on", {platform: (PLAT[m.platform] || {}).label || m.platform},
                                 `Eliminar en ${(PLAT[m.platform] || {}).label || m.platform} para todos…`),
                  () => ctx.action("unsend", {messageId: mid}), true]);
    menu(pane, {x, y}, items);
  };
  b.addEventListener("contextmenu", e => { e.preventDefault(); open(e.clientX, e.clientY); });
  let t0 = 0;
  b.addEventListener("pointerdown", e => { if(e.pointerType !== "mouse"){ t0 = setTimeout(() => open(e.clientX, e.clientY), 450); } });
  ["pointerup", "pointercancel", "pointermove"].forEach(k => b.addEventListener(k, () => clearTimeout(t0)));
  return b;
}

function header(data, ctx, pane, meta, active, conv){
  const hd = el("div", "mxhd");
  const back = hd.appendChild(el("button", "mxib mxback")); back.title = tt("back", null, "Volver"); back.setAttribute("aria-label", back.title);
  back.appendChild(icon("back")); back.onclick = () => nav(ctx, {place: "list"}, "close", {});
  const inbound = (data.active_items || []).filter(m => m.dir !== "out");   // named by the other side, never by himself
  const name = (data.group && data.group.name) || (meta && meta.name) || (conv && conv.name)
    || (inbound.find(m => m.group) || {}).group || (inbound.find(m => m.from) || {}).from || "";
  hd.appendChild(avatar(name, meta && meta.photo, conv ? conv.kind : (meta && meta.isGroup ? "group" : "person")));
  const t = hd.appendChild(el("div", "t"));
  t.appendChild(el("b", "thdname", name || (PLAT[active.platform] || {}).label || tt("chat", null, "Chat")));
  if(data.group){ t.style.cursor = "pointer"; t.onclick = () => toTab(ctx, data.group.tab === "info" ? "chat" : "info"); }   // the header opens its Info
  const sub = t.appendChild(el("small"));
  const plats = (meta && meta.platforms) || [active.platform];
  plats.forEach((p, i) => { if(i) sub.appendChild(document.createTextNode(" · ")); sub.appendChild(brand(p));
                            sub.appendChild(document.createTextNode(" " + ((PLAT[p] || {}).label || p))); });
  if(data.group && data.group.members && data.group.members.length)
    sub.appendChild(document.createTextNode(" · " + tt("n_members", {n: data.group.members.length}, `${data.group.members.length} miembros`)));
  const more = hd.appendChild(el("button", "mxib")); more.title = tt("more", null, "Más"); more.appendChild(icon("more"));
  more.onclick = e => {
    const items = [["checks", tt("mark_read", null, "Marcar como leído"), () => ctx.action("readchat", {})],
                   ["mailOpen", tt("mark_unread", null, "Marcar como no leído"), () => ctx.action("unread", {})],
                   ["bellOff", tt("hide_chat", null, "Silenciar este chat"), () => ctx.action("hide", {})]];
    if(data.group) items.unshift(["gear", tt("tab_info", null, "Info del grupo"), () => toTab(ctx, "info")],
                                 ["users", tt("tab_members", null, "Miembros"), () => toTab(ctx, "members")],
                                 ["file", tt("tab_files", null, "Archivos"), () => toTab(ctx, "files")]);
    menu(pane, {x: e.clientX - 200, y: e.clientY + 10}, items);
  };
  return hd;
}

// The conversation pane. `keep` reuses the bubbles a push did not change (keyed by message id).
export function convPane(pane, data, ctx, conv){
  const active = data.active_chat, meta = data.thread_meta || {};
  pane.textContent = "";
  pane.appendChild(header(data, ctx, pane, meta, active, conv));
  const g = data.group;
  if(g && g.tab === "members"){
    pane.appendChild(membersPane(g, {...ctx, pane, menu: (e, items) => menu(pane, {x: e.clientX - 200, y: e.clientY + 10}, items)})); return;
  }
  if(g && g.tab === "info"){ pane.appendChild(infoPane(g, ctx, pane)); return; }
  if(g && g.tab === "files"){ pane.appendChild(filesPane(g)); return; }
  const list = pane.appendChild(el("div", "mxmsgs"));
  list.dataset.scrollKey = "thread:" + (meta.key || active.platform + ":" + active.chatId); list.dataset.open = "bottom";
  if(meta.can_load_more){
    const o = list.appendChild(el("button", "mxolder")); o.append(icon("up"), document.createTextNode(tt("load_older", null, "Cargar anteriores")));
    o.onclick = () => { o.disabled = true; ctx.action("load_more", {}); };
  }
  const items = data.active_items || [];
  if(conv && items.length && !data.opening) _seen[conv.key] = {items, meta, group: data.group || null};   // for a later tap
  const all = {isGroup: !!(g || meta.isGroup), marks: (meta.platforms || []).length > 1, abilities: data.abilities,
               repaint: S.repaint, active};
  const keep = pane._bubbles || new Map(), next = new Map();
  let prev = 0, unreadAt = items.findIndex(m => m.dir !== "out" && m.read === false);
  items.forEach((m, i) => {
    if(!prev || !sameDay(prev, m.ts)) list.appendChild(el("span", "mxday", dayLabel(m.ts || Date.now() / 1000)));
    if(i === unreadAt && unreadAt > 0){
      const n = items.slice(i).filter(x => x.dir !== "out").length;
      list.appendChild(el("span", "mxunr", tt("n_unread", {n}, `${n} sin leer`)));
    }
    prev = m.ts;
    const id = String(m.messageId || m.ts) + (all.marks ? "*" : ""), sig = JSON.stringify([m.body, m.media, m.read, active.platform, active.chatId]);
    const hit = keep.get(id);
    const b = hit && hit.sig === sig ? hit.el : bubble(m, ctx, pane, all);
    next.set(id, {sig, el: b}); list.appendChild(b);
  });
  pane._bubbles = next;
  // What he just sent, by any of her chats: pending, or failed with Reintentar · Editar (`pending.js`).
  const chats = (meta.chats && meta.chats.length) ? meta.chats : [active];
  let sentHere = 0;
  for(const c of chats){
    const key = "c:" + c.platform + ":" + c.chatId;
    for(const b of bubbles(data, key, e => dispatch(ctx, key, e.chat || c, e.text, e.files || [], null), e => editAgain(key, e))){
      list.appendChild(b); sentHere++;
    }
  }
  if(!items.length && !sentHere && !data.quiet) list.appendChild(el("div", "mxnone", data.opening ? tt("loading_chat", null, "Abriendo la conversación…")
                                                                         : tt("no_messages", null, "Todavía no hay mensajes")));
  const ro = meta.read_only || meta.can_write === false;     // a channel he reads, a group where only admins write
  if(ro){
    const bar = pane.appendChild(el("div", "mxro")); bar.append(icon("mega"),
      el("span", null, tt("read_only", null, "Solo los administradores pueden escribir aquí")));
    return;
  }
  const cmp = pane.appendChild(composer(data, ctx, active, meta));
  pane.ondragover = e => { if(e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files")){ e.preventDefault(); pane.classList.add("drop"); } };
  pane.ondragleave = e => { if(e.target === pane) pane.classList.remove("drop"); };
  pane.ondrop = e => { pane.classList.remove("drop"); const f = Array.from((e.dataTransfer && e.dataTransfer.files) || []);
    if(f.length && cmp._add){ e.preventDefault(); cmp._add(f); } };
}
