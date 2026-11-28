// js/composer.js — The composer of a chat (V2-955 M3): clip · one pill that grows with the text · send. The route lives
// IN the pill — the chip with the platform's mark, only when the person is on more than one — and it is bound to what
// is being written: the platform of the last message unless he picks another, LOCKED to the quoted message's platform
// while a quote is on. The element survives a push for the same conversation, so typing is never repainted.
// Sending is the card's one order (`send_draft` with the box's text, its `chat` and a `ref`), answered by its outbox row.
import { S, PLAT, _draftFiles, _draftLocal, _sendNote, _sending, tt } from "./state.js";
import { el } from "./dom.js";
import { brand, icon } from "./glyph.js";
import { _newRef, _playCompose, _sendFailText, attachControls } from "./compose.js";
import { attachSheet, scheduleSheet } from "./attach.js";
import { canRecord, record } from "./recorder.js";

// The messages of THIS chat that leave later (data.sent's scheduled rows), shown over the composer, compact.
function laterStrip(data, active, ctx){
  const later = (data.sent || []).filter(r => r && r.scheduled_for && r.platform === active.platform && String(r.chatId) === String(active.chatId));
  if(!later.length) return null;
  const s = el("div", "mxlater"); s.appendChild(icon("clock"));
  const first = new Date(Number(later[0].scheduled_for) * 1000);
  const today = first.toDateString() === new Date().toDateString();    // the day only when it is not today
  const at = first.toLocaleString(S.LANG, today ? {hour: "2-digit", minute: "2-digit"} : {weekday: "short", hour: "2-digit", minute: "2-digit"});
  s.appendChild(el("span", null, tt("n_scheduled", {n: later.length, at}, `${later.length} envío programado · ${at}`)));
  const open = s.appendChild(el("button", null, tt("see", null, "Ver")));
  open.onclick = () => {
    s.querySelectorAll(".mxlaterrow").forEach(n => n.remove());
    later.forEach(r => {
      const row = s.appendChild(el("div", "mxlaterrow"));
      row.appendChild(el("span", null, String(r.body || "")));
      const x = row.appendChild(el("button", null, tt("cancel_send", null, "Cancelar")));
      x.onclick = () => { x.disabled = true; ctx.action("cancel_send", {ref: r.id}); };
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

export function composer(data, ctx, active, meta){
  const key = "c:" + active.platform + ":" + active.chatId;     // the open chat's draft, as the server keys it
  const route = routeOf(meta || {}, active);
  const going = _sending[key], row = going && (data.outbox || []).find(r => r && r.ref === going.ref);
  const later = (data.sent || []).filter(r => r && r.scheduled_for && String(r.chatId) === String(active.chatId)).map(r => r.id);
  const sig = JSON.stringify([route, going && going.ref, row && row.state, _sendNote[key], S.quote && S.quote.id, (data.composing || {}).text, later]);
  const hit = _cache[key];
  if(hit && hit.sig === sig && hit.el.isConnected !== undefined) return hit.el;
  const wrap = el("div", "mxcmp");
  if(going && row && row.state === "sent"){ delete _sending[key]; delete _draftLocal[key]; _draftFiles[key] = []; }
  else if(going && row && row.state !== "queued"){ delete _sending[key]; _draftLocal[key] = going.text; _sendNote[key] = _sendFailText(row, row.platform); }
  if(S.quote){
    const q = wrap.appendChild(el("div", "mxquote")); q.appendChild(icon("reply"));
    const d = q.appendChild(el("div")); d.appendChild(el("b", null, S.quote.from || "")); d.appendChild(document.createTextNode(" · " + String(S.quote.body || "").slice(0, 80)));
    const x = q.appendChild(el("button", "mxib")); x.style.width = x.style.height = "28px"; x.appendChild(icon("x"));
    x.onclick = () => { S.quote = null; delete _cache[key]; S.repaint(); };
  }
  if(_sendNote[key]) wrap.appendChild(el("div", "mxerr", _sendNote[key]));
  const strip = laterStrip(data, active, ctx); if(strip) wrap.appendChild(strip);
  if(!(key in _draftFiles)){            // what the conversation's saved draft carries comes back as its thumbnails
    const saved = (((data.drafts || {})[key] || {}).files) || [];
    _draftFiles[key] = saved.map(n => ({name: n, url: "/widgets/mensajeria/asset/" + n, original: String(n).split("_").slice(2).join("_") || n,
                                        type: /\.(jpe?g|png|webp|gif|heic)$/i.test(n) ? "image" : "document"}));
  }
  const files = _draftFiles[key];
  const att = attachControls(ctx, files, () => {      // a file is part of what is being written: it rides in the draft
    sync(); ctx.action("draft", {chat: route.chat, key, text: box.value, files: files.map(f => f.name)}); });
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
  box.value = (key in _draftLocal) ? _draftLocal[key] : String(((data.drafts || {})[key] || {}).text || "");
  const send = bar.appendChild(el("button", "mxgo")); send.title = tt("send", null, "Enviar"); send.setAttribute("aria-label", send.title);
  send.appendChild(icon("send"));
  // A paste in the field is an attachment when it carries files (a screenshot, a photo): the same door as the clip.
  box.addEventListener("paste", e => {
    const f = Array.from((e.clipboardData && e.clipboardData.files) || []);
    if(f.length){ e.preventDefault(); att.add(f); }
  });
  // An empty composer offers the microphone (a voice note); text or a file turn it into send — the house swap.
  const micMode = () => canRecord() && !box.value.trim() && !files.length && !_sending[key];
  const face = () => { send.textContent = ""; const m = micMode(); send.appendChild(icon(m ? "mic" : "send"));
    send.title = m ? tt("voice_note", null, "Grabar nota de voz") : tt("send", null, "Enviar"); send.setAttribute("aria-label", send.title);
    send.classList.toggle("mic", m); };
  const askWhen = () => scheduleSheet(send, (meta && meta.name) || "", route.chat.platform, at => go({at}));
  const grow = () => { if(!box.value){ box.style.height = ""; return; } box.style.height = "auto"; box.style.height = Math.min(132, box.scrollHeight) + "px"; };
  const sync = () => { send.disabled = !!_sending[key] || (!micMode() && !box.value.trim() && !files.length); face(); };
  const busy = () => { send.title = tt("sending", null, "Enviando…"); send.setAttribute("aria-label", send.title); };
  if(_sending[key]){ box.value = _sending[key].text; box.readOnly = true; busy(); }
  let timer = 0;
  box.addEventListener("input", () => {
    _draftLocal[key] = box.value; grow(); sync();
    clearTimeout(timer);
    timer = setTimeout(() => ctx.action("draft", {chat: route.chat, key, text: box.value, files: files.map(f => f.name)}), 500);
  });
  box.addEventListener("keydown", e => { if(e.key === "Enter" && !e.shiftKey && matchMedia("(pointer:fine)").matches){ e.preventDefault(); send.click(); } });
  // Hold send to choose WHEN it leaves.
  let hold = 0;
  send.addEventListener("pointerdown", () => { if(!micMode()) hold = setTimeout(() => { hold = -1; askWhen(); }, 500); });
  ["pointerup", "pointerleave", "pointercancel"].forEach(k => send.addEventListener(k, () => { if(hold > 0) clearTimeout(hold); }));
  send.onclick = async () => {
    if(hold === -1){ hold = 0; return; }
    if(micMode()) return voiceNote();
    go({});
  };
  // Recording: the pill becomes «● 0:07», the clip becomes a bin; send stops and sends the note.
  const voiceNote = async () => {
    let rec;
    try{ rec = await record(); }catch(_){ _sendNote[key] = tt("no_mic", null, "No hay micrófono disponible."); delete _cache[key]; S.repaint(); return; }
    const was = Array.from(pill.childNodes);
    const live = el("div", "mxrec"); live.appendChild(el("span", "dot"));
    const clock = live.appendChild(el("span", null, tt("recording", null, "Grabando") + " 0:00"));
    pill.replaceChildren(live);
    const tick = setInterval(() => { const t = Math.floor((Date.now() - rec.started) / 1000);
      clock.textContent = tt("recording", null, "Grabando") + " " + Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0"); }, 250);
    const bin = att.btn.cloneNode(false); bin.textContent = ""; bin.appendChild(icon("trash")); bin.title = tt("discard", null, "Descartar");
    att.btn.replaceWith(bin);
    send.textContent = ""; send.appendChild(icon("send")); send.classList.remove("mic");
    const idle = send.onclick;
    const end = () => { clearInterval(tick); bin.replaceWith(att.btn); pill.replaceChildren(...was); send.onclick = idle; };
    bin.onclick = () => { rec.cancel(); end(); sync(); };
    send.onclick = async () => {
      const file = await rec.stop(); end();
      if(file && await att.add([file])) go({});
      else sync();
    };
  };
  const go = async (later) => {
    const text = box.value;
    if(_sending[key] || (!text.trim() && !files.length)) return;
    clearTimeout(timer);
    const ref = _newRef();
    _sending[key] = {ref, text}; delete _sendNote[key];
    const quote = S.quote; S.quote = null;
    box.readOnly = true; sync(); busy();
    const res = await ctx.action("send_draft", {chat: route.chat, ref, box_key: key, text, files: files.map(f => f.name),
                                                ...(quote && quote.id ? {quote: quote.id} : {}), ...later});
    if(!res || res.ok === false || (res.error && !res.ok)){
      delete _sending[key]; _draftLocal[key] = text; _sendNote[key] = _sendFailText(res, route.chat.platform);
      delete _cache[key]; S.repaint();
    } else if(res.scheduled_for){         // it leaves later: the box is free now, the strip above shows it waiting
      delete _sending[key]; delete _draftLocal[key]; _draftFiles[key] = []; delete _cache[key]; S.repaint();
    }
  };
  sync(); requestAnimationFrame(grow);
  const c = data.composing;
  if(c && c.platform === active.platform && String(c.chatId) === String(active.chatId)) _playCompose(c, box, send);
  _cache[key] = {el: wrap, sig};
  return wrap;
}
