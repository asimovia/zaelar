// Cycling — the ride being recorded. ONE screen reads the sensors (the one that claims the ride: the phone app, or
// the screen where he tapped Start); every other screen shows the same figures from data.py. In the phone app the
// reading goes on with the screen locked (ctx.device().activity()) and the missed samples arrive in one batch.
// Three panes, as in the source: control (speed, time, distance, heart rate against his zone), map, ghost.

import { tt, txt, btn, dash, fmtSec, fmtKm, fig, icon } from "./util.js";
import { tileMap } from "./map.js";
import * as G from "./ghost.js";
import { bikePicker } from "./bikes.js";
import { paneGhost } from "./ghostpane.js";

// This screen's token, kept for the tab's life (sessionStorage): a reload of the same screen — the phone app's web
// view coming back — is still the screen that owns its ride and goes on recording instead of orphaning it.
function screenToken() {
  const k = "hb-cycling-owner";
  try { const t = sessionStorage.getItem(k); if (t) return t; } catch (_) { /* storage blocked */ }
  const t = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
  try { sessionStorage.setItem(k, t); } catch (_) { /* storage blocked: this tab only */ }
  return t;
}

// The samples not yet taken by data.py (no coverage on the road, a reload): kept on this screen until they are,
// the source's offline queue. Bounded like the native buffer; dropped when the ride they belong to is over.
const QKEY = "hb-cycling-queue", QMAX = 20000;
function loadQueue() {
  try { const q = JSON.parse(localStorage.getItem(QKEY) || "null"); return q && Array.isArray(q.samples) ? q : null; } catch (_) { return null; }
}
function keepQueue() {
  try {
    if (S.queue.length && S.ride != null) localStorage.setItem(QKEY, JSON.stringify({ ride: S.ride, samples: S.queue.slice(-QMAX) }));
    else localStorage.removeItem(QKEY);
  } catch (_) { /* storage full or blocked: the queue stays in memory */ }
}

// The sensor session of THIS screen (module state: it outlives the re-renders every data push causes).
const kept = loadQueue();
export const S = { owner: screenToken(), session: null, starting: false, queue: [], kept, ride: null, flush: null, tapped: false, ctx: null, error: null, failedFor: null, want: null,
  pane: "control", zoom: "mid", endPrompt: null, seenEv: null, toast: null, ghostMap: false, picker: false, notice: null };

export async function flush() {
  if (!S.queue.length || !S.ctx) return;
  const batch = S.queue.splice(0, S.queue.length);
  let r = null;
  try { r = await S.ctx.action("samples", { owner: S.owner, samples: batch }); } catch (_) { r = null; }
  if (!r || (!r.ok && !r.owned_by_another_screen && !r.error)) S.queue.unshift(...batch);   // retried on the next beat
  keepQueue();
}

export async function stopSensors() {
  const s = S.session; S.session = null;
  if (s && s.stop) await s.stop();
  await flush();
  clearInterval(S.flush); S.flush = null;
}

// The ride is over (saved or thrown away, here or elsewhere): what this screen still held for it goes too.
export function forgetRide() { S.queue = []; S.ride = null; S.kept = null; S.want = null; keepQueue(); }

// Started ONLY for a ride he began: his tap here, or — in the phone app — his request (the app he carries).
// The sensors start FIRST and the claim follows, as in Activity: a screen whose sensors fail never holds the ride,
// so another screen (the phone) can still take it. A failure is not retried for the same ride.
export async function ensureSensors(cur, ctx, repaint) {
  if (S.session || S.starting || S.failedFor === cur.id) return;
  if (cur.owner && cur.owner !== S.owner) return;
  S.starting = true;
  S.want = cur.id;
  try {
    const dev = await ctx.device();
    const info = await dev.details();
    if (cur.owner !== S.owner && !S.tapped && !info.background_sessions) return;
    const has = (k) => info.sensors && info.sensors[k] && info.sensors[k].available;
    const sensors = ["location", "heart_rate", "altitude"].filter(has);
    const r = await dev.activity({ sensors: sensors.length ? sensors : ["location"], label: "", kind: "cycling" },
      (sample) => S.queue.push(sample));
    if (!r || r.error) { S.error = (r && r.error) || "unavailable"; S.failedFor = cur.id; }
    else if (S.want !== cur.id) { if (r.stop) await r.stop(); }          // the ride ended while the sensors were starting
    else {
      const c = await ctx.action("claim", { owner: S.owner });
      if (!c || !c.ok) { if (r.stop) await r.stop(); }                   // another screen took it first: it records
      else {
        if (S.kept && S.kept.ride === cur.id) S.queue.unshift(...S.kept.samples);   // what a reload left unsent
        S.kept = null; S.ride = cur.id; S.session = r; S.error = null; S.flush = setInterval(flush, 5000);
      }
    }
    S.starting = false;
    repaint();
  } finally { S.starting = false; S.tapped = false; }
}

export function recorderOf(cur) {
  if (!cur) return "none";
  return cur.owner && cur.owner === S.owner && S.session ? "here" : cur.owner && cur.owner !== S.owner ? "elsewhere" : "none";
}

function eventText(e) {
  const n = e.name || "";
  switch (e.kind) {
    case "enter": return tt("ev_enter", { name: n }, "Entering: {name}");
    case "approach": return tt("ev_approach", { name: n }, "Approaching: {name}");
    case "abandon": return tt("ev_abandon", { name: n }, "You left {name} · segment void");
    case "finish": {
      const base = tt("ev_finish", { name: n, time: fmtSec(e.time_sec) }, "Finished {name}: {time}");
      if (e.delta_sec == null) return base;
      return base + " " + (e.delta_sec < 0 ? tt("ev_pr", { d: fmtSec(-e.delta_sec) }, "PR (−{d})") : "(+" + fmtSec(e.delta_sec) + ")");
    }
    case "gap_rebuilt": return tt("ev_gap", { km: e.km, n: e.points }, "Lost stretch rebuilt: {km} km · {n} points");
    case "gap_straight": return tt("ev_gap_straight", { km: e.km }, "GPS gap (no road found): +{km} km straight");
    default: return "";
  }
}

// What the save did, as the source said it: the PRs and the segments the ride was matched on.
function savedNotice(r) {
  if (!r || !r.ok) return null;
  const n = r.segments_passed || 0, prs = r.prs || 0;
  const text = !n ? tt("saved", null, "Ride saved")
    : prs ? tt("saved_prs", { prs, n }, "🏆 {prs} PR · {n} segment(s) matched") : tt("saved_segments", { n }, "{n} segment(s) matched");
  return { text, until: Date.now() + 6000 };
}

// The speed as the source draws it: the whole kilometres huge, the tenth beside them at half the size.
export function speedFig(v, cls, intCls = "cy-sp-int", decCls = "cy-sp-dec") {
  const f = txt("div", cls);
  const n = Math.max(0, Number(v) || 0);
  f.appendChild(txt("span", intCls, String(Math.floor(n))));
  f.appendChild(txt("span", decCls, "." + Math.floor((n * 10) % 10)));
  return f;
}

const TAB_ICONS = {
  control: [["p", "M12 2a10 10 0 0 0-10 10c0 2.4.85 4.6 2.27 6.32"], ["p", "M21.73 18.32A10 10 0 0 0 12 2"], ["p", "M12 12l4-3"], ["c", 12, 12, 1.5, true]],
  map: [["p", "M9 4l-5 2v14l5-2 6 2 5-2V4l-5 2-6-2z"], ["p", "M9 4v14M15 6v14"]],
  ghost: [["p", "M12 2a8 8 0 0 0-8 8v11l3-2 3 2 2-2 3 2 2-2 3 2V10a8 8 0 0 0-8-8z"], ["c", 9.5, 11, 1, true], ["c", 14.5, 11, 1, true]],
};
const ZOOMS = [
  ["far", "40km", [["c", 12, 12, 9], ["p", "M12 3v18M3 12h18"]]],
  ["mid", "5km", [["c", 12, 12, 6], ["c", 12, 12, 2.5, true]]],
  ["near", "200m", [["c", 12, 12, 3, true], ["p", "M12 5V3M12 21v-2M5 12H3M21 12h-2"]]],
];

// The GPS countdown and the end-of-ride question take the whole pane, as in the source: nothing else is drawn.
function overlay(el, cur, ctx, repaint, tick, now) {
  const ov = txt("div", "cy-overlay");
  if (S.endPrompt) {
    const box = txt("div", "cy-end-inner");
    if (S.endPrompt === "main") {
      box.appendChild(txt("div", "cy-end-q", tt("save_q", null, "Save the ride?")));
      box.appendChild(btn("cy-end-btn cy-end-save", tt("save", null, "SAVE"), async () => { S.endPrompt = null; await stopSensors(); const r = await ctx.action("stop", {}); forgetRide(); S.notice = savedNotice(r); }));
      box.appendChild(btn("cy-end-btn cy-end-discard", tt("discard", null, "DISCARD"), () => { S.endPrompt = "confirm"; repaint(); }));
      box.appendChild(btn("cy-end-cancel", tt("keep_riding", null, "Keep riding"), () => { S.endPrompt = null; repaint(); }));
    } else {
      box.appendChild(txt("div", "cy-end-q", tt("discard_q", null, "Are you sure you want to discard it?")));
      box.appendChild(txt("div", "cy-end-sub", tt("discard_sub", null, "The recording will be deleted and cannot be recovered.")));
      box.appendChild(btn("cy-end-btn cy-end-discard", tt("discard_yes", null, "YES, DISCARD"), async () => { S.endPrompt = null; await stopSensors(); await ctx.action("discard", {}); forgetRide(); S.notice = { text: tt("discarded", null, "Ride discarded"), until: Date.now() + 5000 }; }));
      box.appendChild(btn("cy-end-btn cy-end-save", tt("discard_no", null, "NO, GO BACK"), () => { S.endPrompt = "main"; repaint(); }));
    }
    ov.appendChild(box);
  } else {
    ov.appendChild(txt("div", "cy-cd-lbl", tt("calibrating", null, "Calibrating GPS")));
    const num = txt("div", "cy-cd-num", String(Math.ceil((cur.countdown_until_ms - now) / 1000)));
    ov.appendChild(num);
    ov.appendChild(txt("div", "cy-cd-hint", tt("dont_move", null, "Don't move until it starts")));
    tick.push(() => { const s = Math.ceil((cur.countdown_until_ms - Date.now()) / 1000); if (s <= 0) repaint(); else num.textContent = String(s); });
  }
  el.appendChild(ov);
}

export function renderRide(el, d, ctx, repaint) {
  S.ctx = ctx;
  const cur = d.current;
  ensureSensors(cur, ctx, repaint);
  const now = Date.now();
  const tick = [];                                // what moves every second without a data push
  const run = () => {
    clearInterval(el._cyTick);
    if (tick.length) el._cyTick = setInterval(() => { if (!el.isConnected) { clearInterval(el._cyTick); return; } tick.forEach((f) => f()); }, 1000);
  };

  // ── events (entering a segment, a PR, a rebuilt gap): each one said once on this screen ──
  const evs = cur.events || [];
  const maxN = evs.length ? evs[evs.length - 1].n : 0;
  if (S.seenEv === null || S.seenEv.ride !== cur.id) S.seenEv = { ride: cur.id, n: maxN };   // never replay the past
  const fresh = evs.filter((e) => e.n > S.seenEv.n);
  if (fresh.length) { S.seenEv.n = maxN; S.toast = { text: fresh.map(eventText).filter(Boolean).join(" · "), until: now + 5000 }; }

  if (S.endPrompt || now < cur.countdown_until_ms) { overlay(el, cur, ctx, repaint, tick, now); run(); return; }

  if (S.toast && S.toast.until > now) {
    const t = txt("div", "cy-toast", S.toast.text); t.setAttribute("role", "status"); el.appendChild(t);
  }

  const g = cur.ghost || {};
  const tabs = txt("div", "cy-ridetabs");
  tabs.setAttribute("role", "tablist");
  [["control", tt("pane_control", null, "Ride")], ["map", tt("pane_map", null, "Map")], ["ghost", tt("pane_ghost", null, "Ghost")]].forEach(([k, label]) => {
    const flag = k !== "ghost" || S.pane === "ghost" ? "" : (g.inside || []).length ? " is-blink" : g.approach ? " is-approach" : "";
    const b = btn("cy-ridetab" + (S.pane === k ? " is-on" : "") + flag, null, () => { S.pane = k; repaint(); }, label);
    b.setAttribute("role", "tab"); b.setAttribute("aria-selected", S.pane === k ? "true" : "false");
    const ico = txt("span", "cy-ridetab-ico"); ico.appendChild(icon(TAB_ICONS[k])); b.appendChild(ico);
    tabs.appendChild(b);
  });
  el.appendChild(tabs);

  // ── where it is recorded ──
  const rec = recorderOf(cur);
  const where = rec === "here" ? (S.session.background ? tt("here_locked", null, "Recording on this phone — it keeps going with the screen locked.")
    : tt("here", null, "Recording on this screen — keep it open."))
    : rec === "elsewhere" ? tt("elsewhere", null, "Recording on your other screen.")
      : S.error ? tt("no_sensors", { why: S.error }, "This screen cannot read the GPS ({why}).")
        : tt("waiting", null, "Waiting for the screen that records it.");
  el.appendChild(txt("div", "cy-where", where));

  const elapsedNow = () => cur.paused || now < cur.countdown_until_ms ? cur.elapsed_s
    : cur.elapsed_s + Math.max(0, Math.floor((Date.now() - now) / 1000));
  if (S.pane === "control") paneControl(el, cur, ctx, repaint, tick, elapsedNow, d);
  else if (S.pane === "map") paneMap(el, cur, repaint, tick, elapsedNow);
  else paneGhost(el, cur, ctx, repaint, tick, d.segments || [], elapsedNow, d);
  run();
}

const askEnd = (repaint) => () => { S.endPrompt = "main"; repaint(); };

// The segment he is inside, over the speedometer: its clock, his PR and how far ahead or behind it he is.
function ghostBanner(el, cur, tick) {
  const a = cur.ghost.active;
  if (!a) return;
  const b = txt("div", "cy-gh");
  const r1 = txt("div", "cy-gh-row");
  r1.appendChild(txt("span", "cy-gh-flag", "🏁"));
  r1.appendChild(txt("span", "cy-gh-name", a.name || ""));
  b.appendChild(r1);
  const r2 = txt("div", "cy-gh-row");
  const tm = txt("span", "cy-gh-time", fmtSec((Date.now() - a.entered_ms) / 1000));
  r2.appendChild(tm);
  let dl = null;
  if (a.pr_time_sec) {
    r2.appendChild(txt("span", "cy-gh-pr", tt("pr_short", { t: fmtSec(a.pr_time_sec) }, "PR {t}")));
    dl = txt("span", "cy-gh-delta"); r2.appendChild(dl);
  }
  b.appendChild(r2);
  const upd = () => {
    const sec = (Date.now() - a.entered_ms) / 1000;
    tm.textContent = fmtSec(sec);
    if (dl) { const dd = Math.round(sec - a.pr_time_sec); dl.textContent = (dd < 0 ? "−" : "+") + fmtSec(Math.abs(dd)); b.className = "cy-gh " + (dd < 0 ? "is-ahead" : "is-behind"); }
  };
  upd(); tick.push(upd);
  el.appendChild(b);
}

function paneControl(el, cur, ctx, repaint, tick, elapsedNow, d) {
  const pane = txt("div", "cy-control");
  ghostBanner(pane, cur, tick);

  const top = txt("div", "cy-top");
  const sp = txt("div", "cy-speedo" + (cur.paused ? " is-paused" : ""));
  sp.appendChild(txt("div", "cy-lbl", cur.paused ? tt("paused", null, "⏸ paused") : tt("speed_kmh", null, "SPEED (km/h)")));
  sp.appendChild(speedFig(cur.speed_kmh, "cy-speedo-num"));
  top.appendChild(sp);
  const right = txt("div", "cy-top-right");
  right.appendChild(fig("cy-avg", tt("avg_kmh", null, "AVG (km/h)"), cur.avg_speed_kmh != null ? cur.avg_speed_kmh.toFixed(2) : dash));
  right.appendChild(fig("cy-avg", tt("max_kmh", null, "MAX (km/h)"), cur.max_speed_kmh > 0 ? cur.max_speed_kmh.toFixed(2) : dash));
  top.appendChild(right);
  pane.appendChild(top);

  const grid = txt("div", "cy-rgrid");
  const tStat = fig("cy-rstat", tt("time", null, "TIME"), fmtSec(elapsedNow()));
  grid.appendChild(tStat);
  tick.push(() => tStat.set(fmtSec(elapsedNow())));
  grid.appendChild(fig("cy-rstat", tt("dist", null, "DIST"), cur.has_location ? fmtKm(cur.distance_km) : dash, cur.has_location ? "km" : ""));
  grid.appendChild(fig("cy-rstat", tt("alt", null, "ALT"), cur.altitude_m != null ? String(Math.round(cur.altitude_m)) : dash, cur.altitude_m != null ? "m" : ""));
  pane.appendChild(grid);

  // The heart rate against his zone: a number, a needle on the track, a word — never the colour alone; no strap is
  // no reading.
  const hr = txt("div", "cy-card cy-hrz cy-zone-" + cur.zone_status);
  const head = txt("div", "cy-hrz-head");
  const mini = txt("div", "cy-hr-mini");
  mini.appendChild(txt("span", "cy-hr-ico", "♥"));
  mini.appendChild(txt("span", "cy-hr-num", cur.heart_rate != null ? String(cur.heart_rate) : dash));
  mini.appendChild(txt("span", "cy-hr-unit", cur.heart_rate != null ? tt("bpm", null, "bpm")
    : cur.has_heart_rate ? tt("hr_waiting", null, "strap not sending") : tt("hr_none", null, "no heart-rate strap")));
  head.appendChild(mini);
  const word = { in: tt("zone_in", null, "in zone"), below: tt("zone_below", null, "push harder"), above: tt("zone_above", null, "ease off") }[cur.zone_status] || dash;
  head.appendChild(txt("span", "cy-hrz-word", tt("zone_line", { min: cur.zone.min, max: cur.zone.max, word }, "zone {min}–{max} · {word}")));
  hr.appendChild(head);
  const track = txt("div", "cy-track");
  if (cur.heart_rate != null) {
    const needle = txt("i", "cy-needle");
    needle.style.left = (50 + G.zonePosition(cur.heart_rate, cur.zone.min, cur.zone.max) * 25) + "%";
    track.appendChild(needle);
  }
  hr.appendChild(track);
  pane.appendChild(hr);

  const bk = txt("div", "cy-bikerow");                      // the bike this ride is on, changed here or by voice
  bk.setAttribute("data-strip", "1");
  bk.appendChild(txt("span", "cy-muted", tt("riding_on", null, "Bike")));
  bk.appendChild(bikePicker(d, ctx, { current: cur.bike_id }));
  pane.appendChild(bk);

  const acts = txt("div", "cy-actions");
  acts.setAttribute("data-strip", "1");
  acts.appendChild(btn("cy-xl cy-pause", cur.paused ? tt("resume", null, "▶ RESUME") : tt("pause", null, "⏸ PAUSE"),
    () => ctx.action(cur.paused ? "resume" : "pause", {})));
  acts.appendChild(btn("cy-xl cy-end", tt("end", null, "■ FINISH"), askEnd(repaint)));
  pane.appendChild(acts);
  el.appendChild(pane);
}

function paneMap(el, cur, repaint, tick, elapsedNow) {
  const pane = txt("div", "cy-mappane");
  const wrap = txt("div", "cy-mapwrap");
  const box = txt("div", "cy-mapbox");
  wrap.appendChild(box);
  const zc = txt("div", "cy-zoomctl");
  const zl = { far: tt("zoom_far", null, "Far"), mid: tt("zoom_mid", null, "Mid"), near: tt("zoom_near", null, "Near") };
  for (const [k, label, shapes] of ZOOMS) {
    const b = btn(S.zoom === k ? "is-on" : "", null, () => { S.zoom = k; repaint(); }, zl[k]);
    b.appendChild(icon(shapes)); b.appendChild(txt("span", null, label));
    zc.appendChild(b);
  }
  wrap.appendChild(zc);
  const ov = txt("div", "cy-mapov");
  ov.appendChild(fig("", tt("speed_short", null, "KM/H"), String(Math.round(cur.speed_kmh || 0)), "", "cy-ovbig"));
  ov.appendChild(fig("cy-heart", tt("hr_short", null, "♥"), cur.heart_rate != null ? String(cur.heart_rate) : dash, "", "cy-ovbig"));
  ov.appendChild(fig("", tt("dist", null, "DIST"), fmtKm(cur.distance_km), "", "cy-ovbig"));
  const tStat = fig("", tt("time", null, "TIME"), fmtSec(elapsedNow()), "", "cy-ovbig");
  ov.appendChild(tStat);
  tick.push(() => tStat.set(fmtSec(elapsedNow())));
  wrap.appendChild(ov);
  pane.appendChild(wrap);
  pane.appendChild(btn("cy-xl cy-end cy-wide", tt("end_route", null, "■ FINISH RIDE"), askEnd(repaint)));
  el.appendChild(pane);
  const z = { far: 13, mid: 15, near: 18 }[S.zoom] || 15;
  tileMap(box, { lines: [{ pts: cur.route, cls: "cy-route" }], dots: cur.last ? [{ at: cur.last, cls: "cy-me", r: 8 }] : [],
    follow: cur.last ? { at: cur.last, z } : null, fitTo: cur.route }, "live:" + S.zoom + ":" + (cur.last || []).join(","));
}
