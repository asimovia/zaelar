// js/composer.js — The composer of a chat (V2-955 M3): clip · one pill that grows with the text · send. The route lives
// IN the pill — the chip with the platform's mark, only when the person is on more than one — and it is bound to what
// is being written: the platform of the last message unless he picks another, LOCKED to the quoted message's platform
// while a quote is on. The element survives a push for the same conversation, so typing is never repainted.
// Sending is the card's one order (`send_draft` with the box's text, its `chat` and a `ref`), answered by its outbox row.
import { S, PLAT, _draftFiles, _draftLocal, _sendNote, tt } from "./state.js";
import { el } from "./dom.js";
import { brand, icon } from "./glyph.js";
import { _newRef, _playCompose, _sendFailText, attachControls } from "./compose.js";
import { attachSheet, scheduleSheet } from "./attach.js";
import { canRecord } from "./recorder.js";
import { drop, refuse, track } from "./pending.js";
import { voiceNote } from "./voicenote.js";

// What THIS chat has kept for later, shown over the composer, compact: the card's own tasks for later (`_later`, the
// board's rows — V2-953 #6), and, until the old queue drains, a send held there (`data.sent`'s scheduled rows).
// Cancelar ends a task through the board's one cancel door (`ctx.cancelLater`); an old-queue row through `cancel_send`.
function _laterHere(data, active){
  const here = c => c && c.platform === active.platform && String(c.chatId) === String(active.chatId);
  const rows = (data._later || []).filter(r => r && here((r.payload || {}).chat))
    .map(r => ({id: r.id, at: r.at, text: (r.payload || {}).text || r.title, needs: r.state === "needs_you", why: r.why, task: true}));
  const old = (data.sent || []).filter(r => r && r.scheduled_for && here(r))
    .map(r => ({id: r.id, at: r.scheduled_for, text: r.body, task: false}));
  return rows.concat(old).sort((x, y) => x.at - y.at);
}

function laterStrip(later, ctx){
  if(!later.length) return null;
  const s = el("div", "mxlater" + (later.some(r => r.needs) ? " needs" : "")); s.appendChild(icon(later.some(r => r.needs) ? "alert" : "clock"));
  const when = r => { const d = new Date(Number(r.at) * 1000), today = d.toDateString() === new Date().toDateString();   // in HIS zone
    return d.toLocaleString(S.LANG, today ? {hour: "2-digit", minute: "2-digit"} : {weekday: "short", hour: "2-digit", minute: "2-digit"}); };
  const at = when(later[0]);
  s.appendChild(el("span", null, tt("n_scheduled", {n: later.length, at}, `${later.length} envío programado · ${at}`)));
  const open = s.appendChild(el("button", null, tt("see", null, "Ver")));
  open.onclick = () => {
    s.querySelectorAll(".mxlaterrow").forEach(n => n.remove());
    later.forEach(r => {
      const row = s.appendChild(el("div", "mxlaterrow" + (r.needs ? " needs" : "")));
      row.appendChild(el("span", null, (r.needs ? "" : when(r) + " · ") + String(r.text || "")));
      if(r.needs) row.appendChild(el("small", null, r.why ? tt("later_needs_you", {why: r.why}, "No salió: " + r.why)
                                                             : tt("later_not_sent", null, "No salió.")));
      const x = row.appendChild(el("button", null, tt("cancel_send", null, "Cancelar")));
      x.onclick = () => { x.disabled = true; if(r.task) ctx.cancelLater && ctx.cancelLater(r.id); else ctx.action("cancel_send", {ref: r.id}); };
    });
  };
  return s;
}

const _cache = {};                    // conversation key → {el, sig}

// The route IS the chat open on the card (`active_chat`, server state): the voice, the draft and the screen read the
// same one. Picking another of her chats opens it — her thread stays the same, merged — and a quote moves the route to
// the quoted message's chat, locked while the quote is on.
function routeOf(meta, active){
  const chats = (meta && meta.chats && meta.chats.length) ? meta.chats : [{platform: active.platform, chatId: active.chatId}];
  return {chats, chat: {platform: active.platform, chatId: active.chatId}};
}

function chatLabel(c, chats){
  const label = (PLAT[c.platform] || {}).label || c.platform;
  const twins = chats.filter(x => x.platform === c.platform).length > 1;
  return twins ? label + " · " + (c.name || String(c.chatId).split("@")[0]) : label;
}

// What he is writing moves with the route, at once on screen (the server moves the draft the same way on `open`).
export function carry(from, to){
  const a = "c:" + from.platform + ":" + from.chatId, b = "c:" + to.platform + ":" + to.chatId;
  if(a === b) return;
  if(a in _draftLocal){ _draftLocal[b] = _draftLocal[a]; delete _draftLocal[a]; }
  if(a in _draftFiles){ _draftFiles[b] = _draftFiles[a]; delete _draftFiles[a]; }
  delete _cache[a];
}

function picker(btn, chats, cur, ctx){
  const pane = btn.closest(".mxthread") || btn.closest(".hb-msg");
  pane.querySelectorAll(".mxdim,.mxpop").forEach(n => n.remove());
  const dim = pane.appendChild(el("div", "mxdim")), pop = pane.appendChild(el("div", "mxpop"));
  dim.onclick = () => { dim.remove(); pop.remove(); };
  for(const c of chats){
    const b = pop.appendChild(el("button", "mxmi")); b.append(brand(c.platform), document.createTextNode(chatLabel(c, chats)));
    if(c.platform === cur.platform && String(c.chatId) === String(cur.chatId)) b.appendChild(el("span", "ck")).appendChild(icon("check"));
    b.onclick = () => { dim.remove(); pop.remove(); carry(cur, c); ctx.action("open", {platform: c.platform, chatId: c.chatId}); };
  }
  const box = pane.getBoundingClientRect(), r = btn.getBoundingClientRect();
  pop.style.left = Math.max(8, r.left - box.left) + "px"; pop.style.top = Math.max(8, r.top - box.top - pop.offsetHeight - 8) + "px";
}

// Send what he wrote: the box empties at once and the message is in the thread with its pending mark (`pending.js`),
// reconciled by its outbox row. A send for later is not a bubble — the strip over the box shows it waiting — and if
// it cannot be scheduled his text comes back to the box with the reason. Also the retry of a failed bubble.
export async function dispatch(ctx, key, chat, text, files, quote, later = {}){
  const ref = _newRef(), soon = !later.run_at;
  delete _sendNote[key];
  if(soon) track(key, {ref, text, files, chat});
  _draftLocal[key] = ""; _draftFiles[key] = []; delete _cache[key]; S.repaint();
  // No `quote`: nothing behind the act reads it (the quote fixes the route, above), and an undeclared key is refused.
  const res = await ctx.action("send_draft", {chat, ref, box_key: key, text, files: files.map(f => f.name), ...later});
  const bad = !res || res.ok === false || (res.error && !res.ok);
  if(bad && soon) refuse(key, ref, _sendFailText(res, chat.platform));
  else if(bad){ _draftLocal[key] = text; _draftFiles[key] = files; _sendNote[key] = _sendFailText(res, chat.platform); }
  if(!bad && res.scheduled) ctx.action("draft", {chat, key, text: "", files: []});   // its draft leaves with it, now
  if(bad || res.scheduled){ delete _cache[key]; S.repaint(); }   // kept for later: the strip shows its row
}

// A failed bubble put back in the box, to change it before sending again.
export function editAgain(key, e){
  _draftLocal[key] = e.text || ""; _draftFiles[key] = e.files || []; delete _cache[key]; S.repaint();
}

// A text offered to the box of a conversation («Enviar a…» from a group's invite link): page memory only. It lands
// ONLY where he pointed while he was being asked — a conversation opened by his own tap on the list (`accept`, a
// moment before it opens). Any other conversation that opens (by the voice, a notice, another card, or him later)
// DROPS it and places nothing. It ends with the link's own life (`lifeS`, the holder's), with ✕, and when he leaves
// the list. Choosing the chat writes nothing to the store; from his first keystroke or his Send it is his text.
const TAP_MS = 5000;                 // how long after his tap the conversation it opens may take to arrive
let _offered = null;
export function offer(text, lifeS){
  if(_offered) clearTimeout(_offered.timer);
  _offered = text ? {text: String(text), tapped: 0, timer: 0} : null;
  if(_offered && lifeS > 0) _offered.timer = setTimeout(() => { offer(""); if(S.repaint) S.repaint(); }, lifeS * 1000);
  S.offering = !!_offered;
}
export function accept(){ if(_offered) _offered.tapped = Date.now(); }

export function composer(data, ctx, active, meta){
  const key = "c:" + active.platform + ":" + active.chatId;     // the open chat's draft, as the server keys it
  const route = routeOf(meta || {}, active);
  const later = _laterHere(data, active);
  const sig = JSON.stringify([route, _sendNote[key], S.quote && S.quote.id, (data.composing || {}).text, later]);
  const hit = _cache[key];
  if(hit && hit.sig === sig && hit.el.isConnected !== undefined) return hit.el;
  const wrap = el("div", "mxcmp");
  if(S.quote){
    const q = wrap.appendChild(el("div", "mxquote")); q.appendChild(icon("reply"));
    const d = q.appendChild(el("div")); d.appendChild(el("b", null, S.quote.from || "")); d.appendChild(document.createTextNode(" · " + String(S.quote.body || "").slice(0, 80)));
    const x = q.appendChild(el("button", "mxib")); x.style.width = x.style.height = "28px"; x.appendChild(icon("x"));
    x.onclick = () => { S.quote = null; delete _cache[key]; S.repaint(); };
  }
  if(_sendNote[key]) wrap.appendChild(el("div", "mxerr", _sendNote[key]));
  const strip = laterStrip(later, ctx); if(strip) wrap.appendChild(strip);
  if(!(key in _draftFiles)){            // what the conversation's saved draft carries comes back as its thumbnails
    const saved = (((data.drafts || {})[key] || {}).files) || [];
    _draftFiles[key] = saved.map(n => ({name: n, url: "/widgets/mensajeria/asset/" + n, original: String(n).split("_").slice(2).join("_") || n,
                                        type: /\.(jpe?g|png|webp|gif|heic)$/i.test(n) ? "image" : "document"}));
  }
  const files = _draftFiles[key];
  const att = attachControls(ctx, files, () => {      // a file is part of what is being written: it rides in the draft
    sync(); ctx.action("draft", {chat: route.chat, key, text: box.value, files: files.map(f => f.name)}); },
    names => { _sendNote[key] = tt("too_big", {names: names.join(", "), mb: 64}, `Demasiado grande para enviarlo desde aquí (máx. 64 MB): ${names.join(", ")}`);
               delete _cache[key]; S.repaint(); });
  wrap.appendChild(att.row);
  const bar = wrap.appendChild(el("div", "mxbar"));
  att.btn.className = "mxib attbtn"; att.btn.textContent = ""; att.btn.appendChild(icon("clip"));
  att.btn.onclick = () => attachSheet(att.btn, att, () => askWhen());
  bar.append(att.btn, att.input);
  const pill = bar.appendChild(el("div", "mxpill"));
  if(route.chats.length > 1){
    const v = pill.appendChild(el("button", "mxvia"));
    v.title = tt("send_by", {platform: (PLAT[route.chat.platform] || {}).label}, "Enviar por " + ((PLAT[route.chat.platform] || {}).label || ""));
    v.setAttribute("aria-label", v.title);
    v.append(brand(route.chat.platform), icon(S.quote ? "check" : "down"));
    v.onclick = () => { if(!S.quote) picker(v, route.chats, route.chat, ctx); };
  }
  const box = pill.appendChild(document.createElement("textarea"));
  box.rows = 1; box.placeholder = tt("message_ph", null, "Mensaje"); box.dataset.keep = "compose:" + key;
  if(_offered){                        // a conversation opened: the one he tapped takes it, any other drops it
    if(Date.now() - _offered.tapped < TAP_MS) _draftLocal[key] = _offered.text;
    offer("");
    if(S.repaint) setTimeout(S.repaint, 0);           // the line over his list goes with it (the list may be on screen too)
  }
  box.value = (key in _draftLocal) ? _draftLocal[key] : String(((data.drafts || {})[key] || {}).text || "");
  const send = bar.appendChild(el("button", "mxgo")); send.title = tt("send", null, "Enviar"); send.setAttribute("aria-label", send.title);
  send.appendChild(icon("send"));
  // A paste in the field is an attachment when it carries files (a screenshot, a photo): the same door as the clip.
  box.addEventListener("paste", e => {
    const f = Array.from((e.clipboardData && e.clipboardData.files) || []);
    if(f.length){ e.preventDefault(); att.add(f); }
  });
  const askWhen = () => scheduleSheet(send, (meta && meta.name) || "", route.chat.platform, at => go({run_at: at}));   // his time WITH his offset (V2-953 #6)
  const grow = () => { if(!box.value){ box.style.height = ""; return; } box.style.height = "auto"; box.style.height = Math.min(132, box.scrollHeight) + "px"; };
  // An empty composer offers the microphone (a voice note, `voicenote.js`); text or a file turn it into send.
  const micMode = () => !!ctx.voiceHold && canRecord() && !box.value.trim() && !files.length;
  const face = () => { const m = micMode(); send.textContent = ""; send.appendChild(icon(m ? "mic" : "send"));
    send.title = m ? tt("voice_note", null, "Grabar nota de voz") : tt("send", null, "Enviar"); send.setAttribute("aria-label", send.title);
    send.classList.toggle("mic", m); };
  const sync = () => { send.disabled = !micMode() && !box.value.trim() && !files.length; face(); };
  let timer = 0;
  box.addEventListener("input", () => {
    _draftLocal[key] = box.value; grow(); sync();
    clearTimeout(timer);
    timer = setTimeout(() => ctx.action("draft", {chat: route.chat, key, text: box.value, files: files.map(f => f.name)}), 500);
  });
  box.addEventListener("keydown", e => { if(e.key === "Enter" && !e.shiftKey && matchMedia("(pointer:fine)").matches){ e.preventDefault(); send.click(); } });
  // Hold send to choose WHEN it leaves.
  let hold = 0;
  send.addEventListener("pointerdown", e => {
    if(micMode()){ e.preventDefault(); voiceNote({ctx, key, wrap, pill, att, send, box, route, sync, go, startedBy: e}); return; }
    if(!send.disabled) hold = setTimeout(() => { hold = -1; askWhen(); }, 500); });
  ["pointerup", "pointerleave", "pointercancel"].forEach(k => send.addEventListener(k, () => { if(hold > 0) clearTimeout(hold); }));
  send.onclick = async () => {
    if(hold === -1){ hold = 0; return; }
    if(micMode() || send.dataset.rec) return;     // the microphone answers on pointerdown (`voicenote.js`)
    go({});
  };
  const go = (later) => {
    const text = box.value;
    if(!text.trim() && !files.length) return;
    clearTimeout(timer);
    const quote = S.quote; S.quote = null;
    dispatch(ctx, key, route.chat, text, files.slice(), quote, later);
  };
  sync(); requestAnimationFrame(grow);
  const c = data.composing;
  if(c && c.platform === active.platform && String(c.chatId) === String(active.chatId)) _playCompose(c, box, send);
  wrap._add = att.add;                  // a file dropped on the conversation (conv.js) arrives by the clip's door
  _cache[key] = {el: wrap, sig};
  return wrap;
}
