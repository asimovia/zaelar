// Cycling — the ride's GHOST pane: the segments he is inside (they can overlap), the rivals of the selected one on
// the staff (each its kind's colour, the PR ringed), his position, the figures with his heart rate, the kind switch
// and its legend, and the segment's map. Outside a segment it keeps the ride's own strip.

import { tt, txt, btn, dash, fmtSec, fmtKm, fmtDelta, stat } from "./util.js";
import { tileMap, along } from "./map.js";
import * as G from "./ghost.js";
import { S } from "./ride.js";
import { kindClass, kindMark, legend, compareToggle } from "./bikes.js";

// His heart rate as a figure of a strip: the number, or «–» with no reading (never a zero).
const hrFig = (cur) => stat(cur.heart_rate != null ? String(cur.heart_rate) : dash, tt("hr_bpm", null, "♥ bpm"));

// Outside a segment the ghost pane still shows the ride's own strip — time, distance, speed, heart rate.
function rideStrip(el, cur, tick, elapsedNow) {
  const strip = txt("div", "cy-grid cy-strip");
  const tStat = stat(fmtSec(elapsedNow()), tt("time", null, "TIME"));
  strip.appendChild(tStat); tick.push(() => { tStat.lastChild.textContent = fmtSec(elapsedNow()); });
  strip.appendChild(stat(cur.has_location ? fmtKm(cur.distance_km) : dash, tt("dist", null, "DIST")));
  strip.appendChild(stat(String((Math.floor((cur.speed_kmh || 0) * 10) / 10).toFixed(1)), tt("speed_short", null, "KM/H")));
  strip.appendChild(hrFig(cur));
  el.appendChild(strip);
}

export function paneGhost(el, cur, ctx, repaint, tick, segments, elapsedNow, d) {
  const g = cur.ghost;
  if (g.approach) {
    const ap = txt("div", "cy-approach");
    ap.appendChild(txt("b", null, tt("approaching", null, "Approaching")));
    ap.appendChild(txt("span", null, g.approach.name || ""));
    ap.appendChild(txt("span", "cy-approach-d", (g.approach.dist_m || 0) + " m"));
    el.appendChild(ap);
  }
  if (!segments.length) {
    const e = txt("div", "hb-empty-state cy-empty");
    e.appendChild(txt("p", null, tt("ghost_empty", null, "No segments defined yet.")));
    e.appendChild(txt("p", null, tt("ghost_empty_hint", null, "Ride a route a few times, then create segments from your rides.")));
    el.appendChild(e);
    rideStrip(el, cur, tick, elapsedNow);
    return;
  }
  // The picker: only the segments he is inside right now (they can overlap).
  const pick = txt("div", "cy-picker");
  const inside = g.inside || [];
  const selName = (inside.find((s) => s.id === g.selected) || {}).name;
  const pb = btn("hb-btn hb-btn--secondary cy-picker-btn", selName || (inside.length ? tt("choose_seg", null, "Choose segment") : tt("outside", null, "Not in a segment")),
    () => { if (inside.length) { S.picker = !S.picker; repaint(); } });
  pb.disabled = !inside.length;
  if (inside.length) pb.appendChild(txt("span", "hb-badge hb-badge--accent hb-badge--bare", String(inside.length)));
  pick.appendChild(pb);
  if (S.picker && inside.length) {
    const list = txt("div", "cy-picker-list");
    for (const s of inside) list.appendChild(btn("hb-btn hb-btn--ghost" + (s.id === g.selected ? " is-selected" : ""), s.name || "",
      () => { S.picker = false; ctx.action("ghost_select", { segment: String(s.id) }); }));
    pick.appendChild(list);
  }
  pick.appendChild(btn("hb-btn hb-btn--ghost", S.ghostMap ? tt("hide_map", null, "Hide map") : tt("show_map", null, "Map"), () => { S.ghostMap = !S.ghostMap; repaint(); }));
  el.appendChild(pick);

  const a = g.active;
  const body = txt("div", "cy-ghost");
  el.appendChild(body);
  const draw = () => {
    body.textContent = "";
    if (!a) return;
    const now = Date.now();
    const rivals = G.competitors(g, now);
    const len = txt("div", "cy-seglen" + (G.nearFinish(a, cur.speed_kmh) ? " is-near" : ""));
    const fill = txt("i", "cy-seglen-fill"); fill.style.width = G.progressPct(a) + "%";
    len.appendChild(fill);
    body.appendChild(len);
    const st = txt("div", "cy-staff");
    if (G.beyondAhead(rivals)) st.appendChild(txt("div", "cy-of cy-of-top", "▲ +" + G.beyondAhead(rivals)));
    for (const c of G.staff(rivals)) {
      // The dot's colour is the KIND of the bike that attempt was ridden on (⚡ beside an electric one); a PR is ringed.
      const r = txt("div", "cy-rival " + kindClass(c.kind) + (c.is_pr ? " is-pr" : ""));
      r.style.top = c.y + "%"; r.style.left = c.x + "%";
      r.title = c.is_pr ? tt("ghost_pr", null, "PR") : (c.session_name || tt("ride_n", { n: c.session_id }, "Ride {n}"));
      r.appendChild(txt("span", "cy-rival-lbl", kindMark(c.kind) + (c.deltaSec >= 0 ? "+" : "−") + fmtDelta(c.deltaSec)));
      st.appendChild(r);
    }
    const me = txt("div", "cy-me-mark", tt("me", null, "YOU")); me.style.top = G.myY(rivals) + "%";
    st.appendChild(me);
    if (G.beyondBehind(rivals)) st.appendChild(txt("div", "cy-of cy-of-bot", "▼ +" + G.beyondBehind(rivals)));
    body.appendChild(st);
    const pos = txt("div", "cy-ghost-pos");
    const nb = G.nextBehind(rivals), na = G.nextAhead(rivals);
    pos.appendChild(txt("span", "cy-gp-behind", nb ? "−" + fmtDelta(nb.deltaSec) : dash));
    pos.appendChild(txt("b", "cy-gp-rank", "#" + G.rank(rivals)));
    pos.appendChild(txt("span", "cy-gp-ahead", na ? "+" + fmtDelta(na.deltaSec) : dash));
    body.appendChild(pos);
    const grid = txt("div", "cy-grid");
    grid.appendChild(stat(String((Math.floor((cur.speed_kmh || 0) * 10) / 10).toFixed(1)), tt("speed_short", null, "KM/H")));
    grid.appendChild(stat(cur.avg_speed_kmh != null ? cur.avg_speed_kmh.toFixed(1) : dash, tt("avg_short", null, "AVG · km/h")));
    grid.appendChild(stat(fmtSec((now - a.entered_ms) / 1000), tt("in_seg", null, "IN SEGMENT")));
    grid.appendChild(stat(G.fmtDist(G.distInSeg(a)), tt("seg_dist", null, "SEG. DIST")));
    grid.appendChild(hrFig(cur));       // not in the source's ghost column: added so the heart rate is in sight here too
    body.appendChild(grid);
  };
  draw(); tick.push(draw);
  const kinds = txt("div", "cy-panel-kinds");             // which attempts race him, and what each colour means
  compareToggle(kinds, d, ctx);
  legend(kinds);
  el.appendChild(kinds);
  if (!a) {
    body.appendChild(txt("div", "cy-note", tt("ghost_wait", null, "The ghost appears when you enter a segment.")));
    rideStrip(el, cur, tick, elapsedNow);
  }

  if (S.ghostMap) {
    const box = txt("div", "cy-mapbox");
    el.appendChild(box);
    const sel = g.segment;
    const segPts = sel ? ((g.pr_polyline_of === sel.id && g.pr_polyline) || [[sel.start_lat, sel.start_lng], [sel.end_lat, sel.end_lng]]) : null;
    const lines = (g.nearby || []).filter((n) => !sel || n.id !== sel.id).map((n) => ({ pts: n.polyline, cls: "cy-nearby" }));
    if (segPts) lines.push({ pts: segPts, cls: (g.inside || []).some((s) => sel && s.id === sel.id) ? "cy-seg-in" : "cy-seg" });
    const dots = [];
    if (sel) { dots.push({ at: [sel.start_lat, sel.start_lng], cls: "cy-start" }, { at: [sel.end_lat, sel.end_lng], cls: "cy-end" }); }
    if (a && segPts) for (const c of G.competitors(g, Date.now())) {
      const p = along(segPts, Math.min(1, Math.max(0, ((Date.now() - a.entered_ms) / 1000) / c.time_sec)));
      if (p) dots.push({ at: p, cls: c.deltaSec < 0 ? "cy-rv-behind" : "cy-rv-ahead", label: c.is_pr ? tt("ghost_pr", null, "PR") : (c.session_name || "") });
    }
    if (cur.last) dots.push({ at: cur.last, cls: "cy-me", r: 9 });
    const fitPts = [...(segPts || []), ...dots.map((d) => d.at)];
    tileMap(box, { lines, dots, fitTo: fitPts.length >= 2 ? fitPts : null, follow: fitPts.length < 2 && cur.last ? { at: cur.last, z: 16 } : null },
      "ghost:" + (sel ? sel.id : "") + ":" + (cur.last || []).join(","));
  }
}
