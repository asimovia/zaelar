// V2-890 — an activity the person starts: in the native app the `ZaelarDevice` plugin reads natively (screen locked
// included) and the door hands the missed samples over when the screen comes back, each sample exactly once; in a
// browser only location runs, foreground; with no sensor at all the answer is a value.
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../../../..");
const d = await import(join(ROOT, "frontend/app/services/device.js"));

let vis = "visible";
const docListeners = {};
globalThis.document = { get visibilityState() { return vis; },
  addEventListener: (k, f) => { docListeners[k] = f; }, removeEventListener: (k) => { delete docListeners[k]; } };

// A browser: details() says web/foreground; activity without location is unsupported.
delete globalThis.Capacitor;
const web = await d.details();
assert.equal(web.platform, "web");
assert.equal(web.background_sessions, false, "a browser never claims the locked-screen session");
assert.deepEqual(await d.activity({ sensors: ["heart_rate"] }), { error: "unsupported" }, "no strap in a browser, as a value");
assert.deepEqual((await d.heartRateStraps()).error, "unsupported");

// The native app.
const buffer = [];
let started = null, stopped = false, live = null;
const plugin = {
  capabilities: async () => ({ platform: "ios", form: "phone", background_sessions: true,
    sensors: { heart_rate: { available: true, permission: "granted" } } }),
  startSession: async (o) => { started = o; return { session: { id: "s1" } }; },
  stopSession: async () => { stopped = true; },
  addListener: async (name, f) => { assert.equal(name, "sample"); live = f; return { remove() { live = null; } }; },
  drain: async ({ after }) => ({ samples: buffer.filter((s) => s.seq > after), more: false }),
  scanHeartRate: async (o) => (o.pick ? { saved: o.pick } : { straps: [{ id: "H10", name: "Polar H10" }] }),
};
globalThis.Capacitor = { isNativePlatform: () => true, Plugins: { ZaelarDevice: plugin } };
assert.equal((await d.details()).platform, "ios", "the app's plugin answers what this phone has");

const got = [];
const a = await d.activity({ sensors: ["location", "heart_rate"], label: "ride", kind: "cycling" }, (s) => got.push(s.seq));
assert.equal(a.background, true);
assert.deepEqual(started.sensors, ["location", "heart_rate"]);
assert.equal(started.background, true, "the native session keeps reading with the screen locked");

// Awake: a live sample arrives through the event and is also in the native buffer.
const s1 = { seq: 1, kind: "heart_rate", bpm: 120 };
buffer.push(s1); live(s1);
// Locked: the WebView is frozen, the native side keeps buffering.
vis = "hidden";
buffer.push({ seq: 2, kind: "location", lat: 1, lon: 2 }, { seq: 3, kind: "heart_rate", bpm: 131 });
// Back: the door drains what was missed.
vis = "visible"; docListeners.visibilitychange();
await new Promise((r) => setTimeout(r, 0));
assert.deepEqual(got, [1, 2, 3], "every sample reaches the app once, the locked ones on return");

await a.stop();
assert.equal(stopped, true, "stop() ends the native session");
assert.equal(live, null, "and drops the listener");

const straps = await d.heartRateStraps();
assert.deepEqual(straps.straps, [{ id: "H10", name: "Polar H10" }]);
assert.deepEqual(await straps.pick("H10"), { saved: "H10" });

// A failed native release is observable by the recording owner and can be retried.
const received = [];
const next = await d.activity({ sensors: ["location"] }, sample => received.push(sample.seq));
plugin.stopSession = async () => { throw new Error("busy"); };
assert.equal(await next.stop(), false);
buffer.push({ seq: 4, kind: "location" });
let stops = 0;
plugin.stopSession = async () => { stops++; };
const read = plugin.drain;
plugin.drain = async () => { throw new Error("not ready"); };
assert.equal(await next.stop(), false);
plugin.drain = read;
assert.equal(await next.stop(), true);
assert.equal(received.at(-1), 4);
assert.equal(stops, 1, "retry the failed read without ending another session");

// A native buffer can outlive a view. Time alone cannot separate overlapping recordings.
for (const tagged of [true, false]) {
  const seen = [];
  plugin.startSession = async opts => ({ session: { started_at: 300, ...(tagged && { recording: opts.recording }) } });
  const samples = [
    { seq: 5, t: 310, recording: "first" },  // old sensor still running after the new ride started
    { seq: 6, t: 290, recording: "second" }, // same recording before a view reload
    { seq: 7, t: 320, recording: "second" },
  ];
  if (!tagged) {
    samples[0].t = 299;
    for (const sample of samples) delete sample.recording;
  }
  plugin.drain = async ({ after }) => {
    const rest = samples.filter(s => s.seq > after);
    if (after === -1) live(samples[2]);
    return { samples: rest.slice(0, 1), more: rest.length > 1 };
  };
  const ride = await d.activity({ kind: "cycling", recording: "second" }, sample => seen.push(sample.seq));
  live(samples[2]);
  if (tagged) {
    vis = "hidden"; docListeners.visibilitychange();
    samples.push({ seq: 8, t: 330, recording: "second" }, { seq: 9, t: 340, recording: "second" });
    live(samples.at(-1)); // native delivery can precede the visibility notification
    vis = "visible"; docListeners.visibilitychange();
  }
  await ride.stop();
  assert.deepEqual(seen, tagged ? [6, 7, 8, 9] : [7]);
}

// A refusal is a value.
plugin.startSession = async () => { throw new Error("Location permission was denied"); };
assert.deepEqual(await d.activity({ sensors: ["location"] }), { error: "denied" });
console.log("ok");
