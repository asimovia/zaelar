// Cycling — the segment editor (V2-961 §3.4), ONE kit screen at (editor, the ride). The marks are KM of the ride — the
// same figure its page's charts show and a stretch said by voice («from kilometre 3 to 5.2») names: a tap on the
// elevation profile or on the map puts the mark being placed at that km, and ±10 m nudges it. Its data is the
// `segment_track` read (segment_page.py: the ride's line in its one km, bounded), read again when `saved_rev` moves;
// while a newer read is out the editor keeps what it shows. Saving creates the segment, or redraws the one kept in
// `nav.local.redoSeg`, and lands on its page's ranking (`segment_detail`): every earlier ride is ranked by the owner.

import { tt, txt, btn, dash, fmtKm, topbar } from "./util.js";
import { tileMap } from "./map.js";
import { chart, scrub } from "./charts.js";

const STEP = 0.01;                                          // a nudge: 10 m of the ride
const KM = 0, LAT = 1, LNG = 2, ALT = 3;                    // the read's `cols`
const round3 = (v) => Math.round(v * 1000) / 1000;

// The row nearest to a km (the rows rise in km).
function rowAt(rows, km) {
  let lo = 0, hi = rows.length - 1;
  while (lo < hi) { const m = (lo + hi) >> 1; if (rows[m][KM] < km) lo = m + 1; else hi = m; }
  return lo > 0 && km - rows[lo - 1][KM] < rows[lo][KM] - km ? lo - 1 : lo;
}
function nearest(rows, ll) {
  let bi = 0, bd = Infinity;
  rows.forEach((r, i) => { const d = (r[LAT] - ll[0]) ** 2 + (r[LNG] - ll[1]) ** 2; if (d < bd) { bd = d; bi = i; } });
  return bi;
}

async function read(h, a, key) {
  const gen = ++h.gen;
  const r = await a.ctx.action("segment_track", { ride: String(h.ride) });
  if (gen !== h.gen) return;
  h.track = r && r.ok ? r : { missing: true }; h.key = key;
  draw(h, a);
}

function mark(h, a, which, cls, ico, key, fb) {
  const b = btn("cy-mark " + cls, null, () => { const E = h.E; E.mode = E.mode === which ? null : which; paint(h, a); });
  b.appendChild(txt("span", "cy-mark-ico", ico)); b.appendChild(txt("span", "cy-mark-lbl", tt(key, null, fb)));
  b.appendChild(txt("span", "cy-mark-state"));
  const row = txt("div", "cy-nudges"), km = txt("span", "cy-nudge-km");
  const nudge = (d) => btn("cy-nudge", (d < 0 ? "−" : "+") + "10 m", () => {
    const E = h.E, t = h.track; if (E[which] == null || !t.rows) return;
    E[which] = Math.max(0, Math.min(t.km, round3(E[which] + d))); paint(h, a);
  });
  row.appendChild(nudge(-STEP)); row.appendChild(km); row.appendChild(nudge(STEP));
  h.side.appendChild(b); h.side.appendChild(row);
  return { b, km, row };
}

// What depends on the read: the line on the map and the profile, built once per read.
function draw(h, a) {
  const t = h.track;
  h.wait.hidden = !!(t && t.rows && t.rows.length > 1);
  h.wait.textContent = !t ? tt("loading", null, "Loading…") : t.missing ? tt("not_found", null, "It is no longer there.")
    : tt("no_gps_ride", null, "This ride has no GPS points.");
  h.body.hidden = !h.wait.hidden;
  if (h.body.hidden) return;
  h.prof.textContent = "";
  h.line = chart(h.prof, t.rows, { x: KM, y: ALT }, { cls: "cy-ch-elev", label: tt("m_elev", null, "Elevation"),
    fmt: (v) => (v == null ? dash : Math.round(v) + " m") });
  scrub(h.prof, t.rows, KM, (i) => place(h, a, t.rows[i][KM], i));
  paint(h, a);
}

// A tap on the profile or the map: the cursor goes there, and the mark being placed takes that km.
function place(h, a, km, i) {
  h.line.at(i); h.readout.textContent = tt("km_at", { km: fmtKm(km) }, "km {km}");
  if (h.E.mode) { h.E[h.E.mode] = round3(km); paint(h, a); }
}

// What depends on the marks: patched in place.
function paint(h, a) {
  const E = h.E, t = h.track;
  if (!t || !t.rows) return;
  const both = E.start != null && E.end != null, lo = both ? Math.min(E.start, E.end) : null, hi = both ? Math.max(E.start, E.end) : null;
  h.status.textContent = E.mode === "start" ? tt("tap_start", null, "📍 Tap the profile or the map to mark the start")
    : E.mode === "end" ? tt("tap_end", null, "🏁 Tap the profile or the map to mark the end")
      : both ? tt("both_marked", null, "✓ Start and end marked") : tt("press_mark", null, "Press a button to mark");
  for (const [w, m] of Object.entries(h.marks)) {
    m.b.className = "cy-mark " + (w === "start" ? "cy-mark-a" : "cy-mark-b") + (E[w] != null ? " is-done" : "") + (E.mode === w ? " is-on" : "");
    m.b.setAttribute("aria-pressed", E.mode === w ? "true" : "false");
    m.b.lastChild.textContent = E[w] != null ? "✓" : "";
    m.km.textContent = E[w] != null ? tt("km_at", { km: fmtKm(E[w]) }, "km {km}") : dash;
    m.row.hidden = E[w] == null;
  }
  const rows = t.rows, i0 = both ? rowAt(rows, lo) : null, i1 = both ? rowAt(rows, hi) : null;
  const slice = both ? rows.slice(i0, i1 + 1) : null;
  let gain = 0;
  for (let i = 1; slice && i < slice.length; i++) if (slice[i][ALT] != null && slice[i - 1][ALT] != null && slice[i][ALT] > slice[i - 1][ALT]) gain += slice[i][ALT] - slice[i - 1][ALT];
  h.stats.hidden = !both;
  if (both) { h.dist.textContent = fmtKm(hi - lo) + " km"; h.gain.textContent = "+" + Math.round(gain) + " m"; }
  h.line.band(i0, i1);
  h.host.className = "cy-maphost" + (E.mode ? " is-marking" : "");
  const ll = (r) => [r[LAT], r[LNG]], pts = rows.map(ll);
  const dots = ["start", "end"].filter((w) => E[w] != null).map((w) => ({ at: ll(rows[rowAt(rows, E[w])]), cls: w === "start" ? "cy-start" : "cy-fin" }));
  tileMap(h.map, { lines: [{ pts, cls: "cy-route" }, ...(slice && slice.length > 1 ? [{ pts: slice.map(ll), cls: "cy-highlight" }] : [])],
    dots, fitTo: pts, onTap: (at) => { const i = nearest(rows, at); place(h, a, rows[i][KM], i); } }, "edit:" + h.ride);
  h.save.disabled = !(both && hi - lo >= 0.05 && h.E.name.trim() && !h.saving);
}

// A refusal is a word said in his language; the model's guidance (`note`) is never shown here.
const ERR = { name_taken: (r) => tt("seg_name_taken", { name: r.name }, "A segment is already called «{name}»."),
  too_short: () => tt("seg_too_short", null, "Mark a longer stretch."),
  ride_not_found: () => tt("ride_gone", null, "That ride is no longer saved."),
  segment_not_found: () => tt("seg_gone", null, "That segment is no longer saved."),
  no_track: () => tt("no_track", null, "This ride has no track to draw on.") };
const refusal = (r) => (ERR[r && r.error] || (() => tt("seg_not_saved", null, "It could not be saved.")))(r || {});

async function save(h, a) {
  const E = h.E, redo = a.nav.local.redoSeg || null;
  h.saving = true; h.save.textContent = tt("processing", null, "Processing…"); paint(h, a);
  const p = { ride: String(h.ride), name: E.name.trim(), from_km: round3(Math.min(E.start, E.end)), to_km: round3(Math.max(E.start, E.end)) };
  const res = redo ? await a.ctx.action("redo_segment", { ...p, segment: String(redo) }) : await a.ctx.action("create_segment", p);
  h.saving = false; h.save.textContent = tt("save_seg", null, "✓ Save");
  if (res && res.ok) { a.nav.local.editor = null; a.nav.local.redoSeg = null; a.nav.go("segment", { segment: res.segment, part: "ranking" }); return; }
  h.err.hidden = false; h.err.textContent = refusal(res); paint(h, a);
}

export const EDITOR = {
  mount(box, a) {
    const redo = a.nav.local.redoSeg || null;
    const E = a.nav.local.editor || (a.nav.local.editor = { start: null, end: null, mode: null, name: a.nav.local.redoName || "" });
    const h = box._h = { E, ride: a.at.ride, gen: 0, track: null, key: null, marks: {} };
    h.status = txt("span", "cy-status");
    box.appendChild(topbar(tt("back", null, "Back"), () => a.nav.back(redo ? "segment" : "ride"),
      txt("h2", "cy-h2", redo ? tt("redo_path", null, "Redo the path") : tt("create_seg", null, "Create segment")), h.status));
    h.wait = txt("div", "cy-card cy-muted"); box.appendChild(h.wait);
    h.body = txt("div", "cy-edit"); box.appendChild(h.body);
    const stage = txt("div", "cy-stage"); h.side = txt("div", "cy-side");
    h.marks.start = mark(h, a, "start", "cy-mark-a", "📍", "mark_start", "Mark start");
    h.marks.end = mark(h, a, "end", "cy-mark-b", "🏁", "mark_end", "Mark end");
    h.stats = txt("div", "cy-sstats");
    const cell = (l) => { const c = txt("div", "cy-sstat"), v = txt("div", "cy-sstat-v"); c.appendChild(v); c.appendChild(txt("div", "cy-lbl", l)); h.stats.appendChild(c); return v; };
    h.dist = cell(tt("dist", null, "DIST")); h.gain = cell(tt("climb", null, "CLIMB"));
    h.side.appendChild(h.stats);
    h.host = txt("div", "cy-maphost"); h.map = txt("div", "cy-mapbox"); h.host.appendChild(h.map);
    stage.appendChild(h.side); stage.appendChild(h.host); h.body.appendChild(stage);
    const pc = txt("div", "cy-card"); h.readout = txt("div", "cy-chart-km", tt("tap_profile", null, "Tap the profile to place a mark"));
    h.prof = txt("div", "cy-charts"); pc.appendChild(h.readout); pc.appendChild(h.prof); h.body.appendChild(pc);
    const bottom = txt("div", "cy-bottom"), inp = document.createElement("input");
    inp.className = "cy-name-input"; inp.value = E.name; inp.maxLength = 60;
    inp.placeholder = tt("seg_name_ph", null, "Segment name (e.g. Climb to the village)");
    inp.setAttribute("aria-label", tt("seg_name", null, "Segment name"));
    inp.oninput = () => { E.name = inp.value; paint(h, a); };
    bottom.appendChild(inp);
    bottom.appendChild(btn("cy-bbtn", tt("reset", null, "Reset"), () => { E.start = E.end = E.mode = null; paint(h, a); }));
    h.save = btn("cy-bbtn is-primary", tt("save_seg", null, "✓ Save"), () => save(h, a)); bottom.appendChild(h.save);
    h.body.appendChild(bottom);
    h.err = txt("div", "cy-note cy-warn"); h.err.hidden = true; h.body.appendChild(h.err);
    draw(h, a);
    EDITOR.update(box, a);
  },
  update(box, a) {
    const h = box._h, key = String(a.d.saved_rev || "");
    if (h.key !== key && h.reading !== key) { h.reading = key; read(h, a, key); }   // a trim moves the line: read again
    a.shown = (h.track && h.track.ride && h.track.ride.name) || "";
  },
  unmount(box) { box._h = null; box.textContent = ""; },
};
