// test_the_device_declares_its_input.mjs — R11.1 client half (node 3.254): the device declares which mic, at what rate
// and through which route on its LiveKit participant, so the engine's «turn input» fact (node 3.253) stops reading
// `unknown`. Over the REAL `mic-device.js` and the real text of `session-lk.js::_declareInput`.
// Run: node tests/browser/unit/voice/test_the_device_declares_its_input.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const { inputAttributes, inputRoute, declaredAec } = await import("../../../../frontend/app/services/mic-device.js?v=1");
const LK = readFileSync(new URL("../../../../frontend/app/services/session-lk.js", import.meta.url), "utf8");

const track = (label, sampleRate) => ({ label, getSettings: () => (sampleRate ? { sampleRate } : {}) });
// the phone app's bridge says the route: its INPUT first (iOS), else its output (Android)
// `zaelar.mic` is the input's KIND — the app's port type, else the route — never the capture's label (a person's name)
assert.deepEqual(inputAttributes(track("Pat's AirPods", 48000), { output: "bluetooth", input: "bluetooth", in: "bt_hfp" }),
  { "zaelar.mic": "bt_hfp", "zaelar.rate": "48000", "zaelar.route": "bluetooth" });
assert.deepEqual(inputAttributes(track("Pat's AirPods", 16000)),
  { "zaelar.mic": "bluetooth", "zaelar.rate": "16000", "zaelar.route": "bluetooth" }, "a browser: the kind its label tells, never the label");
assert.equal(inputRoute({ output: "bluetooth", input: "mic" }), "built-in", "AirPods out, the phone's own mic in: built-in");
assert.equal(inputRoute({ output: "car" }), "bluetooth");
assert.equal(inputRoute({ output: "headphones", input: "headphones" }), "wired");
assert.equal(inputRoute({ output: "speaker" }), "built-in");
// a browser: only the capture's label can say it
assert.equal(inputRoute(null, "Default - MacBook Pro Microphone (Built-in)"), "built-in");
assert.equal(inputRoute(null, "AirPods Pro (Bluetooth)"), "bluetooth");
assert.equal(inputRoute(null, "USB Audio Device"), "wired");
// nothing says it → «unknown», sent anyway so a stale route never lingers
assert.deepEqual(inputAttributes(track("", 0)), { "zaelar.mic": "unknown", "zaelar.rate": "unknown", "zaelar.route": "unknown" });
assert.equal(inputAttributes(null), null);

// the session's own `_declareInput`: a connected room gets the attributes; no room, no publish
const src = LK.slice(LK.indexOf("function _declareInput()"), LK.indexOf("\n}\n", LK.indexOf("function _declareInput()")) + 2);
const sent = [];
const room = { state: "connected", localParticipant: { setAttributes: (a) => { sent.push(a); return Promise.resolve(); } } };
const mic = { getAudioTracks: () => [track("AirPods Pro", 16000)] };
const run = (env) => new Function(...Object.keys(env), `${src}\nreturn _declareInput();`)(...Object.values(env));
const env = { inputAttributes, stream: mic, _nativeRoute: { output: "bluetooth", input: "bluetooth" }, room,
              ConnectionState: { Connected: "connected" } };
assert.equal(run(env), true);
assert.deepEqual(sent.pop(), { "zaelar.mic": "bluetooth", "zaelar.rate": "16000", "zaelar.route": "bluetooth" });
assert.equal(run({ ...env, room: { ...room, state: "reconnecting" } }), false, "only on a connected room");
assert.equal(run({ ...env, stream: { __silent: true, getAudioTracks: () => [track("x", 1)] } }), false, "a chat-only session declares no mic");
assert.equal(sent.length, 0);
// it is declared at the three moments: the mic published, a new capture adopted, a route change
{ // right after the mic is published: the next statements up to `_declareInput();` hold no `await` and no `return`
  const after = LK.slice(LK.indexOf("publishTrack(lt) });"));
  const gap = after.slice(0, after.indexOf("_declareInput();"));
  assert.ok(LK.includes("publishTrack(lt) });") && after.includes("_declareInput();") && !/\bawait\b|\breturn\b/.test(gap),
    "after the mic is published");
}
assert.ok(/mic\.readWire\(\);[^\n]*\n\s*_declareInput\(\);/.test(LK), "after a new capture is adopted");
assert.ok(LK.includes("nb.onRouteChange((r) => { _nativeRoute = r; _declareInput(); });"), "on every route change the app reports");
// a Bluetooth or car output declares no echo cancellation (our voice comes back through the room); any other keeps the track's
assert.equal(declaredAec(true, { output: "bluetooth" }), false);
assert.equal(declaredAec(true, { output: "car" }), false);
assert.equal(declaredAec(true, { output: "speaker" }), true);
assert.equal(declaredAec(true, null), true, "a browser: the track's own setting");
assert.equal(declaredAec(false, { output: "earpiece" }), false);
const aec = LK.slice(LK.indexOf("function micAec()"), LK.indexOf("\n}\n", LK.indexOf("function micAec()")) + 2);
const said = (_nativeRoute) => new Function("stream", "declaredAec", "_nativeRoute", `${aec}\nreturn micAec();`)(
  { getAudioTracks: () => [{ getSettings: () => ({ echoCancellation: true }) }] }, declaredAec, _nativeRoute);
assert.equal(said({ output: "bluetooth", input: "bluetooth" }), false, "what the session sends on acquire, steal and the beat");
assert.equal(said({ output: "speaker" }), true);
console.log("ok");
