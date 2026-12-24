// Messaging widget client render. Contract: render(el, data, ctx).
// data = GET /widgets/mensajeria/data. No polling: the host (desktop.js) re-renders only when store.py emits the
//   SSE notice that this widget changed; QR, status, and messages refresh by themselves without timers.
//   data.platforms = { whatsapp:{status,qr}, telegram:{status,qr} }   data.items = [{n,platform,from,group,isGroup,body,urgencia,dirigido_a_mi,motivo}]
// ctx.action(name,payload) -> store mutation (read/dismiss/clear). Connector CONNECTION uses the messaging API
//   (same-origin fetch /api/messaging/*), so no .env editing; the user connects from here.
// SECURITY: bodies are UNTRUSTED (WhatsApp/Telegram). Always use textContent/createTextNode, never innerHTML
//   (anti-XSS), including when linking detected URLs inside a body (see `linkify`).
//
// PROFILE (2026-07-08): "simple" (default, minimal/timeline, no per-message borders) vs "completo" (original
// design, bordered cards + color badges). LOCAL preference (localStorage, cosmetic only); does not touch the store
// contract or pass through the brain. Settings replaces the old footer with "connected" chips.
import { CSS } from "./js/style.js";
import { LOOK } from "./js/look.js";
import { S, ORDER, PLAT, _chatKind, selectPlatform, tt } from "./js/state.js";
import { el } from "./js/dom.js";
import { connectPrompt, settingsPanel } from "./js/settings.js";
import { mailKey } from "./js/list.js";
import { mailDetail } from "./js/mail.js";
import { activityList, criteriaBar } from "./js/chats.js";
import { band, listPane } from "./js/inbox.js";
import { _seen, convPane } from "./js/conv.js";
import { threadView } from "./js/thread.js";
import { mailAct } from "./js/mailrail.js";
import { draftEditor, mailClient, mailMessage } from "./js/mailclient.js";
import { _captureWhere, _restoreWhere } from "./js/where.js";
import { _paintHeader } from "./js/header.js";
import { GROUP_CSS } from "./js/group.js";
import { INFO_CSS } from "./js/groupinfo.js";
import { NEWCHAT_CSS } from "./js/newchat.js";
import { offer } from "./js/composer.js";
import { nav, LOADING_AFTER_MS } from "./js/going.js";

function injectStyles(){
  if(document.getElementById("hb-msg-css"))return;
  const s=document.createElement("style"); s.id="hb-msg-css"; s.textContent=CSS+GROUP_CSS+INFO_CSS+NEWCHAT_CSS+LOOK;
  document.head.appendChild(s);
}

export function render(root, data, ctx){
  const where = _captureWhere(root);
  _paint(root, data, ctx);
  _restoreWhere(root, where);
  reportShown(root, data, ctx);
}

// V2-884 — what the card SHOWS, said through the host's one door after every paint with the revision it applied: the
// conversation or letter open, as its header reads it (a letter with no subject: its sender), with its channel; the
// screen `_paint` drew (`S.screen`, the manifest's `screen` enum), the chat list's kind filter, the platform tab it
// shows (`all` = the main list), on the mail tab the list as the `folder` target names it and on a group its tab.
function reportShown(root, data, ctx){
  if(!ctx || typeof ctx.state !== "function") return;
  const th = root.querySelector(".thread"), t = th && (th.querySelector(".thdname, .mltrsubj") || th.querySelector(".menvv"));
  const plat = th ? ((th.className.match(/plat-([a-z0-9_]+)/) || [])[1] || "") : "";
  const thread_open = t ? `${String(t.textContent || "").trim().slice(0, 48)} (${plat})` : "";
  const screen = S.screen || "list", kind = (screen === "list" && S.inboxKind) || "all", platform = S.platFilter || "all";
  const mb = (data || {}).mailbox || {}, folder = platform === "email" ? String(mb.shown_as || mb.role || mb.folder || "INBOX").slice(0, 40) : "", tab = screen === "group" ? String((data.group || {}).tab || "chat") : "";
  try{ Promise.resolve(ctx.state({thread_open, screen, kind, platform, folder, tab}, {applied: true})).catch(()=>{}); }catch(_){}
}

function _paint(root, data, ctx){
  S.T = (ctx && typeof ctx.t === "function") ? ctx.t : null;
  S.LANG = (ctx && ctx.lang) || "en";
  injectStyles();
  const platforms=data.platforms||{};
  const items=data.items||[];
  const rerender=()=>render(root, data, ctx);
  const connectedCount = ORDER.filter(pl=>(platforms[pl]||{}).status==="connected").length;

  // A pushed VIEW (V2-543) applies only when its witness counter moves: «vuelve a la lista principal» /
  // «solo el WhatsApp» land even when repeated, and a plain repaint never yanks the operator's own choice.
  // V2-626 — it goes through the SAME door as a click, so the body follows the header by itself; and it is
  // resolved BEFORE `connect_focus` on purpose, so that when one payload carries both, the more specific
  // request (open THIS connector's wizard) is the one left standing.
  const pushed = data.view || null;
  if(pushed && Number(pushed.n||0) > 0 && Number(pushed.n) !== S.viewN){
    S.viewN = Number(pushed.n);
    selectPlatform(pushed.platform);
    if(pushed.kind && pushed.platform) _chatKind[pushed.platform] = pushed.kind;   // show_view {kind}: the list's filter
    if(pushed.kind) S.inboxKind = pushed.kind;                                     // …and the one inbox's
  }
  const at = JSON.stringify(data.active_chat || null); if(at !== S.atShown){ S.atShown = at; S.settingsOpen = false; }   // Settings is left by a lens move and by a conversation opened or closed

  // V2-622 — an open thread/mail already carries its OWN header (platform + contact/subject + "← Volver");
  // the dashboard header below (inbox count, every platform dot, connectors/settings/clear) stacked ABOVE
  // that is not a second control surface, it is dead weight — on a hard refresh, with nothing to scroll past
  // to hide it, it read as two headers glued together (operator screenshot, 2026-09-08). Checked here, before
  // the dashboard header is even built, so it never gets appended for these two screens.
  const showChannels = connectedCount===0;
  const mbox = data.mailbox || null;
  const mailThread = data.active_chat && data.active_chat.platform === "email";
  const chatOpen = data.active_chat && !mailThread;              // an open chat wins over a mail screen left behind
  const mailScreen = !chatOpen && (S.platFilter === "email" || S.newMail || mailThread || (mbox && mbox.draft && (data.drafts || {})[mbox.draft]));
  // V2-955 M3 — the chats are ONE inbox and a conversation, painted by pane; the mail section keeps its own client
  // (until the mail card takes it), and so does the first «connect a channel» screen.
  if(!showChannels && !mailScreen){ _panes(root, data, ctx); return; }
  root._mx = null;
  root.className="hb-msg";
  root.textContent="";
  const fItems = S.platFilter ? items.filter(it=>it.platform===S.platFilter) : items.filter(it=>it.highlight);
  S.screen = "list";
  if(mailThread){
    // A mail opened from the archive or by voice is read as a letter (V2-680), on the mail section's own screen.
    S.screen = "thread";
    root.classList.add("full");
    root.appendChild(threadView(data.active_chat, data.active_items||[], data, ctx, rerender, data.thread_meta||null));
    return;
  }
  // The mail section's own full-card screens (mailbox.py): a draft being finished, then one message open.
  const mb = data.mailbox || null;
  const draftKey = (mb && mb.draft && (data.drafts || {})[mb.draft]) ? mb.draft : null;
  // A new message whose Save/Send is on its way settles from the state: saved → the draft it became (or, sent,
  // the folder); refused → the same screen with his text and the reason.
  const pn = mb && mb.note;
  if(S.newMail && S.newMail.pending && pn && pn.at * 1000 >= S.newMail.pending - 1500){
    if(pn.key === "saved" || pn.key === "sent") S.newMail = null; else S.newMail.pending = null;
  }
  if(!showChannels && (S.newMail || draftKey)){
    S.screen = "compose";
    root.classList.add("full");
    root.appendChild(draftEditor(S.newMail || data.drafts[draftKey], S.newMail ? null : draftKey,
      mb || {folders:[], folder:"INBOX", role:"inbox", rows:[]}, data, ctx, mailAct(ctx, data, rerender), rerender));
    return;
  }
  if(!showChannels && S.platFilter==="email" && mb && mb.open){
    S.screen = "letter";
    root.classList.add("full");
    root.appendChild(mailMessage(mb, data, ctx, mailAct(ctx, data, rerender), rerender));
    return;
  }
  const openMailItem = (!showChannels && S.platFilter==="email" && S.openMail!=null)
    ? (fItems.find(x=>mailKey(x)===S.openMail) || items.find(x=>mailKey(x)===S.openMail))
    : null;
  if(openMailItem){
    S.screen = "letter";
    root.classList.add("full");
    root.appendChild(mailDetail(openMailItem, data, ctx, ()=>{ S.openMail=null; rerender(); }, rerender));
    return;
  }

  _paintHeader(root, data, ctx, items, platforms, connectedCount, rerender);
  _paintBody(root, data, ctx, items, fItems, platforms, showChannels, rerender);
}

// Everything below the dashboard header on the legacy path: the «connect a channel» screen, settings, and the mail
// section's client (the chats are the panes below).
function _paintBody(root, data, ctx, items, fItems, platforms, showChannels, rerender){
  if(S.settingsOpen){ S.screen = "settings"; root.appendChild(settingsPanel(platforms, data, ctx, rerender)); }
  if(showChannels){
    if(!S.settingsOpen) S.screen = "connect";
    root.appendChild(connectPrompt(platforms, ctx));
    return;
  }
  const crit = (data.lens_criteria || {}).email;
  if(crit){
    root.appendChild(criteriaBar("email", crit, ctx));
    const rows = (data.activity_chats || []).filter(r=> r.platform === "email");
    if(rows.length) root.appendChild(activityList(rows, ctx));
    else root.appendChild(el("div","empty", tt("no_activity", null, "Sin conversaciones guardadas con actividad en ese período") +
      tt("no_activity_hint", null, " — «Traer del conector» las pide de verdad")));
    return;
  }
  // The mail section is a MAIL CLIENT (mailbox.py): the rail and the list fill the card and scroll each on its own.
  root.classList.add("full");
  if(!S.settingsOpen) S.screen = "mail";
  root.appendChild(mailClient(data, ctx, rerender));
}

// ── The chats, by pane (V2-955 M3) ───────────────────────────────────────────────────────────────────────────
// The list and the conversation are two panes, each repainted only when ITS slice of the data changed; a card at
// least TWO_PANES_PX wide shows both side by side, a narrower one (a phone) shows one at a time. A tap paints first
// and then tells the card: a row opens its conversation's pane at once, its messages arrive with the card's answer.
const TWO_PANES_PX = 720;

function _conv(data){
  const a = data.active_chat;
  if(!a) return null;
  return (data.inbox || []).find(c => (c.chats || []).some(h => h.platform === a.platform && String(h.chatId) === String(a.chatId))) || null;
}

function _panes(root, data, ctx){
  root._last = {data, ctx};
  if(!root._mx || !root.contains(root._mx.list)){
    root.textContent = "";
    const top = root.appendChild(el("div", "mxtop"));
    const body = el("div", "mxbody"), list = body.appendChild(el("div", "mxlist")), thread = body.appendChild(el("div", "mxthread"));
    root.appendChild(body);
    root._mx = {top, list, thread, ls: "", ts: ""};
    if(typeof ResizeObserver === "function" && !root._ro){
      let wide = null;
      root._ro = new ResizeObserver(() => { const w = root.clientWidth >= TWO_PANES_PX;
        if(wide !== null && w !== wide && root._last) render(root, root._last.data, root._last.ctx); wide = w; });
      root._ro.observe(root);
    }
  }
  const mx = root._mx, two = (root.clientWidth || window.innerWidth) >= TWO_PANES_PX;
  const repaint = () => { mx.ls = mx.ts = ""; const l = root._last; render(root, l.data, l.ctx); };
  S.repaint = repaint; S.root = root;
  S.soft = () => { const l = root._last; render(root, l.data, l.ctx); };     // each pane repaints only if its slice moved
  S.paintWith = d => render(root, d, root._last.ctx);
  const cx = ctx;
  // The place his hand asked for, while its answer is on the road (`going.js`): his conversation, or the list.
  const g = S.going || null, at = data.active_chat, toList = !!(g && g.place === "list");
  const there = g && g.conv && at && (g.conv.chats || []).some(h => h.platform === at.platform && String(h.chatId) === String(at.chatId));
  const pend = g && g.conv && !there ? g.conv : null;
  const slow = !!(g && performance.now() - g.at >= LOADING_AFTER_MS), late = !!(pend && slow);
  // What he is shown: the last view given, moved to the place he asked for while its answer is on the road — a tab
  // of the open group (the group comes whole on every tab), a face of the list (its rows, or the frame until they come).
  if(g && g.place === "tab" && data.group) data = {...data, group: {...data.group, tab: g.tab}};
  if(g && g.place === "new") data = {...data, new_chat: !g.kind ? null : data.new_chat ? {...data.new_chat, mode: g.kind}
                                                       : {mode: g.kind, q: "", rows: [], waiting: slow ? "late" : "soon"}};
  const conv = toList ? null : (pend || _conv(data));
  const open = !toList && !!(at || pend);
  root.className = "hb-msg mx" + (two ? " two" : "") + (open ? " open" : "");
  S.screen = S.settingsOpen ? "settings" : open ? (data.group ? "group" : "thread") : "list";
  if(S.offering && S.screen === "settings") offer("");       // he left the list: a link he was about to send is withdrawn
  const ls = JSON.stringify([data.inbox, data.platforms, S.platFilter, S.inboxKind, S.searchOpen, S.inboxQuery, conv && conv.key, S.settingsOpen, two, data.new_chat, S.offering]);
  if(ls !== mx.ls){
    mx.ls = ls;
    const b = band(data, cx, repaint, two); mx.top.replaceWith(b); mx.top = b;
    listPane(mx.list, data, cx, c => _openConv(root, c, cx), repaint, conv && conv.key);
    if(S.settingsOpen) mx.list.appendChild(settingsPanel(data.platforms || {}, data, cx, repaint));
  }
  const ts = JSON.stringify([data.active_chat, data.active_items, data.thread_meta, data.group, data.opening, data.outbox,
                             S.quote && S.quote.id, pend && pend.key, late, toList, two]);
  if(ts !== mx.ts){
    mx.ts = ts;
    const plat = pend ? (pend.last || {}).platform : (at && !toList ? at.platform : "");
    mx.thread.className = "mxthread thread" + (plat ? " plat-" + plat : "");
    if(pend) _pending(mx.thread, pend, cx, late);
    else if(at && !toList) convPane(mx.thread, data, cx, conv);
    else { mx.thread.textContent = ""; if(two) mx.thread.appendChild(el("div", "mxempty", tt("pick_chat", null, "Elige una conversación"))); }
  }
}

// What a tap on a row paints before the card answers: what this page last showed of it, or its own header — with
// «opening» only once the answer is slower than `LOADING_AFTER_MS` (a fast answer never shows a loading line).
function _pending(pane, conv, ctx, late){
  const seen = _seen[conv.key];
  const data = {active_chat: {platform: conv.last.platform, chatId: conv.last.chatId}, active_items: seen ? seen.items : [],
                opening: !seen, quiet: !seen && !late, group: seen ? seen.group : null,
                thread_meta: seen ? seen.meta : {key: conv.key, name: conv.name, platforms: conv.platforms, chats: conv.chats}};
  convPane(pane, data, ctx, conv);
}

function _openConv(root, conv, ctx){
  S.quote = null;
  const last = conv.last || {};
  nav(ctx, {place: "conv", conv}, "open", {platform: last.platform, chatId: last.chatId});
}
