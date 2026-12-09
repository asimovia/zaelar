// Cycling — bike rides with the phone's GPS and a heart-rate strap, the ghost rider, segments and their PRs (V2-901).
// Ported from the person's previous app to work the same here. This file is the shell: one navigation transition,
// the frame (a strip of tabs and the body every screen draws in, ./js/kit.js), every screen declared once, and the
// menu (heart-rate zone, «ready to ride?», start, rides, segments, strap); the other screens are in ./js. No network and no map library: data.py answers
// everything through ctx.action, and the maps are OpenStreetMap tiles drawn as plain images.

import { setT, tt, txt, btn, confirmBtn, dash, fmtSec, fmtKm, date, topbar, light } from "./js/util.js";
import { injectStyles } from "./js/styles.js";
import { S, renderRide, stopSensors, forgetRide, recorderOf } from "./js/ride.js";
import { renderDetail } from "./js/detail.js";
import { renderPicker, renderEditor, renderRanking, renderSegment } from "./js/segments.js";
import { renderBikes, bikePicker } from "./js/bikes.js";
import { frame, show, legacy } from "./js/kit.js";
import { renderHistory } from "./js/history.js";
import { TABS, ADDRESSES, address, keyOf, makeNav as makeAddresses } from "./js/nav.js";

// The card's navigation (module state: it outlives the re-renders every data push causes). A screen change is ONE
// transition, `go`, whoever asks for it: a tap here, the strip, or a view the brain pushed through `show` (ui.n moved).
// Where the card is lives in ./js/nav.js; the frame and the screens' mount/update in ./js/kit.js.
const NAV = makeAddresses();
const N = { local: {}, cache: {}, seenN: null, readyAsked: false, enriching: false, enrichCount: 0, last: null, nav: null };

function makeNav(el, ctx) {
  const moved = (keep) => { N.local = keep; nav.local = N.local; try { if (ctx.top) ctx.top(); } catch (_) {} nav.repaint(); };
  const nav = {
    local: N.local,
    repaint: () => { if (el.isConnected && N.last) render(el, N.last.data, N.last.ctx); },
    go: (view, p = {}) => {
      const keep = view === "ranking" ? { ranking: N.local.ranking }
        : view === "segments" && p.keepRedo ? { redoSeg: N.local.redoSeg, redoName: N.local.redoName }
          : view === "editor" ? { redoSeg: N.local.redoSeg, redoName: N.local.redoName } : {};
      if (NAV.go(view, p)) moved(keep); else nav.repaint();
    },
    back: (fallback) => { NAV.back(fallback); moved({}); },
    reload: () => { const k = cacheKey(); if (k) delete N.cache[k]; nav.repaint(); },
  };
  return nav;
}

function cacheKey() {
  const a = NAV.at, kind = (ADDRESSES[a.view] || {}).needs;
  return kind === "ride" ? "ride:" + a.ride : kind === "segment" ? "segment:" + a.segment : null;
}

// The summary row of what a page shows: when it changes (renamed by voice, a new attempt), the page reloads.
function stamp(data) {
  const a = NAV.at, kind = (ADDRESSES[a.view] || {}).needs;
  if (kind === "ride") return JSON.stringify((data.rides || []).find((r) => r.id === a.ride) || null);
  if (kind === "segment") return JSON.stringify((data.segments || []).find((s) => s.id === a.segment) || null);
  return "";
}

function load(ctx, repaint, data) {
  const k = cacheKey();
  if (!k) return null;
  const c = N.cache[k];
  if (c && c.stamp === stamp(data) && c.data) return c.data;
  if (c && c.pending) return null;
  N.cache[k] = { pending: true, stamp: stamp(data) };
  const [kind, id] = k.split(":");
  Promise.resolve(ctx.action(kind === "ride" ? "ride_detail" : "segment_detail", { [kind]: String(id) })).then((r) => {
    N.cache[k] = { data: r && r.ok ? r : { missing: true }, stamp: stamp(data) };
    if (cacheKey() === k) repaint();
  }).catch(() => { N.cache[k] = { data: { missing: true }, stamp: stamp(data) }; repaint(); });
  return null;
}

// What the last save on THIS screen did, said once at the top of the screen it landed on.
function notice(box) {
  if (S.notice && S.notice.until > Date.now()) {
    const t = txt("div", "cy-toast", S.notice.text); t.setAttribute("role", "status"); box.appendChild(t);
  } else S.notice = null;
}

// A page about ONE ride or segment: its data comes from the detail action, and it says so while it loads or when the
// thing is gone. `shown` is what the card reports it shows.
const page = (paint) => legacy((box, a) => { notice(box); paint(box, a); });
const detailed = (paint, title) => page((box, a) => {
  const det = load(a.ctx, a.nav.repaint, a.d);
  if (!det) { box.appendChild(txt("div", "cy-card cy-muted", tt("loading", null, "Loading…"))); return; }
  if (det.missing) {
    box.appendChild(topbar(tt("back", null, "Back"), () => a.nav.back("menu"), dash));
    box.appendChild(txt("div", "cy-card cy-muted", tt("not_found", null, "It is no longer there.")));
    return;
  }
  paint(box, det, a); a.shown = title(det);
});
const rideName = (det) => det.ride.name || String(det.ride.started_at || "").slice(0, 10);

// Every screen, declared once: what it paints. Where it lives in the strip and where back goes are in ./js/nav.js.
const SCREENS = {
  menu: page((box, a) => renderMenu(box, a.d, a.ctx, a.nav)),
  history: page((box, a) => renderHistory(box, a.d, a.ctx, a.nav)),
  ride: detailed((box, det, a) => renderDetail(box, det, a.ctx, a.nav, a.d), rideName),
  editor: detailed((box, det, a) => renderEditor(box, det, a.ctx, a.nav), rideName),
  segment: detailed((box, det, a) => renderSegment(box, det, a.ctx, a.nav, a.d), (det) => det.segment.name || ""),
  segments: page((box, a) => renderPicker(box, a.d, a.ctx, a.nav)),
  ranking: page((box, a) => { renderRanking(box, a.d, a.ctx, a.nav); a.shown = (N.local.ranking || {}).name || ""; }),
  bikes: page((box, a) => renderBikes(box, a.d, a.ctx, a.nav,
    topbar(tt("back", null, "Back"), () => a.nav.back("menu"), tt("bikes", null, "Bikes")))),
  recording: legacy((box, a) => renderRide(box, a.d, a.ctx, a.nav.repaint)),
};

// The strip: one tab per section and the gear, built once, its selection patched on every paint. Hidden while a ride
// is recorded: the live ride is a mode that takes the whole card.
function strip(fr, recording) {
  const s = fr.strip;
  if (!s._tabs) {
    s._tabs = TABS.map((t) => {
      const label = tt(t.key, null, t.fb);
      const b = btn("cy-tab" + (t.gear ? " cy-tab-gear" : ""), null, () => N.nav.go(t.view, { fromStrip: true }), label);
      b.setAttribute("role", "tab");
      b.appendChild(txt("span", "cy-tab-ico", t.gear ? "⚙" : ""));
      b.appendChild(txt("span", "cy-tab-lbl", label));
      s.appendChild(b);
      return [t, b];
    });
  }
  const tab = (ADDRESSES[NAV.at.view] || {}).tab;
  for (const [t, b] of s._tabs) {
    b.className = "cy-tab" + (t.gear ? " cy-tab-gear" : "") + (t.view === tab ? " is-on" : "");
    b.setAttribute("aria-selected", t.view === tab ? "true" : "false");
    const label = tt(t.key, null, t.fb);                       // the words follow a language switch
    b.lastChild.textContent = label; b.title = label; b.setAttribute("aria-label", label);
  }
  s.hidden = !!recording;
}

export function render(el, data, ctx) {
  setT(ctx);
  injectStyles();
  el.className = "hb-cycling";
  const fr = frame(el);
  const d = data || {};
  N.last = { data: d, ctx };
  const nav = N.nav = makeNav(el, ctx);
  const ui = d.ui || {};
  if (ui.n !== N.seenN) {                        // a view pushed by the brain (or the first paint): one transition
    N.seenN = ui.n;
    const v = ui.view === "segment" && !ui.segment ? "segments" : ui.view || "menu";
    NAV.go(v, { ride: ui.ride, segment: ui.segment, part: ui.part }); N.local = {}; nav.local = N.local;
  }

  const running = d.status === "running" && d.current;
  // The sensor session belongs to this module (./js/ride.js `S`), never to a screen: no screen's mount or unmount
  // starts or stops it. A ride that is over (here or elsewhere) stops what this screen still read for it.
  if (!running) {
    if (S.session) stopSensors();
    if (S.ride != null || S.kept) forgetRide();
    if (NAV.at.view === "recording") NAV.reset(address("menu"));
  }
  const at = running ? address("recording") : NAV.at;
  strip(fr, running);
  const args = { d, ctx, nav, shown: "" };
  show(fr, running ? "recording" : keyOf(at), SCREENS[at.view] || SCREENS.menu, args);
  if (!running) enrich(d, ctx);
  reportShown(ctx, d, running ? "recording" : at.view === "ranking" ? "segment" : at.view, args.shown);
}

// ── The menu ─────────────────────────────────────────────────────────────────────────────────────────────────────

// The target zone, compact as in the source: the title and what it is worked out from on the left, the numbers on
// the right, the three presets under them.
function zonePanel(el, d, ctx) {
  const z = d.zone || {}, def = z.defaults || {};
  const p = txt("div", "cy-card cy-zone");
  const head = txt("div", "cy-zone-head");
  const left = txt("div");
  left.appendChild(txt("h3", "cy-h3", tt("zone_title", null, "Target heart-rate zone")));
  left.appendChild(txt("div", "cy-muted", tt("zone_sub", { age: z.age || 30, max: def.hr_max || dash }, "Age {age} · HR max {max} bpm")));
  head.appendChild(left);
  const vals = txt("div", "cy-zone-vals");
  const num = (val, label, key) => {
    const f = txt("label", "cy-zone-val");
    f.appendChild(txt("span", "cy-lbl", label));
    const i = document.createElement("input");
    i.type = "number"; i.inputMode = "numeric"; i.value = val != null ? String(val) : "";
    i.onchange = () => { const v = parseInt(i.value, 10); if (v) ctx.action("set_zone", { [key]: v }); };
    f.appendChild(i);
    return f;
  };
  vals.appendChild(num(z.min, tt("zone_min", null, "Min"), "min"));
  vals.appendChild(num(z.max, tt("zone_max", null, "Max"), "max"));
  vals.appendChild(num(z.age, tt("age", null, "Age"), "age"));
  head.appendChild(vals);
  p.appendChild(head);
  const pre = txt("div", "cy-presets");
  [["z2", tt("z2", null, "Z2 Endurance")], ["z3", tt("z3", null, "Z3 Tempo")], ["z4", tt("z4", null, "Z4 Threshold")]].forEach(([k, label]) => {
    const on = def[k] && def[k].min === z.min && def[k].max === z.max;
    pre.appendChild(btn("cy-pill" + (on ? " is-on" : ""), label, () => ctx.action("set_zone", { zone: k })));
  });
  p.appendChild(pre);
  el.appendChild(p);
}

const READY_CODES = {
  stable: (p) => tt("w_stable", p, "{temp}° stable ({hours}h)"), rain_now: () => tt("w_rain_now", null, "Raining now"),
  rain_likely: (p) => tt("w_rain_likely", p, "Rain {pct}% ({hours}h)"), heat: (p) => tt("w_heat", p, "Heat {temp}° within {hours}h"),
  heat_uv: (p) => tt("w_heat_uv", p, "Heat + UV {uv}"), rain_possible: (p) => tt("w_rain_possible", p, "Rain possible {pct}%"),
  warming: (p) => tt("w_warming", p, "{now}°→{max}° within {hours}h"), cold: (p) => tt("w_cold", p, "Cold {temp}°"),
  legs_loaded: (p) => tt("l_loaded", p, "Legs loaded ({hours}h)"), hard_ride: (p) => tt("l_hard", p, "Hard ride {hours}h ago"),
  back_to_back: () => tt("l_back_to_back", null, "Rides back to back"), recovered: () => tt("l_recovered", null, "Recovered"),
  no_data: () => tt("w_no_data", null, "No data"), no_place: () => tt("w_no_place", null, "No place yet"),
  model_unavailable: () => tt("not_yet", null, "Not available yet"),
};

function readyPanel(el, d, ctx) {
  const r = d.readiness;
  const fresh = r && r.computed_at && Date.now() - new Date(r.computed_at).getTime() < 30 * 60 * 1000;
  if (!fresh && !N.readyAsked) { N.readyAsked = true; Promise.resolve(ctx.action("readiness", {})).catch(() => {}); }
  const p = txt("div", "cy-card cy-ready");
  const h = txt("div", "cy-ready-head");
  h.appendChild(txt("strong", null, tt("ready_q", null, "Ready to ride?")));
  h.appendChild(btn("cy-link", "↻", async () => {
    let loc = {};
    try { const dev = await ctx.device(); const l = await dev.location({ precise: false }); if (l && !l.error) loc = { lat: l.lat, lng: l.lon }; } catch (_) {}
    ctx.action("readiness", { force: true, ...loc });
  }, tt("refresh", null, "Check again")));
  p.appendChild(h);
  if (!r) { p.appendChild(txt("div", "cy-note", tt("evaluating", null, "Checking…"))); el.appendChild(p); return; }
  const grid = txt("div", "cy-ready-grid");
  [["muscle", tt("legs", null, "Legs")], ["nutrition", tt("food", null, "Food")], ["weather", tt("weather", null, "Weather")]].forEach(([k, label]) => {
    const it = r[k] || { level: "gray", code: "no_data" };
    const c = txt("div", "cy-rd cy-rd-" + (it.level || "gray"));
    c.appendChild(light(it.level));
    const info = txt("div", "cy-rd-info");
    info.appendChild(txt("div", "cy-rd-title", label));
    const lbl = txt("div", "cy-rd-lbl", (READY_CODES[it.code] || (() => dash))(it.params || {}));
    lbl.title = lbl.textContent;
    info.appendChild(lbl);
    c.appendChild(info);
    grid.appendChild(c);
  });
  p.appendChild(grid);
  el.appendChild(p);
}

// The heart-rate source this phone uses, as a setting he can see: its name and «Change». A chest strap and a watch
// broadcasting its heart rate (a Garmin in «Broadcast Heart Rate») are the same Bluetooth service, so both are listed
// and he picks one; the phone app remembers it; the widget keeps the name it was given.
const STRAP_KEY = "hb-cycling-strap";
function strapName() { try { return localStorage.getItem(STRAP_KEY) || ""; } catch (_) { return ""; } }
function keepStrapName(n) { try { localStorage.setItem(STRAP_KEY, n); } catch (_) { /* storage blocked */ } }

async function pickStrap(ctx, box, repaint) {
  const dev = await ctx.device();
  if (!dev.heartRateStraps) return;
  box.textContent = "";
  box.appendChild(txt("div", "cy-note", tt("looking", null, "Looking for your strap… put it on and wake it.")));
  const r = await dev.heartRateStraps(8);
  box.textContent = "";
  if (r.error || !r.straps.length) { box.appendChild(txt("div", "cy-note", tt("no_strap", null, "No heart-rate strap found. Check it is on, or that your watch is broadcasting heart rate."))); return; }
  if (r.straps.length > 1) box.appendChild(txt("div", "cy-note", tt("strap_pick", null, "Several sources found: choose the one to use.")));
  for (const s of r.straps) {
    box.appendChild(btn("hb-btn hb-btn--secondary", s.name, async () => {
      await r.pick(s.id); keepStrapName(s.name); box.textContent = "";
      box.appendChild(txt("div", "cy-note", tt("strap_saved", { name: s.name }, "{name} will be used for your heart rate.")));
      setTimeout(repaint, 1500);
    }));
  }
}

// The strap as the source's banner at the foot of the menu: its name (or «none chosen») and what a tap does.
function strapPanel(el, ctx, repaint) {
  el.appendChild(txt("h3", "cy-h3", tt("strap", null, "Heart-rate strap")));
  let ready = false;
  const banner = btn("cy-strap", null, () => { if (ready) pickStrap(ctx, box, repaint); });
  banner.appendChild(txt("span", "cy-strap-dot"));
  const text = txt("span", "cy-strap-txt");
  const name = txt("strong", null, tt("strap_none", null, "No heart-rate strap chosen")), sub = txt("span", "cy-muted", "");
  text.appendChild(name); text.appendChild(sub);
  banner.appendChild(text);
  banner.disabled = true;
  el.appendChild(banner);
  const box = txt("div", "cy-chips");
  el.appendChild(box);
  Promise.resolve(ctx.device()).then((dev) => dev.details()).then((i) => {
    const hr = i && i.sensors && i.sensors.heart_rate;
    if (!(hr && hr.available)) { sub.textContent = tt("strap_phone", null, "The strap connects through the phone app."); return; }
    const saved = hr.saved_strap ? (strapName() || tt("strap_saved_unnamed", null, "a saved strap")) : "";
    if (saved) { banner.classList.add("is-on"); name.textContent = tt("strap_is", { name: saved }, "Heart rate from {name}"); }
    sub.textContent = saved ? tt("strap_change", null, "Change") : tt("connect_strap", null, "Choose strap");
    banner.disabled = false; ready = true;
  }).catch(() => {});
}

function rideRow(r, ctx, nav) {
  const row = txt("div", "cy-card cy-hrow");
  const open = btn("cy-rowbtn", null, () => nav.go("ride", { ride: r.id }));
  const top = txt("div", "cy-row-top");
  top.appendChild(txt("strong", null, r.name || date(r.started_at, { weekday: "short", day: "numeric", month: "short" })));
  if (r.locality) top.appendChild(txt("span", "cy-muted", "· " + r.locality));
  if (r.status === "active") top.appendChild(txt("span", "cy-hist-on", tt("active", null, "active")));
  open.appendChild(top);
  const bits = [fmtKm(r.distance_km || 0) + " km", fmtSec(r.duration_sec || 0)];
  if (r.avg_speed_kmh) bits.push(Number(r.avg_speed_kmh).toFixed(1) + " km/h");
  open.appendChild(txt("div", "cy-row-sub", bits.join(" · ")));
  row.appendChild(open);
  if (r.status !== "active") row.appendChild(confirmBtn("cy-link cy-danger", "🗑", () => ctx.action("delete_ride", { ride: String(r.id) }), tt("delete_ride", null, "Delete ride")));
  return row;
}

function renderMenu(el, d, ctx, nav) {
  zonePanel(el, d, ctx);
  const start = btn("cy-cta", tt("start", null, "▶ START RIDE"), async () => {
    // Pre-flight, as the source did: without GPS a ride is useless, so a real fix is asked for first — a refused
    // permission and no signal are each said, instead of starting a ride that records nothing.
    N.local.gps = null;
    try {
      const dev = await ctx.device(); const info = await dev.details();
      if (!(info && info.sensors && info.sensors.location && info.sensors.location.available)) { N.local.gps = "none"; nav.repaint(); return; }
      N.local.gps = "probing"; nav.repaint();
      const fix = await dev.location({ precise: true, timeout: 10000 });
      if (fix && fix.error) { N.local.gps = fix.error === "denied" ? "denied" : "nosignal"; nav.repaint(); return; }
      N.local.gps = null;
    } catch (_) { N.local.gps = null; }
    S.tapped = true; ctx.action("start", {});
  });
  el.appendChild(start);
  // The bike this ride will be on: the one in use, changed here or by voice («today I'm on the electric»).
  const bk = txt("div", "cy-bikerow");
  bk.setAttribute("data-strip", "1");
  bk.appendChild(txt("span", "cy-muted", tt("riding_on", null, "Bike")));
  bk.appendChild(bikePicker(d, ctx, { current: d.bike ? d.bike.id : null }));
  bk.appendChild(btn("cy-link cy-sm cy-acc", tt("bikes", null, "Bikes"), () => nav.go("bikes")));
  el.appendChild(bk);
  const gps = { none: tt("no_gps_here", null, "This screen has no GPS: start the ride from the phone."),
    probing: tt("gps_probing", null, "Looking for the GPS signal…"),
    denied: tt("gps_denied", null, "Location is not allowed: turn it on for Zaelar in the phone's settings. Without GPS the ride cannot be recorded."),
    nosignal: tt("gps_nosignal", null, "No GPS signal. Go somewhere open and try again.") }[N.local.gps];
  if (gps) el.appendChild(txt("div", "cy-note" + (N.local.gps === "probing" ? "" : " cy-warn"), gps));
  readyPanel(el, d, ctx);

  const cols = txt("div", "cy-cols");
  const rides = txt("section", "cy-col");
  const rh = txt("div", "cy-col-head");
  rh.appendChild(txt("h3", "cy-h3", tt("rides", null, "Rides")));
  if ((d.rides || []).length > 6) rh.appendChild(btn("cy-link cy-sm", tt("see_all", null, "See all →"), () => nav.go("history")));
  rides.appendChild(rh);
  for (const r of (d.rides || []).slice(0, 6)) rides.appendChild(rideRow(r, ctx, nav));
  if (!(d.rides || []).length) rides.appendChild(txt("div", "cy-card cy-muted", tt("no_rides", null, "No rides yet. Press Start ride.")));
  cols.appendChild(rides);

  const segs = txt("section", "cy-col");
  const sh = txt("div", "cy-col-head");
  sh.appendChild(txt("h3", "cy-h3", tt("segments", null, "Segments")));
  sh.appendChild(btn("cy-link cy-sm cy-acc", tt("create", null, "+ Create"), () => { N.local.redoSeg = null; nav.go("segments"); }));
  segs.appendChild(sh);
  const scv = (n, u) => { const c = txt("div", "cy-scv"); c.appendChild(txt("span", "cy-scv-n", n)); c.appendChild(txt("span", "cy-scv-u", u)); return c; };
  for (const s of d.segments || []) {
    const c = btn("cy-segcard", null, () => nav.go("segment", { segment: s.id }));
    c.appendChild(txt("div", "cy-segcard-t", s.name || tt("segment", null, "Segment")));
    const v = txt("div", "cy-segcard-v");
    v.appendChild(scv(((s.distance_m || 0) / 1000).toFixed(2), tt("km", null, "km")));
    v.appendChild(scv(s.pr_time_sec ? fmtSec(s.pr_time_sec) : dash, tt("pr", null, "PR")));
    v.appendChild(scv(String(s.attempts || 0), tt("attempts", null, "attempts")));
    c.appendChild(v);
    segs.appendChild(c);
  }
  if (!(d.segments || []).length) segs.appendChild(txt("div", "cy-card cy-muted", tt("no_segments", null, "No segments yet: create one from a ride.")));
  cols.appendChild(segs);
  el.appendChild(cols);

  strapPanel(el, ctx, nav.repaint);
}

// The town each ride started in and the temperature it was ridden in, filled one ride at a time.
function enrich(d, ctx) {
  if (N.enriching || N.enrichCount >= 12) return;
  const r = (d.rides || []).find((x) => x.start_lat != null && x.status === "done" &&
    ((!x.locality && !x.locality_tried) || (x.weather_temp_c == null && !x.temp_tried)));
  if (!r) return;
  N.enriching = true; N.enrichCount++;
  Promise.resolve(ctx.action("enrich", { ride: String(r.id), lang: (ctx && ctx.lang) || "en" })).catch(() => {})
    .finally(() => { N.enriching = false; });
}

// V2-884 — what the card SHOWS, said through the host's one door after every paint: whether a ride runs and where it
// is recorded, which screen is open and the ride or segment on it.
function reportShown(ctx, d, view, shown) {
  if (!ctx || typeof ctx.state !== "function") return;
  const cur = d.status === "running" ? d.current : null;
  const phase = !cur ? "idle" : Date.now() < cur.countdown_until_ms ? "countdown" : cur.paused ? "paused" : "running";
  const views = ["menu", "history", "ride", "segments", "segment", "editor", "recording", "bikes"];
  try { Promise.resolve(ctx.state({ phase, recorder: recorderOf(cur), screen: views.includes(view) ? view : "menu",
    shown: String(shown || "").slice(0, 40) }, { applied: true, of: d })).catch(() => {}); } catch (_) {}
}
