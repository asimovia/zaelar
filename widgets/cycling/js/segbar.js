// Cycling — the segment bar (V2-961 §12.2): inside a segment, ONE row of the live ride's frame on every page (data,
// map, ghost), where the state line goes: the segments he is inside as numbered pills in THE order the engine states
// (`ghost.inside`, longest first: 1 is the main one), his gap to the reference of the one the ghost races (green
// ahead, red behind) and a thin progress. A pill is the act `ghost_select {segment: id}` — the same act the voice runs; the
// rest of the bar opens the Ghost page. Outside a segment the bar is not there. At most PILLS_MAX pills, and only the
// ones whose whole name fits the row (no label is cut, §12.7): the rest say how many more, the selected one always shown.
// When the state line has a warning (no GPS, no data) it wins the row: the gap would not be «now».

import { tt, txt, btn, fmtSec } from "./util.js";
import * as G from "./ghost.js";

export const PILLS_MAX = 3;

export function segBar(h, open) {
  const b = txt("div", "cy-segbar"); b.setAttribute("data-strip", "1");
  b.onclick = (e) => { if (!e.target.closest(".cy-segpill")) open(); };
  h.sbPills = txt("div", "cy-segpills"); h.sbGap = txt("span", "cy-seggap");
  const row = txt("div", "cy-segrow"); row.appendChild(h.sbPills); row.appendChild(h.sbGap); b.appendChild(row);
  h.sbProg = txt("div", "cy-segprog"); h.sbFill = txt("i"); h.sbProg.appendChild(h.sbFill); b.appendChild(h.sbProg);
  return b;
}

// The pills shown: the first PILLS_MAX in the order, the selected one always among them; the rest are counted.
export function shownPills(inside, selected) {
  const first = inside.slice(0, PILLS_MAX);
  if (inside.length > PILLS_MAX && !first.some((s) => s.id === selected)) {
    const sel = inside.find((s) => s.id === selected);
    if (sel) first[PILLS_MAX - 1] = sel;
  }
  return { pills: first, more: Math.max(0, inside.length - first.length) };
}

// The gap to the reference of the segment the ghost races: its PR, else its fastest attempt. null when none.
export function gapNow(g, now) {
  const rivals = G.competitors(g, now), ref = G.reference(rivals);
  return ref ? Math.round(ref.deltaSec) : null;
}

export function patchBar(h, g, now, on) {
  const bar = h.segbar; bar.hidden = !on;
  if (!on) return;
  const inside = g.inside || [];
  const key = inside.map((s) => s.n + ":" + s.id + ":" + (s.id === g.selected)).join() + "@" + h.sbPills.clientWidth;
  if (key !== h.sbKey) {
    h.sbKey = key;
    let { pills, more } = shownPills(inside, g.selected);
    const draw = () => {
      h.sbPills.textContent = "";
      for (const s of pills) {
        const p = btn("cy-segpill" + (s.id === g.selected ? " is-on" : ""), inside.length > 1 ? s.n + " · " + (s.name || "") : (s.name || ""),
          () => h.a.ctx.action("ghost_select", { segment: String(s.id) }));   // the identity: a number is a position
        p.title = s.name || "";
        if (s.n === 1) p.setAttribute("aria-label", tt("seg_main", null, "main") + " · " + (s.name || ""));   // the bar's name for it, the digest's too
        h.sbPills.appendChild(p);
      }
      if (more) h.sbPills.appendChild(txt("span", "cy-segmore", tt("seg_more", { n: more }, "+{n} more")));
    };
    draw();
    // What does not fit whole leaves the row and is counted, the last non-selected first. Measured on the next frame,
    // once the card's stylesheet has laid the row out (a measure at mount reads an unstyled row).
    const box = () => h.sbPills.getBoundingClientRect().right;
    const cut = () => [...h.sbPills.children].some((c) => c.scrollWidth > c.clientWidth + 1 || c.getBoundingClientRect().right > box() + 0.5);
    requestAnimationFrame(() => {
      if (h.sbKey !== key) return;
      while (pills.length > 1 && cut()) {
        const i = pills.map((s) => s.id !== g.selected).lastIndexOf(true);
        pills = pills.filter((_, k) => k !== i); more += 1; draw();
      }
      if (cut()) h.sbPills.querySelector(".cy-segpill")?.classList.add("is-wrap");   // one left and still too long: it wraps
      h.sbKey = inside.map((s) => s.n + ":" + s.id + ":" + (s.id === g.selected)).join() + "@" + h.sbPills.clientWidth;
    });
  }
  const gap = g.active ? gapNow(g, now) : null;
  h.sbGap.textContent = gap == null ? "" : (gap > 0 ? "+" : gap < 0 ? "−" : "") + fmtSec(Math.abs(gap));
  h.sbGap.className = "cy-seggap" + (gap == null ? "" : gap > 0 ? " is-behind" : " is-ahead");
  h.sbFill.style.width = G.progressPct(g.active) + "%";
}

// The Ghost page outside a segment: one line, and the next one when one is near.
export function outsideLine(g, nSegs) {
  if (!nSegs) return tt("ghost_empty", null, "No segments defined yet.");
  const next = g.approach || (g.nearby || [])[0];
  return next ? tt("ghost_next", { name: next.name || "", d: G.fmtDist(next.dist_m) }, "Not in a segment. Next: {name} in {d}")
    : tt("ghost_none_near", null, "Not in a segment, and none nearby.");
}
