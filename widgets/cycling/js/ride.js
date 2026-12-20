// Cycling: one screen records, including locked-phone batches. Every screen renders the same ride in live.js.
import { tt, fmtSec } from "./util.js";

// Keep screen identity across reloads. Capabilities belong to each claim, independent of token age.
function screenToken() {
  const k = "hb-cycling-owner";
  try { const t = localStorage.getItem(k); if (t) return t; } catch (_) { /* storage blocked */ }
  const t = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
  try { localStorage.setItem(k, t); } catch (_) { /* storage blocked: this page only */ }
  return t;
}

// Persist unsent samples by ride, bounded like the native buffer.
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
  tapped: false, ctx: null, error: null, failedFor: null, zoom: "mid", endPrompt: null, answered: null, seenEv: null, toast: null, notice: null };

// Share one in-flight flush between timer and stop. Only acknowledged batches leave a live ride’s queue.
export function flush() {
  if (!S.flushing) {
    const queue = S.queue;
    S.flushing = sendQueue(queue).finally(() => { if (queue === S.queue) S.flushing = null; });
  }
  return S.flushing;
}
async function sendQueue(queue) {
  S.queue.sort((a, b) => (a.t || 0) - (b.t || 0));   // in time order: the engine takes what is LATER than it has
  while (S.queue.length && S.ctx) {
    const piece = S.queue.slice(0, S.max || S.queue.length);
    let r = null;
    try { r = await S.ctx.action("samples", { recording: S.ride, owner: S.owner, samples: piece }); } catch (_) { r = null; }
    if (queue !== S.queue) return;  // A receipt cannot consume a replacement recording’s samples.
    if (r && r.ok) S.queue.splice(0, piece.length);
    else if (r && r.too_many && r.max > 0 && r.max < piece.length) { S.max = r.max; continue; }
    else if (r && (r.owned_by_another_screen || r.ride_over)) S.queue.length = 0;
    else { keepQueue(); return; }
    keepQueue();
  }
}

function restoreQueue(id) {
  if (S.kept?.ride === id) S.queue.unshift(...S.kept.samples);
  S.kept = null; S.ride = id;
}
// A failed release must not open another native recorder on top of the old one.
async function release(session) {
  try {
    if (await session.stop?.() === false) throw new Error("session still active");
    S.unreleased = null;
    return true;
  } catch (error) {
    console.warn("cycling: sensor release failed", error);
    S.unreleased = session;
    S.error = "unavailable";
    return false;
  }
}
export async function stopSensors() {
  clearInterval(S.flush); S.flush = null;
  keepQueue();
  const queue = S.queue;
  if (!S.stopping && (S.session || S.unreleased)) {
    const session = S.session || S.unreleased;
    S.session = null;
    S.stopping = release(session).finally(() => { S.stopping = null; });
  }
  if (await S.stopping === false || queue !== S.queue) return false;
  keepQueue();
  await flush();
  return true;
}

// Button and remote requests share the same barrier. A failed save leaves the choice open for retry or resume.
export async function finishRide(cur, ctx, act, notice, repaint, request = null) {
  if (S.ending === cur.id || S.finished === cur.id) return;
  let pending = false;
  S.ending = cur.id; S.retry = false;
  try {
    if (S.starting) return;
    if (S.kept?.ride === cur.id) restoreQueue(cur.id);
    if (!await stopSensors()) return;
    if (S.viewRide !== cur.id || (act === "save" && S.queue.length)) return;
    const owner = { token: S.owner, ride: cur.id, request };
    const r = await ctx.action(act, act === "save" ? { owner } : { recording: cur.id });
    if (S.viewRide !== cur.id || !r || !r.ok) return;
    if (r.pending) { pending = true; return; }
    S.finished = cur.id;
    forgetRide();
    S.notice = notice(r);
    // The action answered before the store push. Ask the host for the actual page once, even if the push is lost.
    await ctx.refresh?.();
  } catch (error) {
    console.warn("cycling: could not finish ride", error);
  } finally {
    if (S.ending === cur.id) S.ending = null;
    if (S.viewRide === cur.id && !pending && S.finished !== cur.id) {
      S.retry = true; S.endPrompt = "main"; S.answered = null;
      repaint();
    }
  }
}

export function recordRide(cur, ctx, repaint) {
  S.ctx = ctx;
  // Every screen follows the store, even off the live page. A new ride can arrive without an idle push.
  if (S.viewRide != null && S.viewRide !== cur.id) {
    if (S.session) stopSensors();
    forgetRide();
  }
  if (S.unreleased || S.stopping) {
    (S.stopping || stopSensors()).then(ok => { if (ok) repaint(); });
    return;
  }
  if (S.viewRide !== cur.id || (S.heldSeen && !cur.held)) resetChoice(cur.id);
  S.heldSeen = !!cur.held;
  if (cur.held && !S.endPrompt && S.answered !== cur.id) S.endPrompt = "main";
  if (S.ending === cur.id || S.finished === cur.id) return;
  const request = cur.held && cur.owner === S.owner && cur.save_request;
  if (request && !S.starting && S.request !== request) {
    S.request = request;
    finishRide(cur, ctx, "save", savedNotice, repaint, request);
  } else if (!cur.held || !S.retry) ensureSensors(cur, ctx, repaint);
}

// Setup tests the strap for 30 s. Stop late sessions if setup ended or recording began.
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

function resetChoice(id) {
  S.viewRide = id; S.heldSeen = false; S.retry = false; S.endPrompt = null; S.answered = null; S.request = null;
}

// The ride is over (saved or thrown away, here or elsewhere): what this screen still held for it goes too.
export function forgetRide() {
  resetChoice(null);
  S.queue = []; S.flushing = null; S.ride = null; S.kept = null; keepQueue();
}

// The phone stores the strap, the widget stores its name.
export const strapName = () => { try { return localStorage.getItem("hb-cycling-strap") || ""; } catch (_) { return ""; } };

// Claim only after sensors start, leaving another screen free to record if they fail.
export async function ensureSensors(cur, ctx, repaint) {
  S.max = cur.batch_max || S.max;                    // the engine's own piece size, said in the live row
  if (S.session || S.starting || S.failedFor === cur.id) return;
  if (cur.owner && cur.owner !== S.owner) return;
  const queue = S.queue, tapped = S.tapped;
  S.starting = true; S.tapped = false;
  let session;
  try {
    const dev = await ctx.device();
    if (queue !== S.queue) return;
    const info = await dev.details();
    if (queue !== S.queue || (cur.owner !== S.owner && !tapped && !info.background_sessions)) return;
    const has = (k) => info.sensors && info.sensors[k] && info.sensors[k].available;
    const sensors = ["location", "heart_rate", "altitude"].filter(has);
    const recording = JSON.stringify(["cycling", cur.id, cur.created_ms]);
    session = await dev.activity({ recording, sensors: sensors.length ? sensors : ["location"], label: "", kind: "cycling" },
      (sample) => { if (queue === S.queue && !(sample.t < cur.created_ms)) queue.push(sample); });
    if (queue !== S.queue) return;
    if (!session || session.error) {
      S.error = session?.error || "unavailable"; S.failedFor = cur.id;
    } else {
      const hr = info.sensors?.heart_rate;
      const c = await ctx.action("claim", { recording: cur.id, owner: S.owner, final_batch: true,
        strap: hr?.available && hr.saved_strap ? { name: strapName() } : null });
      if (queue !== S.queue || !c?.ok) return;
      restoreQueue(cur.id);
      S.session = session; S.error = null; S.flush = setInterval(flush, 5000);
    }
  } catch (error) {
    console.warn("cycling: sensor claim failed", error);
    if (queue === S.queue) S.error = "unavailable";
    return;
  } finally {
    if (session && session !== S.session) await release(session);
    S.starting = false;
    // A replacement may have skipped its start while the old claim was in flight.
    if (queue !== S.queue && !S.unreleased) repaint();
  }
  repaint();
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
