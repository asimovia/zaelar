// Cycling — bike rides with the phone's GPS and a heart-rate strap, the ghost rider, segments and their PRs (V2-901).
// Ported from the person's previous app to work the same here. This file is the shell: one navigation transition,
// the frame (a strip of tabs and the body every screen draws in, ./js/kit.js), every screen declared once, and the
// pill back to a ride in flight; the screens are in ./js (the home in ./js/home.js). No network and no map library: data.py answers
// everything through ctx.action, and the maps are OpenStreetMap tiles drawn as plain images.

import { setT, tt, txt, btn } from "./js/util.js";
import { injectStyles } from "./js/styles.js";
import { S, stopSensors, forgetRide, recorderOf, ensureSensors } from "./js/ride.js";
import { LIVE, pageStrip } from "./js/live.js";
import { RIDE } from "./js/ride_page.js";
import { EDITOR } from "./js/segment_editor.js";
import { SEGMENTS } from "./js/segments_list.js";
import { SEGMENT } from "./js/segment_page.js";
import { STATS } from "./js/stats.js";
import { SETUP } from "./js/setup.js";
import { HOME } from "./js/home.js";
import { closeSheet } from "./js/sheet.js";
import { frame, show, tabs } from "./js/kit.js";
import { HISTORY } from "./js/history.js";
import { TABS, ADDRESSES, address, keyOf, makeNav as makeAddresses } from "./js/nav.js";

// The card's navigation (module state: it outlives the re-renders every data push causes). A screen change is ONE
// transition, `go`, whoever asks for it: a tap here, the strip, or a view the brain pushed through `show` (ui.n moved).
// Where the card is lives in ./js/nav.js; the frame and the screens' mount/update in ./js/kit.js.
const NAV = makeAddresses();
const N = { local: {}, cache: {}, seenN: null, running: false, shownKey: null, enriching: false, enrichCount: 0, last: null, nav: null, livePart: null };

function makeNav(el, ctx) {
  const moved = (keep) => { N.local = keep; nav.local = N.local; try { if (ctx.top) ctx.top(); } catch (_) {} nav.repaint(); };
  const nav = {
    local: N.local,
    repaint: () => { if (el.isConnected && N.last) render(el, N.last.data, N.last.ctx); },
    go: (view, p = {}) => {
      const keep = (view === "segments" && p.keepRedo) || view === "editor" ? { redoSeg: N.local.redoSeg, redoName: N.local.redoName } : {};
      if (NAV.go(view, p)) moved(keep); else nav.repaint();
    },
    back: (fallback) => { NAV.back(fallback); moved({}); },
  };
  return nav;
}

function cacheKey() {
  const a = NAV.at, kind = (ADDRESSES[a.view] || {}).needs;
  return kind === "ride" ? "ride:" + a.ride : kind === "segment" ? "segment:" + a.segment : null;
}

// When a page reads its detail again: the saved things moved (a ride renamed by voice, a bike, a new attempt, a
// segment renamed or redrawn, the comparison switched) — ONE fact, `saved_rev`, never rows the state carries.
function stamp(data) {
  return (ADDRESSES[NAV.at.view] || {}).needs ? String(data.saved_rev || "") : "";
}

function load(ctx, repaint, data) {
  const k = cacheKey();
  if (!k) return null;
  const c = N.cache[k];
  if (c && c.stamp === stamp(data) && c.data) return c.data;
  // While a newer read is out the screen keeps what it has (any saved ride moving moves `saved_rev`); a page says
  // the thing is gone only when a read says so.
  if (c && c.pending) return c.data || null;
  N.cache[k] = { pending: true, stamp: stamp(data), data: c && c.data };
  const [kind, id] = k.split(":");
  Promise.resolve(ctx.action(kind === "ride" ? "ride_detail" : "segment_detail", { [kind]: String(id) })).then((r) => {
    N.cache[k] = { data: r && r.ok ? r : { missing: true }, stamp: stamp(data) };
    if (cacheKey() === k) repaint();
  }).catch(() => { N.cache[k] = { data: { missing: true }, stamp: stamp(data) }; repaint(); });
  return (c && c.data) || null;
}

// Every screen, declared once: what it paints. Where it lives in the strip and where back goes are in ./js/nav.js.
export const SCREENS = {
  menu: HOME,
  history: HISTORY,
  ride: RIDE,
  editor: EDITOR,
  segment: SEGMENT,
  segments: SEGMENTS,
  stats: STATS,
  setup: SETUP,
  recording: LIVE,
};

// The strip: one tab per section and the gear, built once, its selection patched on every paint. Hidden on the live
// ride, a mode that takes the whole card; while a ride runs, every other screen carries the pill back to it.
function pill(fr, on, held) {
  if (!fr.pill) {
    fr.pill = txt("div", "cy-pillbar");
    const b = btn("cy-recpill", null, () => N.nav.go("recording", { part: N.livePart }));   // the page he left
    b.appendChild(txt("i", "cy-recdot")); b.appendChild(txt("span"));
    fr.pill.appendChild(b);
    fr.main.insertBefore(fr.pill, fr.body);
  }
  fr.pill.firstChild.lastChild.textContent = held ? tt("held_pill", null, "Held · Save, discard or continue")
    : tt("rec_pill", null, "Recording · Return to ride");     // held: the clock stopped, the choice open (§12.4)
  fr.pill.hidden = !on;
}

function strip(fr, recording) {
  const tab = (ADDRESSES[NAV.at.view] || {}).tab;
  tabs(fr.strip, TABS.map((t) => ({ id: t.view, base: "cy-tab", flag: t.gear ? "cy-tab-gear" : "", ico: t.gear ? "⚙" : "",
    label: tt(t.key, null, t.fb) })), tab, (view) => N.nav.go(view, { fromStrip: true }));
  fr.strip.hidden = !!recording;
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

  const running = !!(d.status === "running" && d.current);
  // The sensor session belongs to this module (./js/ride.js `S`), never to a screen: no screen's mount or unmount
  // starts or stops it. A ride that starts (or is in flight when the card opens) lands on the live ride; he may
  // leave it and come back by the pill. A ride that is over (here or elsewhere) stops what this screen read for it.
  if (running) {
    if (!N.running) NAV.go("recording");
    S.ctx = ctx; ensureSensors(d.current, ctx, nav.repaint);
  } else {
    if (S.session) stopSensors();
    if (S.ride != null || S.kept) forgetRide();
    if (NAV.at.view === "recording") NAV.reset(address("menu"));
  }
  N.running = running;
  // His option «ghost opens by itself»: entering a segment turns the live ride to its ghost page, once per entry.
  const act = running && ((d.current.ghost || {}).active || null), entry = act ? act.id + ":" + act.entered_ms : null;
  if (entry && entry !== N.entered && (d.options || {}).ghost_auto && NAV.at.view === "recording") NAV.go("recording", { part: "ghost", replace: true });
  N.entered = entry;
  const at = NAV.at, live = at.view === "recording";
  if (N.shownKey !== keyOf(at)) closeSheet();          // a sheet belongs to the screen it was opened on
  N.shownKey = keyOf(at);
  strip(fr, live);
  pill(fr, running && !live, running && !!d.current.held);
  // The live ride is one screen whatever page is on: its pages are its `part`, switched in place (never remounted).
  if (live) N.livePart = at.part;
  pageStrip(fr, live, at.part, (part) => (part === "menu" ? nav.go("menu") : nav.go("recording", { part, replace: true })), d.current);
  const args = { d, ctx, nav, at, shown: "", part: at.part, load: () => load(ctx, nav.repaint, d) };
  const scr = SCREENS[at.view] || SCREENS.menu;
  // A screen whose parts switch in place (the live ride, a ride's page) keeps its key whatever part is on.
  show(fr, scr.inPlace ? keyOf({ ...at, part: null }) : keyOf(at), scr, args);
  if (!running) enrich(d, ctx);
  reportShown(ctx, d, at.view, args.shown, at.part);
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
function reportShown(ctx, d, view, shown, part) {
  if (!ctx || typeof ctx.state !== "function") return;
  const cur = d.status === "running" ? d.current : null;
  const phase = !cur ? "idle" : Date.now() < cur.countdown_until_ms ? "countdown" : cur.paused ? "paused" : "running";
  // A live page is reported as its own screen, the address `show` takes for it (one address per page).
  const live = view === "recording", screen = live ? (part || "data") : view in SCREENS ? view : "menu";
  try { Promise.resolve(ctx.state({ phase, recorder: recorderOf(cur), screen, shown: String(shown || "").slice(0, 40),
    part: live ? "" : String(part || "").slice(0, 12) }, { applied: true, of: d })).catch(() => {}); } catch (_) {}
}
