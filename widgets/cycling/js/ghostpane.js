// Cycling — the ride's GHOST pane, laid out as the source: the header (back to the ride, the segment he is inside —
// they can overlap —, the map switch), the segment's progress bar, then a 60/40 grid: the rivals' staff (each dot its
// bike kind's colour, the PR ringed, arrows for the ones beyond ±3 min, his rank under it) and the live figures with
// his heart rate. The kind switch and its legend close it. Outside a segment it keeps the ride's own strip.

import { tt, txt, btn, dash, fmtSec, fmtKm, fmtDelta, fig, icon } from "./util.js";
import { tileMap, along } from "./map.js";
import * as G from "./ghost.js";
import { S, speedFig } from "./ride.js";
import { kindClass, kindMark, legend, compareToggle } from "./bikes.js";

const speed1 = (cur) => (Math.floor((cur.speed_kmh || 0) * 10) / 10).toFixed(1);
// His heart rate as a figure: the number, or «–» with no reading (never a zero).
const hrFig = (cur) => fig("cy-gd cy-gd-hr", tt("hr_bpm", null, "♥ bpm"), cur.heart_rate != null ? String(cur.heart_rate) : dash, "", "cy-gd-val");

// Outside a segment the ghost pane still shows the ride's own strip — time, distance, speed, heart rate.
function rideStrip(el, cur, tick, elapsedNow) {
  const strip = txt("div", "cy-strip");
  const tStat = fig("cy-gd", tt("time", null, "TIME"), fmtSec(elapsedNow()), "", "cy-gd-val");
  strip.appendChild(tStat); tick.push(() => tStat.set(fmtSec(elapsedNow())));
  strip.appendChild(fig("cy-gd", tt("dist", null, "DIST"), cur.has_location ? fmtKm(cur.distance_km) : dash, "", "cy-gd-val"));
  strip.appendChild(fig("cy-gd", tt("speed_short", null, "KM/H"), speed1(cur), "", "cy-gd-val"));
  strip.appendChild(hrFig(cur));
  el.appendChild(strip);
}

function segmentMap(el, cur, g, a) {
  const box = txt("div", "cy-mapbox cy-mapbox-ghost");
  el.appendChild(box);
  const sel = g.segment;
  const segPts = sel ? ((g.pr_polyline_of === sel.id && g.pr_polyline) || [[sel.start_lat, sel.start_lng], [sel.end_lat, sel.end_lng]]) : null;
  const lines = (g.nearby || []).filter((n) => !sel || n.id !== sel.id).map((n) => ({ pts: n.polyline, cls: "cy-nearby" }));
  if (segPts) lines.push({ pts: segPts, cls: (g.inside || []).some((s) => sel && s.id === sel.id) ? "cy-seg-in" : "cy-seg" });
  const dots = [];
  if (sel) { dots.push({ at: [sel.start_lat, sel.start_lng], cls: "cy-start" }, { at: [sel.end_lat, sel.end_lng], cls: "cy-fin" }); }
  if (a && segPts) for (const c of G.competitors(g, Date.now())) {
    const p = along(segPts, Math.min(1, Math.max(0, ((Date.now() - a.entered_ms) / 1000) / c.time_sec)));
    if (p) dots.push({ at: p, cls: c.deltaSec < 0 ? "cy-rv-behind" : "cy-rv-ahead", label: c.is_pr ? tt("ghost_pr", null, "PR") : (c.session_name || "") });
  }
  if (cur.last) dots.push({ at: cur.last, cls: "cy-me", r: 9 });
  const fitPts = [...(segPts || []), ...dots.map((d) => d.at)];
  tileMap(box, { lines, dots, fitTo: fitPts.length >= 2 ? fitPts : null, follow: fitPts.length < 2 && cur.last ? { at: cur.last, z: 16 } : null },
    "ghost:" + (sel ? sel.id : "") + ":" + (cur.last || []).join(","));
}

// The rivals of the segment on a vertical staff (ahead above him, behind below), ±3 minutes; the rest are arrows.
function staff(rivals) {
  const st = txt("div", "cy-staff");
  for (const x of [20, 40, 60, 80]) { const l = txt("i", "cy-gs-line"); l.style.left = x + "%"; st.appendChild(l); }
  const y = G.myY(rivals);
  const line = txt("i", "cy-me-line"); line.style.top = y + "%"; st.appendChild(line);
  const of = (cls, arrow, n) => { const o = txt("div", "cy-of " + cls); o.appendChild(txt("span", "cy-of-arrow", arrow)); o.appendChild(txt("span", "cy-of-n", "+" + n)); st.appendChild(o); };
  if (G.beyondAhead(rivals)) of("cy-of-top", "▲", G.beyondAhead(rivals));
  for (const c of G.staff(rivals)) {
    // The dot's colour is the KIND of the bike that attempt was ridden on (⚡ beside an electric one); a PR is ringed;
    // the label says by its sign and its colour whether that attempt is ahead of him or behind.
    const r = txt("div", "cy-rival " + kindClass(c.kind) + (c.is_pr ? " is-pr" : "") + (c.deltaSec >= 0 ? " is-ahead" : " is-behind"));
    r.style.top = c.y + "%"; r.style.left = c.x + "%";
    r.title = c.is_pr ? tt("ghost_pr", null, "PR") : (c.session_name || tt("ride_n", { n: c.session_id }, "Ride {n}"));
    r.appendChild(txt("i", "cy-rival-dot"));
    r.appendChild(txt("span", "cy-rival-lbl", kindMark(c.kind) + (c.deltaSec >= 0 ? "+" : "−") + fmtDelta(c.deltaSec)));
    st.appendChild(r);
  }
  const me = txt("div", "cy-me-mark"); me.style.top = y + "%";
  me.appendChild(txt("i", "cy-me-dot")); me.appendChild(txt("span", "cy-me-lbl", tt("me", null, "YOU")));
  st.appendChild(me);
  if (G.beyondBehind(rivals)) of("cy-of-bot", "▼", G.beyondBehind(rivals));
  const pos = txt("div", "cy-posbar");
  pos.setAttribute("data-strip", "1");
  const nb = G.nextBehind(rivals), na = G.nextAhead(rivals);
  pos.appendChild(txt("span", "cy-pb-side cy-pb-behind", nb ? "−" + fmtDelta(nb.deltaSec) : dash));
  pos.appendChild(txt("b", "cy-pb-rank", "#" + G.rank(rivals)));
  pos.appendChild(txt("span", "cy-pb-side cy-pb-ahead", na ? "+" + fmtDelta(na.deltaSec) : dash));
  st.appendChild(pos);
  return st;
}

export function paneGhost(el, cur, ctx, repaint, tick, segments, elapsedNow, d) {
  const g = cur.ghost;
  const pane = txt("div", "cy-ghostpane");
  el.appendChild(pane);
  if (g.approach) {
    const ap = txt("div", "cy-approach"), row = txt("div", "cy-approach-row"), text = txt("div", "cy-approach-text");
    row.appendChild(txt("span", "cy-approach-ico", "⚠"));
    text.appendChild(txt("strong", null, tt("approaching", null, "Approaching")));
    text.appendChild(txt("span", null, g.approach.name || ""));
    row.appendChild(text);
    row.appendChild(txt("span", "cy-approach-d", (g.approach.dist_m || 0) + " m"));
    ap.appendChild(row);
    pane.appendChild(ap);
  }
  if (!segments.length) {
    const e = txt("div", "cy-card cy-gempty");
    e.appendChild(txt("div", "cy-gempty-ico", "👻"));
    e.appendChild(txt("strong", null, tt("ghost_empty", null, "No segments defined yet.")));
    e.appendChild(txt("p", null, tt("ghost_empty_hint", null, "Ride a route a few times, then create segments from your rides.")));
    pane.appendChild(e);
    rideStrip(pane, cur, tick, elapsedNow);
    return;
  }
  // The header: back to the ride, the segments he is inside right now (they can overlap), the segment's map.
  const inside = g.inside || [], a = g.active;
  const hdr = txt("div", "cy-ghdr");
  hdr.setAttribute("data-strip", "1");
  const back = btn("cy-gbtn", null, () => { S.pane = "control"; repaint(); }, tt("pane_control", null, "Ride"));
  back.appendChild(icon([["p", "M15 18l-6-6 6-6"]], 2.6));
  hdr.appendChild(back);
  const pick = txt("div", "cy-gpick" + (S.picker && inside.length ? " is-open" : ""));
  const selName = (inside.find((s) => s.id === g.selected) || {}).name;
  const pb = btn("cy-gcur", null, () => { if (inside.length) { S.picker = !S.picker; repaint(); } });
  pb.disabled = !inside.length;
  pb.appendChild(txt("span", "cy-gname", selName || (inside.length ? tt("choose_seg", null, "Choose segment") : tt("outside", null, "Not in a segment"))));
  if (inside.length) pb.appendChild(txt("span", "cy-gbadge", String(inside.length)));
  if (inside.length > 1) pb.appendChild(txt("span", "cy-gchev", "▾"));
  pick.appendChild(pb);
  if (S.picker && inside.length) {
    const list = txt("div", "cy-glist");
    for (const s of inside) list.appendChild(btn("cy-gopt" + (s.id === g.selected ? " is-selected" : ""), s.name || "",
      () => { S.picker = false; ctx.action("ghost_select", { segment: String(s.id) }); }));
    pick.appendChild(list);
  }
  hdr.appendChild(pick);
  const mapBtn = btn("cy-gbtn cy-gmap" + (S.ghostMap ? " is-on" : ""), null, () => { S.ghostMap = !S.ghostMap; repaint(); },
    S.ghostMap ? tt("hide_map", null, "Hide map") : tt("show_map", null, "Map"));
  mapBtn.appendChild(icon([["p", "M9 4l-5 2v14l5-2 6 2 5-2V4l-5 2-6-2z"], ["p", "M9 4v14M15 6v14"]]));
  hdr.appendChild(mapBtn);
  pane.appendChild(hdr);

  if (a) {
    const panel = txt("div", "cy-gpanel");
    pane.appendChild(panel);
    const draw = () => {
      panel.textContent = "";
      const now = Date.now(), rivals = G.competitors(g, now);
      const len = txt("div", "cy-glen" + (G.nearFinish(a, cur.speed_kmh) ? " is-near" : ""));
      const fill = txt("i", "cy-glen-fill"); fill.style.width = G.progressPct(a) + "%";
      len.appendChild(fill);
      panel.appendChild(len);
      const grid = txt("div", "cy-ggrid");
      grid.appendChild(staff(rivals));
      const data = txt("div", "cy-gdata");
      const sp = txt("div", "cy-gd");
      sp.appendChild(txt("div", "cy-lbl", tt("speed_short", null, "KM/H")));
      sp.appendChild(speedFig(cur.speed_kmh, "cy-gd-speed", "cy-gd-int", "cy-gd-dec"));
      data.appendChild(sp);
      data.appendChild(fig("cy-gd", tt("avg_short", null, "AVG · km/h"), cur.avg_speed_kmh != null ? cur.avg_speed_kmh.toFixed(1) : dash, "", "cy-gd-val"));
      data.appendChild(fig("cy-gd", tt("in_seg", null, "IN SEGMENT"), fmtSec((now - a.entered_ms) / 1000), "", "cy-gd-val"));
      data.appendChild(fig("cy-gd", tt("seg_dist", null, "SEG. DIST"), G.fmtDist(G.distInSeg(a)), "", "cy-gd-val"));
      data.appendChild(hrFig(cur));       // not in the source's ghost column: added so the heart rate is in sight here too
      grid.appendChild(data);
      panel.appendChild(grid);
    };
    draw(); tick.push(draw);
  } else {
    pane.appendChild(txt("div", "cy-note", tt("ghost_wait", null, "The ghost appears when you enter a segment.")));
    rideStrip(pane, cur, tick, elapsedNow);
  }
  const kinds = txt("div", "cy-kinds");                   // which attempts race him, and what each colour means
  compareToggle(kinds, d, ctx);
  legend(kinds);
  pane.appendChild(kinds);
  if (S.ghostMap) segmentMap(pane, cur, g, a);
}
