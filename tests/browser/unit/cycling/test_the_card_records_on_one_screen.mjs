// V2-901 — the cycling card's half: the phone app claims a voice-started ride and reads location, heart rate and
// altitude (only what the device has); a desktop browser only reflects it unless he tapped Start there; a saved ride
// stops the sensors; a view the brain pushes (ui.n) opens that ride's page through `ride_detail`; the card reports
// what it shows; the ghost's arithmetic puts each earlier attempt ahead or behind.
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../../../..");

function fakeDom() {
  const mk = (tag) => {
    const e = { tag, children: [], className: "", style: {}, isConnected: true, attrs: {}, _t: "", value: "", disabled: false,
      classList: { add(c) { e.className += " " + c; }, remove() {}, contains: (c) => e.className.split(" ").includes(c) },
      appendChild(c) { this.children.push(c); return c; }, insertBefore(c) { this.children.unshift(c); return c; },
      setAttribute(k, v) { this.attrs[k] = v; }, querySelectorAll() { return []; }, remove() {},
      getBoundingClientRect() { return { left: 0, top: 0 }; }, setPointerCapture() {}, clientWidth: 360, clientHeight: 240,
      get firstChild() { return this.children[0] || null; }, get lastChild() { return this.children[this.children.length - 1] || { textContent: "" }; },
    };
    Object.defineProperty(e, "textContent", { get() { return e._t + e.children.map((c) => c.textContent || "").join(""); },
      set(v) { e._t = v == null ? "" : String(v); e.children = []; } });
    return e;
  };
  globalThis.document = { getElementById: () => null, createElement: mk, createElementNS: (_, t) => mk(t), head: mk("head") };
}
fakeDom();
const mem = () => { const m = new Map(); return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k) }; };
globalThis.localStorage = mem(); globalThis.sessionStorage = mem();
const tick = () => new Promise((r) => setTimeout(r, 0));
const find = (n, pred) => { if (pred(n)) return n; for (const c of n.children || []) { const f = find(c, pred); if (f) return f; } return null; };

function screen(native, sensors = ["location", "heart_rate", "altitude", "motion"]) {
  const calls = [], states = [];
  let started = 0, stopped = 0;
  const avail = Object.fromEntries(sensors.map((k) => [k, { available: true, saved_strap: k === "heart_rate" }]));
  const dev = {
    details: async () => ({ platform: native ? "ios" : "web", background_sessions: native, sensors: native ? avail : { location: { available: true } } }),
    activity: async (o) => { started++; calls.push(["activity", o.sensors]); return { background: native, stop: async () => { stopped++; } }; },
  };
  const ctx = { t: null, lang: "en", device: async () => dev, top() {},
    state: async (patch) => { states.push(patch); },
    action: async (name, p) => {
      calls.push([name, p]);
      if (name === "segment_detail") return { ok: true, segment: { id: 8, name: "Hill" } };
      if (name === "ride_detail") return { ok: true, ride: { id: 3, name: "Coast", started_at: "2026-11-12T08:00:00Z", distance_km: 20, duration_sec: 3600 },
        route: [[41.4, 2.1, 10], [41.41, 2.1, 12]], hr: [], elevation: [], stats: null, splits: [], attempts: [], gaps: [], trackpoint_count: 2 };
      return { ok: true };
    } };
  return { ctx, calls, states, get started() { return started; }, get stopped() { return stopped; } };
}

const now = Date.now();
const running = (owner) => ({ status: "running", ui: { view: "recording", n: 1 }, segments: [], rides: [],
  current: { id: 7, owner, countdown_until_ms: now - 10_000, started_ms: now - 10_000, paused: false, elapsed_s: 10, distance_km: 0.05,
    speed_kmh: 20, avg_speed_kmh: 18, max_speed_kmh: 22, altitude_m: 12, heart_rate: null, has_heart_rate: false,
    zone: { min: 120, max: 140 }, zone_status: "idle", has_location: true, route: [], last: [41.4, 2.1], events: [],
    ghost: { inside: [], nearby: [], selected: null, approach: null, active: null, attempts: [] } } });

// The desktop browser: a ride started by voice elsewhere is only reflected — no claim, no sensors.
{
  const m = await import(join(ROOT, "widgets/cycling/widget.js") + "?desk");
  const s = screen(false);
  m.render(document.createElement("div"), running(null), s.ctx);
  await tick(); await tick();
  assert.equal(s.calls.filter((c) => c[0] === "claim").length, 0, "a desktop never claims what it did not start");
  assert.equal(s.started, 0);
  assert.deepEqual(s.states.at(-1), { phase: "running", recorder: "none", screen: "data", row_id: "", shown: "", part: "" });
}

// A viewer can miss idle. Even identical overlays must bind their controls to the new ride.
{
  const m = await import(join(ROOT, "widgets/cycling/widget.js") + "?viewer");
  const { S } = await import(join(ROOT, "widgets/cycling/js/ride.js"));
  const s = screen(false), el = document.createElement("div");
  const paint = (id, held) => {
    const d = running("another");
    Object.assign(d.current, { id, held });
    m.render(el, d, s.ctx);
  };
  const button = (name) => find(el, (n) => n.classList.contains("cy-end-" + name));
  for (const [control, action] of [["cy-pause", "pause"], ["cy-lap", "lap"]]) {
    paint(29, false);
    const key = find(el, n => n.classList.contains(control));
    const count = s.calls.length;
    key.onpointerdown?.();
    paint(30, false);
    key.onclick({ detail: 1 });
    assert.equal(s.calls.length, count, "a press on a previous ride must not affect its successor");
    key.onpointerdown?.();
    key.onclick({ detail: 1 });
    assert.deepEqual(s.calls.at(-1), [action, { recording: 30 }]);
  }
  paint(31, true);
  button("discard").onclick();
  paint(31, true);
  assert.equal(S.endPrompt, "confirm");
  paint(32, false);
  assert.equal(S.endPrompt, null, "a new ride never inherits a discard confirmation");
  paint(32, true);
  paint(33, true);
  button("continue").onclick();
  assert.equal(S.answered, 33);
  assert.deepEqual(s.calls.at(-1), ["resume", { recording: 33 }]);
  paint(33, true);
  assert.equal(S.endPrompt, null);
  paint(33, false);
  paint(33, true);
  let resolveSave;
  s.ctx.action = () => new Promise((resolve) => { resolveSave = resolve; });
  const saving = button("save").onclick();
  await tick();
  paint(34, false);
  resolveSave({ ok: false });
  await saving;
  assert.equal(S.endPrompt, null, "a late failure belongs to the previous ride");
  paint(34, true);
  assert.ok(button("save"));
  s.ctx.action = async (act, p) => { s.calls.push([act, p]); return { ok: false }; };
  button("discard").onclick();
  await button("discard").onclick();
  assert.deepEqual(s.calls.at(-1), ["discard", { recording: 34 }]);
  m.render(el, { status: "idle", ui: { view: "history", n: 2 }, rides: [], segments: [] }, s.ctx);
  assert.equal(S.endPrompt, null);
}

// The phone app: the voice-started ride is claimed and read; saving it stops the sensors and opens the history.
{
  const m = await import(join(ROOT, "widgets/cycling/widget.js") + "?phone");
  const s = screen(true, ["location", "heart_rate", "motion"]);
  const el = document.createElement("div");
  localStorage.setItem("hb-cycling-strap", "Polar H10");
  m.render(el, running(null), s.ctx);
  await tick(); await tick(); await tick();
  assert.ok(s.calls.some((c) => c[0] === "claim"), "the phone app claims the ride");
  assert.deepEqual(s.calls.find((c) => c[0] === "claim")[1].strap, { name: "Polar H10" }, "the strap chosen on this phone is said");
  localStorage.removeItem("hb-cycling-strap");
  assert.deepEqual(s.calls.find((c) => c[0] === "activity")[1], ["location", "heart_rate"], "only what this phone has");
  const away = running(null); away.ui = { view: "menu", n: 3 }; away.current.owner = s.calls.find((c) => c[0] === "claim")[1].owner;
  m.render(el, away, s.ctx); m.render(el, { ...away, ui: { view: "recording", part: "map", n: 4 } }, s.ctx); await tick();
  assert.equal(s.stopped, 0, "leaving the live screen or turning its page never stops the sensors");
  assert.equal(s.calls.filter((c) => c[0] === "activity").length, 1, "nor starts them again");
  m.render(el, { status: "idle", ui: { view: "history", n: 5 }, rides: [], segments: [], zone: { defaults: {} } }, s.ctx);
  await tick(); await tick();
  assert.equal(s.stopped, 1, "a saved ride stops the sensors");
  assert.equal(s.states.at(-1).screen, "history");
}

// A silent ride (V2-961 §12.5): no screen shows a face of its own for it. The phone that holds its session (locked,
// its samples not sent yet) keeps the live ride; a screen that does not record it is a viewer: the ONE state line says
// since when nothing came, and its controls are the normal ones.
{
  const silent = (owner) => { const d = running(owner);
    Object.assign(d.current, { idle_s: 700, stale_after_s: 15, fix_age_s: 700, last_sample_ms: Date.UTC(2026, 11, 9, 17, 42) }); return d; };
  const ov = (el) => find(el, (n) => (n.className || "").includes("cy-overlay"));
  const line = (el) => find(el, (n) => (n.className || "").split(" ").includes("cy-state"));
  const ctl = (el) => find(el, (n) => (n.className || "").split(" ").includes("cy-actions"));
  const m = await import(join(ROOT, "widgets/cycling/widget.js") + "?silent");
  const s = screen(true, ["location"]);
  const el = document.createElement("div");
  m.render(el, running(null), s.ctx);
  await tick(); await tick(); await tick();
  const me = s.calls.find((c) => c[0] === "claim")[1].owner;
  m.render(el, silent(me), s.ctx); await tick();
  assert.equal(ov(el).hidden, true, "the phone that records a silent ride is never asked about it");
  assert.equal(line(el).textContent, "No GPS", "on the recording screen a stale fix is lost GPS, said once");
  assert.ok(line(el).className.includes("is-warn"));
  assert.equal(find(el, (n) => (n.className || "").includes("cy-hrz")).hidden, true, "no strap: no heart card");
  const sp = () => find(el, (n) => (n.className || "").split(" ").includes("cy-lspeed"));
  assert.ok(sp().className.includes("is-dim"), "lost GPS: the 0 is dimmed");
  // Standing at a light: the phone sends no position while it does not move. The recorder says its last fix was
  // already about nothing (`still`): 0, undimmed, and no line — never «No GPS» at every stop.
  { const d = silent(me); Object.assign(d.current, { speed_kmh: 0.4, still: true }); m.render(el, d, s.ctx); await tick(); }
  assert.equal(line(el).hidden, true, "standing is not lost GPS");
  assert.ok(!sp().className.includes("is-dim"), "standing: 0, undimmed");
  const d = await import(join(ROOT, "widgets/cycling/widget.js") + "?silent-desk");
  const desk = document.createElement("div");
  d.render(desk, silent("another-phone"), screen(false).ctx); await tick();
  assert.equal(ov(desk).hidden, true, "a viewer shows no face for a silent ride");
  assert.ok(line(desk).textContent.startsWith("No data since "), line(desk).textContent);
  assert.equal(line(desk).hidden, false); assert.equal(ctl(desk).hidden, false, "the viewer keeps the normal controls");
}

// A new page or a new start of the phone app: the owner token lives in the screen's own storage, so the screen that
// owns the ride re-attaches by itself — no tap, no question — and goes on recording.
{
  const R = await import(join(ROOT, "widgets/cycling/js/ride.js"));
  assert.equal(localStorage.getItem("hb-cycling-owner"), R.S.owner, "the token outlives the page");
  await R.stopSensors(); R.forgetRide(); R.S.failedFor = null;
  const m = await import(join(ROOT, "widgets/cycling/widget.js") + "?reattach");
  const s = screen(false), el = document.createElement("div");
  m.render(el, running(R.S.owner), s.ctx); await tick(); await tick(); await tick();
  assert.equal(s.calls.find((c) => c[0] === "claim")[1].final_batch, true);
  assert.equal(s.started, 1, "the owner reads its sensors again by itself");
  assert.equal(s.calls.find((c) => c[0] === "claim")[1].owner, R.S.owner);
  assert.equal(s.calls.find((c) => c[0] === "claim")[1].strap, null, "no strap chosen on this screen: the claim says none");
  await R.stopSensors(); R.forgetRide();
}

// A view the brain pushes: «show me the coast ride» → ui.n moves → the card asks for that ride's page and paints it.
{
  const m = await import(join(ROOT, "widgets/cycling/widget.js") + "?push");
  const s = screen(false);
  const el = document.createElement("div");
  const base = { status: "idle", rides: [{ id: 3, name: "Coast", started_at: "2026-11-12T08:00:00Z" }], segments: [], zone: { defaults: {} } };
  m.render(el, { ...base, ui: { view: "menu", n: 4 } }, s.ctx);
  m.render(el, { ...base, ui: { view: "ride", ride: 3, n: 5 } }, s.ctx);
  await tick(); await tick(); await tick();
  assert.deepEqual(s.calls.find((c) => c[0] === "ride_detail")[1], { ride: "3" });
  assert.ok(find(el, (n) => n.tag === "h3" && n.textContent === "Coast"), "the ride's page is painted");
  assert.deepEqual(s.states.at(-1), { phase: "idle", recorder: "none", screen: "ride", shown: "Coast", row_id: "3", part: "figures" });
  const switchTab = (index, part, row) => {
    const tab = find(el, (n) => n.className === "cy-ptabs").children[index];
    tab.onclick();
    assert.equal(tab.attrs["aria-selected"], "true");
    assert.equal(s.states.at(-1).part, part);
    assert.equal(s.states.at(-1).row_id, row);
  };
  switchTab(2, "splits", "3");
  m.render(el, { ...base, ui: { view: "segment", segment: 8, part: "trend", n: 6 } }, s.ctx);
  assert.equal(s.states.at(-1).row_id, "");
  assert.equal(s.states.at(-1).part, "");
  await tick();
  assert.equal(s.states.at(-1).part, "trend");
  assert.equal(s.states.at(-1).shown, "Hill");
  switchTab(0, "ranking", "8");
}

// The ghost's arithmetic: halfway through a 600 m segment after 60 s, a 100-s PR is 10 s ahead, a 140-s ride 10 s behind.
{
  const G = await import(join(ROOT, "widgets/cycling/js/ghost.js"));
  const g = { active: { entered_ms: 0, distance_m: 600, dist_accum: 300 }, attempts: [{ id: 1, time_sec: 100, is_pr: 1 }, { id: 2, time_sec: 140 }] };
  const r = G.competitors(g, 60_000);
  assert.deepEqual(r.map((c) => c.deltaSec), [10, -10]);
  assert.equal(G.progressPct(g.active), 50);
  assert.equal(G.staff(r).length, 2); assert.equal(G.myY(r), 50);
}
// No coverage on the road: a batch the engine did not take is kept on this screen (and in storage, for a reload of
// the web view) and sent with the next one; once taken, nothing is left behind.
{
  const R = await import(join(ROOT, "widgets/cycling/js/ride.js"));
  let up = false; const sent = [];
  R.S.ctx = { action: async (name, p) => { if (!up) throw new Error("offline"); sent.push(p.samples.length); return { ok: true }; } };
  R.S.ride = 9; R.S.queue.splice(0, R.S.queue.length, { seq: 1 }, { seq: 2 });
  await R.flush();
  assert.equal(R.S.queue.length, 2, "an unsent batch is kept");
  assert.equal(JSON.parse(localStorage.getItem("hb-cycling-queue")).samples.length, 2, "and survives a reload");
  R.S.queue.push({ seq: 3 }); up = true;
  await R.flush();
  assert.deepEqual(sent, [3]); assert.equal(localStorage.getItem("hb-cycling-queue"), null);
  R.forgetRide();
}
// A long silence sends in pieces the engine takes WHOLE: a piece too big is refused whole and the screen splits by the
// engine's own size; a piece leaves the queue only when the engine says it took it; a failed piece stays, in order.
{
  const R = await import(join(ROOT, "widgets/cycling/js/ride.js"));
  const took = []; let fail = 0;
  R.S.max = 0; R.S.ride = 9;
  R.S.ctx = { action: async (name, p) => {
    if (p.samples.length > 3) return { ok: false, too_many: true, max: 3, taken: 0 };
    if (fail-- > 0) return { ok: false, error: "timeout" };
    took.push(...p.samples.map((x) => x.seq)); return { ok: true, taken: p.samples.length }; } };
  R.S.queue.splice(0, R.S.queue.length, ...Array.from({ length: 8 }, (_, i) => ({ seq: i + 1 })));
  await R.flush();
  assert.deepEqual(took, [1, 2, 3, 4, 5, 6, 7, 8], "every sample taken, in order, in pieces of the engine's size");
  assert.equal(R.S.max, 3); assert.equal(R.S.queue.length, 0);
  R.S.queue.push({ seq: 9 }, { seq: 10 }, { seq: 11 }, { seq: 12 }); fail = 1;
  await R.flush();
  assert.deepEqual(R.S.queue.map((x) => x.seq), [9, 10, 11, 12], "a piece the engine did not take stays, nothing after it jumps ahead");
  await R.flush();
  assert.deepEqual(took.slice(8), [9, 10, 11, 12]); assert.equal(R.S.queue.length, 0);
  R.S.queue.push({ seq: 2, t: 20 }, { seq: 3, t: 30 }, { seq: 1, t: 10 }, { seq: 4, t: 40 }); took.length = 0;
  await R.flush();                                   // a kept copy put in front of live ones: sent in time order
  assert.deepEqual(took, [1, 2, 3, 4], "a queue out of order arrives whole, in time order");
  R.S.ctx = { action: async () => ({ ok: false, error: "no ride is being recorded", ride_over: true }) };
  R.S.queue.push({ seq: 13 }); await R.flush();
  assert.equal(R.S.queue.length, 0, "a ride that is over takes what was held for it");
  R.forgetRide(); R.S.max = 0;
}
console.log("ok");
// A final batch must arrive before save. Failed delivery and a rejected save both allow a retry.
{
  const { S, finishRide, recordRide } = await import(join(ROOT, "widgets/cycling/js/ride.js"));
  const calls = [], cur = { id: 21, held: true, owner: S.owner, save_request: "pending-8", events: [] };
  S.ride = cur.id; S.queue.push({ t: 1 });
  const ctx = { action: async (name, p) => {
    calls.push(name);
    if (calls.length === 1) throw new Error("offline");
    if (name === "save") assert.equal(p.owner.ride, cur.id);
    return { ok: calls.length !== 3, saved: true };
  } };
  const retry = () => finishRide(cur, ctx, "save", () => null, () => {});
  recordRide(cur, ctx, () => {});
  await tick();
  assert.deepEqual(calls, ["samples"]);
  assert.equal(JSON.parse(localStorage.getItem("hb-cycling-queue")).samples.length, 1);
  assert.ok(S.retry);
  recordRide(cur, ctx, () => {});
  assert.deepEqual(S.queue, [{ t: 1 }], "a repaint preserves the failed batch");
  assert.ok(S.retry);
  await retry();
  assert.deepEqual(calls, ["samples", "samples", "save"]);
  assert.equal(S.ride, cur.id); assert.ok(S.retry);
  await retry();
  assert.deepEqual(calls, ["samples", "samples", "save", "save"]);
  assert.equal(S.ride, null);
  let reply;
  recordRide({ ...cur, id: 22 }, { action: async (_, p) => { reply = p.owner; return { ok: true }; } }, () => {});
  await tick();
  assert.deepEqual(reply, { token: S.owner, ride: 22, request: cur.save_request });
}

// A voice save ends on the store's page even if the last notification never arrives.
for (const pushed of [false, true]) {
  const { S } = await import(join(ROOT, "widgets/cycling/js/ride.js"));
  const m = await import(join(ROOT, "widgets/cycling/widget.js") + "?finish=" + pushed);
  const el = document.createElement("div"), s = screen(false), held = running(S.owner);
  const id = pushed ? 43 : 42;
  Object.assign(held.current, { id, paused: true, held: true, save_request: "finish-" + id });
  let reply, reads = 0;
  const action = s.ctx.action;
  s.ctx.action = (name, p) => name === "save" ? new Promise(resolve => { reply = resolve; }) : action(name, p);
  const paintSaved = () => m.render(el, { status: "idle", ui: { view: "ride", ride: id, n: 2 },
    rides: [], segments: [] }, s.ctx);
  s.ctx.refresh = () => { reads++; paintSaved(); };
  m.render(el, held, s.ctx);
  await tick();
  m.render(el, held, s.ctx);
  assert.equal(s.states.at(-1).phase, "paused");
  if (pushed) paintSaved();
  reply({ ok: true, saved: true, ride: id, status: "idle" });
  await tick();
  assert.equal(s.states.at(-1).phase, "idle");
  assert.equal(s.states.at(-1).screen, "ride");
  assert.ok(find(el, n => n.tag === "h3" && n.textContent === "Coast"));
  assert.equal(reads, pushed ? 0 : 1);
}

// A replacement can arrive without idle, even while the old screen has a request in flight.
for (const delayed of ["samples", "claim", "stop"]) {
  const R = await import(join(ROOT, "widgets/cycling/js/ride.js") + "?handoff=" + delayed);
  const callbacks = [], stopped = [], calls = [];
  let release;
  const ctx = screen(true).ctx;
  const dev = await ctx.device();
  dev.activity = async (_, receive) => {
    const index = callbacks.push(receive);
    assert.equal(_.recording, JSON.stringify(["cycling", id, id === 61 ? 1 : 3]));
    return { stop: async () => {
      stopped.push(index);
      if (delayed === "stop" && index === 1) await new Promise(resolve => { release = resolve; });
    } };
  };
  ctx.action = async (name, payload) => {
    calls.push([name, payload.recording]);
    if (name === delayed && !release) return new Promise(resolve => { release = resolve; });
    return { ok: true };
  };
  let id = 61;
  const paint = () => R.recordRide({ id, owner: R.S.owner, created_ms: id === 61 ? 1 : 3 }, ctx, paint);
  paint(); await tick();
  callbacks[0]({ t: 1 });
  if (delayed === "samples") R.flush();
  id++;
  paint();
  if (delayed === "stop") {
    assert.equal(callbacks.length, 1, "the native session has not stopped yet");
    release();
  }
  if (delayed === "claim") release({ ok: true });
  await tick();
  assert.deepEqual(stopped, [1]);
  assert.deepEqual(calls.filter(([op]) => op === "claim"), [["claim", 61], ["claim", 62]]);
  callbacks[0]({ t: 2 });
  callbacks[1]({ t: 2 });  // A native drain still contains the previous ride.
  callbacks[1]({ t: 3 });
  if (delayed === "samples") { release({ ok: true }); await tick(); }
  assert.deepEqual(R.S.queue, [{ t: 3 }]);
  await R.flush();
  assert.deepEqual(calls.at(-1), ["samples", 62]);
  assert.equal(R.S.queue.length, 0);
  await R.stopSensors();
}

// An old desktop eligibility check finishing after a replacement must wake the new owner.
{
  const R = await import(join(ROOT, "widgets/cycling/js/ride.js") + "?details");
  const ctx = screen(false).ctx, dev = await ctx.device();
  let release, current = { id: 71 };
  ctx.device = () => new Promise(resolve => { release = resolve; });
  const paint = () => R.recordRide(current, ctx, paint);
  paint();
  current = { id: 72 };
  R.S.tapped = true;
  ctx.device = async () => dev;
  paint();
  release(dev);
  await tick();
  assert.equal(R.S.ride, 72);
  await R.stopSensors();
}

// A refused or disconnected claim releases the candidate and waits for another host update.
for (const failure of ["offline", "refused"]) {
  const R = await import(join(ROOT, "widgets/cycling/js/ride.js") + "?failure=" + failure);
  const s = screen(true);
  let attempts = 0, paints = 0;
  s.ctx.action = async () => {
    attempts++;
    if (failure === "offline") throw new Error("offline");
    return null;
  };
  R.recordRide({ id: 81 }, s.ctx, () => { paints++; });
  await tick();
  assert.equal(attempts, 1);
  assert.equal(s.stopped, 1);
  assert.equal(paints, 0);
  assert.equal(R.S.starting, false);
}

// A failed native stop must be retried before starting the replacement recorder.
{
  const R = await import(join(ROOT, "widgets/cycling/js/ride.js") + "?release");
  const s = screen(true);
  let id = 91, stops = 0;
  const paint = () => R.recordRide({ id }, s.ctx, paint);
  paint(); await tick();
  R.S.session.stop = async () => { if (++stops === 1) return false; };
  id++; paint(); await tick();
  assert.equal(s.started, 1);
  paint(); await tick();
  assert.equal(stops, 2);
  assert.equal(R.S.ride, 92);
  await R.stopSensors();
}

process.exit(0);   // the card's 1 s clock and 5 s flush intervals would keep node alive
