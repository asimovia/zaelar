// Cycling — the home («Ride»), the first screen written mount-once on the kit (./kit.js): its nodes are built ONCE
// and every data push patches their text, classes and visibility. In order: Start with the three chips under it
// (bike, heart-rate source, GPS — each opens a sheet), the target zone in one line (its sheet holds the numbers),
// «Ready to ride?» (a light with no data is hidden), this week (totals(period) of data.py), the last ride and the
// segments he rides most. With no ride yet: one sentence and Start, nothing else.

import { tt, txt, btn, dash, fmtSec, fmtKm, fmtDelta, date, light, lang } from "./util.js";
import { S } from "./ride.js";
import { bikePicker, kindMark } from "./bikes.js";
import { openSheet, patchSheet } from "./sheet.js";

const H = { readyAsked: false, gps: null, dev: null, devAsked: false, d: {} };   // d: the last data the home painted

const READY = {
  stable: (p) => tt("w_stable", p, "{temp}° stable ({hours}h)"), rain_now: () => tt("w_rain_now", null, "Raining now"),
  rain_likely: (p) => tt("w_rain_likely", p, "Rain {pct}% ({hours}h)"), heat: (p) => tt("w_heat", p, "Heat {temp}° within {hours}h"),
  heat_uv: (p) => tt("w_heat_uv", p, "Heat + UV {uv}"), rain_possible: (p) => tt("w_rain_possible", p, "Rain possible {pct}%"),
  warming: (p) => tt("w_warming", p, "{now}°→{max}° within {hours}h"), cold: (p) => tt("w_cold", p, "Cold {temp}°"),
  legs_loaded: (p) => tt("l_loaded", p, "Legs loaded ({hours}h)"), hard_ride: (p) => tt("l_hard", p, "Hard ride {hours}h ago"),
  back_to_back: () => tt("l_back_to_back", null, "Rides back to back"), recovered: () => tt("l_recovered", null, "Recovered"),
};
const LIGHTS = [["muscle", "legs", "Legs"], ["nutrition", "food", "Food"], ["weather", "weather", "Weather"]];

// The heart-rate source this phone uses: the phone app remembers the strap, the widget the name it was given.
const STRAP_KEY = "hb-cycling-strap";
const strapName = () => { try { return localStorage.getItem(STRAP_KEY) || ""; } catch (_) { return ""; } };
const keepStrapName = (n) => { try { localStorage.setItem(STRAP_KEY, n); } catch (_) { /* storage blocked */ } };

// The zone he trains in, said as one line: the preset it is («Z2») or «Zone», and its bpm.
function zoneLine(z) {
  const def = z.defaults || {};
  const k = ["z1", "z2", "z3", "z4", "z5"].find((x) => def[x] && def[x].min === z.min && def[x].max === z.max);
  const name = k ? k.toUpperCase() : tt("zone_word", null, "Zone");
  return z.min && z.max ? name + " · " + z.min + "–" + z.max + " " + tt("bpm", null, "bpm") : tt("zone_unset", null, "No zone set");
}

const sec = (box, cls, title) => {
  const s = txt("section", "cy-hsec " + cls);
  const head = txt("div", "cy-hsec-head"); head.setAttribute("data-strip", "1");
  head.appendChild(txt("h3", "cy-h3 cy-flush", title));
  s.appendChild(head); box.appendChild(s);
  return { s, head };
};
const chip = (cls, onclick) => {
  const c = btn("cy-chip " + cls, null, onclick);
  c.appendChild(txt("span", "cy-chip-k")); c.appendChild(txt("span", "cy-chip-v"));
  return c;
};
const setChip = (c, k, v, on) => { c.firstChild.textContent = k; c.lastChild.textContent = v; c.className = c.className.replace(/ is-(on|off)/g, "") + (on ? " is-on" : on === false ? " is-off" : ""); };

function mount(box, a) {
  const { nav, ctx } = a;
  const root = () => box.closest ? box.closest(".hb-cycling") || box : box;
  const h = box._h = {};
  h.toast = txt("div", "cy-toast"); h.toast.setAttribute("role", "status"); box.appendChild(h.toast);
  h.empty = txt("div", "cy-card cy-empty", tt("empty_home", null, "No rides yet. Start one and it will appear here."));
  box.appendChild(h.empty);
  h.start = btn("cy-cta cy-start", tt("start", null, "▶ START RIDE"), () => startRide(a.ctx, nav));
  box.appendChild(h.start);
  h.gps = txt("div", "cy-note"); box.appendChild(h.gps);

  h.chips = txt("div", "cy-hchips");
  h.bike = chip("cy-chip-bike", () => bikeSheet(root(), ctx, nav));
  h.hr = chip("cy-chip-hr", () => strapSheet(root(), ctx, nav));
  h.gpsChip = chip("cy-chip-gps", () => gpsSheet(root(), ctx, nav));
  [h.bike, h.hr, h.gpsChip].forEach((c) => h.chips.appendChild(c));
  box.appendChild(h.chips);

  h.zone = btn("cy-zline", null, () => zoneSheet(root(), ctx));
  h.zone.appendChild(txt("span", "cy-lbl", tt("zone_title", null, "Target heart-rate zone")));
  h.zoneV = txt("span", "cy-zline-v"); h.zone.appendChild(h.zoneV);
  h.zone.appendChild(txt("span", "cy-muted", "›"));
  box.appendChild(h.zone);

  const rd = sec(box, "cy-hready", tt("ready_q", null, "Ready to ride?"));
  h.ready = rd.s;
  rd.head.appendChild(btn("cy-link cy-sm", "↻", () => refreshReady(ctx), tt("refresh", null, "Check again")));
  h.readyNote = txt("div", "cy-note cy-left"); rd.s.appendChild(h.readyNote);
  const lights = txt("div", "cy-lights"); rd.s.appendChild(lights);
  h.lights = LIGHTS.map(([k, key, fb]) => {
    const c = txt("div", "cy-lt"); c.appendChild(light("gray"));
    const t = txt("div", "cy-lt-t"); t.appendChild(txt("span", "cy-lbl", tt(key, null, fb))); t.appendChild(txt("span", "cy-lt-v"));
    c.appendChild(t); lights.appendChild(c);
    return [k, c];
  });

  const wk = sec(box, "cy-week", tt("this_week", null, "This week"));
  h.week = wk.s;
  const figs = txt("div", "cy-wfigs"); wk.s.appendChild(figs);
  h.wfig = [["w_km", "km"], ["w_time", "time"], ["w_climb", "climb m"], ["w_rides", "rides"]].map(([key, fb]) => {
    const f = txt("div", "cy-wfig"); f.appendChild(txt("span", "cy-wfig-n")); f.appendChild(txt("span", "cy-lbl", tt(key, null, fb)));
    figs.appendChild(f); return f.firstChild;
  });
  h.bars = txt("div", "cy-bars"); h.bars.setAttribute("aria-hidden", "true"); wk.s.appendChild(h.bars);
  h.bar = Array.from({ length: 7 }, (_, i) => {
    const c = txt("div", "cy-bar"); const f = txt("i", "cy-bar-f"); c.appendChild(f);
    c.appendChild(txt("span", "cy-bar-d", new Date(2024, 0, 1 + i).toLocaleDateString(lang(), { weekday: "narrow" })));
    h.bars.appendChild(c); return f;
  });
  h.delta = txt("div", "cy-muted cy-wdelta"); wk.s.appendChild(h.delta);

  const lr = sec(box, "cy-last", tt("last_ride", null, "Last ride"));
  h.last = lr.s;
  lr.head.appendChild(btn("cy-link cy-sm cy-acc", tt("all_rides", null, "All rides →"), () => nav.go("history")));
  h.lastRow = btn("cy-rowbtn cy-card cy-hrow", null, () => { if (h.lastId != null) nav.go("ride", { ride: h.lastId }); });
  h.lastT = txt("strong"); h.lastS = txt("div", "cy-row-sub");
  const lt = txt("div"); lt.appendChild(h.lastT); lt.appendChild(h.lastS); h.lastRow.appendChild(lt);
  lr.s.appendChild(h.lastRow);

  const sg = sec(box, "cy-hsegs", tt("your_segments", null, "Your segments"));
  h.segs = sg.s;
  sg.head.appendChild(btn("cy-link cy-sm cy-acc", tt("all_segments", null, "All segments →"), () => nav.go("segments")));
  h.segRows = [0, 1, 2].map(() => {
    const r = btn("cy-rowbtn cy-card cy-hrow cy-hseg", null, () => { if (r._id != null) nav.go("segment", { segment: r._id }); });
    r.appendChild(txt("strong", "cy-hseg-n")); r.appendChild(txt("span", "cy-hseg-pr")); r.appendChild(txt("span", "cy-hseg-d"));
    sg.s.appendChild(r); return r;
  });
  h.segEmpty = txt("div", "cy-card cy-muted", tt("no_segments", null, "No segments yet: create one from a ride.")); sg.s.appendChild(h.segEmpty);
  update(box, a);
}

function update(box, a) {
  const h = box._h, d = a.d || {}; H.d = d;
  const rides = d.rides || [], none = !rides.length;
  const toast = S.notice && S.notice.until > Date.now() ? S.notice.text : (S.notice = null, "");
  h.toast.textContent = toast; h.toast.hidden = !toast;
  h.empty.hidden = !none;
  for (const n of [h.zone, h.ready, h.week, h.last, h.segs]) n.hidden = none;   // the chips are Start's status: always
  const gpsNote = { none: tt("no_gps_here", null, "This screen has no GPS: start the ride from the phone."),
    probing: tt("gps_probing", null, "Looking for the GPS signal…"),
    denied: tt("gps_denied", null, "Location is not allowed: turn it on for Zaelar in the phone's settings. Without GPS the ride cannot be recorded."),
    nosignal: tt("gps_nosignal", null, "No GPS signal. Go somewhere open and try again.") }[H.gps] || "";
  h.gps.textContent = gpsNote; h.gps.hidden = !gpsNote; h.gps.className = "cy-note" + (H.gps && H.gps !== "probing" ? " cy-warn" : "");
  a.shown = "";
  device(a.ctx, a.nav);
  const b = d.bike;
  setChip(h.bike, tt("riding_on", null, "Bike"), b ? (kindMark(b.kind) ? kindMark(b.kind) + " " : "") + b.name : tt("kind_none", null, "Unassigned"), b ? true : null);
  const hr = H.dev && H.dev.sensors && H.dev.sensors.heart_rate;
  const strap = hr && hr.available ? (hr.saved_strap ? strapName() || tt("strap_saved_unnamed", null, "a saved strap") : "") : "";
  setChip(h.hr, "♥", strap || tt("hr_none", null, "no heart-rate strap"), strap ? true : false);
  const loc = H.dev && H.dev.sensors && H.dev.sensors.location;
  const g = H.gps === "probing" ? [tt("gps_searching", null, "searching"), null] : H.gps || (H.dev && !(loc && loc.available))
    ? [tt("gps_off", null, "off"), false] : H.dev ? [tt("gps_ok", null, "ready"), true] : [dash, null];
  setChip(h.gpsChip, tt("gps", null, "GPS"), g[0], g[1]);
  h.zoneV.textContent = zoneLine(d.zone || {});
  ready(h, d, a.ctx);
  week(h, d.week);
  const last = rides.find((r) => r.status !== "active");
  h.last.hidden = none || !last;
  if (last) {
    h.lastId = last.id;
    h.lastT.textContent = (last.name || date(last.started_at, { weekday: "short", day: "numeric", month: "short" })) +
      (last.name ? " · " + date(last.started_at, { day: "numeric", month: "short" }) : "");
    h.lastS.textContent = [fmtKm(last.distance_km) + " km", fmtSec(last.duration_sec),
      (last.avg_speed_kmh ? Number(last.avg_speed_kmh).toFixed(1) : dash) + " km/h"].join(" · ");
  }
  const top = [...(d.segments || [])].sort((x, y) => (y.attempts || 0) - (x.attempts || 0)).slice(0, 3);
  h.segRows.forEach((r, i) => {
    const s = top[i]; r.hidden = !s; r._id = s ? s.id : null;
    if (!s) return;
    r.children[0].textContent = s.name || tt("segment", null, "Segment");
    const c = s.compared || {};                       // his PR and latest time as he is compared now (bikes.compared)
    r.children[1].textContent = tt("pr_short", { t: c.pr_time_sec ? fmtSec(c.pr_time_sec) : dash }, "PR {t}");
    const dl = c.last_time_sec != null && c.pr_time_sec ? c.last_time_sec - c.pr_time_sec : null;
    r.children[2].textContent = dl == null ? "" : dl <= 0 ? tt("pr_badge", null, "🏆 PR") : "+" + fmtDelta(dl);
    r.children[2].className = "cy-hseg-d" + (dl != null && dl <= 0 ? " is-pr" : "");
  });
  h.segEmpty.hidden = top.length > 0;
  patchSheet(d);
}

function ready(h, d, ctx) {
  const r = d.readiness;
  const fresh = r && r.computed_at && Date.now() - new Date(r.computed_at).getTime() < 30 * 60 * 1000;
  if (!fresh && !H.readyAsked) { H.readyAsked = true; Promise.resolve(ctx.action("readiness", {})).catch(() => {}); }
  let shown = 0;
  for (const [k, c] of h.lights) {
    const it = r && r[k], say = it && READY[it.code];
    c.hidden = !say;                                  // a light with no data is hidden, not grey
    if (!say) continue;
    shown++;
    c.className = "cy-lt cy-lt-" + (it.level || "gray");
    c.replaceChild(light(it.level), c.firstChild);
    c.lastChild.lastChild.textContent = say(it.params || {});
  }
  h.readyNote.textContent = !r ? tt("evaluating", null, "Checking…") : shown ? "" : tt("w_no_data", null, "No data");
  h.readyNote.hidden = !h.readyNote.textContent;
}

function week(h, w) {
  w = w || { km: 0, time_sec: 0, climb_m: 0, rides: 0, days: [], previous: {} };
  const t = Math.round((w.time_sec || 0) / 60), hm = Math.floor(t / 60) ? Math.floor(t / 60) + "h " + String(t % 60).padStart(2, "0") + "m" : t + "m";
  const vals = [fmtKm(w.km).replace(/\.?0+$/, "") || "0", hm, String(w.climb_m || 0), String(w.rides || 0)];
  h.wfig.forEach((n, i) => { n.textContent = vals[i]; });
  const days = w.days || [], top = Math.max(1, ...days);
  h.bar.forEach((f, i) => { const km = days[i] || 0; f.style.height = (km ? Math.max(6, Math.round((km / top) * 100)) : 0) + "%"; f.title = fmtKm(km) + " km"; });
  const p = w.previous || {}, diff = (w.km || 0) - (p.km || 0);
  h.delta.textContent = !(w.km || p.km) ? "" : tt("vs_last_week", { d: (diff >= 0 ? "+" : "−") + fmtKm(Math.abs(diff)) }, "{d} km vs last week");
  h.delta.hidden = !h.delta.textContent;
}

// What the phone has (GPS, a saved strap), asked once; the chips say it when it answers.
function device(ctx, nav) {
  if (H.devAsked) return;
  H.devAsked = true;
  Promise.resolve(ctx.device()).then((dev) => dev.details()).then((i) => { H.dev = i || {}; nav.repaint(); }).catch(() => {});
}

// Pre-flight, as the source did: without GPS a ride is useless, so a real fix is asked for first — a refused
// permission and no signal are each said, instead of starting a ride that records nothing.
async function startRide(ctx, nav) {
  H.gps = null;
  try {
    const dev = await ctx.device(); const info = await dev.details();
    if (!(info && info.sensors && info.sensors.location && info.sensors.location.available)) { H.gps = "none"; nav.repaint(); return; }
    H.gps = "probing"; nav.repaint();
    const fix = await dev.location({ precise: true, timeout: 10000 });
    if (fix && fix.error) { H.gps = fix.error === "denied" ? "denied" : "nosignal"; nav.repaint(); return; }
    H.gps = null;
  } catch (_) { H.gps = null; }
  S.tapped = true; ctx.action("start", {});
}

async function refreshReady(ctx) {
  let loc = {};
  try { const dev = await ctx.device(); const l = await dev.location({ precise: false }); if (l && !l.error) loc = { lat: l.lat, lng: l.lon }; } catch (_) {}
  ctx.action("readiness", { force: true, ...loc });
}

// ── The sheets ──────────────────────────────────────────────────────────────────────────────────────────────────

// The zone: the numbers and the three presets. The age shown is the one the zones were worked out from, as the
// engine says it (zone.defaults.age): one number, wherever the card shows his age.
function zoneSheet(root, ctx) {
  openSheet(root, tt("zone_title", null, "Target heart-rate zone"), (body) => {
    const sub = txt("div", "cy-muted"); body.appendChild(sub);
    const vals = txt("div", "cy-zone-vals");
    const num = (label, key) => {
      const f = txt("label", "cy-zone-val"); f.appendChild(txt("span", "cy-lbl", label));
      const i = document.createElement("input"); i.type = "number"; i.inputMode = "numeric";
      i.onchange = () => { const v = parseInt(i.value, 10); if (v) ctx.action("set_zone", { [key]: v }); };
      f.appendChild(i); vals.appendChild(f); return i;
    };
    const min = num(tt("zone_min", null, "Min"), "min"), max = num(tt("zone_max", null, "Max"), "max"), age = num(tt("age", null, "Age"), "age");
    body.appendChild(vals);
    const pre = txt("div", "cy-presets"); body.appendChild(pre);
    const pills = [["z2", "Z2 Endurance"], ["z3", "Z3 Tempo"], ["z4", "Z4 Threshold"]].map(([k, fb]) => {
      const p = btn("cy-pill", tt(k, null, fb), () => ctx.action("set_zone", { zone: k })); pre.appendChild(p); return [k, p];
    });
    const patch = (d) => {
      const z = d.zone || {}, def = z.defaults || {};
      sub.textContent = tt("zone_sub", { age: def.age || dash, max: def.hr_max || dash }, "Age {age} · HR max {max} bpm");
      for (const [i, v] of [[min, z.min], [max, z.max], [age, def.age]]) if (document.activeElement !== i) i.value = v != null ? String(v) : "";
      for (const [k, p] of pills) p.className = "cy-pill" + (def[k] && def[k].min === z.min && def[k].max === z.max ? " is-on" : "");
    };
    patch(H.d);
    return patch;
  });
}

function bikeSheet(root, ctx, nav) {
  openSheet(root, tt("riding_on", null, "Bike"), (body, close) => {
    const row = txt("div", "cy-bikerow"); row.setAttribute("data-strip", "1"); body.appendChild(row);
    const patch = (d) => { row.textContent = ""; row.appendChild(bikePicker(d, ctx, { current: d.bike ? d.bike.id : null })); };
    patch(H.d);
    body.appendChild(btn("cy-btn2", tt("bikes", null, "Bikes"), () => { close(); nav.go("bikes"); }));
    return patch;
  });
}

function strapSheet(root, ctx, nav) {
  openSheet(root, tt("strap", null, "Heart-rate strap"), (body) => {
    const hr = H.dev && H.dev.sensors && H.dev.sensors.heart_rate;
    const box = txt("div", "cy-chips");
    if (!(hr && hr.available)) { body.appendChild(txt("div", "cy-note cy-left", tt("strap_phone", null, "The strap connects through the phone app."))); return; }
    const saved = hr.saved_strap ? strapName() || tt("strap_saved_unnamed", null, "a saved strap") : "";
    body.appendChild(txt("div", "cy-note cy-left", saved ? tt("strap_is", { name: saved }, "Heart rate from {name}") : tt("strap_none", null, "No heart-rate strap chosen")));
    body.appendChild(btn("cy-btn2", saved ? tt("strap_change", null, "Change") : tt("connect_strap", null, "Choose strap"), () => pickStrap(ctx, box, nav)));
    body.appendChild(box);
  });
}

async function pickStrap(ctx, box, nav) {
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
      H.devAsked = false; nav.repaint();
    }));
  }
}

function gpsSheet(root, ctx, nav) {
  openSheet(root, tt("gps", null, "GPS"), (body) => {
    const loc = H.dev && H.dev.sensors && H.dev.sensors.location;
    body.appendChild(txt("div", "cy-note cy-left", !(loc && loc.available) ? tt("no_gps_here", null, "This screen has no GPS: start the ride from the phone.")
      : H.gps === "denied" ? tt("gps_denied", null, "Location is not allowed.") : H.gps === "nosignal" ? tt("gps_nosignal", null, "No GPS signal.")
        : tt("gps_ready", null, "The GPS answers. Start checks for a real fix before the ride begins.")));
  });
}

export const HOME = { mount, update, unmount: (box) => { box._h = null; } };
