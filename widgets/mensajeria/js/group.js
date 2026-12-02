// js/group.js — An open GROUP: the tabs (Chat · Members · Files) over the one platform-agnostic model `data.group`
// (groups.py), and its two non-chat panes. WhatsApp and Telegram are this same view with each platform's details
// (`SCREEN`): what a member's second line shows and how the admin mark reads. The Chat tab is the thread itself.
// SECURITY: names come from the platform (untrusted) — textContent only.
import { tt } from "./state.js";
import { el } from "./dom.js";
import { fmtWhen, mediaBlock } from "./media.js";
import { icon } from "./glyph.js";
import { memberActions } from "./groupinfo.js";
import { searching, toTab } from "./going.js";

// One entry per platform screen: adding a platform's group screen is one entry here.
const SCREEN = {
  whatsapp: {
    sub: m => m.phone ? "+" + m.phone : "",
    admin: a => a ? tt("group_admin", null, "Admin del grupo") : "",
  },
  telegram: {
    sub: m => m.handle ? "@" + m.handle : (m.phone ? "+" + m.phone : ""),
    admin: a => a === "owner" ? tt("group_owner", null, "propietario") : (a ? tt("group_admin_short", null, "admin") : ""),
  },
};
const screenOf = p => SCREEN[p] || SCREEN.whatsapp;

export const TABS = [["chat", "Chat"], ["members", "Miembros"], ["files", "Archivos"], ["info", "Info"]];

// The tab strip: a click is the same `open {tab}` a voice order sends, so both land on one server state.
export function groupTabs(group, ctx){
  const bar = el("div", "gtabs");
  TABS.forEach(([id, label])=>{
    const n = id === "members" ? (group.members_total == null ? group.members.length : group.members_total)
      : (id === "files" ? group.files.length : 0);
    const b = el("button", "gtab" + (group.tab === id ? " on" : ""), tt("group_tab_" + id, null, label) + (n ? " · " + n : ""));
    b.onclick = ()=>{ if(group.tab !== id) toTab(ctx, id); };
    bar.appendChild(b);
  });
  return bar;
}

function initials(name){
  const w = String(name || "").trim().split(/\s+/).filter(x => /^\p{L}/u.test(x));
  if(!w.length) return "👤";
  return ((w[0] || "?")[0] + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase();
}

// THE MEMBERS FACE (V2-955 M5b): ONE page of the list, searched and paged on the SERVER (`open {tab: members, search,
// more}`: the same act the voice sends), with the honest counts and states the model carries. Typing asks at most
// every SEARCH_MS and its answer is this face alone (`group_members`), painted in place; what he is typing survives
// a repaint of the card (`TYPED`). A long page is drawn in windows of WINDOW rows as it is scrolled.
const SEARCH_MS = 250, WINDOW = 60;
const TYPED = { key: "", q: "", focus: false, at: 0, timer: 0, blurred: 0 };
const REPAINT_MS = 80;      // a blur this close before the face is built again is the repaint taking the box away, not him
const count = n => { try{ return Number(n).toLocaleString(); }catch(_){ return String(n); } };
const label = p => p ? p[0].toUpperCase() + p.slice(1) : "";

function memberRow(m, sc){
  const row = el("div", "gmem");
  const name = m.name || sc.sub(m) || tt("member_unknown", null, "Sin nombre");
  row.appendChild(el("span", "gava", initials(name)));
  const txt = el("div", "gtxt");
  txt.appendChild(el("div", "gname", name));
  const sub = m.name ? sc.sub(m) : "";
  if(sub) txt.appendChild(el("div", "gsub", sub));
  row.appendChild(txt);
  if(m.me) row.appendChild(el("span", "gadm gme", tt("member_you", null, "tú")));
  const adm = sc.admin(m.admin);
  if(adm) row.appendChild(el("span", "gadm", adm));
  const items = sc.more ? sc.more(m) : [];        // what he may do to this member (`groupinfo.memberActions`)
  if(items.length){
    const b = row.appendChild(el("button", "gmore2")); b.appendChild(icon("more"));
    b.setAttribute("aria-label", tt("member_actions", {name}, "Acciones para {name}"));
    b.onclick = e => sc.menu(e, items);
  }
  return row;
}

// The rows, a window at a time: the next WINDOW is drawn when its sentinel nears the view (all at once where the
// browser has no observer).
function drawRows(body, rows, sc){
  let at = 0;
  const more = ()=>{
    const end = Math.min(rows.length, at + WINDOW);
    for(; at < end; at++) body.insertBefore(memberRow(rows[at], sc), sentinel);
    if(at >= rows.length){ io && io.disconnect(); sentinel.remove(); }
  };
  const sentinel = body.appendChild(el("div", "gsent"));
  const io = typeof IntersectionObserver === "undefined" ? null
    : new IntersectionObserver(es => { if(es.some(e => e.isIntersecting)) more(); }, {rootMargin: "400px"});
  more();
  if(io && at < rows.length) io.observe(sentinel); else while(at < rows.length) more();
}

function paintMembers(body, g, ctx){
  body.textContent = "";
  const say = (cls, text) => body.appendChild(el("div", cls, text));
  const total = g.members_total, shown = g.members.length, q = g.members_q || "";
  if(g.members_state === "hidden"){
    say("empty", tt("members_hidden", {platform: label(g.platform), when: fmtWhen(g.members_hidden_at)},
      "{platform} no deja ver quién está en este grupo (comprobado {when})"));
    return;
  }
  if(g.members_state === "failed"){
    say("empty", tt("members_error", null, "No han llegado los miembros: ") + (g.members_error || ""));
    const again = body.appendChild(el("button", "gmore", tt("members_retry", null, "Reintentar")));
    again.onclick = ()=> ask(body, g, ctx, {retry: true});
    return;
  }
  if(!shown){
    say("empty", g.members_state === "loading" ? tt(q ? "members_searching" : "members_loading", null, q ? "Buscando…" : "Pidiendo los miembros…")
      : q ? tt("members_no_match", {q}, "Nadie coincide con «{q}»") : tt("members_none", null, "Sin miembros visibles"));
    return;
  }
  say("ghead", q ? tt("members_matched", {n: count(g.members_matched), q, total: count(total)}, "{n} coinciden con «{q}» (de {total})")
    : tt("members_shown", {shown: count(shown), total: count(total == null ? shown : total)}, "{shown} de {total} miembros"));
  if(g.members_cap) say("ghead", tt("members_cap", {platform: label(g.platform), cap: count(g.members_cap), total: count(total)},
    "{platform} solo deja listar {cap} de {total}"));
  if(g.members_beyond) say("ghead", tt("members_beyond", {n: count(g.members_beyond)}, "{n} más no están en esta lista"));
  const more = memberActions(g, ctx, ctx.pane);
  drawRows(body, g.members, more && ctx.menu ? {...screenOf(g.platform), more, menu: ctx.menu} : screenOf(g.platform));
  if(g.members_state === "loading") say("ghead", tt("members_loading", null, "Pidiendo los miembros…"));
  if(g.members_more){
    const b = body.appendChild(el("button", "gmore", tt("members_more", null, "Cargar más")));
    b.setAttribute("aria-label", tt("members_more_label", null, "Cargar más miembros"));
    b.onclick = ()=>{ b.disabled = true; ask(body, g, ctx, {more: true}); };
  }
}

// One act of the face: its answer is the face itself, painted here; the card's own repaint follows with the same rows.
function ask(body, g, ctx, extra){
  if(!ctx || !ctx.action) return;
  const box = "search" in extra && body.parentNode ? body.parentNode.querySelector(".gsearch") : null;
  searching(box, ctx.action("open", {tab: "members", ...extra})).then(res=>{
    const gm = res && res.group_members;
    if(gm && body.isConnected && gm.id === g.id) paintMembers(body, {...g, ...gm}, ctx);
  });
}

export function membersPane(group, ctx){
  const box = el("div", "tl gpane");
  const key = group.platform + ":" + group.id;
  box.dataset.scrollKey = "group:members:" + key;
  if(TYPED.key !== key){ clearTimeout(TYPED.timer); Object.assign(TYPED, {key, q: group.members_q || "", focus: false, blurred: 0}); }
  const typing = TYPED.focus || performance.now() - TYPED.blurred < REPAINT_MS;
  const body = el("div", "gbody");
  if(group.members_state !== "hidden"){
    const inp = el("input", "gsearch");
    inp.type = "search"; inp.value = typing ? TYPED.q : (group.members_q || "");
    inp.placeholder = tt("members_search", null, "Buscar un miembro");
    inp.setAttribute("aria-label", inp.placeholder);
    inp.oninput = ()=>{
      TYPED.q = inp.value; TYPED.at = inp.selectionStart || 0;
      clearTimeout(TYPED.timer);
      TYPED.timer = setTimeout(()=> ask(body, group, ctx, {search: TYPED.q}), SEARCH_MS);
    };
    inp.onfocus = ()=>{ TYPED.focus = true; };
    inp.onblur = e =>{ TYPED.focus = false; TYPED.blurred = e.relatedTarget ? 0 : performance.now(); };
    box.appendChild(inp);
    if(typing) setTimeout(()=>{ if(inp.isConnected){ inp.focus(); try{ inp.setSelectionRange(TYPED.at, TYPED.at); }catch(_){} } }, 0);
  }
  box.appendChild(body);
  paintMembers(body, group, ctx);
  return box;
}

export function filesPane(group){
  const box = el("div", "tl gpane");
  box.dataset.scrollKey = "group:files:" + group.platform + ":" + group.id;
  if(!group.files.length){
    box.appendChild(el("div", "empty", tt("files_none", null, "Ningún archivo en lo que tengo guardado de este grupo")));
    return box;
  }
  const grid = el("div", "gfiles");
  group.files.forEach(f=>{
    const cell = el("div", "gfile" + (f.type === "image" || f.type === "video" ? " vis" : ""));
    const media = mediaBlock({media: [f], mediaType: f.type}, "");
    if(!media) return;
    cell.appendChild(media);
    cell.appendChild(el("div", "gsub", [f.from, fmtWhen(f.ts)].filter(Boolean).join(" · ")));
    grid.appendChild(cell);
  });
  box.appendChild(grid);
  return box;
}

// The group screen's own rules, design-system tokens first; the platform accent marks the open tab.
export const GROUP_CSS = `
  .hb-msg .gtabs{display:flex;gap:var(--sp-1,4px);padding:var(--sp-1,4px) 0;border-bottom:1px solid var(--hb-line,#e3e8f0);flex:0 0 auto}
  .hb-msg .gtab{flex:1 1 0;border:0;border-bottom:2px solid transparent;background:transparent;cursor:pointer;
    padding:var(--sp-2,8px) var(--sp-1,4px);font-size:var(--fs-ui,14px);color:var(--hb-muted,#5b6b82)}
  .hb-msg .gtab:hover{background:var(--hb-hover,#eef3f9)}
  .hb-msg .gtab.on{color:var(--hb-ink,#0d1622);font-weight:600;border-bottom-color:var(--hb-accent,#3D6FE0)}
  .hb-msg .plat-whatsapp .gtab.on{border-bottom-color:#16B8A6}
  .hb-msg .plat-telegram .gtab.on{border-bottom-color:#2AABEE}
  .hb-msg .ghead{font-size:var(--fs-micro,12px);color:var(--hb-muted-2,#7d8a9c);padding:var(--sp-2,8px) 2px}
  .hb-msg .gmem{display:flex;gap:var(--sp-2,8px);align-items:center;padding:var(--sp-2,8px) 2px;border-bottom:1px solid var(--hb-line-subtle,#eef1f6)}
  .hb-msg .gava{flex:0 0 auto;width:34px;height:34px;border-radius:50%;display:flex;align-items:center;justify-content:center;
    font-size:var(--fs-micro,12px);font-weight:600;color:var(--hb-muted,#3a4757);background:var(--hb-hover,#eef3f9)}
  .hb-msg .gtxt{flex:1 1 auto;min-width:0}
  .hb-msg .gname{font-size:var(--fs-ui,14px);color:var(--hb-ink,#0d1622);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-msg .gsub{font-size:var(--fs-micro,12px);color:var(--hb-muted-2,#7d8a9c);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-msg .gadm{flex:0 0 auto;font-size:11px;padding:1px var(--sp-2,8px);border-radius:var(--hb-r-s,8px);border:1px solid var(--hb-line,#e3e8f0);color:var(--hb-muted,#5b6b82)}
  .hb-msg .plat-whatsapp .gadm{color:#0f766e;border-color:#16B8A6}
  .hb-msg .plat-telegram .gadm{color:#1d7fb8;border-color:#2AABEE}
  .hb-msg .gsearch{width:100%;box-sizing:border-box;margin:var(--sp-2,8px) 0 0;padding:var(--sp-2,8px);font-size:var(--fs-ui,14px);
    border:1px solid var(--hb-line,#e3e8f0);border-radius:var(--hb-r-s,8px);background:var(--hb-surface,#fff);color:var(--hb-ink,#0d1622)}
  .hb-msg .gmore{display:block;width:100%;margin:var(--sp-2,8px) 0;padding:var(--sp-2,8px);min-height:44px;cursor:pointer;
    border:1px solid var(--hb-line,#e3e8f0);border-radius:var(--hb-r-s,8px);background:transparent;color:var(--hb-ink,#0d1622);font-size:var(--fs-ui,14px)}
  .hb-msg .gmore:disabled{opacity:.5;cursor:default}
  .hb-msg .gsent{height:1px}
  .hb-msg .gfiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:var(--sp-2,8px);padding:var(--sp-2,8px) 0}
  .hb-msg .gfile{min-width:0}
  .hb-msg .gfile .matt,.hb-msg .gfile .mvid{width:100%;max-width:none;max-height:none;aspect-ratio:1/1;object-fit:cover;border-radius:var(--hb-r-s,8px)}
`;
