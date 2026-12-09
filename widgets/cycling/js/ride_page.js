// Cycling — one saved ride's page (V2-961 P4), ONE kit screen at its address (view `ride`, the ride, `part`). The
// map stays on top, coloured by the figure he picks (speed, heart rate, elevation), with the segments crossed marked;
// under it the page's sections are its parts, switched in place by the kit's one strip: figures, charts, splits and
// laps, segments. The charts share ONE scrubber: a finger across them moves a dot on the map and reads the three
// values — it patches positions and text, nothing is drawn again. Its data is the `ride_detail` read (ride_page.py);
// a new read (the saved rides moved: `saved_rev`) paints the sections again, a push that brings none patches nothing.

import { tt, txt, btn, dash, fmtSec, fmtKm, date, rideTitle, titleBar, topbar, stat } from "./util.js";
import { tileMap } from "./map.js";
import { bikePicker } from "./bikes.js";
import { tabs } from "./kit.js";
import { chart, scrub } from "./charts.js";
import { trimBar, gpxButton } from "./ride_edit.js";

export const PARTS = ["figures", "charts", "splits", "segments"];
const PART_LABEL = { figures: () => tt("part_figures", null, "Figures"), charts: () => tt("part_charts", null, "Charts"),
  splits: () => tt("part_splits", null, "Splits"), segments: () => tt("part_segments", null, "Segments") };
const METRICS = [{ id: "speed", col: "speed", key: "m_speed", fb: "Speed" }, { id: "hr", col: "hr", key: "m_hr", fb: "Heart rate" },
  { id: "elev", col: "alt", key: "m_elev", fb: "Elevation" }];
// The series' columns by name, resolved ONCE from the read's own `cols` (the read owns the row's shape).
export const colsOf = (det) => Object.fromEntries((det.cols || []).map((c, i) => [c, i]));
const at = (C, r) => [r[C.lat], r[C.lng]];
const BANDS = 5;
const num = (v, d = 0) => (v == null ? dash : Number(v).toFixed(d));
const card = (title) => { const c = txt("div", "cy-card"); if (title) c.appendChild(txt("h3", "cy-h3 cy-flush", title)); return c; };

// The route in runs of one colour: each row takes the band of its value among the ride's own (quantiles), a row with
// no value is grey; a run carries the next row so the line stays whole.
export function colourRuns(rows, C, col) {
  const vs = rows.map((r) => r[col]).filter((v) => v != null).sort((a, b) => a - b);
  const cut = [...Array(BANDS - 1)].map((_, k) => vs[Math.floor(((k + 1) * vs.length) / BANDS)] ?? Infinity);
  const band = (v) => (v == null || !vs.length ? 0 : 1 + cut.filter((c) => v >= c).length);
  const runs = [];
  for (const r of rows) {
    const b = band(r[col]), last = runs[runs.length - 1], pt = at(C, r);
    if (last && last.b === b) last.pts.push(pt);
    else runs.push({ b, pts: last ? [last.pts[last.pts.length - 1], pt] : [pt] });
  }
  return runs.map((x) => ({ pts: x.pts, cls: "cy-band cy-band-" + x.b }));
}

function header(h, det, a) {
  const r = det.ride, key = r.id + ":" + r.name + ":" + !!a.nav.local.editingName;
  if (h.headKey === key) return;
  h.headKey = key; h.head.textContent = "";
  h.head.appendChild(titleBar(a.nav, () => a.nav.back("history"), { value: r.name, shown: rideTitle(r) }, tt("name_ph", null, "Name this ride"),
    (name) => a.ctx.action("rename_ride", { ride: String(r.id), name }),
    async () => { await a.ctx.action("delete_ride", { ride: String(r.id) }); a.nav.go("history", { replace: true }); }, tt("delete_ride", null, "Delete ride")));
  const sub = [date(r.started_at, { weekday: "long", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })];
  if (r.locality) sub.push(r.locality);
  if (r.weather_temp_c != null) sub.push(Math.round(r.weather_temp_c) + "°C");
  h.head.appendChild(txt("div", "cy-subtitle", sub.join(" · ")));
}

function drawMap(h, det) {
  const rows = det.series || [], m = METRICS.find((x) => x.id === h.metric) || METRICS[0];
  h.mapCard.hidden = rows.length < 2;
  if (rows.length < 2) return;
  const C = h.C, segs = (det.attempts || []).filter((x) => x.rows).map((x) => ({ pts: rows.slice(x.rows[0], x.rows[1] + 1).map((r) => at(C, r)), cls: "cy-segline" }));
  const pts = rows.map((r) => at(C, r));
  h.map = tileMap(h.mapBox, { lines: [...colourRuns(rows, C, C[m.col]), ...segs], fitTo: pts,
    dots: [{ at: pts[0], cls: "cy-start" }, { at: pts[pts.length - 1], cls: "cy-fin" }] }, "ride:" + det.ride.id + ":" + rows.length);
  tabs(h.metricBar, METRICS.map((x) => ({ id: x.id, base: "cy-mchip", label: tt(x.key, null, x.fb) })), m.id, (id) => { h.metric = id; drawMap(h, det); });
}

function figures(box, det, a) {
  const r = det.ride, st = det.stats || {}, c = card(), g = txt("div", "cy-stats cy-stats-4");
  const elapsed = r.started_at && r.ended_at ? Math.round((Date.parse(r.ended_at) - Date.parse(r.started_at)) / 1000) : null;
  [[fmtKm(r.distance_km || 0), tt("dist_km", null, "DIST. (km)")], [fmtSec(st.moving_time_sec || r.duration_sec || 0), tt("moving", null, "MOVING TIME")],
    [elapsed != null ? fmtSec(elapsed) : dash, tt("elapsed", null, "ELAPSED")], [num(r.avg_speed_kmh, 1), tt("avg_kmh", null, "AVG (km/h)")],
    [num(r.max_speed_kmh, 1), tt("max_kmh", null, "MAX (km/h)")], [r.elevation_gain_m != null ? r.elevation_gain_m + " m" : dash, tt("elev_up", null, "CLIMB +")],
    [r.avg_hr ? String(r.avg_hr) : dash, tt("hr_avg", null, "♥ AVG")], [r.max_hr ? String(r.max_hr) : dash, tt("hr_max", null, "♥ MAX")]]
    .forEach(([v, l]) => g.appendChild(stat(v, l)));
  c.appendChild(g);
  const bk = txt("div", "cy-bikerow");
  bk.setAttribute("data-strip", "1");
  bk.appendChild(txt("span", "cy-muted", tt("riding_on", null, "Bike")));
  bk.appendChild(bikePicker(a.d, a.ctx, { ride: r.id, current: r.bike_id }));
  c.appendChild(bk);
  box.appendChild(c);
  if ((det.zones || []).length) {
    // the live screen's zone bar (one atom): each zone a segment placed by its left and width, here its share of time
    const z = card(tt("in_zone", null, "Time in heart-rate zone")), bar = txt("div", "cy-zbar is-share"), total = det.zones.reduce((s, x) => s + x.sec, 0) || 1;
    let left = 0;
    for (const x of det.zones) {
      const seg = txt("i", "cy-zseg cy-" + x.zone), w = (100 * x.sec) / total;
      seg.style.left = left + "%"; seg.style.width = w + "%"; seg.title = x.zone.toUpperCase(); bar.appendChild(seg); left += w;
    }
    z.appendChild(bar);
    for (const x of det.zones) {
      const row = txt("div", "cy-zrow");
      row.appendChild(txt("span", "cy-zkey cy-" + x.zone, x.zone.toUpperCase()));
      row.appendChild(txt("span", "cy-muted", x.min + "–" + x.max));
      row.appendChild(txt("span", null, fmtSec(x.sec) + " · " + Math.round((100 * x.sec) / total) + "%"));
      z.appendChild(row);
    }
    box.appendChild(z);
  }
  gapsCard(box, det, a);
  box.appendChild(btn("cy-btn2", tt("make_segment", null, "Create a segment from this ride"), () => a.nav.go("editor", { ride: r.id })));
  gpxButton(box, det, a);
}

function gapsCard(box, det, a) {
  if (!det.trackpoint_count) return;
  const r = det.ride, L = a.nav.local, p = card(tt("gaps", null, "GPS gaps")), gaps = det.gaps || [];
  p.appendChild(txt("div", "cy-note cy-left", tt("gaps_found", { n: gaps.length }, "{n} gap(s) over 30 s") +
    (det.reconstructed_count ? " · " + tt("tps_rebuilt", { n: det.reconstructed_count }, "{n} rebuilt") : "")));
  if (L.recon) p.appendChild(txt("div", "cy-note cy-left", tt("recon_done", { f: L.recon.gaps_filled, n: L.recon.gaps_found,
    p: L.recon.trackpoints_inserted, km: ((L.recon.distance_added_m || 0) / 1000).toFixed(2) }, "Rebuilt {f}/{n} · {p} virtual points · +{km} km")));
  const b = btn("cy-cta", tt("rebuild", null, "Rebuild and save"), async () => {
    b.disabled = true; b.textContent = tt("rebuilding", null, "Rebuilding…");
    const res = await a.ctx.action("reconstruct_gaps", { ride: String(r.id) });
    L.recon = res && res.ok ? res : null;          // the page reads again when the saved ride moves (`saved_rev`)
  });
  b.disabled = !gaps.length;
  const gr = txt("div", "cy-gaprow"); gr.appendChild(b); p.appendChild(gr);
  box.appendChild(p);
}

function charts(box, det, a, h) {
  const rows = det.series || [];
  if (rows.length < 2) { box.appendChild(txt("div", "cy-card cy-muted", tt("no_gps", null, "No GPS data"))); return; }
  const c = card(), host = txt("div", "cy-charts"), km = txt("div", "cy-chart-km");
  c.appendChild(km); c.appendChild(host); box.appendChild(c);
  const C = h.C, ax = (y) => ({ x: C.km, y });
  const list = [chart(host, rows, ax(C.alt), { cls: "cy-ch-elev", label: tt("m_elev", null, "Elevation"), fmt: (v) => (v == null ? dash : Math.round(v) + " m") }),
    chart(host, rows, ax(C.speed), { cls: "cy-ch-speed", label: tt("m_speed", null, "Speed"), fmt: (v) => (v == null ? dash : v.toFixed(1) + " km/h") }),
    chart(host, rows, ax(C.hr), { cls: "cy-ch-hr", label: tt("m_hr", null, "Heart rate"), fmt: (v) => (v == null ? dash : "♥ " + v) })];
  list.forEach((x, k) => { if (x.empty) host.children[k].hidden = true; });
  h.at = (i) => {
    h.i = i; const r = rows[i];
    list.forEach((x) => x.at(i));
    km.textContent = r[C.km].toFixed(2) + " km · " + fmtSec(r[C.t]);
    if (h.map) h.map.cursor(at(C, r));
  };
  scrub(host, rows, C.km, h.at);
  h.at(Math.min(h.i || 0, rows.length - 1));
  if (det.trimmable) trimBar(box, det, h, a);
}

function splits(box, det) {
  const sp = det.splits || [];
  if (sp.length) {
    const c = card(tt("splits", null, "Splits · every km")), top = Math.max(...sp.map((s) => s.avg_speed_kmh || 0)) || 1;
    const bars = txt("div", "cy-sbars");
    for (const s of sp) { const b = txt("i", "cy-sbar"); b.style.height = Math.round((100 * (s.avg_speed_kmh || 0)) / top) + "%"; b.title = s.idx + " km"; bars.appendChild(b); }
    c.appendChild(bars);
    for (const s of sp) {
      const li = txt("div", "cy-split");
      [[tt("split_km", { n: s.idx }, "{n} km"), "cy-split-n"], [fmtSec(s.duration_sec), "cy-split-t"], [s.avg_speed_kmh + " km/h", "cy-split-s"],
        [s.elevation_gain_m ? "+" + s.elevation_gain_m + "m" : "", "cy-muted"], [s.avg_hr ? "♥ " + s.avg_hr : "", "cy-muted"]]
        .forEach(([t, cls]) => li.appendChild(txt("span", cls, t)));
      c.appendChild(li);
    }
    box.appendChild(c);
  }
  if ((det.laps || []).length) {
    const c = card(tt("laps", null, "Laps"));
    for (const l of det.laps) {
      const li = txt("div", "cy-split");
      [[tt("lap_n", { n: l.n }, "Lap {n}"), "cy-split-n"], [fmtSec(l.duration_sec), "cy-split-t"], [fmtKm(l.distance_km) + " km", "cy-split-s"],
        [l.duration_sec ? ((l.distance_km / l.duration_sec) * 3600).toFixed(1) + " km/h" : "", "cy-muted"]]
        .forEach(([t, cls]) => li.appendChild(txt("span", cls, t)));
      c.appendChild(li);
    }
    box.appendChild(c);
  }
  if (!sp.length && !(det.laps || []).length) box.appendChild(txt("div", "cy-card cy-muted", tt("no_splits", null, "No splits for this ride.")));
}

function segments(box, det, a) {
  const c = card(tt("segs_in_ride", null, "Segments on this ride"));
  if (!(det.attempts || []).length) c.appendChild(txt("div", "cy-muted", tt("no_segs_in_ride", null, "You did not ride through any known segment on this ride.")));
  for (const x of det.attempts || []) {
    const row = btn("cy-rowbtn cy-rseg", null, () => a.nav.go("segment", { segment: x.segment_id }));
    const top = txt("div", "cy-row-top");
    top.appendChild(txt("strong", null, x.segment_name || tt("segment", null, "Segment")));
    if (x.position === 1) top.appendChild(txt("span", "cy-pr-badge", tt("pr_badge", null, "🏆 PR")));
    row.appendChild(top);
    const bits = [fmtSec(x.time_sec)];
    if (x.avg_speed_kmh) bits.push(x.avg_speed_kmh + " km/h");
    if (x.pr_time_sec && x.time_sec !== x.pr_time_sec) bits.push("Δ " + (x.time_sec > x.pr_time_sec ? "+" : "−") + fmtSec(Math.abs(x.time_sec - x.pr_time_sec)));
    if (x.position) bits.push(tt("position", { n: x.position, of: x.of }, "#{n} of {of}"));
    row.appendChild(txt("div", "cy-row-sub", bits.join(" · ")));
    c.appendChild(row);
  }
  box.appendChild(c);
}

const SECTION = { figures, charts, splits, segments };

function paint(h, det, a) {
  h.det = det; h.drawn = {}; h.C = colsOf(det);
  for (const p of PARTS) h.sec[p].textContent = "";
  drawMap(h, det);
}

function part(h, a) {
  const p = PARTS.includes(a.part) ? a.part : PARTS[0];
  tabs(h.parts, PARTS.map((id) => ({ id, base: "cy-ptab", label: PART_LABEL[id]() })), p,
    (id) => a.nav.go("ride", { ride: h.det.ride.id, part: id, replace: true }));
  for (const k of PARTS) h.sec[k].hidden = k !== p;
  if (!h.drawn[p]) { h.drawn[p] = true; SECTION[p](h.sec[p], h.det, a, h); }   // a section is drawn the first time it is seen
  const r = (h.det.series || [])[h.i || 0];
  if (h.map) h.map.cursor(p === "charts" && r ? at(h.C, r) : null);
}

export const RIDE = {
  inPlace: true,
  mount(box, a) {
    const h = box._h = { metric: "speed", sec: {}, drawn: {}, i: 0 };
    h.wait = txt("div", "cy-card cy-muted", tt("loading", null, "Loading…"));
    h.gone = topbar(tt("back", null, "Back"), () => a.nav.back("history"), dash);
    h.head = txt("div", "cy-rp-head");
    h.mapCard = txt("div", "cy-card cy-mapcard");
    h.metricBar = txt("div", "cy-mchips"); h.metricBar.setAttribute("data-strip", "1");
    h.mapBox = txt("div", "cy-mapbox cy-mapbox-ride");
    h.mapCard.appendChild(h.mapBox); h.mapCard.appendChild(h.metricBar);
    h.parts = txt("div", "cy-ptabs"); h.parts.setAttribute("data-strip", "1");
    for (const el of [h.gone, h.wait, h.head, h.mapCard, h.parts]) box.appendChild(el);
    for (const p of PARTS) { h.sec[p] = txt("div", "cy-rp-sec cy-rp-" + p); box.appendChild(h.sec[p]); }
    RIDE.update(box, a);
  },
  update(box, a) {
    const h = box._h, det = a.load();
    const ready = !!(det && !det.missing);
    h.wait.hidden = ready; h.gone.hidden = !(det && det.missing);
    if (det && det.missing) h.wait.textContent = tt("not_found", null, "It is no longer there.");
    for (const el of [h.head, h.mapCard, h.parts, ...Object.values(h.sec)]) if (!ready) el.hidden = true;
    if (!ready) return;
    h.head.hidden = h.parts.hidden = false;
    if (det !== h.det) paint(h, det, a);
    header(h, det, a);
    part(h, a);
    a.shown = det.ride.name || String(det.ride.started_at || "").slice(0, 10);
  },
  unmount(box) { box._h = null; box.textContent = ""; },
};
