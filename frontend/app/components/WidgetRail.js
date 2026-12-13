// WidgetRail — the vertical bar on the LEFT that always says WHAT is on the canvas (V2-537, docked in V2-538).
//
// The operator's spec (2026-09-01, with his screenshot in front of him): a new widget had opened UNDER the
// floating chat and he had no way to know it was there. The rule this surface enforces: nothing on the canvas
// may be fully hidden without a visible trace — one small chip per open card, always on top, so covering or
// minimizing a widget never makes it unknowable.
//
// LAYOUT (operator, 2026-12-10 — supersedes V2-623's orb at the centre and V2-666's chevron): the bar MIRRORS the
// phone dock. Its controls sit in the ONE declared order both shells read (lib/bar-order.js): ☰ · 💬 · 🤖 | 🎤 | 🔊 · ▦,
// the mic at the true centre (the ⏻ there while the agent is off or out of credit), the outermost of each side on the
// bar's edge and the rest beside the mic. The chips of the open widgets fill the left half between ☰ and 💬. What the
// bar has that is not declared on a side — the camera, «only my voice», captions, ⏻, the face, and the four layout
// gestures V2-552 named (⊟ hide all · ⊞ show all · ▦ repack · ⤢ fit) — lives in the ☰ (BarMenu.js). The 💬 carries
// the live count of RUNNING PROCESSES (ProcessCount.js, the phone's component and number); it opens the chat as a
// column on the left (the old chevron's gesture). The agent's voice is the thin bar on the top edge, as on the phone.
//
// DOCKED, not floating: the bar OWNS the bottom edge — widgets get less vertical room while it is open, they
// never slide under it (Desktop.railBand() reserves the band; this file only announces footprint changes with
// the "hb:rail-resized" event).
//
// NEVER HIDDEN, FIXED HEIGHT (V2-619's rule carried over the rotation): the bar never hides and never
// resizes — its height is the `--wrail-h` token. The chevron still collapses the CHAT COLUMN («lo que se
// puede esconder es la columna del chat»), toggling store.chatOpen.
//
// DELIBERATE LIMITS:
//  · Not voice-addressable (name:null in SYSTEM_SURFACES, like the top bar) — the voice already opens widgets
//    by name; the rail is pure chrome. Aliases can come later without touching this file's logic.
//  · It reaches the Desktop LAZILY through window.__zaelarDesktop (the same handle the SSE bridge uses):
//    system surfaces mount before the Desktop instance exists, so a captured reference would be null forever.
//  · It repaints on the "hb:canvas-changed" event the Desktop fires from its own persistence choke points —
//    no polling, no import cycle.
//  · Generic taskbar CONCEPT only: own glyphs and layout, no OS's trade dress is imitated.
import { t } from "../core/i18n.js?v=1";
import { createEffect } from "../core/reactive.js?v=2";
import * as store from "../core/store.js?v=2";
import { chatOpen, setChatOpen, setChatTab, openChatFrom, agentState, screenState } from "../core/store.js?v=2";
import * as power from "../services/power.js?v=1";
import { APPS_ICON, CHAT_ICON, FACE_ICON, FACE_OFF_ICON, GEAR_ICON, USER_ICON } from "../lib/icons.js?v=1"; import { presenceOn, togglePresence } from "../presence/state.js?v=1";   // V2-928: the bar's swap is the face toggle
import { ProcessCount } from "./ProcessCount.js?v=1";
import { BarMenu, BAR_MENU_CSS } from "./BarMenu.js?v=1";
import { barSides } from "../lib/bar-order.js?v=1";
import { creditAction, noCredit, noticeKind } from "../core/account-link.js?v=3"; import { accountHref, spendTicket, topUpSection } from "../core/account-door.js?v=1";
import { inNativeApp } from "../core/native.js?v=1";   // V2-870: no purchase path inside the app
import * as api from "../services/api.js?v=2";

function injectStyles(){
  if(document.getElementById("wrail-css")) return;
  const s=document.createElement("style"); s.id="wrail-css";
  s.textContent=`
  /* V2-623 — the system bar lives at the BOTTOM now (operator, 2026-09-08: «move the left bar to bottom.
     orbe goes to center, left and right side contains the open widgets and the other icons»). Zones, L→R:
     the LEFT cluster (chat chevron + process count, V2-666) · chips (flex:1) · orb centre (fixed) · tools
     (flex:1) — the two flexible halves are equal so the orb zone sits at the true middle. */
  /* V2-689 — the DOCK has to read as part of the operating system at a glance, not as one more row floating
     over the desk. What makes it read that way is not decoration: its own ground (the sidebar rung, distinct
     from the desk under it), a real border along its top edge, and a shadow cast UPWARD that is barely there —
     just enough to say the band is in front of the desk rather than painted onto it. The blur stays very
     small: this is a clean dark interface, not glass. */
  #wrail{position:fixed;left:0;right:0;bottom:0;z-index:9002;display:none;box-sizing:border-box;
    flex-direction:row;align-items:center;gap:var(--sp-2,8px);padding:0 var(--sp-3,12px);
    height:var(--wrail-h,58px);overflow:hidden;
    background:color-mix(in srgb,var(--hb-sidebar,#0E1014) 94%,transparent);
    border-top:1px solid var(--hb-line,rgba(255,255,255,.10));
    box-shadow:0 -1px 0 rgba(255,255,255,.02), 0 -6px 20px rgba(0,0,0,.28);
    backdrop-filter:blur(8px)}
  #wrail.on{display:flex}
  /* V2-617 — orb-style silhouettes: big hit targets, thick strokes, no box until you hover (the orb lid's
     own language). The operator's report on the old 30px/11px buttons: «no logro entender ninguno».
     V2-692 — 44/21 → 40/20 so the controls still breathe inside the shorter band (9px of air above and
     below). 40 is the floor a pointer target may sit at, so this is the last px the band can give back. */
  #wrail button{width:40px;height:40px;flex:none;border-radius:var(--hb-r-m,10px);border:1px solid transparent;
    cursor:pointer;background:transparent;color:var(--hb-muted,#A7AFBC);
    display:flex;align-items:center;justify-content:center;
    font:600 var(--fs-micro,0.75rem)/1 var(--sans,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif);
    overflow:hidden;padding:0;box-sizing:border-box;
    transition:background var(--hb-t-fast,120ms) ease,color var(--hb-t-fast,120ms) ease,
               border-color var(--hb-t-fast,120ms) ease}
  #wrail button svg{width:20px;height:20px;flex:none}
  #wrail button:hover{background:var(--hb-hover,#242A34);color:var(--hb-ink,#F2F4F7)}
  #wrail button:active{background:var(--hb-bubble,#1D222A)}
  #wrail button:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px var(--hb-accent,#9B7CFF))}
  #wrail button:disabled{opacity:.35;cursor:default;background:transparent}
  /* V2-666 — chips carry the widget's NAME, not just its initials (operator, 2026-09-11: "vídeo", "música",
     "archivos" have to fit, more or less, in five or six characters). Three fixed widths, same for every
     chip at a given level — refresh() PICKS the level from the space actually left between the chips'
     left edge and the orb zone, widest-that-fits first, falling back to 3 then 1 character when there are
     too many open widgets to letter them out in full. */
  /* a chip is a card ON the dock: the widget rung, so it stands out from the band the way a widget stands out
     from the desk — the same ladder, one level down. */
  /* V2-692 — a chip is a LABEL, not an icon (operator, on his own screenshot: «no hay padding lateral, el
     botón es muy alto, cosa que no tiene sentido, parece un desperdicio de espacio»). It inherited the 44px
     square of the icon buttons beside it and then wore 12px text inside it: 31px of dead air, and the word
     ran edge to edge because the rule that zeroes padding for an icon also zeroed it for a word. So the chip
     leaves the icon geometry and takes the product's own small-control height instead — the same
     --hb-ctl-h-sm the tray icons and the widgets' own toolbars stand at, which is what makes it read as part
     of one system rather than as a dock invention. Radius drops to --hb-r-s for the shorter box. */
  #wrail .wr-chip{border:1px solid var(--hb-line,rgba(255,255,255,.14));background:var(--hb-bg,#1F242B);
    color:var(--hb-ink,#F2F4F7);flex:none;
    width:96px;height:var(--hb-ctl-h-sm,32px);padding:0 10px;border-radius:var(--hb-r-s,8px)}
  /* The name is TRUNCATED BY THE PIXEL, not by a character count: the label carries the widget's whole name
     and the box ellipses whatever does not fit. A hard slice produced "CONTAC", a word cut mid-syllable with
     no mark, which reads as a rendering bug rather than as an abbreviation — and it also meant a chip could
     hold six narrow letters or six wide ones and only one of those fit. The full name stays in textContent,
     so anything reading the dock aloud still gets the real word. */
  #wrail .wr-chip .wr-chipn{display:block;min-width:0;max-width:100%;
    overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  /* Only the FIRST letter is forced up, never the whole string: a widget whose name never reached a manifest
     falls back to its bare id, which is lower-case, and a chip reading "contactos" beside a header reading
     "Contactos" is the kind of seam the eye finds immediately. capitalize would also re-case the rest. */
  #wrail .wr-chip .wr-chipn::first-letter{text-transform:uppercase}
  #wrail .wr-chip.wr-lv3{width:52px;padding:0 var(--sp-2,8px)}
  /* one letter: no padding to give, and no ellipsis either — an initial is an abbreviation on purpose. */
  #wrail .wr-chip.wr-lv1{width:32px;padding:0;letter-spacing:.04em}
  #wrail .wr-chip:hover{background:var(--hb-hover,#3C434F);border-color:var(--hb-line-strong,rgba(255,255,255,.24))}
  /* MINIMIZED is said twice — dimmer AND dashed — so the state survives a colourblind reader (the operator's
     rule about never leaning on colour alone), and it is the one chip state that is not merely a hover. */
  #wrail .wr-chip.min{opacity:.45;border-style:dashed}
  /* V2-690 — THE ACTIVE APPLICATION. The dock could say what is OPEN and what is HIDDEN and had no way to say
     which card the operator is actually in, which is the one thing a system bar exists to answer at a glance.
     Said TWICE, like every other state here: an accent underline pinned to the bar's own edge (the shape a
     dock uses, and the half that survives a colourblind reader) plus a light accent wash. It is a DEGREE of
     the same chip, never a different chip — the card it points at is marked the same way, with .hb-focus.
     A minimized card is never the active one, so .min wins by coming after. */
  /* V2-692 — what the underline MEANS, since the operator asked and could not tell from looking: it is not
     "running" and not "open" (every chip on the bar is open — that is what being a chip is). It marks the one
     card that is IN FRONT: the one a click lands on, the one a drag moves, the one the window border is
     already marking with .hb-focus. His own objection is the reason it stays a whisper and not a badge —
     voice reaches any widget by name whether or not it is in front, so this is a fact about the pointer, not
     about which widget is listening. The hover tooltip now says it in words. Said three times so no single
     channel carries it: accent wash, accent border, and the weight of the label itself — the last one is the
     half that survives a reader who cannot separate the colours. */
  #wrail .wr-chip.on{background:color-mix(in srgb,var(--hb-accent,#AE90FF) 15%,var(--hb-bg,#1F242B));
    border-color:color-mix(in srgb,var(--hb-accent,#AE90FF) 45%,transparent);color:var(--hb-ink,#F2F4F7);
    font-weight:700;position:relative}
  /* INSIDE the chip, not hanging below it: every button in this bar is overflow:hidden (chip labels are
     clipped rather than allowed to widen the bar), which clips at the PADDING box — so a marker at
     bottom:-1px paints one of its two pixels and silently renders at half the weight it declares.
     Inset by the radius so it starts and ends where the chip's straight edge does, instead of running into
     the corner curve — at the old 44px box nobody could see the difference; at 32px it is the whole look. */
  #wrail .wr-chip.on::after{content:"";position:absolute;left:8px;right:8px;bottom:0;height:2px;
    border-radius:2px 2px 0 0;background:var(--hb-accent,#AE90FF)}
  #wrail .wr-chip.on.min::after{display:none}
  /* THE HALVES (2026-12-10): two equal flexible halves around the centre, so the mic sits at the true middle. Each half
     is [edge] … [beside the mic]; the left half's middle holds the chips (and, out of credit, the way back to credit). */
  #wrail .wr-half{flex:1 1 0;min-width:0;display:flex;align-items:center;gap:2px}
  #wrail .wr-edge,#wrail .wr-flank,#wrail .wr-centre{flex:none;display:flex;align-items:center;gap:2px}
  #wrail .wr-rgap{flex:1 1 0}
  /* V2-822 — the process count is ProcessCount.js (.pcount, in core/shared-surfaces.css), riding the 💬 as on the
     phone: hidden at zero, a bare number beside the glyph. */
  #wrail .wr-chat{width:auto;min-width:40px;gap:4px;padding:0 8px}
  #wrail .wr-chat .pcount{display:none;gap:4px;color:var(--hb-ink,#F2F4F7)}
  #wrail .wr-chat .pcount.on{display:inline-flex;align-items:center}
  #wrail .wr-chat .pcount.pausing,#wrail .wr-chat .pcount.held{color:var(--hb-warn-ink,#e8b673)}
  #wrail .wr-chat.on{color:var(--hb-accent,#AE90FF)}
  /* chips flow LEFT→RIGHT and scroll among themselves */
  #wrail .wr-chips{display:flex;flex-direction:row;gap:6px;align-items:center;justify-content:flex-start;
    flex:1 1 0;min-width:0;overflow-x:auto;overflow-y:hidden;scrollbar-width:none;padding:0 6px}
  #wrail .wr-chips::-webkit-scrollbar{display:none}
  #wrail .wr-mid{flex:1 1 0;min-width:0;display:flex;align-items:center}
  /* V2-823 — the apps launcher and the face say they are open the way every switch here does: accent ink on a wash. */
  #wrail .wr-apps.on,.wr-swap.on{color:var(--hb-accent,#9B7CFF);background:color-mix(in srgb,var(--hb-accent,#9B7CFF) 16%,transparent)}
  #wrail .orbic{width:40px;height:40px}
  /* V2-792 §9: the same language as the phone — LILAC on/open, GREY off/closed. */
  #wrail .orbic.on{color:var(--hb-accent,#AE90FF)}
  #wrail .orbic.off,#wrail .orbic.wait{color:var(--hb-muted-2,#99A2AE)}   /* .wait: parked for the wake word (4.327) */
  /* THE CENTRE: the mic (Orb.js hands it over while the eye is docked in the bar), and the ⏻ in its place while the
     agent is off or out of credit (one tap rule, services/power.js centreTap). Both stay mounted, swapped by
     visibility (V2-124's lesson, node 4.19). */
  #wrail .wr-pwr{display:none;color:var(--hb-muted,#A7AFBC)}
  #wrail .wr-pwr.off,#wrail .wr-pwr.free{display:flex}
  #wrail .wr-pwr.free{color:var(--hb-accent,#AE90FF)}
  #wrail .wr-pwr.off~[data-ctl="mic"]{display:none}
  /* THE AGENT'S VOICE: the phone's bar on the top edge (visualizer.js writes --lv), only while the eye is in the bar. */
  #wrail .wr-vbar{position:absolute;left:50%;top:0;width:min(60%,520px);height:2px;transform:translateX(-50%);pointer-events:none}
  #wrail .wr-vbar i{position:absolute;top:0;height:2px;width:calc(46px + var(--lv,0) * (50% - 46px));border-radius:2px;
    background:var(--hb-wave,var(--hb-muted-2,#99A2AE));transition:width .06s linear,background .2s}
  #wrail .wr-vbar i.a{right:50%} #wrail .wr-vbar i.b{left:50%}
  #wrail[data-st="speaking"] .wr-vbar i{background:var(--hb-wave,#ff8a2a);box-shadow:0 0 8px var(--hb-wave,rgba(255,138,42,.7))}
  body:not(.hb-orb-bar) #wrail .wr-vbar,#wrail[data-st="off"] .wr-vbar{display:none}
  /* FREE MODE (INI-089): out of credit the controls that think aloud leave the bar — the 💬 and its count, the mic,
     speaker, captions, wake word and «only my voice» — the centre is the plain ⏻ (lit: the agent runs), and the way
     back to credit arrives. The credit coming back undoes it, the body class being derived. */
  body.hb-free #wrail .wr-chat,body.hb-free #wrail .wr-vbar,body.hb-free [data-ctl="mic"],body.hb-free [data-ctl="spk"],
  body.hb-free [data-ctl="cap"],body.hb-free [data-ctl="bot"],body.hb-free [data-ctl="lock"]{display:none!important}
  /* The way back to credit: centred between ☰ and ⏻ (operator, 2026-12-10) — free, the middle is a 3-column grid,
     chips in the first, so no track sizes from content (the chip RO cannot feed itself). An outline lit on hover. */
  body.hb-free #wrail .wr-mid{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr)}
  #wrail .wr-topup{display:none;align-items:center;height:32px;padding:0 16px;border-radius:16px;white-space:nowrap;text-decoration:none;
    font:600 13px/1 var(--sans,system-ui);color:var(--hb-ink,#F2F4F7);background:transparent;border:1px solid var(--hb-accent,#AE90FF);transition:background .18s,color .18s,box-shadow .18s}
  #wrail .wr-topup:hover,#wrail .wr-topup:active,#wrail .wr-topup:focus-visible{background:var(--hb-accent-fill,#AE90FF);color:var(--canvas,#0B0D10);box-shadow:0 0 14px color-mix(in srgb,var(--hb-accent,#AE90FF) 55%,transparent);outline:none}
  body.hb-free #wrail .wr-topup:not(.unknown){display:flex;grid-column:2}   /* V2-801: no top-up without a known empty account */
  ${BAR_MENU_CSS}
  `; document.head.appendChild(s);
}

function desk(){ return window.__zaelarDesktop || null; }

// V2-666 — same width for every chip at a level; the widest level that fits wins. Matches the CSS widths
// above (`.wr-chip`/`.wr-lv3`/`.wr-lv1`) and the gap the flex row lays chips out with.
// V2-692 — the widths grew with the padding the chips finally have, and the widest one grew again so a real
// widget name lands whole: 96/52/32. A level is a WIDTH now, not a character budget (see chipLabel).
const CHIP_CHARS = [6, 3, 1];
const CHIP_W = { 6: 96, 3: 52, 1: 32 };
const CHIP_GAP = 6;
const CHIP_LV_CLASS = { 6: "", 3: " wr-lv3", 1: " wr-lv1" };

function chipName(w, id){
  // The card header already carries the canonical NAME (V2-082); the chip wears it whole, and in the SAME
  // case the header wears it. V2-692 dropped the upper-casing: it was inherited from the days when a chip
  // held two initials, and on a whole word it costs about a fifth of the width for text that is harder to
  // read than the mixed case it replaced — which is the wrong side of the standing rule that reading wins.
  // Written out, the chip is now the window title one size down, which is the point of a dock.
  return (w && w.nameBtn && w.nameBtn.textContent || id).trim() || "?";
}

function chipLabel(w, id, chars){
  // V2-692 — the label is no longer SLICED at levels 6 and 3: the box ellipses whatever does not fit, which
  // is the only cut that knows how wide the letters actually are. A hard six-character slice produced
  // "CONTAC" — a word broken mid-syllable with no mark, which reads as a rendering fault. The ONE level that
  // still counts characters is the single initial, because an initial is an abbreviation by intent and
  // "C…" would be a worse one.
  const name=chipName(w, id);
  return chars===1 ? name.slice(0,1).toUpperCase() : name;
}

// The widest level whose chips, all together, still fit the space actually left for them — measured
// against the chips container's OWN width, which the flex layout already fixes independently of its
// content (flex:1 1 0, min-width:0; the orb zone and the tools column are the siblings that box it in).
function chipLevel(chipsEl, count){
  if(!count) return CHIP_CHARS[0];
  const avail = chipsEl ? chipsEl.clientWidth : 0;
  for(const lvl of CHIP_CHARS){
    const needed = count*CHIP_W[lvl] + (count-1)*CHIP_GAP;
    if(needed <= avail) return lvl;
  }
  return CHIP_CHARS[CHIP_CHARS.length-1];
}

// V2-690 — the ACTIVE card, i.e. the one the operator is working in. `hb-focus` is the desktop's own
// single-writer marker (_bringFront), so the dock reports the same fact the window border already shows
// rather than inventing a second opinion about it. A canvas nobody has clicked yet has no focused card;
// there the topmost visible one is the honest answer, because that is what a click would reach.
function activeCardId(d){
  let focused=null;
  d.wins.forEach((w,id)=>{ if(w && w.card && w.card.classList.contains("hb-focus")) focused=id; });
  if(focused && !d.isMinimized(focused)) return focused;
  return topCardId(d);
}

function topCardId(d){
  // The visible card with the highest z — the one a click would reach first.
  let best=null, bz=-1;
  d.wins.forEach((w,id)=>{
    if(!w.card || w.card.classList.contains("hb-minned")) return;
    const z=parseInt(w.card.style.zIndex)||0;
    if(z>=bz){ bz=z; best=id; }
  });
  return best;
}

// Footprint change → tell the Desktop, which shoves any card out from under the bar. Announced only when the
// occupied width actually changed: refresh() runs on every canvas event and must not echo it back as a resize.
let _lastFoot = null;
function announce(el){
  const w = el.classList.contains("on") ? el.getBoundingClientRect().width : 0;
  if(_lastFoot !== null && Math.abs(w - _lastFoot) < 1) return;
  _lastFoot = w;
  try{ document.dispatchEvent(new CustomEvent("hb:rail-resized")); }catch(_){}
}

function refresh(el){
  const d=desk();
  const chips=el.querySelector(".wr-chips");
  // V2-619, the operator's rule: the system bar NEVER hides — with zero widgets the chips area is simply
  // empty and the layout tools sit disabled. (It used to vanish with the last card, which also made the
  // version tag and the desk's left inset come and go with it.)
  el.classList.add("on");
  if(!d || !d.wins || d.wins.size===0){
    chips.innerHTML="";
    for(const b of [el._hide,el._show]) if(b) b.disabled=true;
    announce(el); return;
  }
  const level=chipLevel(chips, d.wins.size);
  const lvClass=CHIP_LV_CLASS[level];
  const active=activeCardId(d);
  chips.innerHTML="";
  d.wins.forEach((w,id)=>{
    const b=document.createElement("button");
    b.className="wr-chip"+lvClass+(id===active?" on":"")+(d.isMinimized(id)?" min":"");
    b.dataset.wid=id;
    const name=(w && w.nameBtn && w.nameBtn.textContent || id).trim();
    // The label goes in its OWN element: text-overflow needs a block to ellipse, and the chip itself is a
    // centring flex box, where the text would be an anonymous item the property can never reach.
    const lb=document.createElement("span"); lb.className="wr-chipn";
    lb.textContent=chipLabel(w,id,level);
    b.appendChild(lb);
    // V2-692 — the tooltip SAYS what the accent underline means, because the operator looked at it and could
    // not tell («esa barrita de color abajo entiendo que indica, bueno no sé lo que indica»). A marker whose
    // meaning has to be guessed is decoration; one sentence on hover turns it back into information.
    b.title=name
      +(d.isMinimized(id)?" · "+t("rail.minimized"):(id===active?" · "+t("rail.inFront"):""));
    // Taskbar semantics: minimized → bring it back on top; buried → bring it on top; already on top → minimize.
    b.onclick=()=>{ const dd=desk(); if(!dd) return;
      if(dd.isMinimized(id)) dd.reveal(id);
      else if(topCardId(dd)===id) dd.minimize(id);
      else { const ww=dd.wins.get(id); if(ww&&ww.card) dd._bringFront(ww.card); }
      refresh(el);
    };
    chips.appendChild(b);
  });
  // HIDE ALL and SHOW ALL are two buttons, not one toggle whose meaning flips (V2-552, his spec: «un botón que
  // esconde todos los widgets… y luego tiene que haber otro botón para restaurarlos»). A single glyph that
  // changes under you is a control you have to read before you can use it, and it cannot be aimed at from
  // muscle memory. Each is disabled when it would do nothing, which says the same thing without moving.
  const anyVisible=[...d.wins.keys()].some(id=>!d.isMinimized(id));
  const anyHidden=[...d.wins.keys()].some(id=>d.isMinimized(id));
  const hide=el._hide, show=el._show;
  if(hide){ hide.disabled=!anyVisible; hide.title=t("rail.hideAll"); }
  if(show){ show.disabled=!anyHidden;  show.title=t("rail.showAll"); }
  announce(el);
}

export function WidgetRail(){
  injectStyles();
  const el=document.createElement("div"); el.id="wrail";
  // V2-617: the tools are SILHOUETTE icons (stroke currentColor, the orb lid's language) instead of the old
  // 11px text glyphs the operator could not read. Same four gestures, same handlers — only the face changed.
  const ICONS={
    hide:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="4.5" width="17" height="15" rx="3"/><path d="M8 15h8"/></svg>',
    show:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/></svg>',
    comp:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2.5"/><path d="M4 12h16M12 4v16"/></svg>',
    fit:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 17 17 7M10 7h7v7"/></svg>',
  };
  const mk=(cls,svg)=>{ const b=document.createElement("button"); b.className=cls; if(svg) b.innerHTML=svg; return b; };
  const hide=mk("wr-hide",ICONS.hide);   // minimize every card — hide, never close: the chips stay, so each comes back
  const show=mk("wr-show",ICONS.show);   // bring back everything that was hidden
  const comp=mk("wr-compact",ICONS.comp);// close the gaps, KEEPING every card's size
  const fitA=mk("wr-fitall",ICONS.fit);  // shrink to fit: everything on screen at once
  const apps=mk("wr-apps",APPS_ICON);    // V2-823 — the apps window (a toggle: a second click closes it)
  const swap=mk("wr-swap","");           // V2-928 — the agent's face, shown or hidden
  const menu=BarMenu();
  // The person and the setup, reachable from the bar as from the phone's ☰: the account on a hosted engine, Settings on
  // a self-hosted one (the top bar's own split). The one that does not apply is hidden, and so is its row.
  const acct=mk("wr-acct",USER_ICON), conf=mk("wr-conf",GEAR_ICON);
  acct.onclick=(e)=>{ e.stopPropagation(); store.setAccountOpen(!store.accountOpen()); };
  conf.onclick=(e)=>{ e.stopPropagation(); store.setConfigOpen(!store.configOpen()); };
  createEffect(()=>{ const cloud=!!store.cloudProfile(); acct.hidden=!cloud; conf.hidden=cloud;
                     acct.title=t("topbar.account.title"); conf.title=t("topbar.settings.title"); });
  el._hide=hide; el._show=show;
  // THE 💬 with the live count of running processes (V2-822: one component, one number on both shells). From the bar
  // the wall opens NESTED to the left (operator, 2026-10-04); a tap on the number goes to the processes (decision 4).
  const chat=mk("wr-chat",CHAT_ICON); chat.append(ProcessCount({ as: "span" }));
  chat.onclick=(e)=>{ e.stopPropagation(); if (e.target.closest(".pcount")) return openChatFrom("bar", "procesos");
    if (chatOpen()) return setChatOpen(false);
    openChatFrom("bar", store.liveProcessCount()>0 && store.chatTab()==="procesos" ? "procesos" : "chat"); };
  createEffect(()=>{ const open=!!chatOpen(); chat.classList.toggle("on", open);
                     chat.title=open?t("rail.hideChat"):t("rail.showChat"); });
  // THE CENTRE's ⏻ face: off → a tap switches the agent on; free → lit, a tap switches it off (services/power.js).
  const pwr=mk("wr-pwr",'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/></svg>');
  pwr.onclick=(e)=>{ e.stopPropagation(); power.centreTap("bar"); };
  createEffect(()=>{ const s=screenState(); el.dataset.st=s;
                     pwr.classList.toggle("off", s==="off"); pwr.classList.toggle("free", s==="free");
                     pwr.title=t("orb.power_"+(s==="free"?"free":agentState())); });
  const paintSwap=()=>{
    const on=presenceOn();
    swap.innerHTML=on?FACE_ICON:FACE_OFF_ICON;
    swap.title=on?t("presence.hide"):t("presence.show");
    swap.classList.toggle("on",on);
  };
  swap.onclick=(e)=>{ e.stopPropagation(); togglePresence("bar"); };
  createEffect(paintSwap);
  hide.onclick=()=>{ const d=desk(); if(d){ d.minimizeAll(); refresh(el); } };
  show.onclick=()=>{ const d=desk(); if(d){ d.revealAll();  refresh(el); } };
  // The two bulk layouts are DIFFERENT gestures and used to be one: `compact` closes the gaps and leaves every
  // card the size the operator made it; `arrange` shrinks everything into equal cells so it all fits at once.
  comp.onclick=()=>{ const d=desk(); if(d){ d.compact(); refresh(el); } };
  fitA.onclick=()=>{ const d=desk(); if(d){ d.arrange(); refresh(el); } };
  apps.onclick=(e)=>{ e.stopPropagation(); store.setAppsWindowOpen(!store.appsWindowOpen()); };
  createEffect(()=>{ apps.classList.toggle("on", !!store.appsWindowOpen()); });
  // FREE MODE (INI-089): the body class every shell rule above reads, and the way back to credit.
  const topup=document.createElement("a"); topup.className="wr-topup"; topup.target="_blank"; topup.rel="noopener";
  topup.onclick=()=>{ spendTicket(); api.uiEvent("energy:top_up", { where: "bar" }); };
  createEffect(()=>{ document.body.classList.toggle("hb-free", noCredit(store.energy()));
                     const href=noticeKind(store.energy())==="out" && accountHref(topUpSection());
                     if (href) topup.href=href; else topup.removeAttribute("href");
                     topup.textContent=t(inNativeApp() ? "energy.free.account" : "energy.free." + creditAction(store.energy()));
                     topup.title=t("energy.free.label"); topup.classList.toggle("unknown", noticeKind(store.energy())!=="out"); });
  // THE PLACES, and the seating: the bar's own controls plus whatever the eye lends it while docked here (Orb.js sends
  // them on `hb:bar-seat`), placed by the ONE declared order (lib/bar-order.js). Controls are MOVED, never rebuilt.
  const div=(cls)=>{ const d=document.createElement("div"); d.className=cls; return d; };
  const edgeL=div("wr-edge wr-edge-l"), flankL=div("wr-flank wr-flank-l"), centre=div("wr-centre");
  const flankR=div("wr-flank wr-flank-r"), edgeR=div("wr-edge wr-edge-r");
  const chips=div("wr-chips"), mid=div("wr-mid"); mid.append(chips,topup);
  const lhalf=div("wr-half wr-lhalf"), rhalf=div("wr-half wr-rhalf"); lhalf.append(edgeL,mid,flankL); rhalf.append(flankR,div("wr-rgap"),edgeR);
  const vbar=document.createElement("span"); vbar.className="wr-vbar"; vbar.setAttribute("aria-hidden","true");
  vbar.append(document.createElement("i"),document.createElement("i")); vbar.firstChild.className="a"; vbar.lastChild.className="b";
  const own={ menu: menu.button, chat, apps, account: acct, settings: conf, face: swap, hide, show, compact: comp, fit: fitA };
  let lent={};
  const seat=()=>{
    const all={ ...lent, ...own }, at=barSides(Object.keys(all)), pick=(id)=>{ all[id].dataset.bar=id; return all[id]; };
    const L=at.left.map(pick), R=at.right.map(pick);
    edgeL.replaceChildren(...L.slice(0,1)); flankL.replaceChildren(...L.slice(1));
    flankR.replaceChildren(...R.slice(0,-1)); edgeR.replaceChildren(...R.slice(-1));
    centre.replaceChildren(pwr, ...(at.centre ? [pick(at.centre)] : []));
    menu.fill(at.menu.map(pick));
    announce(el);
  };
  document.addEventListener("hb:bar-seat",(e)=>{ lent=(e.detail)||{}; seat(); });
  seat();
  el.append(lhalf,centre,rhalf,vbar);
  el.classList.add("on");   // V2-619: visible from birth — the bar never hides, widgets or none
  document.addEventListener("hb:canvas-changed",()=>refresh(el));
  // V2-666 — the chip level has to track the space actually LEFT for chips, not just the widget count: a
  // narrower window (or a docked chat column eating into the bar) can shrink that space with the canvas
  // itself unchanged. `chips` is a 0-based flex item (a 1fr grid track when free): its width never grows from its
  // content — safe to watch without the watch re-triggering itself.
  try{ new ResizeObserver(()=>refresh(el)).observe(chips); }catch(_){ addEventListener("resize",()=>refresh(el)); }
  // Tooltips read the i18n bundle, which loads async — repaint once shortly after mount so they land translated.
  const titles=()=>{ comp.title=t("rail.compact"); fitA.title=t("rail.fitAll");
                     hide.title=t("rail.hideAll"); show.title=t("rail.showAll");
                     apps.title=t("rail.apps"); apps.setAttribute("aria-label", t("rail.apps")); };
  setTimeout(()=>{ titles(); paintSwap(); refresh(el); }, 800);
  titles();
  return el;
}
