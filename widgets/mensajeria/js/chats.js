// js/chats.js — The ACTIVITY criterion (V2-624: its chip, its rows) and the «Nuevo chat / Nuevo grupo» form. The chat
// lists themselves are the one inbox (`inbox.js`, V2-955 M3).
// Moved verbatim out of widget.js (refactor2710-12).
import { tt } from "./state.js";
import { actionIcon, el, platformChip } from "./dom.js";
import { displayBody, fmtWhen } from "./media.js";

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

// The criterion as a chip over the list: its window, the fetch where the transport serves one, and its ✕.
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
