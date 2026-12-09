// Cycling — the segment editor (mark a start and an end on the ride's route, snapped to it, the real path between them
// highlighted with its distance and climb) and the ranking a new segment gets over every earlier ride. Both are
// rewritten on the kit in V2-961 P5b; the list and a segment's page are ./segments_list.js and ./segment_page.js.

import { tt, txt, btn, fmtSec, date, topbar } from "./util.js";
import { tileMap } from "./map.js";
import { compareKind, compareToggle, kindClass, kindMark, legend } from "./bikes.js";

// The attempts he is compared with: with «only the same kind» on, those ridden on a bike of the kind in use.
function sameKind(rows, d, kindOf) {
  const k = compareKind(d);
  return k ? rows.filter((a) => kindOf(a) === k) : rows;
}
function kindPanel(el, d, ctx) { const p = txt("div", "cy-card cy-kinds"); compareToggle(p, d, ctx); legend(p); el.appendChild(p); }
const back = () => tt("back", null, "Back");

const R = 6371000, rad = Math.PI / 180;
function hav(a, b) { const dl = (b[0] - a[0]) * rad, dn = (b[1] - a[1]) * rad;
  const h = Math.sin(dl / 2) ** 2 + Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin(dn / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(h)); }
function nearestIdx(pts, ll) { let bi = 0, bd = Infinity;
  pts.forEach((p, i) => { const d = (p[0] - ll[0]) ** 2 + (p[1] - ll[1]) ** 2; if (d < bd) { bd = d; bi = i; } }); return bi; }

// The editor as the source lays it out: the two mark buttons (beside an enormous map on a wide card, over it on a
// phone), what the marked stretch measures, and the name with its two buttons under the map.
export function renderEditor(el, det, ctx, nav) {
  const E = nav.local.editor || (nav.local.editor = { start: null, end: null, mode: null, name: nav.local.redoName || "", saving: false });
  const redo = nav.local.redoSeg;
  const pts = (det.route || []).map((p) => [p[0], p[1], p[2]]);
  const status = E.mode === "start" ? tt("tap_start", null, "📍 Tap the map to mark the start")
    : E.mode === "end" ? tt("tap_end", null, "🏁 Tap the map to mark the end")
      : E.start != null && E.end != null ? tt("both_marked", null, "✓ Start and end marked") : tt("press_mark", null, "Press a button to mark");
  el.appendChild(topbar(back(), () => nav.back("ride"), txt("h2", "cy-h2", redo ? tt("redo_path", null, "Redo the path") : tt("create_seg", null, "Create segment")),
    txt("span", "cy-status", status)));
  if (pts.length < 2) { el.appendChild(txt("div", "cy-card cy-muted", tt("no_gps_ride", null, "This ride has no GPS points."))); return; }

  let slice = null, distM = 0, gain = 0;
  if (E.start != null && E.end != null) {
    const a = Math.min(E.start, E.end), b = Math.max(E.start, E.end);
    slice = pts.slice(a, b + 1);
    for (let i = 1; i < slice.length; i++) {
      distM += hav(slice[i - 1], slice[i]);
      if (slice[i][2] != null && slice[i - 1][2] != null && slice[i][2] > slice[i - 1][2]) gain += slice[i][2] - slice[i - 1][2];
    }
  }
  const stage = txt("div", "cy-stage"), side = txt("div", "cy-side");
  const mark = (which, cls, ico, label) => {
    const done = E[which] != null;
    const b = btn("cy-mark " + cls + (done ? " is-done" : "") + (E.mode === which ? " is-on" : ""), null, () => { E.mode = E.mode === which ? null : which; nav.repaint(); });
    b.appendChild(txt("span", "cy-mark-ico", ico));
    b.appendChild(txt("span", "cy-mark-lbl", label));
    b.appendChild(txt("span", "cy-mark-state", done ? "✓" : ""));
    b.setAttribute("aria-pressed", E.mode === which ? "true" : "false");
    return b;
  };
  side.appendChild(mark("start", "cy-mark-a", "📍", tt("mark_start", null, "Mark start")));
  side.appendChild(mark("end", "cy-mark-b", "🏁", tt("mark_end", null, "Mark end")));
  if (slice) {
    const st = txt("div", "cy-sstats");
    const cell = (v, l) => { const c = txt("div", "cy-sstat"); c.appendChild(txt("div", "cy-sstat-v", v)); c.appendChild(txt("div", "cy-lbl", l)); return c; };
    st.appendChild(cell((distM / 1000).toFixed(2) + " km", tt("dist", null, "DIST")));
    st.appendChild(cell("+" + Math.round(gain) + " m", tt("climb", null, "CLIMB")));
    side.appendChild(st);
  }
  stage.appendChild(side);
  const host = txt("div", "cy-maphost" + (E.mode ? " is-marking" : "")), box = txt("div", "cy-mapbox");
  host.appendChild(box);
  stage.appendChild(host);
  el.appendChild(stage);
  if (!slice) el.appendChild(txt("div", "cy-where", status));
  const dots = [];
  if (E.start != null) dots.push({ at: pts[E.start], cls: "cy-start" });
  if (E.end != null) dots.push({ at: pts[E.end], cls: "cy-fin" });
  tileMap(box, { lines: [{ pts, cls: "cy-route" }, ...(slice ? [{ pts: slice, cls: "cy-highlight" }] : [])], dots, fitTo: pts,
    onTap: (ll) => { if (!E.mode) return; E[E.mode] = nearestIdx(pts, ll); E.mode = null; nav.repaint(); } }, "edit:" + det.ride.id);

  const bottom = txt("div", "cy-bottom");
  const inp = document.createElement("input");
  inp.className = "cy-name-input"; inp.value = E.name; inp.maxLength = 60;
  inp.placeholder = tt("seg_name_ph", null, "Segment name (e.g. Climb to the village)");
  inp.setAttribute("aria-label", tt("seg_name", null, "Segment name"));
  bottom.appendChild(inp);
  bottom.appendChild(btn("cy-bbtn", tt("reset", null, "Reset"), () => { E.start = E.end = E.mode = null; nav.repaint(); }));
  const save = btn("cy-bbtn is-primary", E.saving ? tt("processing", null, "Processing…") : tt("save_seg", null, "✓ Save"), async () => {
    E.saving = true; nav.repaint();
    const p = { ride: String(det.ride.id), name: E.name.trim(), start: pts[E.start].slice(0, 2), end: pts[E.end].slice(0, 2) };
    const res = redo ? await ctx.action("redo_segment", { ...p, segment: String(redo) }) : await ctx.action("create_segment", p);
    E.saving = false;
    if (res && res.ok) { nav.local.editor = null; nav.local.redoSeg = null; nav.local.ranking = res; nav.go("ranking", { segment: res.segment }); }
    else { nav.local.error = (res && res.error) || "error"; nav.repaint(); }
  });
  const ready = () => E.start != null && E.end != null && !!E.name.trim() && !E.saving;
  save.disabled = !ready();
  inp.oninput = () => { E.name = inp.value; save.disabled = !ready(); };
  bottom.appendChild(save);
  el.appendChild(bottom);
  if (nav.local.error) { el.appendChild(txt("div", "cy-note cy-warn", String(nav.local.error))); nav.local.error = null; }
}

// The ranking a new segment gets over every earlier ride: the place in a disc, the time, the day and its figures.
export function renderRanking(el, d, ctx, nav) {
  const kindOf = (p) => p.kind;                    // each pass carries its ride's kind (segment_actions._ranked)
  const res = nav.local.ranking || {};
  el.appendChild(topbar(back(), () => nav.go("menu"), tt("ranking_title", null, "🏆 Ranking")));
  const head = txt("div", "cy-card");
  head.appendChild(txt("strong", null, res.name || tt("segment", null, "Segment")));
  head.appendChild(txt("div", "cy-muted", (res.distance_m ? (res.distance_m / 1000).toFixed(2) + " km · " : "") +
    tt("passes_found", { n: res.passes || 0 }, "{n} pass(es) found in your history")));
  el.appendChild(head);
  const list = txt("div", "cy-ranks");
  const ranking = sameKind(res.ranking || [], d, kindOf);
  ranking.forEach((p, i) => {
    const row = txt("div", "cy-rank " + kindClass(kindOf(p)) + (i === 0 ? " is-pr" : ""));
    row.appendChild(txt("span", "cy-rk-num", String(i + 1)));
    row.appendChild(txt("span", "cy-rk-time", kindMark(kindOf(p)) + fmtSec(p.time_sec)));
    const data = txt("div", "cy-rk-data");
    data.appendChild(txt("div", "cy-rk-date", date(p.started_at, { weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })));
    const stats = txt("div", "cy-rk-stats");
    const st = (v, u) => { const c = txt("span", "cy-rk-stat"); c.appendChild(txt("strong", null, v)); if (u) c.appendChild(txt("span", "cy-rk-unit", u)); stats.appendChild(c); };
    if (p.avg_speed_kmh) st(String(p.avg_speed_kmh), "km/h");
    if (p.max_speed_kmh) st("⚡ " + p.max_speed_kmh, "");
    if (p.avg_hr) st("♥ " + p.avg_hr + (p.max_hr ? "/" + p.max_hr : ""), "");
    if (p.weather_temp_c != null) st(Math.round(p.weather_temp_c) + "°C", "");
    data.appendChild(stats);
    row.appendChild(data);
    list.appendChild(row);
  });
  if (!ranking.length) list.appendChild(txt("div", "cy-card cy-muted", tt("no_passes", null, "No earlier ride goes through it yet.")));
  el.appendChild(list);
  kindPanel(el, d, ctx);
  if (res.segment) el.appendChild(btn("cy-btn2", tt("open_seg", null, "Open the segment"), () => nav.go("segment", { segment: res.segment })));
}
