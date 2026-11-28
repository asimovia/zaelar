// js/pending.js — What he just sent, in the thread at once (V2-955 M4): a bubble with a pending mark the moment he
// sends, reconciled by its order's outbox row. «sent» drops it (the connector's echo is the real message); «failed»
// or a refusal keeps it in the thread with the reason, Reintentar and Editar — his text is never lost and never
// silently gone (V2-819: a box emptied before anything was known lost a message). An «unconfirmed» row says so and
// offers no retry: it may have left, and a second order could send it twice.
import { PLAT, tt } from "./state.js";
import { el } from "./dom.js";
import { icon } from "./glyph.js";
import { _sendFailText } from "./compose.js";

const _out = {};          // conversation key → [{ref, text, files, chat, at, fail}] — this screen's sends, oldest first

export function track(key, entry){ (_out[key] = _out[key] || []).push({...entry, at: Date.now()}); }
export function refuse(key, ref, why){ const e = (_out[key] || []).find(x => x.ref === ref); if(e) e.fail = why; }
const _gone = new Set();   // refs he retried or took back to the box: their old failed row is not drawn again
export function drop(key, ref){ _gone.add(ref); _out[key] = (_out[key] || []).filter(x => x.ref !== ref); }

// The rows to draw for `key`: this screen's sends, and a failed order of this conversation from before a reload.
export function rows(data, key){
  const box = data.outbox || [], byRef = new Map(box.filter(r => r && r.ref).map(r => [r.ref, r]));
  const mine = (_out[key] || []).filter(e => {
    const r = byRef.get(e.ref);
    return !(r && r.state === "sent");
  });
  _out[key] = mine;
  const known = new Set(mine.map(e => e.ref));
  const older = box.filter(r => r && r.key === key && !known.has(r.ref) && !_gone.has(r.ref) && (r.state === "failed" || r.state === "unconfirmed"))
                   .map(r => ({ref: r.ref, text: r.text, files: [], chat: {platform: r.platform, chatId: r.chatId}}));
  return [...older, ...mine].map(e => {
    const r = byRef.get(e.ref);
    if(r && r.not_before && r.not_before * 1000 > Date.now()) return null;           // waits for later: the strip says it
    const state = e.fail ? "failed" : r ? r.state : "queued";
    const why = e.fail || (r && (r.state === "failed" || r.state === "unconfirmed") ? _sendFailText(r, r.platform) : "");
    return {...e, state, why};
  }).filter(Boolean);
}

// One bubble per row. `resend(entry)` sends it again; `edit(entry)` puts it back in the box.
export function bubbles(data, key, resend, edit){
  return rows(data, key).map(e => {
    const b = el("div", "mxb out pend " + e.state);
    b.dataset.ref = e.ref;
    const bg = (PLAT[(e.chat || {}).platform] || {}).bg; if(bg && e.state === "queued") b.style.background = bg;
    if(e.text) b.appendChild(el("div", "tx", e.text));
    if(e.files && e.files.length){ const f = b.appendChild(el("div", "tx")); f.append(icon("clip"), document.createTextNode(" " + e.files.map(x => x.original || x.name).join(", "))); }
    const m = b.appendChild(el("div", "m"));
    if(e.state === "queued"){
      m.appendChild(icon("clock")); m.appendChild(document.createTextNode(" " + tt("sending", null, "Enviando…")));
      return b;
    }
    m.appendChild(icon("alert")); m.appendChild(document.createTextNode(" " + e.why));
    const acts = b.appendChild(el("div", "mxpact"));
    if(e.state === "failed"){
      const again = acts.appendChild(el("button", null, tt("retry", null, "Reintentar")));
      again.onclick = () => { again.disabled = true; drop(key, e.ref); resend(e); };
    }
    const fix = acts.appendChild(el("button", null, tt("edit", null, "Editar")));
    fix.onclick = () => { drop(key, e.ref); edit(e); };
    return b;
  });
}
