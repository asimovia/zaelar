// Cycling — «Stats» (V2-961 §3.5), ONE kit screen at (stats, part): its part is the period — week, month, year, all —
// switched in place by the kit's one strip. Each period is ONE internal read, `stats` (stats.py: the totals of
// `totals.totals` with the span before it, bars per sub-period, the split by bike kind, time in zone, records, the PRs
// a ride of the period holds, weeks ridden in a row). Built once and patched; a read that is out keeps what is shown;
// what makes the periods read again is ONE fact, `saved_rev`. Only figures the data holds: nothing estimated.

import { tt, txt, btn, fmtKm, date, topbar, stat } from "./util.js";
import { tabs } from "./kit.js";
import { bars, barLabels, zoneShare } from "./charts.js";
import { kindLabel, kindMark } from "./bikes.js";

export const PERIODS = ["week", "month", "year", "all"];
const LABEL = { week: ["st_week", "Week"], month: ["st_month", "Month"], year: ["st_year", "Year"], all: ["st_all", "All"] };
const VS = { week: ["vs_prev_week", "vs last week"], month: ["vs_prev_month", "vs last month"], year: ["vs_prev_year", "vs last year"] };
// What the periods hold (module state: back on Stats finds them as they were); per period, the last read asked wins.
const L = { got: {}, rev: null, gen: {}, busy: new Set(), stale: new Set(PERIODS), at: "week", ctx: null, nav: null };

const hm = (sec) => { const t = Math.round((sec || 0) / 60); return Math.floor(t / 60) ? Math.floor(t / 60) + "h " + String(t % 60).padStart(2, "0") + "m" : t + "m"; };
const signed = (v, f) => (v > 0 ? "+" : v < 0 ? "−" : "±") + f(Math.abs(v));
const FIGS = [["km", "w_km", "km", (v) => fmtKm(v)], ["time_sec", "w_time", "time", hm],
  ["climb_m", "w_climb", "climb m", (v) => String(Math.round(v))], ["rides", "w_rides", "rides", (v) => String(v)]];
const RECS = [["longest_km", "st_longest", "Longest ride", (v) => fmtKm(v) + " km"],
  ["most_climb_m", "st_most_climb", "Most climb", (v) => Math.round(v) + " m"],
  ["fastest_avg_kmh", "st_fastest", "Fastest average", (v) => v.toFixed(1) + " km/h"]];

async function read(h, p) {
  const gen = L.gen[p] = (L.gen[p] || 0) + 1;
  L.busy.add(p); L.stale.delete(p); paint(h, L.at);
  const r = await L.ctx.action("stats", { period: p });
  if (gen !== L.gen[p]) return;
  L.busy.delete(p);
  if (r && r.ok) L.got[p] = r; else L.stale.add(p);
  if (h.body) paint(h, L.at);
}

function card(box, key, fb) {
  const c = txt("div", "cy-card"); c.appendChild(txt("h3", "cy-h3 cy-flush", tt(key, null, fb))); box.appendChild(c); return c;
}

function build(box, h) {
  const figs = txt("div", "cy-card cy-st-figs"); box.appendChild(figs);
  h.figs = FIGS.map(([, key, fb]) => {
    const s = stat("", tt(key, null, fb), "cy-st-fig"), d = txt("div", "cy-muted cy-st-delta"); s.appendChild(d); figs.appendChild(s);
    return { v: s.lastChild.previousSibling, d };
  });
  h.vs = txt("div", "cy-muted cy-st-vs"); figs.appendChild(h.vs);
  h.bars = bars(card(box, "st_by", "Distance"));
  h.kinds = card(box, "st_kinds", "By kind of bike"); h.kindRows = new Map();
  h.zoneCard = card(box, "in_zone", "Time in heart-rate zone"); h.zones = zoneShare(h.zoneCard);
  const rec = card(box, "st_records", "Records");
  h.recs = RECS.map(([, key, fb]) => {
    const b = btn("cy-rowbtn cy-hrow cy-st-rec", null, () => b._ride != null && L.nav.go("ride", { ride: b._ride }));
    const top = txt("div", "cy-row-top"); top.appendChild(txt("strong", null, tt(key, null, fb))); top.appendChild(txt("span"));
    b.appendChild(top); b.appendChild(txt("div", "cy-row-sub")); rec.appendChild(b); return b;
  });
  h.prs = card(box, "st_prs", "PRs set"); h.prRows = new Map();
  h.streak = txt("div", "cy-card cy-st-streak"); box.appendChild(h.streak);
}

function rows(host, map, items, keyOf, make, patch) {
  const keep = new Set();
  for (const it of items) {
    const k = keyOf(it); let n = map.get(k);
    if (!n) { n = make(); map.set(k, n); }
    patch(n, it); keep.add(k); host.appendChild(n);
  }
  for (const [k, n] of map) if (!keep.has(k)) { n.remove(); map.delete(k); }
}

function paint(h, p) {
  const s = L.got[p];
  h.body.hidden = !s || !s.rides;
  h.note.textContent = !s ? tt("loading", null, "Loading…") : !s.rides ? tt("st_none", null, "No rides in this period.") : "";
  if (!s) return;
  const prev = s.previous;
  h.figs.forEach((f, i) => {
    const [k, , , fmt] = FIGS[i];
    f.v.textContent = fmt(s[k] || 0);
    f.d.textContent = prev ? signed((s[k] || 0) - (prev[k] || 0), fmt) : ""; f.d.hidden = !prev;
  });
  h.vs.textContent = prev ? tt(VS[p][0], null, VS[p][1]) : ""; h.vs.hidden = !prev;
  h.bars.set(s.bars || [], barLabels(p, s.start, (s.bars || []).length), (km) => fmtKm(km) + " km");
  rows(h.kinds, h.kindRows, s.kinds || [], (x) => x.kind, () => {
    const r = txt("div", "cy-row-top cy-st-kind"); r.appendChild(txt("span")); r.appendChild(txt("span", "cy-muted")); return r;
  }, (n, x) => {
    n.firstChild.textContent = (kindMark(x.kind) ? kindMark(x.kind) + " " : "") + kindLabel(x.kind);
    n.lastChild.textContent = [fmtKm(x.km) + " km", hm(x.time_sec), tt("bike_rides", { n: x.rides }, "{n} rides")].join(" · ");
  });
  h.kinds.hidden = (s.kinds || []).length < 2;
  h.zoneCard.hidden = !(s.zones || []).length;
  if ((s.zones || []).length) h.zones.set(s.zones);
  h.recs.forEach((b, i) => {
    const r = (s.records || {})[RECS[i][0]];
    b._ride = r ? r.ride : null; b.hidden = !r;
    if (r) { b.firstChild.lastChild.textContent = RECS[i][3](r.value); b.lastChild.textContent = r.name || date(r.started_at, { day: "numeric", month: "short", year: "numeric" }); }
  });
  rows(h.prs, h.prRows, s.prs || [], (x) => x.segment, () => {
    const b = btn("cy-rowbtn cy-hrow", null, () => L.nav.go("segment", { segment: b._id }));
    b.appendChild(txt("span")); b.appendChild(txt("span", "cy-muted")); return b;
  }, (n, x) => { n._id = x.segment; n.firstChild.textContent = x.name || tt("segment", null, "Segment"); n.lastChild.textContent = "🏆 " + hm(x.time_sec); });
  h.prs.hidden = !(s.prs || []).length;
  const k = s.streak || {};
  h.streak.textContent = tt("st_streak", { n: k.weeks || 0, best: k.best || 0 }, "{n} weeks ridden in a row · best {best}");
}

export const STATS = {
  inPlace: true,
  mount(box, a) {
    const h = box._h = {};
    box.appendChild(topbar(tt("back", null, "Back"), () => a.nav.back("menu"), tt("stats", null, "Stats")));
    h.parts = txt("div", "cy-ptabs"); h.parts.setAttribute("data-strip", "1"); box.appendChild(h.parts);
    h.note = txt("div", "cy-muted cy-rcount"); box.appendChild(h.note);
    h.body = txt("div", "cy-st"); box.appendChild(h.body); build(h.body, h);
    STATS.update(box, a);
  },
  update(box, a) {
    const h = box._h, p = PERIODS.includes(a.part) ? a.part : "week";
    L.ctx = a.ctx; L.nav = a.nav; L.at = p;
    tabs(h.parts, PERIODS.map((id) => ({ id, base: "cy-ptab", label: tt(LABEL[id][0], null, LABEL[id][1]) })), p,
      (id) => a.nav.go("stats", { part: id, replace: true }));
    if (a.d.saved_rev !== L.rev) { L.rev = a.d.saved_rev; L.stale = new Set(PERIODS); }
    // a read that is out keeps what is shown; a period not read since the saved things moved is read again
    if (L.stale.has(p) && !L.busy.has(p)) read(h, p); else paint(h, p);
    a.shown = p;
  },
  unmount(box) { box._h = null; box.textContent = ""; },
};
