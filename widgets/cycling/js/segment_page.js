// Cycling — one segment's page (V2-961 §3.4), ONE kit screen at (segment, the segment, part). On top: its figures, the
// PR naming its reference («PR · electric · 4 Aug» — the kind he compares with, or every bike, and the day), the map
// and its acts (rename and delete in the title, recount, redraw). Under them its parts, switched in place by the kit's
// one strip: the ranking (`bikes.ranking` of the kind he compares with, with the existing switch) and the trend of his
// times (the one chart builder, ./charts.js, and its scrubber). Its data is the `segment_detail` read (segment_page.py),
// read again on `saved_rev`; while a newer read is out the page keeps what it shows, and a push that brings none
// patches nothing.

import { tt, txt, btn, fmtSec, fmtKm, avgKmh, date, titleBar, topbar } from "./util.js";
import { tileMap } from "./map.js";
import { tabs } from "./kit.js";
import { chart, scrub } from "./charts.js";
import { compareToggle, kindClass, kindLabel, kindMark, legend } from "./bikes.js";

export const PARTS = ["ranking", "trend"];
const LABEL = { ranking: () => tt("part_ranking", null, "Ranking"), trend: () => tt("part_trend", null, "Trend") };
const DAY = { day: "numeric", month: "short", year: "numeric" };

function header(h, det, a) {
  const s = det.segment, key = s.id + ":" + s.name + ":" + !!a.nav.local.editingName;
  if (h.headKey === key) return;
  h.headKey = key; h.head.textContent = "";
  h.head.appendChild(titleBar(a.nav, () => a.nav.back("segments"), { value: s.name, shown: s.name || tt("segment", null, "Segment") },
    tt("seg_name", null, "Segment name"), (name) => a.ctx.action("rename_segment", { segment: String(s.id), name }),
    async () => { await a.ctx.action("delete_segment", { segment: String(s.id) }); a.nav.go("segments", { replace: true }); },
    tt("delete_seg", null, "Delete segment")));
}

// The figures, the PR's reference, the map and the acts: drawn once per read.
const kmh = (distM, sec) => { const v = avgKmh(distM, sec); return v == null ? "" : v + " km/h"; };

function top(h, det, a) {
  const s = det.segment, pr = det.pr || {};
  h.hero.textContent = "";
  const cell = (n, l, acc) => { if (n == null) return; const c = txt("div", "cy-hero-cell"); c.appendChild(txt("div", "cy-hero-n" + (acc ? " is-accent" : ""), n));
    c.appendChild(txt("div", "cy-hero-l", l)); h.hero.appendChild(c); };
  cell(s.distance_m ? fmtKm(s.distance_m / 1000) : null, tt("km", null, "km"));
  cell(pr.time_sec ? fmtSec(pr.time_sec) : null, tt("pr", null, "PR"), true);
  cell(s.grade_pct != null ? s.grade_pct + " %" : null, tt("grade", null, "grade"));
  cell(String(det.ranked || 0), tt("attempts", null, "attempts"));
  h.ref.textContent = pr.time_sec ? [tt("pr", null, "PR"), pr.kind ? kindLabel(pr.kind) : tt("every_bike", null, "every bike"),
    date(pr.at, DAY), kmh(s.distance_m, pr.time_sec)].filter(Boolean).join(" · ") : tt("no_attempts", null, "No attempts recorded yet.");
  h.mapCard.hidden = (det.polyline || []).length < 2;
  if (!h.mapCard.hidden) tileMap(h.mapBox, { lines: [{ pts: det.polyline, cls: "cy-seg" }], fitTo: det.polyline,
    dots: [{ at: [s.start_lat, s.start_lng], cls: "cy-start" }, { at: [s.end_lat, s.end_lng], cls: "cy-fin" }] }, "seg:" + s.id + ":" + det.polyline.length);
}

function ranking(box, det, a) {
  const s = det.segment, list = txt("div", "cy-list");
  for (const x of det.ranking || []) {
    const r = btn("cy-rowbtn cy-att " + kindClass(x.kind) + (x.place === 1 ? " is-pr" : ""), null, () => a.nav.go("ride", { ride: x.session_id }));
    const t = txt("div", "cy-row-top");
    t.appendChild(txt("b", "cy-rank-n", String(x.place)));
    t.appendChild(txt("b", "cy-att-t", kindMark(x.kind) + fmtSec(x.time_sec)));
    if (x.place === 1) t.appendChild(txt("span", "cy-pr-badge", tt("pr_badge", null, "🏆 PR")));
    t.appendChild(txt("span", "cy-muted cy-att-d", date(x.started_at, { ...DAY, hour: "2-digit", minute: "2-digit" })));
    r.appendChild(t);
    const bits = [kmh(s.distance_m, x.time_sec)].filter(Boolean).map((v) => "💨 " + v);
    if (x.max_speed_kmh) bits.push("⚡ " + Number(x.max_speed_kmh).toFixed(1));
    if (x.avg_hr) bits.push("♥ " + x.avg_hr);
    if (x.temp_c != null) bits.push("🌡 " + Math.round(x.temp_c) + "°C");
    r.appendChild(txt("div", "cy-row-sub", bits.join(" · ")));
    list.appendChild(r);
  }
  if (!(det.ranking || []).length) list.appendChild(txt("div", "cy-card cy-muted", tt("no_attempts_hint", null, "No attempts yet: ride through it and save the ride.")));
  if ((det.ranked || 0) > (det.ranking || []).length) list.appendChild(txt("div", "cy-muted cy-rcount",
    tt("ranked_shown", { n: det.ranking.length, of: det.ranked }, "The best {n} of {of}")));
  box.appendChild(list);
  const p = txt("div", "cy-card cy-kinds"); compareToggle(p, a.d, a.ctx); legend(p); box.appendChild(p);
}

// His times in the order he rode them: the line, and under a finger the day, the time and its place.
function trend(box, det) {
  const rows = det.trend || [];
  if (rows.length < 2) { box.appendChild(txt("div", "cy-card cy-muted", tt("trend_empty", null, "Ride it twice to see a trend."))); return; }
  const c = txt("div", "cy-card"), read = txt("div", "cy-chart-km"), host = txt("div", "cy-charts");
  c.appendChild(read); c.appendChild(host); box.appendChild(c);
  const line = chart(host, rows, { x: "n", y: "time_sec" }, { cls: "cy-ch-trend", label: tt("your_times", null, "Your times"),
    fmt: (v) => fmtSec(v) });
  const at = (i) => { const r = rows[i]; line.at(i); read.textContent = date(r.started_at, DAY) + " · " + tt("position", { n: r.place, of: det.ranked }, "#{n} of {of}"); };
  scrub(host, rows, "n", at);
  at(rows.length - 1);
}

const SECTION = { ranking, trend };

function part(h, a) {
  const p = PARTS.includes(a.part) ? a.part : PARTS[0];
  a.visiblePart = p;
  tabs(h.parts, PARTS.map((id) => ({ id, base: "cy-ptab", label: LABEL[id]() })), p,
    (id) => a.nav.go("segment", { segment: h.det.segment.id, part: id, replace: true }));
  for (const k of PARTS) h.sec[k].hidden = k !== p;
  if (!h.drawn[p]) { h.drawn[p] = true; SECTION[p](h.sec[p], h.det, a); }   // a section is drawn the first time it is seen
}

export const SEGMENT = {
  inPlace: true,
  mount(box, a) {
    const h = box._h = { sec: {}, drawn: {} };
    h.wait = txt("div", "cy-card cy-muted", tt("loading", null, "Loading…"));
    h.gone = topbar(tt("back", null, "Back"), () => a.nav.back("segments"), "");
    h.head = txt("div");
    h.hero = txt("div", "cy-card cy-hero");
    h.ref = txt("div", "cy-subtitle cy-prref");
    h.mapCard = txt("div", "cy-card cy-mapcard"); h.mapBox = txt("div", "cy-mapbox cy-mapbox-seg"); h.mapCard.appendChild(h.mapBox);
    h.acts = txt("div", "cy-row2");
    h.recount = btn("cy-btn2", tt("recalc", null, "↻ Recalculate passes"), async () => {
      h.recount.disabled = true; h.recount.textContent = tt("processing", null, "Processing…");
      await a.ctx.action("recalc_segment", { segment: String(h.det.segment.id) });
      h.recount.disabled = false; h.recount.textContent = tt("recalc", null, "↻ Recalculate passes");   // its times: `saved_rev`
    });
    h.acts.appendChild(h.recount);
    h.acts.appendChild(btn("cy-btn2", tt("redo_path", null, "Redo the path"), () => {     // on the ride it was drawn on
      const s = h.det.segment; a.nav.local.redoSeg = s.id; a.nav.local.redoName = s.name || "";
      if (s.drawn_on != null) a.nav.go("editor", { ride: s.drawn_on }); else a.nav.go("segments", { part: "new", keepRedo: true });
    }));
    h.parts = txt("div", "cy-ptabs"); h.parts.setAttribute("data-strip", "1");
    for (const el of [h.gone, h.wait, h.head, h.hero, h.ref, h.mapCard, h.acts, h.parts]) box.appendChild(el);
    for (const p of PARTS) { h.sec[p] = txt("div", "cy-rp-sec cy-sp-" + p); box.appendChild(h.sec[p]); }
    SEGMENT.update(box, a);
  },
  update(box, a) {
    const h = box._h, det = a.load(), ready = !!(det && !det.missing);
    h.wait.hidden = ready; h.gone.hidden = !(det && det.missing);
    if (det && det.missing) h.wait.textContent = tt("not_found", null, "It is no longer there.");
    for (const el of [h.head, h.hero, h.ref, h.mapCard, h.acts, h.parts, ...Object.values(h.sec)]) el.hidden = !ready;
    if (!ready) return;
    if (det !== h.det) { h.det = det; h.drawn = {}; for (const p of PARTS) h.sec[p].textContent = ""; top(h, det, a); }
    else h.mapCard.hidden = (det.polyline || []).length < 2;
    header(h, det, a);
    part(h, a);
    a.rowId = det.segment.id;
    a.shown = det.segment.name || "";
  },
  unmount(box) { box._h = null; box.textContent = ""; },
};
