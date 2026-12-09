// Cycling — the live ride: ONE screen on the kit (`recording`) with three pages, its `part`: data · map · ghost.
// Mounted once. A data push (every 5-s batch) and the 1-s tick patch text, classes and positions: the map's tiles, its
// drawing and every figure stay the same nodes. The page changes by the strip of pages (`pageStrip`, in the card's
// frame, outside the scroller) or the address — never by a swipe: one finger sideways is the deck's page turn.
// The sensor session is the module's (ride.js `S`): nothing here starts or stops it on mount or unmount. The countdown
// and the end question cover the whole screen; Stop is held for a second, so a stray touch never ends a ride.

import { tt, txt, btn, dash, fmtSec, fmtKm, fig, icon, topbar } from "./util.js";
import { tileMap, project } from "./map.js";
import * as G from "./ghost.js";
import { tabs } from "./kit.js";
import { bikePicker } from "./bikes.js";
import { S, stopSensors, forgetRide, recorderOf, eventText, savedNotice } from "./ride.js";

export const PAGES = [
  ["data", "pane_control", "Ride", [["p", "M12 2a10 10 0 0 0-10 10c0 2.4.85 4.6 2.27 6.32"], ["p", "M21.73 18.32A10 10 0 0 0 12 2"], ["p", "M12 12l4-3"], ["c", 12, 12, 1.5, true]]],
  ["map", "pane_map", "Map", [["p", "M9 4l-5 2v14l5-2 6 2 5-2V4l-5 2-6-2z"], ["p", "M9 4v14M15 6v14"]]],
  ["ghost", "pane_ghost", "Ghost", [["p", "M12 2a8 8 0 0 0-8 8v11l3-2 3 2 2-2 3 2 2-2 3 2V10a8 8 0 0 0-8-8z"], ["c", 9.5, 11, 1, true], ["c", 14.5, 11, 1, true]]],
];
export const pageOf = (part) => (PAGES.some(([k]) => k === part) ? part : "data");
const ZOOMS = [["far", 13, "zoom_far", "Far"], ["mid", 15, "zoom_mid", "Mid"], ["near", 18, "zoom_near", "Near"]];
const HOLD_MS = 1000, RESULT_MS = 15000;

// The strip of pages, built once in the card's frame (beside the section strip, outside the scroller); shown on the
// live ride only. The Ghost tab says when a segment is near or entered, whichever page he is on.
export function pageStrip(fr, on, part, go, cur) {
  if (!fr.pages) {
    fr.pages = txt("div", "cy-pages"); fr.pages.setAttribute("data-strip", "1");
    fr.frame.insertBefore(fr.pages, fr.body);
  }
  fr.pages.hidden = !on;
  const g = (cur && cur.ghost) || {}, page = pageOf(part);
  tabs(fr.pages, PAGES.map(([k, key, fb, shape]) => ({ id: k, base: "cy-page", ico: () => icon(shape), label: tt(key, null, fb),
    flag: k !== "ghost" || page === "ghost" ? "" : (g.inside || []).length ? "is-blink" : g.approach ? "is-approach" : "" })), page, go);
}

const elapsedNow = (h) => { const c = h.a.d.current || {}; return c.paused || Date.now() < c.countdown_until_ms ? c.elapsed_s || 0
  : (c.elapsed_s || 0) + Math.max(0, Math.floor((Date.now() - h.at) / 1000)); };
const show = (n, on) => { n.hidden = !on; };
// How old the last fix is NOW (the push says it, the clock runs on): past 15 s the speed is not «now» and shows «–».
const fixAge = (h, cur) => cur.fix_age_s == null ? null : cur.fix_age_s + Math.max(0, (Date.now() - h.at) / 1000);
const fresh = (h, cur) => !!cur.has_location && (fixAge(h, cur) ?? 0) <= (cur.stale_after_s ?? Infinity);   // the recorder's numbers
const idleNow = (h, cur) => (cur.idle_s || 0) + Math.max(0, (Date.now() - h.at) / 1000);

function mount(box, a) {
  const h = box._h = { a, box, at: Date.now(), ovKey: null, result: null, bikesKey: null };
  box.appendChild(topbar(tt("back", null, "Back"), () => h.a.nav.back("menu"), tt("recording", null, "Recording")));
  h.toast = txt("div", "cy-toast"); h.toast.setAttribute("role", "status"); box.appendChild(h.toast);
  h.where = txt("div", "cy-where"); box.appendChild(h.where);
  h.pages = { data: dataPage(h), map: mapPage(h), ghost: ghostPage(h) };
  for (const p of Object.values(h.pages)) box.appendChild(p);
  box.appendChild(controls(h));
  h.ov = txt("div", "cy-overlay"); box.appendChild(h.ov);
  h.tick = setInterval(() => { if (box.isConnected) tick(h); }, 1000);
  patch(h);
}

function update(box, a) { const h = box._h; h.a = a; h.at = Date.now(); S.ctx = a.ctx; patch(h); }

function unmount(box) {
  const h = box._h;
  if (h) { clearInterval(h.tick); clearTimeout(h.hold); try { if (h.mapBox._cyRO) h.mapBox._cyRO.disconnect(); } catch (_) { /* none */ } }
  box._h = null;
}

export const LIVE = { inPlace: true, mount, update, unmount };   // its pages are its part, switched in place

// ── what a push changes ───────────────────────────────────────────────────────────────────────────────────────────
function patch(h) {
  const { d, ctx } = h.a, cur = d.current || {}, now = Date.now(), page = pageOf(h.a.part);
  const evs = cur.events || [], maxN = evs.length ? evs[evs.length - 1].n : 0;
  if (S.seenEv === null || S.seenEv.ride !== cur.id) S.seenEv = { ride: cur.id, n: maxN };   // never replay the past
  const fresh = evs.filter((e) => e.n > S.seenEv.n);
  if (fresh.length) {
    S.seenEv.n = maxN; S.toast = { text: fresh.map(eventText).filter(Boolean).join(" · "), until: now + 5000 };
    const fin = fresh.filter((e) => e.kind === "finish").pop();
    if (fin) h.result = { e: fin, until: now + RESULT_MS };
  }
  const rec = recorderOf(cur);
  h.where.textContent = rec === "here" ? (S.session.background ? tt("here_locked", null, "Recording on this phone — it keeps going with the screen locked.")
    : tt("here", null, "Recording on this screen — keep it open."))
    : rec === "elsewhere" ? tt("elsewhere", null, "Recording on your other screen.")
      : S.error ? tt("no_sensors", { why: S.error }, "This screen cannot read the GPS ({why}).") : tt("waiting", null, "Waiting for the screen that records it.");
  for (const [k, p] of Object.entries(h.pages)) show(p, k === page);
  h.pause.textContent = cur.paused ? tt("resume", null, "▶ RESUME") : tt("pause", null, "⏸ PAUSE");
  h.lapBtn.textContent = tt("lap", null, "LAP");
  patchBike(h, d, ctx, cur);
  tick(h);
}

// what moves every second without a push: the clock, the countdown, the ghost, the banners that run out
function tick(h) {
  const cur = h.a.d.current || {}, now = Date.now(), page = pageOf(h.a.part);
  overlay(h, cur, now);
  const t = S.toast && S.toast.until > now ? S.toast.text : "";
  h.toast.textContent = t; show(h.toast, !!t);
  if (page === "data") patchData(h, cur);
  else if (page === "map") patchMap(h, cur);
  else patchGhost(h, cur, now);
}

// ── Data: the speed huge, then time, distance, average, altitude, the heart rate in its zone, the bike ─────────────
function dataPage(h) {
  const p = txt("div", "cy-lpage cy-ldata");
  const sp = h.sp = txt("div", "cy-lspeed");
  h.spLbl = txt("div", "cy-lbl"); sp.appendChild(h.spLbl);
  const num = txt("div", "cy-lspeed-num"); h.spInt = txt("span", "cy-sp-int"); h.spDec = txt("span", "cy-sp-dec");
  num.appendChild(h.spInt); num.appendChild(h.spDec); sp.appendChild(num); p.appendChild(sp);
  h.lapLine = txt("div", "cy-lapline"); p.appendChild(h.lapLine);
  const grid = txt("div", "cy-rgrid");
  h.fTime = fig("cy-rstat", tt("time", null, "TIME"), dash); h.fDist = fig("cy-rstat", tt("dist", null, "DIST"), dash);
  h.fAvg = fig("cy-rstat", tt("avg_kmh", null, "AVG (km/h)"), dash); h.fAlt = fig("cy-rstat", tt("alt", null, "ALT"), dash);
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
  h.bike = txt("div", "cy-bikerow"); h.bike.setAttribute("data-strip", "1");
  h.bike.appendChild(txt("span", "cy-muted", tt("riding_on", null, "Bike"))); p.appendChild(h.bike);
  return p;
}

function patchData(h, cur) {
  const v = Math.max(0, Number(cur.speed_kmh) || 0), gps = !!cur.has_location, now = fresh(h, cur);
  h.spLbl.textContent = cur.auto_paused ? tt("auto_paused", null, "⏸ auto-paused") : cur.paused ? tt("paused", null, "⏸ paused") : tt("speed_kmh", null, "SPEED (km/h)");
  h.spInt.textContent = now ? String(Math.floor(v)) : dash; h.spDec.textContent = now ? "." + Math.floor((v * 10) % 10) : "";
  const lap = cur.lap, lapS = lap ? lap.elapsed_s + (cur.paused ? 0 : Math.max(0, Math.floor((Date.now() - h.at) / 1000))) : 0;
  h.lapLine.textContent = lap ? tt("lap_line", { n: lap.n, t: fmtSec(lapS) }, "Lap {n} · {t}") : ""; show(h.lapLine, !!lap);
  h.sp.className = "cy-lspeed" + (cur.paused ? " is-paused" : "");
  h.fTime.set(fmtSec(elapsedNow(h)));
  h.fDist.set(gps ? fmtKm(cur.distance_km) : dash);
  h.fAvg.set(cur.avg_speed_kmh != null ? cur.avg_speed_kmh.toFixed(1) : dash);
  h.fAlt.set(cur.altitude_m != null ? Math.round(cur.altitude_m) + " m" : dash);
  const bpm = cur.heart_rate, z = cur.zone || {};
  h.hr.className = "cy-card cy-hrz cy-zone-" + (cur.zone_status || "none");
  h.hrNum.textContent = bpm != null ? String(bpm) : dash;
  h.hrUnit.textContent = bpm != null ? tt("bpm", null, "bpm") : cur.has_heart_rate ? tt("hr_waiting", null, "strap not sending") : tt("hr_none", null, "no heart-rate strap");
  const word = { in: tt("zone_in", null, "in zone"), below: tt("zone_below", null, "push harder"), above: tt("zone_above", null, "ease off") }[cur.zone_status] || dash;
  h.hrWord.textContent = tt("zone_line", { min: z.min, max: z.max, word }, "zone {min}–{max} · {word}");
  // five zones on one bar (his age's, the engine's), the target band over them, a marker at his heart rate
  const df = (h.a.d.zone || {}).defaults || {}, top = df.hr_max || 190, lo = Math.round(((df.z1 || {}).max || top * 0.6) * 0.75);
  const at = (b) => Math.max(0, Math.min(100, ((b - lo) / (top - lo)) * 100));
  h.zsegs.forEach((s, i) => { const zz = df["z" + (i + 1)] || {}; s.style.left = at(Math.max(lo, zz.min || lo)) + "%"; s.style.width = (at(zz.max || top) - at(Math.max(lo, zz.min || lo))) + "%"; });
  h.zband.style.left = at(z.min || lo) + "%"; h.zband.style.width = (at(z.max || top) - at(z.min || lo)) + "%";
  show(h.zmark, bpm != null); if (bpm != null) h.zmark.style.left = at(bpm) + "%";
}

function patchBike(h, d, ctx, cur) {
  const key = JSON.stringify((d.bikes || []).map((b) => [b.id, b.name, b.kind]));
  if (key !== h.bikesKey) {                                   // his bikes changed: the picker is made again (rare)
    h.bikesKey = key;
    if (h.bikeSel) h.bikeSel.remove();
    h.bikeSel = bikePicker(d, ctx, { current: cur.bike_id }); h.bike.appendChild(h.bikeSel);
  } else h.bikeSel.value = cur.bike_id != null ? String(cur.bike_id) : "";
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
  const s = txt("div", "cy-strip"), f = (key, fb) => { const x = fig("cy-gd", tt(key, null, fb), dash, "", "cy-gd-val"); s.appendChild(x); return x; };
  const out = { speed: f("speed_short", "KM/H"), hr: f("hr_short", "♥"), third: f("dist", "DIST"), time: f("time", "TIME") };
  p.appendChild(s);
  return out;
}

function patchStrip(st, h, cur, third) {
  st.speed.set(fresh(h, cur) ? String(Math.round(cur.speed_kmh || 0)) : dash);
  st.hr.set(cur.heart_rate != null ? String(cur.heart_rate) : dash);
  st.third.set(third != null ? third : cur.has_location ? fmtKm(cur.distance_km) : dash);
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
  h.gAp = txt("div", "cy-approach"); p.appendChild(h.gAp);
  h.gPick = txt("div", "cy-gpicks"); h.gPick.setAttribute("data-strip", "1"); p.appendChild(h.gPick);
  h.gHead = txt("div", "cy-ghead"); h.gName = txt("strong", "cy-gname"); h.gRef = txt("span", "cy-muted");
  h.gHead.appendChild(h.gName); h.gHead.appendChild(h.gRef); p.appendChild(h.gHead);
  h.gGap = txt("div", "cy-ggap"); p.appendChild(h.gGap);
  h.gBar = txt("div", "cy-gbar"); h.gFill = txt("i", "cy-gbar-fill"); h.gMe = txt("i", "cy-gbar-me");
  h.gBar.appendChild(h.gFill); h.gBar.appendChild(h.gMe); h.gDots = new Map(); p.appendChild(h.gBar);
  h.gNote = txt("div", "cy-note"); p.appendChild(h.gNote);
  h.gRes = txt("div", "cy-card cy-gres"); h.gRes.setAttribute("role", "status"); p.appendChild(h.gRes);
  h.gStrip = strip(p);
  return p;
}

function patchGhost(h, cur, now) {
  const g = cur.ghost || {}, a = g.active, segs = h.a.d.segments || [], inside = g.inside || [];
  h.gAp.textContent = g.approach ? tt("approaching", null, "Approaching") + " · " + (g.approach.name || "") + " · " + (g.approach.dist_m || 0) + " m" : "";
  show(h.gAp, !!g.approach && !a);
  const pk = inside.map((s) => s.id + ":" + (s.id === g.selected)).join();
  if (pk !== h.gPickKey) {                                      // the segments he is inside (they can overlap)
    h.gPickKey = pk; h.gPick.textContent = "";
    if (inside.length > 1) for (const s of inside) h.gPick.appendChild(btn("cy-pill" + (s.id === g.selected ? " is-on" : ""), s.name || "",
      () => h.a.ctx.action("ghost_select", { segment: String(s.id) })));
  }
  const rivals = a ? G.competitors(g, now) : [], ref = rivals.find((r) => r.is_pr) || rivals.slice().sort((x, y) => x.time_sec - y.time_sec)[0];
  show(h.gHead, !!a); show(h.gGap, !!a); show(h.gBar, !!a);
  h.gNote.textContent = !segs.length ? tt("ghost_empty", null, "No segments defined yet.") : tt("ghost_wait", null, "The ghost appears when you enter a segment.");
  show(h.gNote, !a);
  if (a) {
    h.gName.textContent = a.name || "";
    h.gRef.textContent = ref ? tt("gap_vs", { ref: ref.is_pr ? tt("ghost_pr", null, "PR") : (ref.session_name || ""), t: fmtSec(ref.time_sec) }, "vs {ref} · {t}") : "";
    const gap = ref ? Math.round(ref.deltaSec) : null;
    h.gGap.textContent = gap == null ? dash : (gap > 0 ? "+" : gap < 0 ? "−" : "") + fmtSec(Math.abs(gap));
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

// ── Controls: Pause/Resume, Stop held for a second (a tap from the keyboard asks straight away) ─────────────────────
function controls(h) {
  const acts = txt("div", "cy-actions"); acts.setAttribute("data-strip", "1");
  h.pause = btn("cy-xl cy-pause", "", () => { const c = h.a.d.current || {}; h.a.ctx.action(c.paused ? "resume" : "pause", {}); });
  const stop = h.stop = btn("cy-xl cy-end", tt("hold_finish", null, "■ Hold to finish"), (e) => { if (e && e.detail === 0) askEnd(h); });
  stop.onpointerdown = () => { stop.classList.add("is-holding"); clearTimeout(h.hold); h.hold = setTimeout(() => { stop.classList.remove("is-holding"); askEnd(h); }, HOLD_MS); };
  stop.onpointerup = stop.onpointerleave = stop.onpointercancel = () => { clearTimeout(h.hold); stop.classList.remove("is-holding"); };
  h.lapBtn = btn("cy-xl cy-lap", "", () => h.a.ctx.action("lap", {}));
  acts.appendChild(h.pause); acts.appendChild(h.lapBtn); acts.appendChild(stop);
  return acts;
}

const askEnd = (h) => { S.endPrompt = "main"; tick(h); };

// The countdown and the end question: the only thing in sight while they are up (they cover the whole screen).
function overlay(h, cur, now) {
  // Unfinished is «nobody is feeding it»: a ride silent past the recorder's limit, seen from a screen that does not
  // record it (the one that does holds its samples, e.g. while locked). Its own face until he answers.
  const stuck = now >= cur.countdown_until_ms && recorderOf(cur) !== "here" && idleNow(h, cur) > (cur.unfinished_after_s ?? Infinity)
    && S.answered !== cur.id + ":" + cur.last_sample_ms;
  const key = S.endPrompt || (now < cur.countdown_until_ms ? "countdown" : stuck ? "unfinished" : "");
  show(h.ov, !!key);
  h.box.className = "cy-screen cy-live" + (key ? " is-over" : "");
  if (key === "countdown" && h.cdNum) h.cdNum.textContent = String(Math.max(1, Math.ceil((cur.countdown_until_ms - now) / 1000)));
  if (key === h.ovKey) return;
  h.ovKey = key; h.ov.textContent = ""; h.cdNum = null;
  const ctx = h.a.ctx, again = () => tick(h), box = txt("div", "cy-end-inner");
  const end = async (act, notice) => { S.endPrompt = null; await stopSensors();
    const r = await ctx.action(act, act === "stop" ? { owner: S.owner } : {}); forgetRide(); S.notice = notice(r); };   // who saves it
  if (key === "countdown") {
    h.ov.appendChild(txt("div", "cy-cd-lbl", tt("calibrating", null, "Calibrating GPS")));
    h.cdNum = txt("div", "cy-cd-num", String(Math.ceil((cur.countdown_until_ms - now) / 1000))); h.ov.appendChild(h.cdNum);
    h.ov.appendChild(txt("div", "cy-cd-hint", tt("dont_move", null, "Don't move until it starts")));
    box.appendChild(btn("cy-end-cancel", tt("cancel_ride", null, "Cancel"), () => end("discard", () => null)));
  } else if (key === "unfinished") {
    box.appendChild(txt("div", "cy-end-q", tt("unfinished_q", { m: Math.round(idleNow(h, cur) / 60) }, "This ride has received nothing for {m} min")));
    box.appendChild(btn("cy-end-btn cy-end-save", tt("resume", null, "▶ RESUME"), () => {
      S.answered = cur.id + ":" + cur.last_sample_ms; if (cur.paused) ctx.action("resume", {}); again(); }));
    box.appendChild(btn("cy-end-btn cy-end-save", tt("save_what", null, "SAVE WHAT THERE IS"), () => end("stop", savedNotice)));
    box.appendChild(btn("cy-end-btn cy-end-discard", tt("discard", null, "DISCARD"), () => { S.endPrompt = "confirm"; again(); }));
  } else if (key === "main") {
    box.appendChild(txt("div", "cy-end-q", tt("save_q", null, "Save the ride?")));
    box.appendChild(btn("cy-end-btn cy-end-save", tt("save", null, "SAVE"), () => end("stop", savedNotice)));
    box.appendChild(btn("cy-end-btn cy-end-discard", tt("discard", null, "DISCARD"), () => { S.endPrompt = "confirm"; again(); }));
    box.appendChild(btn("cy-end-cancel", tt("keep_riding", null, "Keep riding"), () => { S.endPrompt = null; again(); }));
  } else if (key === "confirm") {
    box.appendChild(txt("div", "cy-end-q", tt("discard_q", null, "Are you sure you want to discard it?")));
    box.appendChild(txt("div", "cy-end-sub", tt("discard_sub", null, "The recording will be deleted and cannot be recovered.")));
    box.appendChild(btn("cy-end-btn cy-end-discard", tt("discard_yes", null, "YES, DISCARD"),
      () => end("discard", () => ({ text: tt("discarded", null, "Ride discarded"), until: Date.now() + 5000 }))));
    box.appendChild(btn("cy-end-btn cy-end-save", tt("discard_no", null, "NO, GO BACK"), () => { S.endPrompt = "main"; again(); }));
  }
  if (key) h.ov.appendChild(box);
}
