// js/chats.js — The ACTIVITY view (V2-624) and the CHAT LISTS: criteria bar, a platform's chat list, the «Nuevo» form, grouped chats.
// Moved verbatim out of widget.js (refactor2710-12).
import { _chatKind, _chatQuery, _newForm, tt } from "./state.js";
import { actionIcon, el, iconButton, markBusy, platformChip, splitBody } from "./dom.js";
import { displayBody, fmtWhen } from "./media.js";
import { attachControls } from "./compose.js";

// CHAT list (simple profile, default): one item per conversation instead of per message. Shows name, pending
// count, and the last message as preview. Click, or [[msg.open:N]] by voice, enters the full thread.
// ── ACTIVITY view (V2-624) ──────────────────────────────────────────────────
// A lens whose platform carries a view CRITERION («conversaciones con actividad en las últimas 72 h») lists
// CONVERSATIONS from the thread store — movement includes what he already read and what he himself sent —
// instead of the pending inbox. The criterion is per-platform STATE the operator set, so it is VISIBLE (a bar
// with a ✕), never a silent mode; without one, the lens stays byte-for-byte the classic pending view.
export function fmtWindow(h){
  const n = Number(h||0);
  if(n <= 48) return tt("last_f", null, "últimas ") + Math.round(n) + " h";
  return tt("last_m", null, "últimos ") + Math.round(n/24) + tt("_days", null, " días");
}

export function criteriaBar(platform, crit, ctx){
  const bar = el("div","critrow"); bar.appendChild(critChip(platform, crit, ctx)); return bar;
}

export function activityList(rows, ctx){
  const wrap = el("div","tl");
  rows.forEach(c=>{
    const row = el("div","trow chatrow");
    const lead = el("span","tlead");
    lead.style.background = c.unread ? "var(--hb-accent,#3D6FE0)" : "transparent";
    row.appendChild(lead);
    const main = el("div","tmain");
    const head = el("div","thead");
    head.appendChild(platformChip(c.platform));
    head.appendChild(el("span","tfrom", c.name));
    if(c.unread) head.appendChild(el("span","tcount", String(c.unread)));
    if(c.isGroup) head.appendChild(el("span","tpara",tt("group", null, "· grupo")));
    const when = fmtWhen(c.lastTs);
    if(when) head.appendChild(el("span","twhen", when));
    main.appendChild(head);
    const who = c.lastFrom ? c.lastFrom + ": " : "";
    main.appendChild(el("div","tprev", who + displayBody(c.lastBody, c.lastMediaType)));
    row.appendChild(main);
    row.onclick = ()=> { ctx.top(); ctx.action("open", {platform: c.platform, chatId: c.chatId}); };
    wrap.appendChild(row);
  });
  return wrap;
}

export const KIND_FILTERS = {
  whatsapp: ["all", "unread", "person", "group"],
  telegram: ["all", "unread", "person", "group", "channel"],
};

export function chatRowMatches(r, kind, q){
  if(kind === "unread" && !(r.unread || r.pending)) return false;
  if(kind === "person" || kind === "group" || kind === "channel"){ if((r.kind || "person") !== kind) return false; }
  if(q){
    const hay = ((r.name || "") + " " + (r.preview || "")).toLowerCase();
    if(!hay.includes(q)) return false;
  }
  return true;
}

// One row of a platform's list, shaped like the app it stands for: the avatar, the name and the time on one line,
// the last message and the unread badge on the next.
export function platformChatRows(platform, rows, ctx, drafts){
  const wrap = el("div","tl");
  rows.forEach(c=>{
    const row = el("div","trow chatrow cxrow" + (c.archived ? " cxarch" : ""));
    row.appendChild(avatar(c));
    const main = el("div","tmain");
    const head = el("div","thead");
    head.appendChild(el("span","tfrom", c.name));
    if(c.forMe) head.appendChild(el("span","cxforme",tt("for_you", null, "para ti")));
    if(c.muted){ const m = el("span","cxtag"); m.appendChild(actionIcon("bellOff")); m.title = tt("muted_chat", null, "Silenciado"); head.appendChild(m); }
    if(c.archived) head.appendChild(el("span","cxtag",tt("archived", null, "archivado")));
    const count = c.unread || c.pending || 0;
    const when = fmtWhen(c.ts);
    if(when) head.appendChild(el("span","twhen" + (count ? " on" : ""), when));
    main.appendChild(head);
    const line = el("div","cxline");
    const d = drafts && drafts.byChat[String(c.chatId)];
    const mine = c.fromMe ? tt("you_prefix", null, "Tú: ") : "";
    line.appendChild(d ? draftPreview(d) : el("div","tprev", mine + displayBody(c.preview, c.mediaType)));
    if(count) line.appendChild(el("span","tcount" + (c.urgent ? " urgent" : ""), String(count)));
    main.appendChild(line);
    row.appendChild(main);
    row.onclick = ()=> { ctx.top(); ctx.action("open", {platform: platform, chatId: c.chatId}); };
    wrap.appendChild(row);
  });
  return wrap;
}

// The photo the connector gave, else the first letter of the name (a group or a channel wears its own mark).
function avatar(c){
  if(c.photo && String(c.photo).match(/^(\/widgets\/|data:image\/)/)){
    const ph = document.createElement("img"); ph.className = "cxava"; ph.src = c.photo; ph.alt = ""; return ph;
  }
  const a = el("span","cxava cxini" + (c.kind && c.kind !== "person" ? " k-" + c.kind : ""));
  if(c.kind === "group") a.appendChild(actionIcon("users"));
  else if(c.kind === "channel") a.appendChild(actionIcon("megaphone"));
  else a.textContent = (String(c.name || "").trim().match(/\p{L}|\p{N}/u) || ["·"])[0].toUpperCase();
  return a;
}

// A conversation of the ACTIVITY view (thread store, V2-624) in the shape of a chat-list row.
function asListRow(a){
  return {chatId: a.chatId, name: a.name, kind: a.isGroup ? "group" : "person", ts: a.lastTs, unread: a.unread,
          preview: (a.lastFrom ? a.lastFrom + ": " : "") + (a.lastBody || ""), mediaType: a.lastMediaType};
}

// «Nuevo chat» / «Nuevo grupo»: the same doors the voice uses (`send_to`, `create_group`), with the same
// resolution of who is who — an unknown or ambiguous name comes back as the action's own sentence, shown here.
export function newForm(platform, mode, ctx, close){
  const f = el("div","newform");
  const err = el("div","newerr");
  const files = [];
  const name = document.createElement("input");
  const who = document.createElement("input");
  const text = document.createElement("textarea"); text.rows = 3;
  if(mode === "group"){
    name.placeholder = tt("group_name", null, "Nombre del grupo");
    who.placeholder = tt("group_members", null, "Personas (separadas por comas)");
    text.placeholder = tt("group_first", null, "Primer mensaje (opcional)");
    f.append(name, who, text);
  } else {
    who.placeholder = tt("new_to", null, "Para: nombre del contacto");
    text.placeholder = tt("new_text", null, "Mensaje");
    f.append(who, text);
  }
  const att = attachControls(ctx, files, ()=>{});
  const go = el("button","bt bt-primary", mode === "group" ? tt("group_create", null, "Crear grupo") : tt("send", null, "Enviar ➤"));
  const cancel = el("button","bt", tt("cancel", null, "Cancelar"));
  cancel.onclick = close;
  go.onclick = async ()=>{
    err.textContent = ""; go.disabled = true;
    const names = files.map(x=>x.name);
    const res = mode === "group"
      ? await ctx.action("create_group", {platform, name: name.value.trim(),
          members: who.value.split(",").map(x=>x.trim()).filter(Boolean), text: text.value.trim(), files: names})
      : await ctx.action("send_to", {contact: who.value.trim(), channel: platform, text: text.value.trim(), files: names});
    go.disabled = false;
    if(res && res.ok === false){ err.textContent = res.message || res.error || tt("new_failed", null, "No se ha podido"); return; }
    close();
  };
  const row = el("div","row"); row.append(err, att.btn, att.input, cancel, go);
  f.append(att.row, row);
  return f;
}

// The first screen of a platform, like its own app: the kind tabs, the search, then the conversations newest first.
// A view criterion (`window_h`, V2-624) narrows THIS list to the chats that moved in that window — a chip with its ✕
// beside the search, never a screen of its own that hides the tabs. A tab is the act the voice takes (`show_view {kind}`).
export function platformChats(platform, v, ctx, held, crit, activity){
  const drafts = draftsByChat(held, v.rows);
  const box = el("div","cxwrap");
  const nb = el("div","cxnew");
  const formSlot = el("div");
  const openForm = (mode)=>{
    _newForm[platform] = _newForm[platform] === mode ? null : mode;
    formSlot.replaceChildren();
    if(_newForm[platform]) formSlot.appendChild(newForm(platform, mode, ctx, ()=>{ _newForm[platform] = null; formSlot.replaceChildren(); }));
  };
  const iconBtn = (icon, label)=>{ const b = el("button","cxnewbt"); b.type = "button"; b.title = label;
    b.setAttribute("aria-label", label); b.append(actionIcon(icon)); return b; };
  const nc = iconBtn("pencil", tt("new_chat", null, "Nuevo chat")); nc.onclick = ()=> openForm("chat");
  const ng = iconBtn("users", tt("new_group", null, "Nuevo grupo")); ng.onclick = ()=> openForm("group");
  nb.append(nc, ng);
  if(_newForm[platform]) formSlot.appendChild(newForm(platform, _newForm[platform], ctx, ()=>{ _newForm[platform] = null; formSlot.replaceChildren(); }));

  // What the list holds: the connector's list, and under a criterion only what moved in its window (plus a
  // conversation the thread store saw move that the list has not paged in yet).
  let all = v.rows || [];
  if(crit){
    const cutoff = Date.now() / 1000 - Number(crit.window_h || 0) * 3600;
    const ids = new Set(all.map(r=> String(r.chatId)));
    all = all.filter(r=> Number(r.ts || 0) >= cutoff)
      .concat((activity || []).filter(a=> !ids.has(String(a.chatId))).map(asListRow))
      .sort((a, b)=> Number(b.ts || 0) - Number(a.ts || 0));
  }
  const labels = {all: tt("kind_all", null, "Todos"), unread: tt("kind_unread", null, "No leídos"),
                  person: tt("kind_person", null, "Personas"), group: tt("kind_group", null, "Grupos"),
                  channel: tt("kind_channel", null, "Canales")};
  const tabs = el("div","hb-tabs cxtabs");
  tabs.setAttribute("role", "tablist");
  const listBox = el("div","cxlist");
  const fill = ()=>{
    const k = _chatKind[platform] || "all";
    const q = (_chatQuery[platform] || "").trim().toLowerCase();
    const rows = all.filter(r=> chatRowMatches(r, k, q));
    const lone = crit ? [] : drafts.lone.filter(d=> chatRowMatches({name: draftName(d), kind: "person"}, k === "unread" ? "all" : k, q));
    listBox.replaceChildren();
    if(lone.length) listBox.appendChild(draftRows(lone, ctx));
    if(rows.length) listBox.appendChild(platformChatRows(platform, rows, ctx, drafts));
    else if(!crit && (v.loading || !v.asked)) listBox.appendChild(el("div","empty",tt("chats_loading", null, "Cargando tus chats…")));
    else if(crit && !q && k === "all") listBox.appendChild(el("div","empty", tt("no_activity", null, "Sin conversaciones guardadas con actividad en ese período")));
    else listBox.appendChild(el("div","empty", (q || k !== "all")
      ? tt("chats_none_match", null, "Ningún chat de los cargados coincide")
      : tt("chats_none", null, "No hay chats todavía")));
  };
  const unread = all.filter(r=> r.unread || r.pending).length;
  (KIND_FILTERS[platform] || KIND_FILTERS.whatsapp).forEach(k=>{
    const on = k === (_chatKind[platform] || "all");
    const b = el("button","hb-tab cxtab" + (on ? " is-on" : ""), labels[k]);
    b.type = "button"; b.setAttribute("role", "tab"); b.setAttribute("aria-selected", String(on));
    if(k === "unread" && unread) b.appendChild(el("span","cxtabn", String(unread)));
    b.onclick = ()=>{ _chatKind[platform] = k;
      tabs.querySelectorAll(".cxtab").forEach(x=>{ x.classList.toggle("is-on", x === b); x.setAttribute("aria-selected", String(x === b)); });
      fill(); ctx.action("show_view", {platform, kind: k}); };   // the same act his voice takes
    tabs.appendChild(b);
  });
  const tabRow = el("div","cxtabrow"); tabRow.append(tabs, nb);

  const bar = el("div","cxbar");
  const search = el("input","cxsearch");
  search.type = "search";
  search.placeholder = tt("chats_search", null, "Buscar un chat");
  search.value = _chatQuery[platform] || "";
  search.dataset.keep = "chatsearch:" + platform;
  search.oninput = ()=>{ _chatQuery[platform] = search.value; fill(); };
  bar.appendChild(search);
  if(crit) bar.appendChild(critChip(platform, crit, ctx));
  box.append(tabRow, bar, formSlot, listBox);
  fill();
  if(v.error) box.appendChild(el("div","cxnote", tt("chats_error", null, "La app no me ha dado más chats: ") + v.error));
  if(crit) return box;                                   // the window bounds the list: no paging under it
  if(v.more){
    const more = el("button","bt bt-ghost cxmore", v.loading ? tt("chats_loading_more", null, "Cargando…") : tt("chats_more", null, "Cargar más"));
    more.disabled = !!v.loading;
    more.onclick = ()=>{ more.disabled = true; more.textContent = tt("chats_loading_more", null, "Cargando…");
      ctx.action("chats_more", {platform: platform}); };
    box.appendChild(more);
  } else if((v.rows || []).length){
    box.appendChild(el("div","cxnote", platform === "whatsapp"
      ? tt("chats_end_whatsapp", null, "Son todos los chats que WhatsApp ha pasado a este dispositivo")
      : tt("chats_end", null, "No hay más chats")));
  }
  return box;
}

// The criterion as a chip (beside the search, or alone over the activity view): its window and its ✕; Telegram and
// mail can also be asked again for that window.
function critChip(platform, crit, ctx){
  const chip = el("div","critbar cxcrit");
  chip.appendChild(el("span","critlbl",tt("activity_", null, "Actividad · ") + fmtWindow(crit.window_h)));
  if(platform === "telegram" || platform === "email"){
    const f = el("button","critfetch",tt("fetch_connector", null, "⟳ Traer del conector"));
    f.type = "button"; f.title = tt("fetch_connector_hint", null, "Pedirle al conector las conversaciones con actividad en ese período");
    f.onclick = ()=>{ f.textContent = tt("fetch_asked", null, "⟳ Pedido…"); f.disabled = true;
      ctx.action("fetch_now", {platform: platform, since_hours: crit.window_h}); };
    chip.appendChild(f);
  }
  const off = el("button","critoff"); off.type = "button"; off.appendChild(actionIcon("close"));
  const word = tt("clear_criteria", null, "Quitar el criterio (volver a la vista de pendientes)");
  off.title = word; off.setAttribute("aria-label", word);
  off.onclick = ()=> ctx.action("show_view", {platform: platform, window_h: 0});
  chip.appendChild(off);
  return chip;
}

export function chatList(chats, ctx){
  const wrap = el("div","tl");
  chats.forEach(c=>{
    const row = el("div","trow chatrow");
    const lead = el("span","tlead");
    lead.style.background = c.urgencia === "alta" ? "var(--hb-risk,#e5484d)"
      : (c.dirigido_a_mi ? "var(--hb-accent,#3D6FE0)" : "transparent");
    row.appendChild(lead);

    const main = el("div","tmain");
    const head = el("div","thead");
    head.appendChild(platformChip(c.platform));
    head.appendChild(el("span","tfrom", c.name));
    if(c.count > 1) head.appendChild(el("span","tcount", String(c.count)));
    if(c.dirigido_a_mi) head.appendChild(el("span","tpara",tt("dot_for_you", null, "· para ti")));
    const when = fmtWhen(c.lastTs);
    if(when) head.appendChild(el("span","twhen", when));
    main.appendChild(head);

    const {title, rest} = splitBody(displayBody(c.lastBody, c.lastMediaType));
    main.appendChild(el("div","tprev", title ? (title+" — "+rest) : rest));
    row.appendChild(main);
    // V2-616 F2 — opening a thread swaps the whole screen (a chat list row for the thread's own header +
    // messages), so the outer card scroller has to go back to the top. Without this, a chat list left
    // scrolled down handed the fresh thread a stale scrollTop: its own header rendered scrolled PAST the
    // visible area on first paint, reported live as "se ha metido como por debajo el header del otro" — his
    // own scroll gesture only fixed it by accident, forcing the browser to reflow.
    row.onclick = ()=> { ctx.top(); ctx.action("open", {n:c.n}); };

    const acts = el("div","tacts");
    const read=iconButton("check",tt("read_whole_chat", null, "Marcar todo el chat como leído"));
    read.onclick=(ev)=>{ ev.stopPropagation(); ctx.action("readchat",{n:c.n}); };
    const mute=iconButton("mute",tt("mute_channel", null, "Silenciar este canal"));
    mute.onclick=(ev)=>{ ev.stopPropagation(); markBusy(mute); ctx.action("hide",{n:c.n}); };
    acts.append(read,mute);
    row.appendChild(acts);

    wrap.appendChild(row);
  });
  return wrap;
}

// A message he has not sent yet lives in its CONVERSATION, never as a banner over the list (operator, 2026-11-22): its
// chat's row reads «Borrador: …» (the reply box holds the text, compose.js); one to a person with no chat yet is a row.
export function draftsByChat(held, rows){
  const ids = new Set((rows || []).map(r=> String(r.chatId))), byChat = {}, lone = [];
  (held || []).forEach(d=>{ const t = d.target || {}, id = String(t.chatId || "");
    if(id && ids.has(id)) byChat[id] = d; else if(t.new) lone.push(d); });
  return {byChat, lone};
}
const draftName = d => (d.target || {}).name || (d.target || {}).to || "";
function draftPreview(d){
  const p = el("div","tprev");
  p.append(el("span","tdraft", tt("draft_prefix", null, "Borrador: ")), String(d.text || "").replace(/\s+/g, " ").trim());
  return p;
}
export function draftRows(drafts, ctx){
  const wrap = el("div","tl");
  drafts.forEach(d=>{
    const row = el("div","trow chatrow cxrow draftrow"), main = el("div","tmain"), head = el("div","thead");
    head.appendChild(el("span","tfrom", draftName(d)));
    main.append(head, draftPreview(d)); row.append(avatar({name: draftName(d)}), main);
    row.onclick = ()=> { markBusy(row); ctx.action("open_draft", {key: d.key}); };
    wrap.appendChild(row);
  });
  return wrap;
}
