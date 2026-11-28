// js/list.js — A message's mail actions and the compact email row and list (the chats are `inbox.js`/`conv.js`, V2-955).
// Moved verbatim out of widget.js (refactor2710-12).
import { _expanded, tt } from "./state.js";
import { el, iconButton, markBusy } from "./dom.js";
import { displayBody, fmtWhen } from "./media.js";

export function messageActions(it, ctx){
  const acts = el("div","tacts");
  const read=iconButton("check",tt("mark_read", null, "Marcar como leído")); read.onclick=()=>ctx.action("read",{n:it.n});
  const dis=iconButton("close",tt("dismiss", null, "Descartar (no marcar leído)")); dis.onclick=()=>ctx.action("dismiss",{n:it.n});
  acts.append(read,dis);
  if(it.platform==="email"){
    // Email-only affordances (V2-543): they act on the REAL mailbox, which is the whole point of the widget
    // being a substitute — other platforms have no archive/delete API and get no fake buttons.
    const arc=iconButton("archive",tt("archive", null, "Archivar en tu buzón real"));
    arc.onclick=()=>{ markBusy(arc); ctx.action("archive",{n:it.n}); };
    const del=iconButton("trash",tt("trash", null, "Borrar en tu buzón real (pide confirmación)"));
    del.onclick=()=>ctx.action("trash",{n:it.n});
    acts.append(arc,del);
  }
  const mute=iconButton("mute",tt("mute_channel", null, "Silenciar este canal"));
  mute.onclick=()=>{ markBusy(mute); ctx.action("hide",{n:it.n}); };
  acts.append(mute);
  return acts;
}

// V2-616 — a bubble timeline, not a repeated-name log. His report: in a 1:1 chat the sender's name on
// EVERY line is noise (the header above the list already names who this is), and his OWN replies need to
// stand apart from theirs at a glance — the classic left/right convention, not an indented quieter copy of
// the same row shape. `isGroup` is the ONLY thing that still earns a per-bubble name: a group has no single
// "who this is" to put in the header, so each inbound bubble still has to say which member sent it.
export function emailRow(it, ctx, openMail){
  const urgente = it.urgencia === "alta";
  const row = el("div","mrow");
  row.title = tt("open", null, "Abrir");
  const lead = el("span","tlead");
  lead.style.background = urgente ? "var(--hb-risk,#e5484d)" : "var(--hb-accent,#3D6FE0)";
  row.appendChild(lead);

  const main = el("div","mmain");
  const line1 = el("div","mline1");
  line1.appendChild(el("span","mfrom", it.from!=null ? it.from : "?"));
  const when = fmtWhen(it.ts);
  if(when) line1.appendChild(el("span","mwhen", when));
  main.appendChild(line1);
  // `subject` is a first-class field on the item (mailbox.py/service.py) — reading it directly is more
  // reliable than parsing it back out of `body`, which only carries "[Asunto: X]\n…" on a LIVE arrival and
  // nothing at all on history (V2-546's `load_more` already folds subject into body there for that reason).
  const subj = (it.subject || "").trim() || displayBody(it.body, it.mediaType).split("\n")[0] || tt("no_subject", null, "(sin asunto)");
  main.appendChild(el("div","msubj", subj));
  row.appendChild(main);

  row.onclick=()=>{ ctx.top(); openMail(mailKey(it)); };
  return row;
}

// `n` is POSITIONAL and gets REUSED the moment an earlier item leaves the list (`_renumber` in data.py
// reassigns 1..len by order on every save) — `S.openMail` holding a bare `n` across a repaint would resolve
// to whatever mail inherited that number next, and silently show the WRONG one instead of falling back to
// the list. `messageId` is the STABLE identity every item already carries for exactly this reason (`_key()`
// in data.py, and the same fallback `_expanded`'s own key already uses a few lines above).
export function mailKey(it){ return it.messageId != null ? it.messageId : it.n; }

export function emailList(items, ctx, openMail){
  const wrap = el("div","tl");
  items.forEach(it=> wrap.appendChild(emailRow(it, ctx, openMail)));
  return wrap;
}
