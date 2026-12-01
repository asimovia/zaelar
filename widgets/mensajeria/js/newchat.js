// js/newchat.js — «Nuevo chat» (V2-955 M5c-2c): HIS CONTACTS as a face of the list, over `data.new_chat`
// (picker.py). One page at a time, searched on the SERVER (`show_view {new, search, more}`: the same act the voice
// sends); a search's answer is the face alone, painted in place. Choosing a person is the existing `open`, by the
// row he chose. A row's second line (a handle, a number) is his own address book on his own screen; the people he
// cannot be written to now are one line that opens the connectors, never greyed rows.
// SECURITY: names come from his contacts and the platforms (untrusted) — textContent only.
import { S, tt } from "./state.js";
import { el } from "./dom.js";
import { brand, icon } from "./glyph.js";
import { avatar } from "./inbox.js";

const SEARCH_MS = 250;
let timer = 0;
const count = n => { try{ return Number(n).toLocaleString(S.LANG); }catch(_){ return String(n); } };

function fill(list, f, ctx){
  list.textContent = "";
  list.appendChild(el("div", "mxsech", f.q ? tt("new_matched", {n: count(f.matched), q: f.q}, "{n} coinciden con «{q}»")
    : tt("new_contacts", {n: count(f.total)}, "Contactos · {n}")));
  for(const r of f.rows){
    const b = list.appendChild(el("button", "mxrow"));
    b.dataset.rowKey = "contact:" + r.id;
    b.appendChild(avatar(r.name, null, "person"));
    const body = b.appendChild(el("div", "mxrb"));
    body.appendChild(el("div", "mxr1")).appendChild(el("b", null, r.name || "?"));
    const l2 = body.appendChild(el("div", "mxr2"));
    r.platforms.forEach(p => l2.appendChild(brand(p)));
    l2.appendChild(el("p", null, r.sub || ""));
    b.onclick = () => { ctx.top && ctx.top(); ctx.action("open", {_contactId: r.id}); };
  }
  for(const a of f.addresses || []){          // what he typed has the shape of an address there: his choice names the channel
    const b = list.appendChild(el("button", "mxrow"));
    b.dataset.rowKey = "address:" + a.platform;
    b.appendChild(avatar(a.address, null, "person"));
    const body = b.appendChild(el("div", "mxrb"));
    body.appendChild(el("div", "mxr1")).appendChild(el("b", null, tt("new_write_to", {address: a.address}, "Escribir a {address}")));
    body.appendChild(el("div", "mxr2")).appendChild(brand(a.platform));
    b.onclick = () => { ctx.top && ctx.top(); ctx.action("open", {_address: a.address, platform: a.platform}); };
  }
  if(!f.rows.length && !(f.addresses || []).length) list.appendChild(el("div", "mxnone", f.q ? tt("new_no_match", {q: f.q}, "Nadie coincide con «{q}»")
    : tt("new_nobody", null, "Ningún contacto con un canal conectado")));
  if(f.more){
    const m = list.appendChild(el("button", "mxolder mxmore"));
    m.append(icon("down"), document.createTextNode(tt("load_more_contacts", null, "Cargar más")));
    m.onclick = () => { m.disabled = true; Promise.resolve(ctx.action("show_view", {more: true})).then(res => {
      if(res && res.new_chat && list.isConnected) fill(list, res.new_chat, ctx); }); };
  }
  if(f.unreachable){
    const rest = list.appendChild(el("button", "mxnewrest", tt("new_unreachable", {n: count(f.unreachable)}, "{n} más sin canal conectado")));
    rest.onclick = () => ctx.openConnector && ctx.openConnector("");
  }
}

export function newChatPane(pane, data, ctx, toGroup){
  const f = data.new_chat;
  pane.textContent = "";
  const hd = pane.appendChild(el("div", "mxnewhd"));
  const back = hd.appendChild(el("button", "mxib")); back.appendChild(icon("back"));
  back.title = tt("back_plain", null, "Volver"); back.setAttribute("aria-label", back.title);
  back.onclick = () => ctx.action("show_view", {new: ""});
  hd.appendChild(el("b", null, tt("new_chat", null, "Nuevo chat")));
  const s = pane.appendChild(el("label", "mxsearch"));
  s.appendChild(icon("search"));
  const q = s.appendChild(document.createElement("input"));
  q.type = "search"; q.placeholder = tt("new_search", null, "Buscar contacto"); q.setAttribute("aria-label", q.placeholder);
  q.value = f.q || ""; q.dataset.keep = "newchat:q";
  const list = el("div", "mxrows");
  q.oninput = () => { clearTimeout(timer); timer = setTimeout(() => Promise.resolve(ctx.action("show_view", {search: q.value})).then(res => {
    if(res && res.new_chat && list.isConnected) fill(list, res.new_chat, ctx); }), SEARCH_MS); };
  const grp = pane.appendChild(el("button", "mxrow mxnewgrp"));
  grp.append(icon("users"), document.createTextNode(tt("new_group", null, "Nuevo grupo")));
  grp.onclick = () => { toGroup(); ctx.action("show_view", {new: ""}); };
  pane.appendChild(list);
  list.dataset.scrollKey = "newchat";
  fill(list, f, ctx);
}

export const NEWCHAT_CSS = `
  .hb-msg .mxnewhd{display:flex;align-items:center;gap:8px;padding:6px 8px;font-size:17px;color:var(--hb-ink);flex:0 0 auto}
  .hb-msg .mxnewhd .mxib{min-width:44px;min-height:44px}
  .hb-msg .mxrow.mxnewgrp{color:var(--hb-accent);font-size:15px;min-height:52px;padding-left:22px;gap:16px;flex:0 0 auto}
  .hb-msg .mxsech{padding:10px 16px 4px;font-size:12px;font-weight:600;color:var(--hb-muted-2);text-transform:uppercase;letter-spacing:.04em}
  .hb-msg .mxrows .mxmore{min-height:44px}
  .hb-msg .mxnewrest{display:block;width:100%;min-height:48px;padding:8px 16px;border:0;background:none;text-align:left;cursor:pointer;
    font-size:13px;color:var(--hb-accent)}
`;
