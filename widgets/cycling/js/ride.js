// Cycling — the ride being recorded. ONE screen reads the sensors (the one that claims the ride: the phone app, or
// the screen where he tapped Start); every other screen shows the same figures from data.py. In the phone app the
// reading goes on with the screen locked (ctx.device().activity()) and the missed samples arrive in one batch.
// What he sees while it records is ./live.js: one screen, three pages.

import { tt, fmtSec } from "./util.js";

// This screen's token, kept in the screen's own storage (localStorage): a new page or a new start of the phone app is
// still the screen that owns its ride — it re-attaches by itself (`ensureSensors`: the owner needs no tap) and goes on
// recording, never asked about it. Storage blocked: a token for this page only (the ride is then ended by Stop like
// any other, from whichever screen).
function screenToken() {
  const k = "hb-cycling-owner";
  try { const t = localStorage.getItem(k); if (t) return t; } catch (_) { /* storage blocked */ }
  const t = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
  try { localStorage.setItem(k, t); } catch (_) { /* storage blocked: this page only */ }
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
export const S = { owner: screenToken(), session: null, starting: false, queue: [], kept, ride: null, flush: null, flushing: null, max: 0,
  tapped: false, ctx: null, error: null, failedFor: null, want: null, zoom: "mid", endPrompt: null, answered: null, seenEv: null, toast: null, notice: null };

// The queue goes in pieces the engine takes WHOLE (its `batch_max`, said by the engine when a piece is too big), front
// first; a piece leaves the queue only when the engine says it took it. A ride that is over, or recorded by another
// screen, ends what this screen still held for it; anything else (no answer, an error) keeps the piece for the next
// beat. One flush at a time: the 5-s beat and a stop never send the same samples twice.
export function flush() {
  if (!S.flushing) S.flushing = sendQueue().finally(() => { S.flushing = null; });
  return S.flushing;
}
async function sendQueue() {
  S.queue.sort((a, b) => (a.t || 0) - (b.t || 0));   // in time order: the engine takes what is LATER than it has
  while (S.queue.length && S.ctx) {
    const piece = S.queue.slice(0, S.max || S.queue.length);
    let r = null;
    try { r = await S.ctx.action("samples", { owner: S.owner, samples: piece }); } catch (_) { r = null; }
    if (r && r.ok) S.queue.splice(0, piece.length);
    else if (r && r.too_many && r.max > 0 && r.max < piece.length) { S.max = r.max; continue; }
    else if (r && (r.owned_by_another_screen || r.ride_over)) S.queue = [];
    else { keepQueue(); return; }
    keepQueue();
  }
}

export async function stopSensors() {
  const s = S.session; S.session = null;
  if (s && s.stop) await s.stop();
  await flush();
  clearInterval(S.flush); S.flush = null;
}

// A test of the strap outside a ride (Setup): its own short session on the device door, held by this module (`S.test`),
// stopped after 30 s, when he leaves Setup or when a ride starts. While a ride reads the strap there is no test.
// A test is one turn of `S.testing`: a stop (he left Setup, a ride started) ends it at once, and a session that
// arrives after its turn ended — or once a ride reads the strap — is stopped, never kept by nobody.
export async function testHeart(ctx, onBpm, onFail) {
  if (S.session || S.starting) { onFail("busy"); return; }
  await stopHeartTest();
  const me = S.testing = {}, gone = () => S.testing !== me || S.session || S.starting;
  let got = false;
  const dev = await ctx.device();
  if (gone()) return;
  const r = await dev.activity({ sensors: ["heart_rate"], label: "", kind: "cycling" },
    (x) => { if (!gone() && x && x.kind === "heart_rate" && x.bpm) { got = true; onBpm(Math.round(x.bpm)); } });
  if (gone()) { if (r && r.stop) await r.stop(); return; }
  if (!r || r.error) { S.testing = null; onFail((r && r.error) || "unavailable"); return; }
  S.test = r;
  S.testEnd = setTimeout(() => { onFail(got ? "ended" : "none"); stopHeartTest(); }, 30000);
}
export async function stopHeartTest() {
  clearTimeout(S.testEnd); const t = S.test; S.test = null; S.testing = null;
  if (t && t.stop) await t.stop();
}

// The ride is over (saved or thrown away, here or elsewhere): what this screen still held for it goes too.
export function forgetRide() { S.queue = []; S.ride = null; S.kept = null; S.want = null; keepQueue(); }

// Started ONLY for a ride he began: his tap here, or — in the phone app — his request (the app he carries).
// The sensors start FIRST and the claim follows, as in Activity: a screen whose sensors fail never holds the ride,
// so another screen (the phone) can still take it. A failure is not retried for the same ride.
// The name the widget gave the strap this phone uses (the phone app keeps the strap itself: `saved_strap`).
export const strapName = () => { try { return localStorage.getItem("hb-cycling-strap") || ""; } catch (_) { return ""; } };

export async function ensureSensors(cur, ctx, repaint) {
  S.max = cur.batch_max || S.max;                    // the engine's own piece size, said in the live row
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
      const hr = info.sensors && info.sensors.heart_rate;   // a strap chosen on this phone: the card looks for it
      const c = await ctx.action("claim", { owner: S.owner, strap: hr && hr.available && hr.saved_strap ? { name: strapName() } : null });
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

export function eventText(e) {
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
    case "lap": return tt("ev_lap", { n: e.n }, "Lap {n}");
    case "auto_pause": return tt("ev_auto_pause", null, "Auto-paused: standing still");
    case "auto_resume": return tt("ev_auto_resume", null, "Moving again");
    default: return "";
  }
}

// What the save did, as the source said it: the PRs and the segments the ride was matched on.
// What a save says: saved (and its segments), its still ends cut in figures (§12.10, N4), or that nothing was kept.
export function savedNotice(r) {
  if (!r || !r.ok) return null;
  if (r.not_kept) return { text: tt("not_kept", null, "Not kept: nothing was recorded (no distance, no moving time)."), until: Date.now() + 8000 };
  const n = r.segments_passed || 0, prs = r.prs || 0, c = r.still_cut;
  const text = (!n ? tt("saved", null, "Ride saved")
    : prs ? tt("saved_prs", { prs, n }, "🏆 {prs} PR · {n} segment(s) matched") : tt("saved_segments", { n }, "{n} segment(s) matched"))
    + (c && c.start ? " · " + tt("saved_cut", { start: c.start, end: c.end }, "Standing cut: {start} at the start, {end} at the end") : "");
  return { text, until: Date.now() + 8000 };
}
