// Cycling — bike rides with the phone's GPS and a heart-rate strap, the ghost rider, segments and their PRs (V2-901).
// Ported from the person's previous app to work the same here. This file is the shell: one navigation transition,
// the frame (a strip of tabs and the body every screen draws in, ./js/kit.js), every screen declared once, and the
// pill back to a ride in flight; the screens are in ./js (the home in ./js/home.js). No network and no map library: data.py answers
// everything through ctx.action, and the maps are OpenStreetMap tiles drawn as plain images.

import { setT, tt, txt, btn, topbar } from "./js/util.js";
import { injectStyles } from "./js/styles.js";
import { S, renderRide, stopSensors, forgetRide, recorderOf, ensureSensors } from "./js/ride.js";
import { renderDetail } from "./js/detail.js";
import { renderPicker, renderEditor, renderRanking, renderSegment } from "./js/segments.js";
import { renderBikes } from "./js/bikes.js";
import { HOME } from "./js/home.js";
import { closeSheet } from "./js/sheet.js";
import { frame, show, legacy } from "./js/kit.js";
import { renderHistory } from "./js/history.js";
import { TABS, ADDRESSES, address, keyOf, makeNav as makeAddresses } from "./js/nav.js";

// The card's navigation (module state: it outlives the re-renders every data push causes). A screen change is ONE
// transition, `go`, whoever asks for it: a tap here, the strip, or a view the brain pushed through `show` (ui.n moved).
// Where the card is lives in ./js/nav.js; the frame and the screens' mount/update in ./js/kit.js.
const NAV = makeAddresses();
const N = { local: {}, cache: {}, seenN: null, running: false, shownKey: null, enriching: false, enrichCount: 0, last: null, nav: null };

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
// `legacy` marks the ones not yet written mount-once (./js/kit.js); their count only goes down.
export const SCREENS = {
  menu: HOME,
  history: page((box, a) => renderHistory(box, a.d, a.ctx, a.nav)),
  ride: detailed((box, det, a) => renderDetail(box, det, a.ctx, a.nav, a.d), rideName),
  editor: detailed((box, det, a) => renderEditor(box, det, a.ctx, a.nav), rideName),
  segment: detailed((box, det, a) => renderSegment(box, det, a.ctx, a.nav, a.d), (det) => det.segment.name || ""),
  segments: page((box, a) => renderPicker(box, a.d, a.ctx, a.nav)),
  ranking: page((box, a) => { renderRanking(box, a.d, a.ctx, a.nav); a.shown = (N.local.ranking || {}).name || ""; }),
  bikes: page((box, a) => renderBikes(box, a.d, a.ctx, a.nav,
    topbar(tt("back", null, "Back"), () => a.nav.back("menu"), tt("bikes", null, "Bikes")))),
  recording: legacy((box, a) => {                // its back row, except under the countdown and the end question,
    const cur = a.d.current || {};                 // which stay the only thing drawn while they are up
    if (!S.endPrompt && !(Date.now() < cur.countdown_until_ms))
      box.appendChild(topbar(tt("back", null, "Back"), () => a.nav.back("menu"), tt("recording", null, "Recording")));
    renderRide(box, a.d, a.ctx, a.nav.repaint);
  }),
};

// The strip: one tab per section and the gear, built once, its selection patched on every paint. Hidden on the live
// ride, a mode that takes the whole card; while a ride runs, every other screen carries the pill back to it.
function pill(fr, on) {
  if (!fr.pill) {
    fr.pill = txt("div", "cy-pillbar");
    const b = btn("cy-recpill", null, () => N.nav.go("recording"));
    b.appendChild(txt("i", "cy-recdot")); b.appendChild(txt("span"));
    fr.pill.appendChild(b);
    fr.frame.insertBefore(fr.pill, fr.body);
  }
  fr.pill.firstChild.lastChild.textContent = tt("rec_pill", null, "Recording · Return to ride");
  fr.pill.hidden = !on;
}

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
  const at = NAV.at, live = at.view === "recording";
  if (N.shownKey !== keyOf(at)) closeSheet();          // a sheet belongs to the screen it was opened on
  N.shownKey = keyOf(at);
  strip(fr, live);
  pill(fr, running && !live);
  const args = { d, ctx, nav, shown: "" };
  show(fr, keyOf(at), SCREENS[at.view] || SCREENS.menu, args);
  if (!running) enrich(d, ctx);
  reportShown(ctx, d, at.view === "ranking" ? "segment" : at.view, args.shown);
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
