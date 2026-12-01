// ============================================================================
// test_the_voice_level_holds_where_the_element_ignores_it.mjs — V2-930 (gain), node 4.573.
//
// iOS WebKit (Safari and the app's WKWebView) ignores `HTMLMediaElement.volume`, so on the phone «volumen al 30 %»
// changed nothing. There the agent's voice leaves through a Web Audio gain (services/audio.js) and the element stays
// silent; everywhere else the element's own volume is still the level. Driven over the REAL `volume.js`, `audio.js`
// and `store.js` with a recorded Web Audio graph. Pinned:
//   • iOS WebKit routes the voice through the gain even though its element READS BACK the volume it ignores (measured on
//     an iPhone, iOS 18.7); a platform that honours the element's volume does not;
//   • routed: the gain carries the level (30 % → 0.3, 100 % → 1) and the 🔊 (muted → 0), the element is held muted
//     even after the vendor un-mutes it, and only ONE route reaches the speakers after a second track;
//   • the route gone (session stop), the element is the way out again, at his level;
//   • a context opened before any touch is resumed by the unlock, and inside the app the end of an interruption (a
//     call, Siri) resumes it too, with no tap;
//   • V2 (2026-11-24, D1a) — routed means the gain AND a RUNNING context: while the context is suspended or
//     interrupted the element carries the voice (un-muted, system volume) and goes quiet again once it runs; a route
//     change resumes it; a context still stuck REBUILD_MS later is rebuilt on the same tracks, routed as before;
//   • R1 — ENTERING `interrupted` revives it by itself (device-health), and rebuilds are bounded per window.
//
// Run: node tests/browser/unit/voice/test_the_voice_level_holds_where_the_element_ignores_it.mjs
// ============================================================================
import assert from "node:assert/strict";

const mem = new Map([["hb_lang", "en"]]);
globalThis.localStorage = { getItem: k => (mem.has(k) ? mem.get(k) : null),
                            setItem: (k, v) => mem.set(k, String(v)), removeItem: k => mem.delete(k) };
globalThis.fetch = async () => ({ ok: true, json: async () => ({}), text: async () => "" });
// iOS WebKit as measured (iOS 18.7, WKWebView): an element's volume READS BACK what the page wrote and still plays at
// full, so only the platform gives it away.
let honours = true;
const ua = (s, platform = "", touch = 0) => Object.defineProperty(globalThis, "navigator",
  { configurable: true, value: { userAgent: s, platform, maxTouchPoints: touch } });
ua("Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 ZaelarApp/1.1.0 (ios)", "iPhone", 5);
globalThis.document = { documentElement: { lang: "en", setAttribute(){}, style: { setProperty(){} } },
                        querySelectorAll: () => [], querySelector: () => null, addEventListener(){},
                        createElement: () => { let v = 1; return { get volume() { return v; }, set volume(x) { if (honours) v = x; } }; } };
globalThis.MediaStream = class MediaStream {};

// A recorded Web Audio graph: which nodes reach the destination, and each gain's value.
const toSpeakers = new Set();
let resumed = 0, stuck = false, born = "suspended";
class Node_ { constructor(ctx) { this.ctx = ctx; this.out = new Set(); }
  connect(n) { this.out.add(n); if (n === this.ctx.destination) toSpeakers.add(this); return n; }
  disconnect() { for (const n of this.out) if (n === this.ctx.destination) toSpeakers.delete(this); this.out.clear(); } }
class Ctx extends EventTarget { constructor() { super(); this.state = born; this.destination = { kind: "destination" }; }
  go(st) { this.state = st; this.dispatchEvent(new Event("statechange")); }
  createAnalyser() { return Object.assign(new Node_(this), { fftSize: 0 }); }
  createGain() { return Object.assign(new Node_(this), { gain: { value: 1 } }); }
  createMediaStreamSource() { return new Node_(this); }
  resume() { resumed++; if (!stuck) this.go("running"); return Promise.resolve(); }
  close() { this.go("closed"); } }
// The app's audio bridge (mobile-app/www/in-app.js), recorded: the page subscribes and the test fires its events.
const fire = {};
const bridge = { onInterruption: (cb) => { fire.int = cb; return Promise.resolve(() => {}); },
                 onRouteChange: (cb) => { fire.route = cb; return Promise.resolve(() => {}); } };
globalThis.window = { addEventListener(){}, location: { href: "http://localhost/" }, AudioContext: Ctx,
                      ZaelarNative: { audio: bridge } };

const store = await import("../../../../frontend/app/core/store.js?v=2");
const audio = await import("../../../../frontend/app/services/audio.js?v=2");
const volume = await import("../../../../frontend/app/services/volume.js?v=1");

const gainOut = () => { assert.equal(toSpeakers.size, 1, `exactly one route reaches the speakers: ${toSpeakers.size}`);
                        return [...toSpeakers][0].gain.value; };
const near = (a, b, why) => assert.ok(Math.abs(a - b) < 1e-9, `${why}: ${a} ≠ ${b}`);

// ══ 1 · iOS: the voice leaves through the gain, the element stays silent ═══════════════════════════════════
store.setBotMuted(false);
assert.equal(volume.elementHonoursVolume(), false);
assert.equal(volume.routesOut(), true, "where the element's volume is ignored the voice goes out by the gain");
assert.equal(volume.settable(), true, "and the level CAN be honoured: the screen must not say «follows the buttons»");
audio.initMic(new MediaStream());
const el = { muted: false, volume: 1 };
volume.bind(el);
// binding inside the app (this stub is its bridge) bypasses the gain for good: the voice is the element's there, never
// a level of ours (operator 2026-11-28). The rest of this section is the gain's own behaviour, as on iOS Safari.
audio.attachBot(new MediaStream(), volume.routesOut());
audio.context().go("running");
assert.equal(audio.botOutRouted(), false, "inside the app the gain is never the way out, even running");
assert.equal(el.muted, false, "the element carries the voice");
audio.reset("in_app_checked"); audio.initMic(new MediaStream()); audio.bypassGain(false);
audio.attachBot(new MediaStream(), volume.routesOut());
assert.equal(audio.context().state, "suspended");
assert.equal(audio.botOutRouted(), false, "a gain in a context that does not run is not a way out");
assert.equal(el.muted, false, "context not running → the element carries the voice (system volume)");
audio.resumeContext();
assert.equal(audio.botOutRouted(), true);
assert.equal(el.muted, true, "routed, the element is held muted — the voice must come out once");
near(gainOut(), 1, "the default level is full");
volume.setLevel(30);
near(gainOut(), 0.3, "30 % is the gain at 0.3");
volume.setLevel(100);
near(gainOut(), 1, "100 % is full");
volume.setLevel(60);
store.setBotMuted(true);
near(gainOut(), 0, "the 🔊 muted is the gain at 0");
assert.equal(el.muted, true);
store.setBotMuted(false);
near(gainOut(), 0.6, "un-muted, his level again");
// the vendor un-mutes the element on every attach; the session re-holds it on `volumechange`
el.muted = false; volume.enforce(el);
assert.equal(el.muted, true, "a vendor un-mute is reverted while routed");
// a new track (reconnection inside the same context) replaces the route instead of adding a second voice
audio.attachBot(new MediaStream(), volume.routesOut());
near(gainOut(), 0.6, "the new route starts at his level");
// the unlock resumes a context opened before any touch
audio.context().go("suspended"); assert.equal(el.muted, false);
audio.resumeContext();
assert.equal(resumed, 2, "the gesture's unlock resumes the context the gain plays in");
assert.equal(el.muted, true);
// inside the app: a call took the audio (iOS suspends the context); its end brings the voice back without a tap
assert.equal(typeof fire.int, "function", "binding the voice subscribes to the app's interruptions");
audio.context().go("interrupted");
assert.equal(el.muted, false, "an INTERRUPTED context is never silence: the element is audible at once");
fire.int({ phase: "began", reason: "default" });
assert.equal(resumed, 2, "an interruption that begins resumes nothing");
fire.int({ phase: "ended", shouldResume: true });
assert.equal(resumed, 3, "the end of an interruption resumes the context the voice gain plays in");
assert.equal(el.muted, true, "running again → the element goes quiet, one voice");
// a route change (AirPods out) leaves the context interrupted and nobody ends it: the route itself resumes it
audio.context().go("interrupted");
fire.route({ output: "speaker", name: "Altavoz", reason: "device_removed" });   // AirPods out: the phone speaks
assert.equal(resumed, 4, "a route change resumes the context");
assert.equal(el.muted, true);
near(gainOut(), 0.6, "a route change leaves his level alone");
// iOS refuses: the context stays interrupted → rebuilt on the same tracks REBUILD_MS later, routed as before
const old = audio.context();
stuck = true; born = "running";           // measured in the app: a NEW context starts running with no tap
old.go("interrupted");
fire.route({ output: "speaker", name: "Speaker", reason: "override" });
assert.equal(el.muted, false, "while it is stuck the element carries the voice");
await new Promise((r) => setTimeout(r, audio.REBUILD_MS + 50));
assert.notEqual(audio.context(), old, "a context still stuck is rebuilt");
assert.equal(old.state, "closed", "the stuck one is closed, not left hanging");
assert.equal(audio.context().state, "running");
assert.equal(audio.botOutRouted(), true, "the rebuilt context routes the voice as before");
assert.equal(el.muted, true);
near(gainOut(), 0.6, "at his level");
// a Bluetooth output in the app: the element carries the voice (WebKit's voice path), the gain falls silent —
// iOS ducks the gain's output while the voice listens, and the volume must never drop by itself (2026-11-28)
audio.bypassGain(true);
assert.equal(audio.botOutRouted(), false, "on Bluetooth the gain is not the way out");
assert.equal(el.muted, false, "the element carries the voice");
near(gainOut(), 0, "and the gain says nothing: one voice, never two");
audio.bypassGain(false);
assert.equal(el.muted, true, "back on the phone: the gain again");
near(gainOut(), 0.6, "at his level");
// R1 — ENTERING an interruption with no other event (47 s measured): device-health revives it by itself
await import("../../../../frontend/app/services/device-health.js?v=1");   // it watches every context audio.js opens
stuck = false;
let before = resumed;
audio.context().go("interrupted");
assert.ok(resumed > before, "entering `interrupted` alone resumes the context");
assert.equal(el.muted, true, "…and the voice is back on the gain");
// still stuck: rebuilt with no event at all — but at most REBUILD_MAX in REBUILD_WINDOW_MS (a long call is no loop)
stuck = true;
const built = [];
for (let i = 0; i < audio.REBUILD_MAX + 1; i++) {
  const c = audio.context();
  c.go("interrupted");
  assert.equal(el.muted, false, "while it lasts the element carries the voice");
  await new Promise((r) => setTimeout(r, audio.REBUILD_MS + 50));
  built.push(audio.context() !== c);
}
// the first rebuild of this window was the route case above: REBUILD_MAX - 1 more, then none
assert.deepEqual(built, [true, true, false, false], "rebuilds are bounded per window");
assert.equal(el.muted, false, "past the bound the element keeps carrying the voice");
stuck = false; born = "suspended";

// ══ 2 · the route gone: the element is the way out again ═══════════════════════════════════════════════════
audio.reset("session_stop");
assert.equal(audio.botOutRouted(), false);
assert.equal(toSpeakers.size, 0, "a stopped session leaves no route behind");
assert.equal(el.muted, false, "with no route the element plays again (un-muted 🔊)");

// ══ 3 · a platform that honours the element's volume keeps it (Chrome: its echo canceller hears the element) ══
honours = true; ua("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/142.0 Safari/537.36", "MacIntel", 0);
const desk = await import("../../../../frontend/app/services/volume.js?v=desk");
assert.equal(desk.routesOut(), false, "where the element's volume works the voice is NOT moved to Web Audio");
assert.equal(desk.settable(), true);
audio.initMic(new MediaStream());
const el2 = { muted: false, volume: 1 };
desk.bind(el2);
audio.attachBot(new MediaStream(), desk.routesOut());
assert.equal(audio.botOutRouted(), false);
assert.equal(toSpeakers.size, 0, "nothing reaches the speakers through Web Audio there");
desk.setLevel(30);
near(el2.volume, 0.3, "the element plays at the level");
assert.equal(el2.muted, false);

// an iPad asking for the desktop site is a touch «MacIntel»: still iOS WebKit
ua("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.7 Safari/605.1.15", "MacIntel", 5);
assert.equal((await import("../../../../frontend/app/services/volume.js?v=ipad")).routesOut(), true, "an iPad is iOS WebKit");
// any other platform whose element reads back deaf goes out by the gain too
ua("Mozilla/5.0 (X11; Linux x86_64)", "Linux x86_64", 0); honours = false;
assert.equal((await import("../../../../frontend/app/services/volume.js?v=deaf")).routesOut(), true, "a deaf read-back routes by the gain");

// ══ 4 · neither: the screen says the level follows the device's buttons ═══════════════════════════════════════
honours = false; delete globalThis.window.AudioContext;
const bare = await import("../../../../frontend/app/services/volume.js?v=bare");
assert.equal(bare.routesOut(), false);
assert.equal(bare.settable(), false, "no Web Audio and an ignored volume: the level cannot be honoured here");

console.log("ok — the voice level holds where the element ignores it");
