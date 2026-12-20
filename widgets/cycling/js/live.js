// Cycling — the live ride: ONE screen on the kit (`recording`) with three pages, its `part`: data · map · ghost.
// Mounted once. A data push (every 5-s batch) and the 1-s tick patch text, classes and positions: the map's tiles, its
// drawing and every figure stay the same nodes. The page changes by the strip of pages (`pageStrip`, in the card's
// frame, outside the scroller) or the address — never by a swipe: one finger sideways is the deck's page turn.
// The sensor session is the module's (ride.js `S`): nothing here starts or stops it on mount or unmount. The countdown
// and the end question cover the whole screen; Stop is held for a second, so a stray touch never ends a ride.
// No bar and no title of its own (§12.1): the strip names the page, the state line says the state.
// It does not scroll (§12.7): the card's frame is rows — page strip · state line (when there is one) · the page, which
// takes what is left · the controls, a row of the FRAME outside the scroller. Every figure is a number (§12.6): 0
// before the start and standing still; with no strap the heart card is not shown; lost GPS is said on the state line.

import { tt, txt, btn, fmtSec, fmtKm, fig, icon } from "./util.js";
import { tileMap, project } from "./map.js";
import * as G from "./ghost.js";
import { tabs } from "./kit.js";
import { S, finishRide, recorderOf, eventText, savedNotice } from "./ride.js";
import { segBar, patchBar, outsideLine } from "./segbar.js";

export const PAGES = [
  ["data", "name_data", "Riding", [["p", "M12 2a10 10 0 0 0-10 10c0 2.4.85 4.6 2.27 6.32"], ["p", "M21.73 18.32A10 10 0 0 0 12 2"], ["p", "M12 12l4-3"], ["c", 12, 12, 1.5, true]]],
  ["map", "name_map", "Map", [["p", "M9 4l-5 2v14l5-2 6 2 5-2V4l-5 2-6-2z"], ["p", "M9 4v14M15 6v14"]]],
  ["ghost", "name_ghost", "Ghost", [["p", "M12 2a8 8 0 0 0-8 8v11l3-2 3 2 2-2 3 2 2-2 3 2V10a8 8 0 0 0-8-8z"], ["c", 9.5, 11, 1, true], ["c", 14.5, 11, 1, true]]],
];
// Home leads the strip: a ride always has a touch exit (the ride goes on recording; the pill on every other screen
// brings him back to the page he left). It is a BUTTON that leaves, never a tab of the live screen, and it wears the
// widget's own icon (the bike), not a house: the host's bar has the house, for the system. Its icon alone, its name
// the button's accessible label (four labels do not fit 375 px in Spanish).
// The widget's own icon (icon.svg): its wheels and frame, at 24 px.
const BIKE = [["c", 7, 15, 3.8], ["c", 17, 15, 3.8], ["p", "M7 15l3-5.5h5L17 15M10 9.5l2.5 5.5H7M15 9.5L12.5 15M8.5 7.5H11"]];
export const pageOf = (part) => (PAGES.some(([k]) => k === part) ? part : "data");
const ZOOMS = [["far", 13, "zoom_far", "Far"], ["mid", 15, "zoom_mid", "Mid"], ["near", 18, "zoom_near", "Near"]];
const HOLD_MS = 1000, RESULT_MS = 15000;

// The strip of pages, built once in the card's frame (beside the section strip, outside the scroller); shown on the
// live ride only. The Ghost tab says when a segment is near or entered, whichever page he is on.
export function pageStrip(fr, on, part, go, cur) {
  if (!fr.pages) {
    fr.pages = txt("div", "cy-pages"); fr.pages.setAttribute("data-strip", "1");
    fr.home = btn("cy-page cy-page-home", null, () => fr.pages._go("menu")); fr.home.appendChild(txt("span", "cy-page-ico"));
    fr.home.firstChild.appendChild(icon(BIKE)); fr.pages.appendChild(fr.home);
    fr.tabs = txt("div", "cy-page-tabs"); fr.pages.appendChild(fr.tabs);
    fr.main.insertBefore(fr.pages, fr.body);
  }
  fr.pages.hidden = !on; fr.pages._go = go;
  const home = tt("name_menu", null, "Home"); fr.home.title = home; fr.home.setAttribute("aria-label", home);
  const g = (cur && cur.ghost) || {}, page = pageOf(part);
  tabs(fr.tabs, PAGES.map(([k, key, fb, shape]) => ({ id: k, base: "cy-page", ico: () => icon(shape), label: tt(key, null, fb),
    flag: k !== "ghost" || page === "ghost" ? "" : (g.inside || []).length ? "is-blink"
      : g.approach ? "is-approach" : "" })), page, go);
}

const elapsedNow = (h) => { const c = h.a.d.current || {}; return c.paused || Date.now() < c.countdown_until_ms ? c.elapsed_s || 0
  : (c.elapsed_s || 0) + Math.max(0, Math.floor((Date.now() - h.at) / 1000)); };
const show = (n, on) => { n.hidden = !on; };
const dim = (n, on) => { n.className = n.className.split(" ").filter((c) => c && c !== "is-dim").concat(on ? ["is-dim"] : []).join(" "); };
// How old the last fix is NOW (the push says it, the clock runs on): past the recorder's limit the speed is not «now»:
// it shows 0 dimmed, and the state line says why.
const fixAge = (h, cur) => cur.fix_age_s == null ? null : cur.fix_age_s + Math.max(0, (Date.now() - h.at) / 1000);
const fresh = (h, cur) => !!cur.has_location && (fixAge(h, cur) ?? 0) <= (cur.stale_after_s ?? Infinity);   // the recorder's numbers
// Silence after a fix that was already about nothing is standing (the phone sends no position while it does not move):
// 0, undimmed, no line. Silence after a moving fix is lost GPS. The recorder says which (`still`).
// The heart card's three states: bpm arriving → the number; a strap chosen (or one that sent) and silent → «Looking
// for <name>»; none chosen → no card.
const heartShown = (cur) => cur.heart_rate != null || !!cur.strap || !!cur.has_heart_rate;
const standing = (h, cur) => !fresh(h, cur) && !!cur.has_location && !!cur.still;
const idleNow = (h, cur) => (cur.idle_s || 0) + Math.max(0, (Date.now() - h.at) / 1000);
const clockAt = (ms, lang) => new Date(ms).toLocaleTimeString(lang || undefined, { hour: "2-digit", minute: "2-digit" });

// The ONE state line, where the segment bar goes: what a figure cannot say. On the screen that records it, lost GPS
// («No GPS», warning colour). On any other screen (a viewer, its controls the normal ones): «No data since 17:42» once
// nothing has come for longer than a fix is «now», else where it is recorded. Nothing when there is nothing to say.
function stateLine(h, cur, now) {
  if (now < cur.countdown_until_ms) return null;
  const rec = recorderOf(cur);
  if (rec === "here") return fresh(h, cur) || standing(h, cur) ? null : { text: tt("no_gps", null, "No GPS"), warn: true };
  if (S.error && rec === "none") return { text: tt("no_sensors", { why: S.error }, "This screen cannot read the GPS ({why})."), warn: true };
  if (idleNow(h, cur) > (cur.stale_after_s ?? Infinity))
    return { text: tt("no_data_since", { t: clockAt(cur.last_sample_ms || cur.started_ms, h.a.ctx && h.a.ctx.lang) }, "No data since {t}"), warn: true };
  return { text: rec === "elsewhere" ? tt("elsewhere", null, "Recording on your other screen.") : tt("waiting", null, "Waiting for the screen that records it."), warn: false };
}

function mount(box, a) {
  const h = box._h = { a, box, at: Date.now(), ovKey: null, result: null };
  h.toast = txt("div", "cy-toast"); h.toast.setAttribute("role", "status"); box.appendChild(h.toast);
  h.pages = { data: dataPage(h), map: mapPage(h), ghost: ghostPage(h) };
  for (const p of Object.values(h.pages)) box.appendChild(p);
  h.ov = txt("div", "cy-overlay"); box.appendChild(h.ov);
  // The state line and the controls are rows of the card's FRAME, around the body: the body holds the page only, at
  // its height (`.cy-live` is 100% of it), so there is nothing to scroll.
  h.body = box.parentNode; h.frame = h.body && h.body.parentNode;   // the body's column (`.cy-main`)
  h.state = txt("div", "cy-state"); h.state.setAttribute("role", "status"); h.acts = controls(h);
  h.segbar = segBar(h, () => h.a.nav && h.a.nav.go("recording", { part: "ghost", replace: true }));
  if (h.frame) { h.frame.insertBefore(h.state, h.body); h.frame.insertBefore(h.segbar, h.body); h.frame.appendChild(h.acts); }
  else { box.insertBefore(h.segbar, box.firstChild); box.insertBefore(h.state, box.firstChild); box.appendChild(h.acts); }
  h.tick = setInterval(() => { if (box.isConnected) tick(h); }, 1000);
  patch(h);
}

function update(box, a) { const h = box._h; h.a = a; h.at = Date.now(); S.ctx = a.ctx; patch(h); }

function unmount(box) {
  const h = box._h;
  if (h) {
    clearInterval(h.tick); clearTimeout(h.hold); try { if (h.mapBox._cyRO) h.mapBox._cyRO.disconnect(); } catch (_) { /* none */ }
    h.state.remove(); h.segbar.remove(); h.acts.remove();
  }
  box._h = null;
}

export const LIVE = { inPlace: true, mount, update, unmount };   // its pages are its part, switched in place

// ── what a push changes ───────────────────────────────────────────────────────────────────────────────────────────
function patch(h) {
  const { d, ctx } = h.a, cur = d.current || {}, now = Date.now(), page = pageOf(h.a.part);
  // The host reuses the buttons. End a held keyboard activation before they represent a different ride.
  if (h.ovRide !== cur.id) h.acts.querySelector?.(":focus")?.blur();
  const evs = cur.events || [], maxN = evs.length ? evs[evs.length - 1].n : 0;
  if (S.seenEv === null || S.seenEv.ride !== cur.id) S.seenEv = { ride: cur.id, n: maxN };   // never replay the past
  const fresh = evs.filter((e) => e.n > S.seenEv.n);
  if (fresh.length) {
    S.seenEv.n = maxN; S.toast = { text: fresh.map(eventText).filter(Boolean).join(" · "), until: now + 5000 };
    const fin = fresh.filter((e) => e.kind === "finish").pop();
    if (fin) h.result = { e: fin, until: now + RESULT_MS };
  }
  for (const [k, p] of Object.entries(h.pages)) show(p, k === page);
  h.pause.textContent = cur.paused ? tt("resume", null, "▶ RESUME") : tt("pause", null, "⏸ PAUSE");
  h.lapBtn.textContent = tt("lap", null, "LAP");
  tick(h);
}

// what moves every second without a push: the clock, the countdown, the ghost, the banners that run out
function tick(h) {
  const cur = h.a.d.current || {}, now = Date.now(), page = pageOf(h.a.part);
  overlay(h, cur, now);
  // ONE row for the state line and the segment bar (§12.2/§12.5): a warning wins it (the gap would not be «now»),
  // else the bar while he is inside a segment, else the state line.
  const st = h.ovKey ? null : stateLine(h, cur, now), g = cur.ghost || {};
  const barOn = !h.ovKey && (g.inside || []).length > 0 && !(st && st.warn);
  h.state.textContent = st ? st.text : ""; h.state.className = "cy-state" + (st && st.warn ? " is-warn" : ""); show(h.state, !!st && !barOn);
  patchBar(h, g, now, barOn);
  const t = S.toast && S.toast.until > now ? S.toast.text : "";
  h.toast.textContent = t; show(h.toast, !!t);
  if (page === "data") patchData(h, cur);
  else if (page === "map") patchMap(h, cur);
  else patchGhost(h, cur, now);
}

// ── Data: the speed huge, then time, distance, average, altitude, the heart rate in its zone ──────────────────────
// The bike is not on this page (§12.7: it is chosen in Setup, and by voice): what does not fit the smallest phone
// leaves the page, never under a button.
function dataPage(h) {
  const p = txt("div", "cy-lpage cy-ldata");
  const sp = h.sp = txt("div", "cy-lspeed");
  h.spLbl = txt("div", "cy-lbl"); sp.appendChild(h.spLbl);
  const num = txt("div", "cy-lspeed-num"); h.spInt = txt("span", "cy-sp-int"); h.spDec = txt("span", "cy-sp-dec");
  num.appendChild(h.spInt); num.appendChild(h.spDec); sp.appendChild(num); p.appendChild(sp);
  h.lapLine = txt("div", "cy-lapline"); p.appendChild(h.lapLine);
  const grid = txt("div", "cy-rgrid");
  h.fTime = fig("cy-rstat", tt("time", null, "TIME"), "0:00"); h.fDist = fig("cy-rstat", tt("dist", null, "DIST"), "0");
  h.fAvg = fig("cy-rstat", tt("avg_kmh", null, "AVG (km/h)"), "0"); h.fAlt = fig("cy-rstat", tt("alt", null, "ALT"), "0");
  for (const f of [h.fTime, h.fDist, h.fAvg, h.fAlt]) grid.appendChild(f);
  p.appendChild(grid);
  const hr = h.hr = txt("div", "cy-card cy-hrz");
  const head = txt("div", "cy-hrz-head"), mini = txt("div", "cy-hr-mini");
  mini.appendChild(txt("span", "cy-hr-ico", "♥")); h.hrNum = txt("span", "cy-hr-num"); h.hrUnit = txt("span", "cy-hr-unit");
  mini.appendChild(h.hrNum); mini.appendChild(h.hrUnit); head.appendChild(mini);
  h.hrWord = txt("span", "cy-hrz-word"); head.appendChild(h.hrWord); hr.appendChild(head);
  h.zbar = txt("div", "cy-zbar"); h.zband = txt("i", "cy-zband"); h.zmark = txt("i", "cy-zmark");
  h.zsegs = [1, 2, 3, 4, 5].map((n) => { const s = txt("i", "cy-zseg cy-z" + n); h.zbar.appendChild(s); return s; });
  h.zbar.appendChild(h.zband); h.zbar.appendChild(h.zmark); hr.appendChild(h.zbar);
  p.appendChild(hr);
  return p;
}

function patchData(h, cur) {
  const now = fresh(h, cur), v = now ? Math.max(0, Number(cur.speed_kmh) || 0) : 0;   // not «now»: 0, dimmed
  h.spLbl.textContent = cur.auto_paused ? tt("auto_paused", null, "⏸ auto-paused") : cur.paused ? tt("paused", null, "⏸ paused") : tt("speed_kmh", null, "SPEED (km/h)");
  h.spInt.textContent = String(Math.floor(v)); h.spDec.textContent = "." + Math.floor((v * 10) % 10);
  const lap = cur.lap, lapS = lap ? lap.elapsed_s + (cur.paused ? 0 : Math.max(0, Math.floor((Date.now() - h.at) / 1000))) : 0;
  h.lapLine.textContent = lap ? tt("lap_line", { n: lap.n, t: fmtSec(lapS) }, "Lap {n} · {t}") : ""; show(h.lapLine, !!lap);
  h.sp.className = "cy-lspeed" + (cur.paused ? " is-paused" : "") + (now || standing(h, cur) ? "" : " is-dim");
  h.fTime.set(fmtSec(elapsedNow(h)));
  h.fDist.set(fmtKm(cur.distance_km || 0));
  h.fAvg.set((Number(cur.avg_speed_kmh) || 0).toFixed(1));
  h.fAlt.set(Math.round(Number(cur.altitude_m) || 0) + " m");
  const bpm = cur.heart_rate, z = cur.zone || {};
  show(h.hr, heartShown(cur));          // a strap chosen on the recording phone, or bpm arriving; none chosen: no card
  h.hr.className = "cy-card cy-hrz cy-zone-" + (cur.zone_status || "none") + (bpm != null ? "" : " is-dim");
  h.hrNum.textContent = String(bpm != null ? bpm : 0);
  h.hrUnit.textContent = bpm != null ? tt("bpm", null, "bpm") : tt("hr_looking", { name: (cur.strap && cur.strap.name) || tt("strap_saved_unnamed", null, "a saved strap") }, "Looking for {name}");
  const word = { in: tt("zone_in", null, "in zone"), below: tt("zone_below", null, "push harder"), above: tt("zone_above", null, "ease off") }[cur.zone_status];
  h.hrWord.textContent = word ? tt("zone_line", { min: z.min, max: z.max, word }, "zone {min}–{max} · {word}") : tt("zone_short", { min: z.min, max: z.max }, "zone {min}–{max}");
  // five zones on one bar (his age's, the engine's), the target band over them, a marker at his heart rate
  const df = (h.a.d.zone || {}).defaults || {}, top = df.hr_max || 190, lo = Math.round(((df.z1 || {}).max || top * 0.6) * 0.75);
  const at = (b) => Math.max(0, Math.min(100, ((b - lo) / (top - lo)) * 100));
  h.zsegs.forEach((s, i) => { const zz = df["z" + (i + 1)] || {}; s.style.left = at(Math.max(lo, zz.min || lo)) + "%"; s.style.width = (at(zz.max || top) - at(Math.max(lo, zz.min || lo))) + "%"; });
  h.zband.style.left = at(z.min || lo) + "%"; h.zband.style.width = (at(z.max || top) - at(z.min || lo)) + "%";
  show(h.zmark, bpm != null); if (bpm != null) h.zmark.style.left = at(bpm) + "%";
}

// ── Map: follow-me over tiles drawn ONCE per view; a push moves the trace and his dot in place ──────────────────────
function mapPage(h) {
  const p = txt("div", "cy-lpage cy-lmap");
  h.mapBox = txt("div", "cy-mapbox cy-livemap"); p.appendChild(h.mapBox);
  const zc = txt("div", "cy-zooms"); zc.setAttribute("data-strip", "1");
  h.zoomBtns = ZOOMS.map(([k, , key, fb]) => { const b = btn("cy-pill", tt(key, null, fb), () => { S.zoom = k; h.mapBox._cyCam = null; h.mapView = null; patchMap(h, h.a.d.current || {}); }); zc.appendChild(b); return [k, b]; });
  p.appendChild(zc);
  h.mStrip = strip(p);
  return p;
}

function strip(p) {
  const s = txt("div", "cy-strip"), f = (key, fb) => { const x = fig("cy-gd", tt(key, null, fb), "0", "", "cy-gd-val"); s.appendChild(x); return x; };
  const out = { speed: f("speed_short", "KM/H"), hr: f("hr_short", "♥"), third: f("dist", "DIST"), time: f("time", "TIME") };
  p.appendChild(s);
  return out;
}

function patchStrip(st, h, cur, third) {
  const now = fresh(h, cur);
  st.speed.set(String(now ? Math.round(cur.speed_kmh || 0) : 0)); dim(st.speed, !now && !standing(h, cur));
  show(st.hr, heartShown(cur)); st.hr.set(String(cur.heart_rate != null ? cur.heart_rate : 0));
  st.third.set(third != null ? third : fmtKm(cur.distance_km || 0));
  st.time.set(fmtSec(elapsedNow(h)));
}

function patchMap(h, cur) {
  patchStrip(h.mStrip, h, cur);
  for (const [k, b] of h.zoomBtns) b.className = "cy-pill" + ((S.zoom || "mid") === k ? " is-on" : "");
  const box = h.mapBox, last = cur.last, z = (ZOOMS.find(([k]) => k === (S.zoom || "mid")) || ZOOMS[1])[1];
  if (!last || !box.clientWidth) return;
  const w = box.clientWidth, hh = box.clientHeight, v = h.mapView, me = project(last[0], last[1], z);
  // He has not panned and has ridden out of the middle (or changed the zoom): a new view, its tiles drawn once.
  if (!v || (!box._cyCam && (v.z !== z || Math.abs(me.x - v.cx) > w * 0.3 || Math.abs(me.y - v.cy) > hh * 0.3))) {
    h.mapView = { z, cx: me.x, cy: me.y };
    tileMap(box, { lines: [{ pts: cur.route || [], cls: "cy-route" }], dots: [{ at: last, cls: "cy-me", r: 8 }], follow: { at: last, z } },
      "live:" + z + ":" + Math.round(me.x) + ":" + Math.round(me.y));
    return;
  }
  const c = box._cyCam || v, px = (ll) => { const q = project(ll[0], ll[1], c.z); return [q.x - (c.cx - w / 2), q.y - (c.cy - hh / 2)]; };
  const line = box.querySelector(".cy-ovl polyline.cy-route"), dot = box.querySelector(".cy-ovl circle.cy-me");
  if (line && (cur.route || []).length >= 2) line.setAttribute("points", cur.route.map((q) => px(q).map((n) => n.toFixed(1)).join(",")).join(" "));
  if (dot) { const [x, y] = px(last); dot.setAttribute("cx", x.toFixed(1)); dot.setAttribute("cy", y.toFixed(1)); }
}

// ── Ghost: the gap to the reference, huge; the segment as a bar with every earlier attempt on it ──────────────────
function ghostPage(h) {
  const p = txt("div", "cy-lpage cy-lghost");
  h.gHead = txt("div", "cy-ghead"); h.gName = txt("strong", "cy-gname"); h.gRef = txt("span", "cy-muted");
  h.gHead.appendChild(h.gName); h.gHead.appendChild(h.gRef); p.appendChild(h.gHead);
  h.gGap = txt("div", "cy-ggap"); p.appendChild(h.gGap);
  h.gBar = txt("div", "cy-gbar"); h.gFill = txt("i", "cy-gbar-fill"); h.gMe = txt("i", "cy-gbar-me");
  h.gBar.appendChild(h.gFill); h.gBar.appendChild(h.gMe); h.gDots = new Map(); p.appendChild(h.gBar);
  h.gNote = txt("div", "cy-note"); p.appendChild(h.gNote);
  h.gRes = txt("div", "cy-card cy-gres"); h.gRes.setAttribute("role", "status"); p.appendChild(h.gRes);
  h.gStrip = strip(p); h.gStripBox = p.lastChild;
  return p;
}

function patchGhost(h, cur, now) {
  // The view of the segment the ghost races (the bar above says which, and switches it). Outside one: one line and
  // the next segment near, no empty gauges (§12.2).
  const g = cur.ghost || {}, a = g.active, nSegs = h.a.d.segments_total || 0;
  const rivals = a ? G.competitors(g, now) : [], ref = G.reference(rivals);
  show(h.gHead, !!a); show(h.gGap, !!a && !!ref); show(h.gBar, !!a); show(h.gStripBox, !!a);
  h.gNote.textContent = outsideLine(g, nSegs);
  show(h.gNote, !a);
  if (a) {
    h.gName.textContent = a.name || "";
    h.gRef.textContent = ref ? tt("gap_vs", { ref: ref.is_pr ? tt("ghost_pr", null, "PR") : (ref.session_name || ""), t: fmtSec(ref.time_sec) }, "vs {ref} · {t}") : "";
    const gap = ref ? Math.round(ref.deltaSec) : null;
    h.gGap.textContent = gap == null ? "" : (gap > 0 ? "+" : gap < 0 ? "−" : "") + fmtSec(Math.abs(gap));
    h.gGap.className = "cy-ggap" + (gap == null ? "" : gap > 0 ? " is-behind" : " is-ahead");
    const pct = G.progressPct(a), inSeg = (now - a.entered_ms) / 1000;
    h.gFill.style.width = pct + "%"; h.gMe.style.left = pct + "%";
    const keep = new Set();
    for (const r of rivals) {                                   // each earlier attempt where it was at this moment
      let dot = h.gDots.get(r.id);
      if (!dot) { dot = txt("i"); h.gDots.set(r.id, dot); h.gBar.insertBefore(dot, h.gMe); }
      dot.className = "cy-gdot cy-k-" + (r.kind || "none") + (r.is_pr ? " is-pr" : "");
      dot.style.left = Math.min(100, (inSeg / r.time_sec) * 100) + "%"; dot.title = r.is_pr ? tt("ghost_pr", null, "PR") : (r.session_name || "");
      keep.add(r.id);
    }
    for (const [id, dot] of h.gDots) if (!keep.has(id)) { dot.remove(); h.gDots.delete(id); }
  }
  const res = h.result && h.result.until > now ? h.result.e : null;
  show(h.gRes, !!res);
  if (res) h.gRes.textContent = eventText(res);
  const left = a && a.distance_m ? G.fmtDist(Math.max(0, a.distance_m - G.distInSeg(a))) : null;
  patchStrip(h.gStrip, h, cur, left);
}

// ── Controls: Pause/Resume, Lap, Stop held for a second (a tap from the keyboard stops straight away) ───────────────
// Stop ends nothing: it holds the ride and its choice opens (§12.4).
function controls(h) {
  const acts = txt("div", "cy-actions"); acts.setAttribute("data-strip", "1");
  // The host can replace a ride in place between pointerdown and click.
  const control = (cls, action) => {
    let press;
    const key = btn(cls, "", e => {
      const current = h.a.d.current, origin = e?.detail ? press : current;
      if (origin?.id === current.id) h.a.ctx.action(action(origin), { recording: current.id });
    });
    key.onpointerdown = () => { press = h.a.d.current; };
    return key;
  };
  h.pause = control("cy-xl cy-pause", c => c.paused ? "resume" : "pause");
  const stop = h.stop = btn("cy-xl cy-end", tt("hold_finish", null, "■ Hold to finish"), (e) => { if (e && e.detail === 0) askEnd(h); });
  stop.onpointerdown = () => { const id = h.a.d.current.id; stop.classList.add("is-holding"); clearTimeout(h.hold); h.hold = setTimeout(() => { stop.classList.remove("is-holding"); askEnd(h, id); }, HOLD_MS); };
  stop.onpointerup = stop.onpointerleave = stop.onpointercancel = () => { clearTimeout(h.hold); stop.classList.remove("is-holding"); };
  h.lapBtn = control("cy-xl cy-lap", () => "lap");
  acts.appendChild(h.pause); acts.appendChild(h.lapBtn); acts.appendChild(stop);
  return acts;
}

function askEnd(h, recording = h.a.d.current.id) {
  if (recording !== h.a.d.current.id) return;
  S.endPrompt = "main"; tick(h); h.a.ctx.action("stop", { recording });
}

// The countdown and the end question: the only thing in sight while they are up (they cover the whole screen).
// A silent ride has no face of its own (§12.5): the screen that owns it re-attaches by itself, any other one is a viewer
// with the state line and the normal controls.
function overlay(h, cur, now) {
  const key = S.ending === cur.id ? "ending" : S.retry && S.endPrompt === "main" ? "retry" : S.endPrompt || (now < cur.countdown_until_ms ? "countdown" : "");
  show(h.ov, !!key); show(h.acts, !key);
  h.box.className = "cy-screen cy-live" + (key ? " is-over" : "");
  if (key === "countdown" && h.cdNum) h.cdNum.textContent = String(Math.max(1, Math.ceil((cur.countdown_until_ms - now) / 1000)));
  if (key === h.ovKey && cur.id === h.ovRide) return;
  h.ovRide = cur.id; h.ovKey = key; h.ov.textContent = ""; h.cdNum = null;
  const ctx = h.a.ctx, again = () => tick(h), box = txt("div", "cy-end-inner");
  const end = (act, notice) => finishRide(cur, ctx, act, notice, h.a.nav.repaint);
  if (key === "ending") {
    box.appendChild(txt("div", "cy-end-q", tt("finishing", null, "Finishing ride…")));
  } else if (key === "countdown") {
    h.ov.appendChild(txt("div", "cy-cd-lbl", tt("calibrating", null, "Calibrating GPS")));
    h.cdNum = txt("div", "cy-cd-num", String(Math.ceil((cur.countdown_until_ms - now) / 1000))); h.ov.appendChild(h.cdNum);
    h.ov.appendChild(txt("div", "cy-cd-hint", tt("dont_move", null, "Don't move until it starts")));
    box.appendChild(btn("cy-end-cancel", tt("cancel_ride", null, "Cancel"), () => end("discard", () => null)));
  } else if (key === "main" || key === "retry") {
    if (key === "retry") box.appendChild(txt("div", "cy-end-sub", tt("end_retry", null, "Could not finish the ride. Try again.")));
    box.appendChild(txt("div", "cy-end-q", tt("save_q", null, "Save the ride?")));
    box.appendChild(btn("cy-end-btn cy-end-save", tt("save", null, "SAVE"), () => end("save", savedNotice)));
    box.appendChild(btn("cy-end-btn cy-end-discard", tt("discard", null, "DISCARD"), () => { S.endPrompt = "confirm"; again(); }));
    box.appendChild(btn("cy-end-cancel cy-end-continue", tt("continue", null, "Continue"), () => { S.retry = false; S.endPrompt = null; S.answered = cur.id; again(); ctx.action("resume", { recording: cur.id }); }));
  } else if (key === "confirm") {
    box.appendChild(txt("div", "cy-end-q", tt("discard_q", null, "Are you sure you want to discard it?")));
    box.appendChild(txt("div", "cy-end-sub", tt("discard_sub", null, "The recording will be deleted and cannot be recovered.")));
    box.appendChild(btn("cy-end-btn cy-end-discard", tt("discard_yes", null, "YES, DISCARD"),
      () => end("discard", () => ({ text: tt("discarded", null, "Ride discarded"), until: Date.now() + 5000 }))));
    box.appendChild(btn("cy-end-btn cy-end-save", tt("discard_no", null, "NO, GO BACK"), () => { S.endPrompt = "main"; again(); }));   // back to the choice, still held
  }
  if (key) h.ov.appendChild(box);
}
