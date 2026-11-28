// js/attach.js — The composer's sheets (V2-955 M4): what the clip offers — Galería · Cámara · Archivo · Pegar · Programar —
// and when a message leaves later. A sheet rises from the bottom of the conversation over a dim; a tap outside closes it.
import { S, PLAT, tt } from "./state.js";
import { el } from "./dom.js";
import { icon } from "./glyph.js";

function sheet(anchor){
  const pane = anchor.closest(".mxthread") || anchor.closest(".hb-msg");
  pane.querySelectorAll(".mxdim,.mxpop,.mxsheet").forEach(n => n.remove());
  const dim = pane.appendChild(el("div", "mxdim")), sh = pane.appendChild(el("div", "mxsheet"));
  sh.appendChild(el("div", "grab"));
  const close = () => { dim.remove(); sh.remove(); };
  dim.onclick = close;
  return {sh, close};
}

function picker(accept, capture, add){
  const i = document.createElement("input");
  i.type = "file"; i.multiple = !capture; i.style.display = "none";
  if(accept) i.accept = accept;
  if(capture) i.setAttribute("capture", "environment");
  i.onchange = () => { const f = Array.from(i.files || []); i.remove(); add(f); };
  document.body.appendChild(i);
  i.click();
}

// The clip's sheet. `att` is the composer's attachments (`compose.attachControls`); `onSchedule` opens the schedule.
export function attachSheet(anchor, att, onSchedule){
  const {sh, close} = sheet(anchor);
  const opts = sh.appendChild(el("div", "mxopts"));
  const opt = (ic, colour, label, run) => {
    const b = opts.appendChild(el("button", "mxopt")); b.setAttribute("aria-label", label);
    const c = b.appendChild(el("i")); c.style.background = colour; c.appendChild(icon(ic));
    b.appendChild(el("span", null, label));
    b.onclick = () => { close(); run(); };
  };
  opt("img", "#6d4ae8", tt("att_gallery", null, "Galería"), () => picker("image/*,video/*", false, att.add));
  opt("cam", "#d6336c", tt("att_camera", null, "Cámara"), () => picker("image/*", true, att.add));
  opt("file", "#1c7ed6", tt("att_file", null, "Archivo"), () => picker("", false, att.add));
  if(navigator.clipboard && typeof navigator.clipboard.read === "function") opt("paste", "#e8890c", tt("att_paste", null, "Pegar"), async () => {
    try{
      const items = await navigator.clipboard.read();
      const files = [];
      for(const it of items){
        const type = it.types.find(t => t.startsWith("image/"));
        if(type){ const blob = await it.getType(type); files.push(new File([blob], "pegado." + type.split("/")[1], {type})); }
      }
      if(files.length) att.add(files);
    }catch(_){ /* no clipboard permission: a paste in the field (Ctrl/⌘+V) still works */ }
  });
  opt("sched", "#0f9d76", tt("att_schedule", null, "Programar"), onSchedule);
  return sh;
}

// `withZone`: the full timestamp the send travels with, his offset included («2026-11-29T09:00+01:00»), so the
// engine reads the instant he meant wherever it runs; without it, the value a datetime-local input takes.
function localIso(d, withZone = false){
  const p = n => String(n).padStart(2, "0");
  const s = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  if(!withZone) return s;
  const o = -d.getTimezoneOffset(), a = Math.abs(o);
  return s + (o < 0 ? "-" : "+") + p(Math.floor(a / 60)) + ":" + p(a % 60);
}

// When it leaves: the next hour, tonight's or tomorrow morning's, or a time he picks — future only, and the sheet says
// to whom and by which platform it goes (it leaves even with the app closed: the engine holds it, `held.when`).
export function scheduleSheet(anchor, who, platform, onPick){
  const {sh, close} = sheet(anchor);
  sh.appendChild(el("b", "mxsht", tt("schedule_title", null, "Programar envío")));
  sh.appendChild(el("div", "mxshs", tt("schedule_to", {name: who, platform: (PLAT[platform] || {}).label || platform},
    `A ${who} por ${(PLAT[platform] || {}).label || platform} · sale aunque cierres la app`)));
  const now = new Date(), chips = sh.appendChild(el("div", "mxchips"));
  const at = [];
  const inHour = new Date(now.getTime() + 3600e3); at.push([tt("sch_in_hour", null, "En 1 hora"), inHour]);
  const tonight = new Date(now); tonight.setHours(now.getHours() < 19 ? 19 : 21, 0, 0, 0);
  if(tonight > now) at.push([tt("sch_today_at", {t: tonight.getHours() + ":00"}, `Hoy ${tonight.getHours()}:00`), tonight]);
  const morning = new Date(now); morning.setDate(now.getDate() + 1); morning.setHours(9, 0, 0, 0);
  at.push([tt("sch_tomorrow", null, "Mañana 9:00"), morning]);
  let chosen = at[0][1];
  const go = el("button", "mxwide");
  const label = () => { go.textContent = ""; go.append(icon("clock"), document.createTextNode(" " + tt("sch_go", {when: chosen.toLocaleString(S.LANG,
    {weekday: "short", hour: "2-digit", minute: "2-digit"})}, "Programar · " + chosen.toLocaleString(S.LANG, {weekday: "short", hour: "2-digit", minute: "2-digit"})))); };
  at.forEach(([text, d], i) => {
    const c = chips.appendChild(el("button", "mxtab" + (i ? "" : " on"), text));
    c.onclick = () => { chosen = d; chips.querySelectorAll(".mxtab").forEach(x => x.classList.remove("on")); c.classList.add("on"); label(); };
  });
  const pick = document.createElement("input"); pick.type = "datetime-local"; pick.className = "mxwhen"; pick.min = localIso(now);
  pick.oninput = () => { const d = new Date(pick.value); if(d > new Date()){ chosen = d; chips.querySelectorAll(".mxtab").forEach(x => x.classList.remove("on")); label(); } };
  sh.appendChild(pick);
  label();
  go.onclick = () => { close(); onPick(localIso(chosen, true)); };
  sh.appendChild(go);
  return sh;
}
