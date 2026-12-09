// Cycling — segments: pick the ride to draw one on, the editor (mark a start and an end on the ride's route,
// snapped to it, the real path between them highlighted with its distance and climb), the segment's page (map,
// PR, its three best times, every attempt) and the ranking a new segment gets over every earlier ride.

import { tt, txt, btn, dash, fmtSec, fmtKm, avgKmh, date, topbar, titleBar } from "./util.js";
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

// The segments: every one he has (each opens its page), then «Create segment» / «Redo the path»: which ride to draw
// it on. Rides under 1 minute or 500 m are tests.
export function renderPicker(el, d, ctx, nav) {
  const redo = nav.local.redoSeg;
  el.appendChild(topbar(back(), () => nav.back("menu"), redo ? tt("redo_path", null, "Redo the path") : tt("segments", null, "Segments")));
  if (!redo && (d.segments || []).length) {
    const mine = txt("div", "cy-list");
    for (const s of d.segments) {
      const row = btn("cy-rowbtn cy-card cy-hrow cy-segrow", null, () => nav.go("segment", { segment: s.id }));
      const top = txt("div", "cy-row-top");
      top.appendChild(txt("strong", null, s.name || tt("segment", null, "Segment")));
      row.appendChild(top);
      row.appendChild(txt("div", "cy-row-sub", [((s.distance_m || 0) / 1000).toFixed(2) + " km",
        tt("pr_short", { t: s.pr_time_sec ? fmtSec(s.pr_time_sec) : dash }, "PR {t}"), (s.attempts || 0) + " " + tt("attempts", null, "attempts")].join(" · ")));
      mine.appendChild(row);
    }
    el.appendChild(mine);
    el.appendChild(txt("h3", "cy-h3", tt("create_seg", null, "Create segment")));
  }
  const help = txt("div", "cy-card");
  help.appendChild(txt("div", "cy-muted", tt("pick_help", null,
    "Choose an earlier ride to mark the segment's start and end on it. Rides under 1 minute or 500 m are left out (they are usually tests).")));
  el.appendChild(help);
  const rides = (d.rides || []).filter((s) => (s.duration_sec || 0) >= 60 && (s.distance_km || 0) >= 0.5 && s.status === "done");
  if (!rides.length) { el.appendChild(txt("div", "cy-card cy-muted", tt("no_rides_for_seg", null, "No ride long enough yet."))); return; }
  const list = txt("div", "cy-list");
  for (const r of rides) {
    const row = btn("cy-rowbtn cy-card cy-hrow", null, () => nav.go("editor", { ride: r.id }));
    const body = txt("div");
    const top = txt("div", "cy-row-top");
    top.appendChild(txt("strong", null, r.name || date(r.started_at, { weekday: "short", day: "numeric", month: "short", year: "numeric" })));
    if (r.locality) top.appendChild(txt("span", "cy-muted", "· " + r.locality));
    body.appendChild(top);
    body.appendChild(txt("div", "cy-row-sub", fmtKm(r.distance_km) + " km · " + fmtSec(r.duration_sec) + (r.avg_speed_kmh ? " · " + r.avg_speed_kmh + " km/h" : "")));
    row.appendChild(body);
    row.appendChild(txt("span", "cy-muted", "→"));
    list.appendChild(row);
  }
  el.appendChild(list);
}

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
  const seg = (d.segments || []).find((s) => s.id === res.segment) || {};
  el.appendChild(topbar(back(), () => nav.go("menu"), tt("ranking_title", null, "🏆 Ranking")));
  const head = txt("div", "cy-card");
  head.appendChild(txt("strong", null, seg.name || res.name || tt("segment", null, "Segment")));
  head.appendChild(txt("div", "cy-muted", (seg.distance_m ? (seg.distance_m / 1000).toFixed(2) + " km · " : "") +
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

// One segment: its four figures large, the map, then its three best times beside every attempt (stacked on a phone).
export function renderSegment(el, det, ctx, nav, d = {}) {
  const s = det.segment;
  const atts = sameKind(det.attempts || [], d, (a) => a.kind);
  const best = atts.filter((a) => a.time_sec != null).sort((x, y) => x.time_sec - y.time_sec);
  const prTime = compareKind(d) ? (best[0] ? best[0].time_sec : null) : s.pr_time_sec;   // the PR of the kind in use
  el.appendChild(titleBar(nav, () => nav.back("menu"), { value: s.name, shown: s.name || tt("segment", null, "Segment") }, tt("seg_name", null, "Segment name"),
    (name) => ctx.action("rename_segment", { segment: String(s.id), name }),
    async () => { await ctx.action("delete_segment", { segment: String(s.id) }); nav.go("menu", { replace: true }); }, tt("delete_seg", null, "Delete segment")));

  const hero = txt("div", "cy-card cy-hero");
  const cell = (n, l, acc) => { const c = txt("div", "cy-hero-cell"); c.appendChild(txt("div", "cy-hero-n" + (acc ? " is-accent" : ""), n)); c.appendChild(txt("div", "cy-hero-l", l)); hero.appendChild(c); };
  cell(s.distance_m ? (s.distance_m / 1000).toFixed(2) : dash, tt("km", null, "km"));
  cell(prTime ? fmtSec(prTime) : dash, tt("pr", null, "PR"), true);
  cell(prTime && s.distance_m ? avgKmh(s.distance_m, prTime) : dash, tt("pr_avg", null, "PR avg km/h"));
  cell(String(compareKind(d) ? atts.length : (s.attempts || atts.length || 0)), tt("attempts", null, "attempts"));
  el.appendChild(hero);

  if ((det.polyline || []).length >= 2) {
    const mc = txt("div", "cy-card cy-mapcard"), box = txt("div", "cy-mapbox cy-mapbox-seg");
    mc.appendChild(box);
    el.appendChild(mc);
    tileMap(box, { lines: [{ pts: det.polyline, cls: "cy-seg" }], dots: [{ at: [s.start_lat, s.start_lng], cls: "cy-start" }, { at: [s.end_lat, s.end_lng], cls: "cy-fin" }],
      fitTo: det.polyline }, "seg:" + s.id + ":" + det.polyline.length);
  }
  const row = txt("div", "cy-row2");
  row.appendChild(btn("cy-btn2", nav.local.recalcBusy ? tt("processing", null, "Processing…") : tt("recalc", null, "↻ Recalculate passes"), async () => {
    nav.local.recalcBusy = true; nav.repaint();
    await ctx.action("recalc_segment", { segment: String(s.id) });
    nav.local.recalcBusy = false; nav.repaint();   // read again when its attempts move (`rides_rev`)
  }));
  row.appendChild(btn("cy-btn2", tt("redo_path", null, "Redo the path"), () => {
    nav.local.redoSeg = s.id; nav.local.redoName = s.name || ""; nav.go("segments", { keepRedo: true });
  }));
  el.appendChild(row);

  const cols = txt("div", "cy-segcols");
  const top = txt("section", "cy-col");
  top.appendChild(txt("h3", "cy-h3", tt("best_times", null, "🏆 Best times")));
  const bl = txt("div", "cy-best");
  best.slice(0, 3).forEach((a, i) => {
    const r = txt("div", "cy-board " + kindClass(a.kind) + (i === 0 ? " is-gold" : ""));
    r.appendChild(txt("b", "cy-rank-n", String(i + 1)));
    r.appendChild(txt("b", "cy-rank-t", kindMark(a.kind) + fmtSec(a.time_sec)));
    const bits = [date(a.started_at, { day: "numeric", month: "short", year: "numeric" }), avgKmh(s.distance_m, a.time_sec) + " km/h"];
    if (a.temp_c != null) bits.push(Math.round(a.temp_c) + "°C");
    r.appendChild(txt("span", "cy-muted", bits.join(" · ")));
    bl.appendChild(r);
  });
  if (!best.length) bl.appendChild(txt("div", "cy-card cy-muted", tt("no_attempts", null, "No attempts recorded yet.")));
  top.appendChild(bl);
  cols.appendChild(top);

  const all = txt("section", "cy-col");
  all.appendChild(txt("h3", "cy-h3", tt("attempts_title", null, "Attempts")));
  const al = txt("div", "cy-list");
  for (const a of atts) {
    const pr = best[0] && a.id === best[0].id && (compareKind(d) || a.is_pr);
    const r = btn("cy-rowbtn cy-att " + kindClass(a.kind) + (pr ? " is-pr" : ""), null, () => nav.go("ride", { ride: a.session_id }));
    const t = txt("div", "cy-row-top");
    t.appendChild(txt("i", "cy-kdot"));
    t.appendChild(txt("b", "cy-att-t", kindMark(a.kind) + fmtSec(a.time_sec)));
    if (pr) t.appendChild(txt("span", "cy-pr-badge", tt("pr_badge", null, "🏆 PR")));
    t.appendChild(txt("span", "cy-muted cy-att-d", date(a.started_at, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })));
    r.appendChild(t);
    const bits = ["💨 " + avgKmh(s.distance_m, a.time_sec) + " km/h"];
    if (a.max_speed_kmh) bits.push("⚡ " + Number(a.max_speed_kmh).toFixed(1));
    if (a.avg_hr) bits.push("♥ " + a.avg_hr);
    if (a.temp_c != null) bits.push("🌡 " + Math.round(a.temp_c) + "°C");
    r.appendChild(txt("div", "cy-row-sub", bits.join(" · ")));
    al.appendChild(r);
  }
  if (!atts.length) al.appendChild(txt("div", "cy-card cy-muted", tt("no_attempts_hint", null, "No attempts yet: ride through it and save the ride.")));
  all.appendChild(al);
  cols.appendChild(all);
  el.appendChild(cols);
  kindPanel(el, d, ctx);
}
