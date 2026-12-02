// js/groupinfo.js — A group's INFO face (V2-955 M5c): what the group is and what he may change in it, over the one
// model `data.group` (groups.py + group_info.py). Every control is a DECLARED act, the one the voice sends
// (`edit_group`, `leave_group`, `open {tab: info, link}`) with its DECLARED fields — the group by its name, and the
// caller's own `_chatId` beside it so a group that shares its name is never touched; what is offered is what the platform declares (`group.can`)
// — no platform is named here. A control only its admins may use is hidden when he is KNOWN not to be one, and drawn
// when that is not known: the platform answers.
// A change shows at once and is reconciled by the server's `group.edit` (queued → the echoed row, or failed with its
// reason: the old value comes back). A question before what cannot be taken back is the ACT'S OWN, asked of the
// server (`open {tab: info, ask}`): no question is written here.
// THE LINK IS A KEY: asked for only on his press, answered only in that act's result, kept in this module's memory
// for the face on screen and never in the card's data. SECURITY: every text is textContent.
import { tt } from "./state.js";
import { el } from "./dom.js";
import { icon } from "./glyph.js";
import { offer } from "./composer.js";

const LINK_WAIT_MS = 45000;           // ONE wait for the platform's answer; past it: «could not read» and a retry
const HOLD = {};          // per group: what he just changed, until the server's `edit` settles it
const LINK = {};          // per group: {state, link, code} — memory of this page only
const keyOf = g => g.platform + ":" + g.id;
// A control is withheld only for a change the platform DECLARES admin-only (`can.admin_only`) when he is KNOWN not to
// be an admin. Not known is not «no», and a name or a description is every member's unless the platform says otherwise.
const may = (g, change) => !(g.me_admin === false && ((g.can && g.can.admin_only) || []).includes(change));
const label = p => p ? p[0].toUpperCase() + p.slice(1) : "";
const again = ctx => { if(ctx.action) ctx.action("open", {tab: "info"}); };

function act(ctx, name, payload){
  return Promise.resolve(ctx.action(name, payload)).catch(() => ({ok: false}));
}

// ONE sheet over the pane: a line he must see, with its way out — and, when the line is a question, its yes.
function sheet(pane, text, yes, run){
  pane.querySelectorAll(".gidim,.gisheet").forEach(n => n.remove());
  const dim = pane.appendChild(el("div", "mxdim gidim")), sh = pane.appendChild(el("div", "gisheet"));
  sh.setAttribute("role", "alertdialog"); sh.setAttribute("aria-label", text);
  sh.appendChild(el("p", "giq", text));
  const row = sh.appendChild(el("div", "girow"));
  const no = row.appendChild(el("button", "gibtn", yes ? tt("cancel", null, "Cancelar") : tt("close", null, "Cerrar")));
  const close = () => { dim.remove(); sh.remove(); };
  dim.onclick = no.onclick = close;
  if(yes) row.appendChild(el("button", "gibtn red", yes)).onclick = () => { close(); run(); };
  no.focus();
}

// The act's own question before it runs, asked of the server. No question → no act (it could not name its facts).
export function askThen(run, pane, ctx, name, payload, yes){
  act(ctx, "open", {tab: "info", ask: {act: name, payload}}).then(res => {
    const q = res && res.group_ask && res.group_ask.question;
    if(q && pane.isConnected) sheet(pane, q, yes, run);
  });
}

// An act of the screen that was refused is shown, never swallowed.
export const notice = (pane, text) => sheet(pane, text);

// What a member's ⋮ offers on the Members face: the role the platform declares he can be given, for who is not himself.
export function memberActions(g, ctx, pane){
  const roles = (g.can && g.can.roles) || [];
  if(!ctx || !ctx.action) return null;
  return m => {
    if(m.me) return [];
    const to = m.admin ? "member" : "admin", who = {group: g.name, _chatId: g.id, platform: g.platform};
    // his conversation with that person — the one that exists or an empty one (`open`, the row named by its id);
    // a refusal is shown, never swallowed
    const items = [["send", tt("member_message", null, "Enviar mensaje"), () => act(ctx, "open", {_memberId: m.id}).then(res => {
      if(res && res.ok === false && pane) notice(pane, res.message || tt("edit_failed", null, "No se ha podido cambiar")); })]];
    if(m.admin === "owner") return items;
    if(roles.includes(to) && may(g, "roles")) items.push(["users", to === "admin" ? tt("member_make_admin", null, "Hacer admin del grupo") : tt("member_drop_admin", null, "Quitar como admin"),
      () => act(ctx, "edit_group", {...who, roles: [{id: m.id, role: to}]})]);
    const out = {...who, _member_ids: [m.id]};
    if(pane && may(g, "remove")) items.push(["trash", tt("member_remove", null, "Quitar del grupo"),
      () => askThen(() => ctx.action("remove_from_group", out), pane, ctx, "remove_from_group", out, tt("member_remove_yes", null, "Quitar")), true]);
    return items;
  };
}

// «Add people»: names as he would say them (the one contact search finds each); a refusal is said under the box.
function addPeople(sec, g, ctx){
  sec.appendChild(el("h4", "gih", tt("group_add", null, "Añadir personas")));
  const inp = sec.appendChild(el("input", "giinp"));
  inp.placeholder = tt("group_members", null, "Personas (separadas por comas)"); inp.setAttribute("aria-label", inp.placeholder);
  inp.dataset.keep = "group:add:" + keyOf(g);
  if(g.can.max_members) sec.appendChild(el("p", "gisub", tt("group_max", {n: Number(g.can.max_members).toLocaleString()}, "Hasta {n} personas")));
  const err = sec.appendChild(el("p", "gisub girisk")); err.setAttribute("role", "alert");
  const row = sec.appendChild(el("div", "girow"));
  const go = row.appendChild(el("button", "gibtn on", tt("group_add_go", null, "Añadir")));
  go.onclick = () => {
    const members = inp.value.split(",").map(x => x.trim()).filter(Boolean);
    if(!members.length) return;
    go.disabled = true; err.textContent = "";
    act(ctx, "add_to_group", {group: g.name, _chatId: g.id, platform: g.platform, members}).then(res => {
      if(!go.isConnected) return;
      go.disabled = false;
      if(res && res.ok === false) err.textContent = res.message || res.error || tt("edit_failed", null, "No se ha podido cambiar");
      else inp.value = "";
    });
  };
}

function editable(box, g, ctx, field, value, placeholder, multi){
  const k = keyOf(g);
  const wrap = el("div", "giedit");
  const inp = wrap.appendChild(el(multi ? "textarea" : "input", "giinp"));
  inp.value = value; inp.placeholder = placeholder; inp.setAttribute("aria-label", placeholder);
  if(!multi) inp.maxLength = 100;
  const row = wrap.appendChild(el("div", "girow"));
  const no = row.appendChild(el("button", "gibtn", tt("cancel", null, "Cancelar")));
  const ok = row.appendChild(el("button", "gibtn on", tt("save", null, "Guardar")));
  no.onclick = () => wrap.replaceWith(box);
  ok.onclick = () => {
    const v = inp.value.trim();
    if(v === value || (!multi && !v)){ wrap.replaceWith(box); return; }
    HOLD[k] = {[field]: v, ref: "", fail: ""};                 // shown at once
    ok.disabled = no.disabled = true;
    act(ctx, "edit_group", {group: g.name, _chatId: g.id, platform: g.platform, [field]: v}).then(res => {
      if(res && res.ok !== false && res.result) HOLD[k].ref = res.result.ref || "";
      else HOLD[k] = {fail: (res && (res.message || res.error)) || tt("edit_failed", null, "No se ha podido cambiar")};
      again(ctx);
    });
  };
  box.replaceWith(wrap); inp.focus();
}

// The server's word on his last change: done → the hold goes (the row carries the new value); failed → the old
// value comes back with the reason.
function settle(g){
  const k = keyOf(g), h = HOLD[k], e = g.edit;
  if(!h) return {};
  if(e && h.ref && e.ref === h.ref && e.state !== "queued"){
    HOLD[k] = e.state === "failed" ? {fail: e.reason || tt("edit_failed", null, "No se ha podido cambiar")} : undefined;
    if(!HOLD[k]) delete HOLD[k];
  }
  return HOLD[k] || {};
}

function linkBox(sec, g, ctx, pane){
  const k = keyOf(g), st = LINK[k] || {};
  sec.textContent = ""; sec.dataset.link = k;
  sec.appendChild(el("h4", "gih", tt("group_link", null, "Enlace de invitación")));
  const paint = () => { const live = document.querySelector('.gisec[data-link="' + CSS.escape(k) + '"]'); if(live) linkBox(live, g, ctx, pane); };
  // One ask is one act; its answer is the link's face. No timer asks again: the connector's answer moves the row's
  // `link_at`, the card is painted with it, and THAT notice asks once more (below).
  const ask = want => act(ctx, "open", {tab: "info", link: want}).then(res => {
    const f = res && res.group_link, was = LINK[k] || {};
    if(!f || f.id !== g.id) return;
    if(f.state !== "asking") clearTimeout(was.timer);
    LINK[k] = f.state === "asking" ? {...was, state: "asking", want} : f;
    paint();
  });
  const start = want => {
    clearTimeout(st.timer);
    const timer = setTimeout(() => { if((LINK[k] || {}).state === "asking"){ LINK[k] = {state: "failed", code: "timeout", want}; paint(); } }, LINK_WAIT_MS);
    LINK[k] = {state: "asking", want, at: g.link_at || 0, timer};
    linkBox(sec, g, ctx, pane); ask(want);
  };
  if(st.state === "ready" && st.link){
    const a = sec.appendChild(el("div", "gilnk", st.link)); a.setAttribute("aria-label", tt("group_link", null, "Enlace de invitación"));
    const row = sec.appendChild(el("div", "girow"));
    const copy = row.appendChild(el("button", "gibtn", tt("copy", null, "Copiar")));
    copy.onclick = () => { try{ navigator.clipboard.writeText(st.link); copy.textContent = tt("copied", null, "Copiado"); }catch(_){} };
    // «Enviar a…»: the normal send. He chooses the chat in his list; the link waits in that chat's box, written by nobody but him.
    const to = row.appendChild(el("button", "gibtn", tt("link_send_to", null, "Enviar a…")));
    to.onclick = () => { offer(st.link, st.expires_in); ctx.top && ctx.top(); ctx.action("show_view", {platform: "all"}); };
    if(may(g, "revoke_link")){
      const rv = row.appendChild(el("button", "gibtn red", tt("link_revoke", null, "Revocar…")));
      const payload = {group: g.name, _chatId: g.id, platform: g.platform, revoke_link: true};
      // his yes: the link leaves this page's memory first, then the act (whose answer paints the face again)
      rv.onclick = () => askThen(() => (delete LINK[k], offer(""), act(ctx, "edit_group", payload)), pane, ctx, "edit_group", payload, tt("link_revoke_yes", null, "Revocar"));
    }
    return;
  }
  if(st.state === "asking"){
    sec.appendChild(el("p", "gisub", tt("link_asking", {platform: label(g.platform)}, "Pidiéndoselo a {platform}…")));
    if((g.link_at || 0) !== st.at && !st.again){ st.again = true; ask(st.want); }      // the row's notice: once
    return;
  }
  if(st.state === "none" || (g.has_link === false && !st.state)){
    sec.appendChild(el("p", "gisub", tt("link_none", null, "Este grupo no tiene enlace de invitación")));
    if(may(g, "revoke_link")) sec.appendChild(el("button", "gibtn", tt("link_create", null, "Crear enlace"))).onclick = () => start("create");
    return;
  }
  if(st.state === "failed"){
    const why = sec.appendChild(el("p", "gisub girisk", st.code === "not_admin" ? tt("link_only_admins", null, "Solo los admins del grupo pueden ver su enlace")
      : tt("link_unread", null, "No se pudo leer el enlace")));
    why.setAttribute("role", "alert");
  }
  sec.appendChild(el("button", "gibtn", st.state === "failed" ? tt("retry", null, "Reintentar") : tt("link_show", null, "Ver enlace"))).onclick = () => start(st.want || "show");
  if(g.link_ready && !st.state) start("show");        // asked for by voice: it is his own screen that shows it
}

export function infoPane(group, ctx, pane){
  const g = group, k = keyOf(g), held = settle(g), can = g.can || {};
  const box = el("div", "tl gpane ginfo");
  box.dataset.scrollKey = "group:info:" + k;
  const shut = box.appendChild(el("button", "mxib gishut")); shut.appendChild(icon("x"));
  shut.title = tt("close", null, "Cerrar"); shut.setAttribute("aria-label", shut.title);
  shut.onclick = () => ctx.action("open", {tab: "chat"});
  const top = box.appendChild(el("div", "gitop"));
  const name = held.name || g.name;
  top.appendChild(el("span", "gava gibig", (name || "?").trim().slice(0, 1).toUpperCase()));
  const title = top.appendChild(el("div", "giname"));
  title.appendChild(el("b", null, name));
  if(can.rename && may(g, "name")){
    const pen = title.appendChild(el("button", "mxib")); pen.appendChild(icon("pen"));
    pen.title = tt("group_rename", null, "Cambiar el nombre"); pen.setAttribute("aria-label", pen.title);
    pen.onclick = () => editable(title, g, ctx, "name", name, tt("group_name", null, "Nombre del grupo"), false);
  }
  const n = g.members_total == null ? (g.members || []).length : g.members_total;
  const count = top.appendChild(el("button", "gicount", tt("n_members", {n}, "{n} miembros")));
  count.onclick = () => { ctx.top && ctx.top(); ctx.action("open", {tab: "members"}); };
  if(held.name != null || held.description != null) top.appendChild(el("p", "gisub", tt("edit_saving", null, "Guardando…")));
  if(held.fail) top.appendChild(el("p", "gisub girisk", held.fail)).setAttribute("role", "alert");

  if(can.describe || g.description){
    const sec = box.appendChild(el("div", "gisec"));
    sec.appendChild(el("h4", "gih", tt("group_description", null, "Descripción")));
    const text = held.description != null ? held.description : (g.description || "");
    const mine = can.describe && may(g, "description");
    const d = sec.appendChild(el(mine ? "button" : "p", "gidesc" + (text ? "" : " none"),
      text || (mine ? tt("group_description_add", null, "Añadir una descripción") : "")));
    if(mine) d.onclick = () => editable(d, g, ctx, "description", text, tt("group_description", null, "Descripción"), true);
  }
  addPeople(box.appendChild(el("div", "gisec")), g, ctx);
  if(can.link) linkBox(box.appendChild(el("div", "gisec")), g, ctx, pane || box);

  const end = box.appendChild(el("div", "gisec"));
  const mute = end.appendChild(el("button", "giact")); mute.append(icon("bellOff"), document.createTextNode(tt("hide_chat", null, "Silenciar este chat")));
  mute.onclick = () => ctx.action("hide", {});
  const leave = end.appendChild(el("button", "giact red")); leave.append(icon("back"), document.createTextNode(tt("group_leave", null, "Salir del grupo")));
  const payload = {groups: [g.name], _chatIds: [g.id], platform: g.platform};
  leave.onclick = () => askThen(() => ctx.action("leave_group", payload), pane || box, ctx, "leave_group", payload, tt("group_leave_yes", null, "Salir"));
  return box;
}

export const INFO_CSS = `
  .hb-msg .ginfo{padding:0 var(--sp-2,8px);position:relative;overflow-y:auto}
  .hb-msg .gishut{position:absolute;top:var(--sp-2,8px);right:var(--sp-2,8px);min-width:44px;min-height:44px}
  .hb-msg .gitop{display:flex;flex-direction:column;align-items:center;gap:var(--sp-1,4px);padding:var(--sp-4,16px) 0}
  .hb-msg .gibig{width:72px;height:72px;font-size:28px}
  .hb-msg .giname{display:flex;align-items:center;gap:var(--sp-1,4px);font-size:18px;color:var(--hb-ink,#0d1622);max-width:100%}
  .hb-msg .giname b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
  .hb-msg .gicount{border:0;background:none;cursor:pointer;color:var(--hb-muted,#5b6b82);font-size:var(--fs-ui,14px);min-height:44px}
  .hb-msg .gisec{padding:var(--sp-3,12px) 0;border-top:1px solid var(--hb-line-subtle,#eef1f6)}
  .hb-msg .gih{margin:0 0 var(--sp-1,4px);font-size:var(--fs-micro,12px);font-weight:600;color:var(--hb-muted-2,#7d8a9c);text-transform:uppercase;letter-spacing:.04em}
  .hb-msg .gidesc{display:block;width:100%;margin:0;padding:var(--sp-1,4px) 0;border:0;background:none;text-align:left;font-size:var(--fs-ui,14px);
    color:var(--hb-ink,#0d1622);white-space:pre-wrap;overflow-wrap:anywhere}
  .hb-msg button.gidesc{cursor:pointer;min-height:44px}
  .hb-msg .gidesc.none{color:var(--hb-accent,#3D6FE0)}
  .hb-msg .gisub{margin:var(--sp-1,4px) 0;font-size:var(--fs-micro,12px);color:var(--hb-muted-2,#7d8a9c)}
  .hb-msg .girisk{color:var(--hb-risk,#c0392b)}
  .hb-msg .gilnk{font-size:var(--fs-ui,14px);color:var(--hb-ink,#0d1622);overflow-wrap:anywhere;user-select:all;padding:var(--sp-1,4px) 0}
  .hb-msg .girow{display:flex;gap:var(--sp-2,8px);justify-content:flex-end;margin-top:var(--sp-2,8px);flex-wrap:wrap}
  .hb-msg .gibtn{min-height:44px;padding:0 var(--sp-4,16px);border:1px solid var(--hb-line,#e3e8f0);border-radius:var(--hb-r-s,8px);
    background:transparent;color:var(--hb-ink,#0d1622);font-size:var(--fs-ui,14px);cursor:pointer}
  .hb-msg .gibtn.on{background:var(--hb-accent,#3D6FE0);border-color:var(--hb-accent,#3D6FE0);color:#fff}
  .hb-msg .gibtn.red{color:var(--hb-risk,#c0392b);border-color:var(--hb-risk,#c0392b)}
  .hb-msg .gibtn:disabled{opacity:.5;cursor:default}
  .hb-msg .giedit{width:100%}
  .hb-msg .giinp{width:100%;box-sizing:border-box;padding:var(--sp-2,8px);font:inherit;font-size:var(--fs-ui,14px);border:1px solid var(--hb-line,#e3e8f0);
    border-radius:var(--hb-r-s,8px);background:var(--hb-surface,#fff);color:var(--hb-ink,#0d1622)}
  .hb-msg textarea.giinp{min-height:88px;resize:vertical}
  .hb-msg .giact{display:flex;align-items:center;gap:var(--sp-3,12px);width:100%;min-height:48px;border:0;background:none;cursor:pointer;
    font-size:15px;color:var(--hb-ink,#0d1622);text-align:left}
  .hb-msg .giact.red,.hb-msg .giact.red svg{color:var(--hb-risk,#c0392b)}
  .hb-msg .gisheet{position:absolute;left:0;right:0;bottom:0;z-index:6;background:var(--hb-bg,#fff);border-radius:14px 14px 0 0;
    box-shadow:0 -10px 34px #0004;padding:var(--sp-4,16px)}
  .hb-msg .giq{margin:0;font-size:15px;color:var(--hb-ink,#0d1622)}
  .hb-msg .gmore2{flex:0 0 auto;border:0;background:none;cursor:pointer;min-width:44px;min-height:44px;color:var(--hb-muted,#5b6b82)}
`;
