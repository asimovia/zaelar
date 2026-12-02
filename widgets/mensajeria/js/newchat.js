// js/newchat.js — «Nuevo chat» and «Nuevo grupo» (V2-955 M5c-2c): HIS CONTACTS as a face of the list, over
// `data.new_chat` (picker.py). One page at a time, searched on the SERVER (`show_view {new, search, more}`: the same
// act the voice sends); a search's answer is the face alone, painted in place. Choosing a person is the existing
// `open`, by the row he chose; a group is the existing `create_group` with the people ticked, by their ids.
// A row's second line (a handle, a number) is his own address book on his own screen; the people he cannot be
// written to now are one line that opens the connectors, never greyed rows.
// The group's platform is DERIVED from what all the chosen share (a choice only when more than one fits; whoever
// lacks it is named before «Crear»), and how many it holds is the platform's declared value — no platform and no
// number is written here.
// SECURITY: names come from his contacts and the platforms (untrusted) — textContent only.
import { S, PLAT, tt } from "./state.js";
import { el } from "./dom.js";
import { brand, icon } from "./glyph.js";
import { avatar } from "./inbox.js";
import { accept } from "./composer.js";
import { nav, searching, toNew } from "./going.js";

const SEARCH_MS = 250;
let timer = 0;
const G = {rows: {}, name: "", platform: "", ref: "", gaveUp: "", timer: 0};  // the group being made: who is ticked, its name, its platform, its order
const count = n => { try{ return Number(n).toLocaleString(S.LANG); }catch(_){ return String(n); } };
const label = p => (PLAT[p] || {}).label || p;
const chosen = () => Object.values(G.rows);

// Where the group can be made: the platforms ALL the chosen share; with none shared, the one most of them have.
function platformsFor(){
  const rows = chosen(), tally = {};
  rows.forEach(r => r.platforms.forEach(p => { tally[p] = (tally[p] || 0) + 1; }));
  const shared = Object.keys(tally).filter(p => tally[p] === rows.length).sort();
  return shared.length ? shared : Object.keys(tally).sort((a, b) => tally[b] - tally[a] || a.localeCompare(b)).slice(0, 1);
}

function fill(list, f, ctx, again){
  list.textContent = "";
  if(f.waiting){                // the face he asked for, its rows not given yet: said only when they are slow
    if(f.waiting === "late") list.appendChild(el("div", "mxnone", tt("loading_contacts", null, "Cargando contactos…")));
    return;
  }
  const group = f.mode === "group";
  list.appendChild(el("div", "mxsech", f.q ? tt("new_matched", {n: count(f.matched), q: f.q}, "{n} coinciden con «{q}»")
    : tt("new_contacts", {n: count(f.total)}, "Contactos · {n}")));
  for(const r of f.rows){
    const b = list.appendChild(el("button", "mxrow"));
    b.dataset.rowKey = "contact:" + r.id;
    b.appendChild(avatar(r.name, null, "person"));
    const body = b.appendChild(el("div", "mxrb"));
    const l1 = body.appendChild(el("div", "mxr1")); l1.appendChild(el("b", null, r.name || "?"));
    const l2 = body.appendChild(el("div", "mxr2"));
    r.platforms.forEach(p => l2.appendChild(brand(p)));
    l2.appendChild(el("p", null, r.sub || ""));
    if(group){
      const on = !!G.rows[r.id];
      const box = b.appendChild(el("span", "mxcbx" + (on ? " on" : ""))); if(on) box.appendChild(icon("check"));
      b.setAttribute("role", "checkbox"); b.setAttribute("aria-checked", String(on));
      b.onclick = () => { if(G.rows[r.id]) delete G.rows[r.id]; else G.rows[r.id] = {id: r.id, name: r.name, platforms: r.platforms}; again(); };
    } else b.onclick = () => { accept(); nav(ctx, {place: "conv", conv: {key: "new:" + r.id, name: r.name, platforms: r.platforms, chats: [], last: {platform: r.platforms[0]}}}, "open", {_contactId: r.id}); };
  }
  for(const a of group ? [] : f.addresses || []){          // what he typed has the shape of an address there: his choice names the channel
    const b = list.appendChild(el("button", "mxrow"));
    b.dataset.rowKey = "address:" + a.platform;
    b.appendChild(avatar(a.address, null, "person"));
    const body = b.appendChild(el("div", "mxrb"));
    body.appendChild(el("div", "mxr1")).appendChild(el("b", null, tt("new_write_to", {address: a.address}, "Escribir a {address}")));
    body.appendChild(el("div", "mxr2")).appendChild(brand(a.platform));
    b.onclick = () => { accept(); nav(ctx, {place: "conv", conv: {key: "new:" + a.address, name: a.address, platforms: [a.platform], chats: [], last: {platform: a.platform}}}, "open", {_address: a.address, platform: a.platform}); };
  }
  if(!f.rows.length && (group || !(f.addresses || []).length)) list.appendChild(el("div", "mxnone", f.q ? tt("new_no_match", {q: f.q}, "Nadie coincide con «{q}»")
    : tt("new_nobody", null, "Ningún contacto con un canal conectado")));
  if(f.more){
    const m = list.appendChild(el("button", "mxolder mxmore"));
    m.append(icon("down"), document.createTextNode(tt("load_more_contacts", null, "Cargar más")));
    m.onclick = () => { m.disabled = true; Promise.resolve(ctx.action("show_view", {more: true})).then(res => {
      if(res && res.new_chat && list.isConnected) fill(list, res.new_chat, ctx, again); }); };
  }
  if(f.unreachable){
    const rest = list.appendChild(el("button", "mxnewrest", tt("new_unreachable", {n: count(f.unreachable)}, "{n} más sin canal conectado")));
    rest.onclick = () => ctx.openConnector && ctx.openConnector("");
  }
}

// The head of «Nuevo grupo»: its name, who is in it, where it is made and how many it holds, and what stops «Crear».
function groupHead(top, data, ctx, repaint){
  top.textContent = "";
  // The server's word on the order he gave from here: asked of the platform (he waits here, and lands in the group
  // on its echo), or refused — the face is back as he left it, with the reason.
  const made = (data.new_chat || {}).creating;
  if(made && !G.ref) G.ref = made.ref;                  // the card was painted with the order before its answer came back
  const mine = made && made.ref === G.ref ? made : null;
  if(G.ref && !mine){ G.rows = {}; G.name = ""; G.platform = ""; G.ref = ""; }       // an order of before, long settled
  // The wait has ONE end (the server's value, `wait_s`): past it nothing confirmed the group — he is told so, with his
  // ticks, and may try again. It may have been made: that is said, never «it failed».
  const unsure = !!mine && (mine.state === "unconfirmed" || G.gaveUp === mine.ref);
  const waiting = !!(mine && mine.state === "queued") && !unsure;
  clearTimeout(G.timer);
  if(waiting && mine.wait_s > 0) G.timer = setTimeout(() => { G.gaveUp = mine.ref; if(top.isConnected) repaint(); }, mine.wait_s * 1000);
  const failed = mine && mine.state === "failed" ? (mine.reason || tt("new_failed", null, "No se ha podido"))
    : unsure ? tt("group_unconfirmed", {platform: label(G.platform)}, "{platform} no ha confirmado el grupo: puede que se haya creado. Míralo en tu lista antes de reintentar.") : "";
  const rows = chosen(), fits = platformsFor();
  if(!fits.includes(G.platform)) G.platform = fits[0] || "";
  const lacking = rows.filter(r => !r.platforms.includes(G.platform));
  const max = (((data.abilities || {})[G.platform] || {}).group || {}).max_members;
  const name = top.appendChild(el("input", "mxnewname"));
  name.placeholder = tt("group_name", null, "Nombre del grupo"); name.setAttribute("aria-label", name.placeholder);
  name.value = G.name; name.maxLength = 100; name.dataset.keep = "newgroup:name";
  if(rows.length){
    const chips = top.appendChild(el("div", "mxchips mxpick"));
    rows.forEach(r => { const c = chips.appendChild(el("button", "mxpickc", r.name));
      c.setAttribute("aria-label", tt("group_unpick", {name: r.name}, "Quitar a {name}"));
      c.onclick = () => { delete G.rows[r.id]; repaint(); }; });
    const where = top.appendChild(el("div", "mxnewwhere"));
    const pick = where.appendChild(el(fits.length > 1 ? "button" : "span", "mxnewplat"));
    pick.append(brand(G.platform), document.createTextNode(" " + label(G.platform) + (fits.length > 1 ? " ▾" : "")));
    if(fits.length > 1){
      pick.setAttribute("aria-label", tt("group_platform", null, "Dónde se crea el grupo"));
      pick.onclick = () => { G.platform = fits[(fits.indexOf(G.platform) + 1) % fits.length]; repaint(); };
    }
    if(max) where.appendChild(el("span", "mxnewmax" + (rows.length + 1 > max ? " over" : ""),
      tt("group_of_max", {n: count(rows.length + 1), max: count(max)}, "{n} de {max} personas")));
  }
  if(lacking.length){
    const no = top.appendChild(el("p", "mxnewwarn", tt("group_lacking", {platform: label(G.platform), names: lacking.map(r => r.name).join(", ")},
      "Sin {platform}: {names}"))); no.setAttribute("role", "alert");
  }
  const err = top.appendChild(el("p", "mxnewwarn", failed)); err.setAttribute("role", "alert");
  const go = top.appendChild(el("button", "mxnewgo", waiting ? tt("group_creating", null, "Creando el grupo…")
    : unsure ? tt("retry", null, "Reintentar") : tt("group_create", null, "Crear grupo")));
  // he is one of the group: the count the platform's limit is read against includes him, as the server counts it
  const ready = () => !!(!waiting && G.name.trim() && rows.length && G.platform && !lacking.length && !(max && rows.length + 1 > max));
  go.disabled = !ready();
  name.oninput = () => { G.name = name.value; go.disabled = !ready(); };
  go.onclick = () => {
    go.disabled = true; err.textContent = ""; G.gaveUp = "";
    Promise.resolve(ctx.action("create_group", {platform: G.platform, name: G.name.trim(), members: rows.map(r => r.id), _open: true})).then(res => {
      if(res && res.ok === false){ if(err.isConnected){ err.textContent = res.message || res.error || tt("new_failed", null, "No se ha podido"); go.disabled = false; } return; }
      G.ref = (res && res.result && res.result.ref) || "";      // he waits on this face: its echo lands him in the group
    });
  };
}

export function newChatPane(pane, data, ctx){
  const f = data.new_chat, group = f.mode === "group";
  if(!group){ G.rows = {}; G.name = ""; G.platform = ""; G.ref = ""; }
  pane.textContent = "";
  const hd = pane.appendChild(el("div", "mxnewhd"));
  const back = hd.appendChild(el("button", "mxib")); back.appendChild(icon("back"));
  back.title = tt("back_plain", null, "Volver"); back.setAttribute("aria-label", back.title);
  back.onclick = () => toNew(ctx, group ? "chat" : "");
  hd.appendChild(el("b", null, group ? tt("new_group", null, "Nuevo grupo") : tt("new_chat", null, "Nuevo chat")));
  const top = group ? pane.appendChild(el("div", "mxnewtop")) : null;
  const s = pane.appendChild(el("label", "mxsearch"));
  s.appendChild(icon("search"));
  const q = s.appendChild(document.createElement("input"));
  q.type = "search"; q.placeholder = group ? tt("group_add", null, "Añadir personas") : tt("new_search", null, "Buscar contacto");
  q.setAttribute("aria-label", q.placeholder);
  q.value = f.q || ""; q.dataset.keep = "newchat:q";
  const list = el("div", "mxrows");
  let shown = f;
  const again = () => { if(top) groupHead(top, data, ctx, again); fill(list, shown, ctx, again); };
  q.oninput = () => { clearTimeout(timer); timer = setTimeout(() => searching(s, ctx.action("show_view", {search: q.value})).then(res => {
    if(res && res.new_chat && list.isConnected){ shown = res.new_chat; fill(list, shown, ctx, again); } }), SEARCH_MS); };
  if(!group){
    const grp = pane.appendChild(el("button", "mxrow mxnewgrp"));
    grp.append(icon("users"), document.createTextNode(tt("new_group", null, "Nuevo grupo")));
    grp.onclick = () => toNew(ctx, "group");
  }
  pane.appendChild(list);
  list.dataset.scrollKey = "newchat";
  again();
}

export const NEWCHAT_CSS = `
  .hb-msg .busy{animation:mxbusy 1s ease-in-out infinite}
  @keyframes mxbusy{50%{opacity:.45}}
  .hb-msg .mxnewhd{display:flex;align-items:center;gap:8px;padding:6px 8px;font-size:17px;color:var(--hb-ink,#0d1622);flex:0 0 auto}
  .hb-msg .mxnewhd .mxib{min-width:44px;min-height:44px}
  .hb-msg .mxrow.mxnewgrp{color:var(--hb-accent,#3D6FE0);font-size:15px;min-height:52px;padding-left:22px;gap:16px;flex:0 0 auto}
  .hb-msg .mxsech{padding:10px 16px 4px;font-size:12px;font-weight:600;color:var(--hb-muted-2,#7d8a9c);text-transform:uppercase;letter-spacing:.04em}
  .hb-msg .mxrows .mxmore{min-height:44px}
  .hb-msg .mxnewrest{display:block;width:100%;min-height:48px;padding:8px 16px;border:0;background:none;text-align:left;cursor:pointer;
    font-size:13px;color:var(--hb-accent,#3D6FE0)}
  .hb-msg .mxnewtop{padding:0 12px;flex:0 0 auto}
  .hb-msg .mxoffer{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:4px 8px 4px 16px;flex:0 0 auto;
    background:var(--chip,#eef3f9);color:var(--hb-ink,#0d1622);font-size:14px}
  .hb-msg .mxoffer .mxib{min-width:44px;min-height:44px}
  .hb-msg .mxnewname{width:100%;box-sizing:border-box;min-height:44px;padding:0 12px;font:inherit;font-size:16px;border:0;
    border-bottom:1px solid var(--hb-line,#e3e8f0);background:none;color:var(--hb-ink,#0d1622)}
  .hb-msg .mxpick{margin:8px 0 0}
  .hb-msg .mxpickc{min-height:44px;padding:0 14px;border-radius:22px;border:1px solid var(--hb-line,#e3e8f0);background:var(--chip,#eef3f9);color:var(--hb-ink,#0d1622);
    font:inherit;font-size:14px;cursor:pointer;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-msg .mxnewwhere{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:13px;color:var(--hb-muted,#5b6b82);margin-top:4px}
  .hb-msg .mxnewplat{display:inline-flex;align-items:center;gap:4px;min-height:44px;border:0;background:none;font:inherit;color:var(--hb-ink,#0d1622)}
  .hb-msg button.mxnewplat{cursor:pointer;color:var(--hb-accent,#3D6FE0)}
  .hb-msg .mxnewmax.over,.hb-msg .mxnewwarn{color:var(--hb-risk,#c0392b)}
  .hb-msg .mxnewwarn{margin:4px 0;font-size:13px}
  .hb-msg .mxnewwarn:empty{display:none}
  .hb-msg .mxnewtop .mxnewgo{display:block;width:100%;min-height:44px;margin:8px 0;border:0;border-radius:22px;background:var(--hb-accent,#3D6FE0);color:#fff;
    font:inherit;font-size:15px;cursor:pointer}
  .hb-msg .mxnewtop .mxnewgo:disabled{opacity:.45;cursor:default}
  .hb-msg .mxrow .mxcbx{flex:0 0 auto;width:24px;height:24px;box-sizing:border-box;border-radius:12px;border:2px solid var(--hb-muted-2,#7d8a9c);display:grid;place-items:center}
  .hb-msg .mxrow .mxcbx.on{background:var(--hb-accent,#3D6FE0);border-color:var(--hb-accent,#3D6FE0);color:#fff}
  .hb-msg .mxrow .mxcbx svg{width:14px;height:14px}
`;
