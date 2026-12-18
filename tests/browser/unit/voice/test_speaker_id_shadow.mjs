// V2-651 / INI-078 item 4 — browser-side speaker recognition by a speaker EMBEDDING (CAM++), fail-open until calibrated.
//
// The operator's directive: the browser carries the cost and sends only a tiny verdict. These drive the REAL module
// (lib/speaker-id.js): the Kaldi fbank against kaldi-native-fbank's own numbers, the cosine profiles and the verdict,
// the segmenter, and the SpeakerID adapter through a fake tap and a stand-in embedder (the ONNX model itself is
// measured in the browser, not here) — and assert the session wiring.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  rmsOf, fbank, normalize, buildProfile, isProfile, matchScore, distancesTo, classify, labelFor,
  Segmenter, SpeakerID, MIN_SEG_S, MAX_SEG_S, MODEL_ID, READY_CHUNKS,
} from "../../../../frontend/app/lib/speaker-id.js";

const SR = 16000;
const sine = (hz, amp, n) => Float32Array.from({ length: n }, (_, i) => amp * Math.sin(2 * Math.PI * hz * i / SR));

// ── the pure math ──
{
  assert.ok(rmsOf(new Float32Array(512)) < 1e-6, "silence has ~zero RMS");
  assert.ok(rmsOf(sine(150, 0.3, 512)) > 0.15, "a 0.3-amp sine has real RMS");
}

// ── the fbank IS Kaldi's: the model was trained on kaldi fbank, a drift here silently ruins every embedding ──
{
  // the same deterministic signal kaldi-native-fbank was run on (140 Hz harmonics + Park–Miller noise, 0.5 s)
  const n = 8000, x = new Float32Array(n);
  let s = 12345;
  for (let i = 0; i < n; i++) {
    s = (16807 * s) % 2147483647;
    let v = 0;
    for (let k = 1; k < 9; k++) v += 0.3 / k * Math.sin(2 * Math.PI * 140 * k * i / 16000);
    x[i] = v + 0.02 * (s / 2147483647 - 0.5);
  }
  const f = fbank(x);
  assert.equal(f.frames, 48, "25 ms frames every 10 ms, snip edges: 48 frames in 0.5 s");
  // kaldi_native_fbank 1.x, FbankOptions(dither=0, num_bins=80), then the per-bin mean subtracted
  const REF = [[0, 0, 1.5668], [0, 9, 0.0088], [0, 40, -0.099], [0, 79, 0.051], [10, 0, 1.5454], [10, 9, 0.0032],
    [10, 40, 0.6567], [10, 79, -0.3455], [25, 0, 1.5338], [25, 9, -0.0105], [25, 40, -0.734], [25, 79, -0.0655],
    [47, 0, -2.6192], [47, 9, -0.0424], [47, 40, -1.1031], [47, 79, -0.4073]];
  for (const [t, b, want] of REF) {
    const got = f.data[t * 80 + b];
    assert.ok(Math.abs(got - want) < 2e-3, `fbank[${t}][${b}] = ${got.toFixed(4)}, kaldi says ${want}`);
  }
  assert.equal(fbank(new Float32Array(399)).frames, 0, "under one frame: no frames, no crash");
}

// ── profiles, cosine, verdict: fail-OPEN until a threshold is calibrated ──
{
  const A = normalize(Float32Array.from([1, 0.1, 0])), A2 = normalize(Float32Array.from([0.9, 0.2, 0.05]));
  const B = normalize(Float32Array.from([0.1, 1, 0.2])), K = normalize(Float32Array.from([0, 0.1, 1]));
  const op = buildProfile([A, A2], 0.05), kid = buildProfile([K]);
  assert.ok(isProfile(op) && op.kind === MODEL_ID && op.vec.length === 3 && op.rms.m === 0.05, "a profile of this model");
  assert.ok(!isProfile({ pitch: { m: 120, s: 10 }, centroid: { m: 900, s: 80 }, rms: { m: 0.1 } }),
    "a voice kept by the old acoustic fingerprint is NOT a profile — it is learned again");
  assert.ok(matchScore(A, op) > 0.95 && matchScore(B, op) < 0.4, "his voice is near his profile, another one far");
  assert.equal(matchScore(A, { pitch: {} }), 0, "an incompatible profile scores nothing");
  assert.ok(Math.abs(distancesTo(A, op).mean - (1 - matchScore(A, op))) < 1e-9, "the distance is 1 − cosine");

  const profiles = { operator: op, "known:kid": kid };
  const bestA = classify(A, profiles), bestK = classify(K, profiles);
  assert.equal(bestA.id, "operator");
  assert.equal(bestK.id, "known:kid", "a known household voice classifies as that person");
  assert.ok(bestA.gap > 0, "the gap to the runner-up is reported");
  assert.equal(classify(A, {}).id, null, "nothing enrolled: no match");

  assert.equal(labelFor(bestA, null), "unsure", "NO threshold → «unsure», never a guess (fail-open)");
  assert.equal(labelFor(bestA, NaN), "unsure");
  assert.equal(labelFor(bestA, 0.5), "operator", "with a threshold his voice is his");
  assert.equal(labelFor(classify(B, profiles), 0.5), "other", "and a stranger is another voice");
  assert.equal(labelFor(bestK, 0.5), "known:kid");
}

// ── the Segmenter opens once on speech and closes once on silence ──
{
  const seg = new Segmenter();
  const evs = [];
  for (let i = 0; i < 5; i++) { const e = seg.feed(0.05); if (e) evs.push(e); }
  for (let i = 0; i < 15; i++) { const e = seg.feed(0.001); if (e) evs.push(e); }
  assert.deepEqual(evs, ["start", "end"], "one start then one end across a speech→silence run");

  seg.tune(0.026, 0.001);
  assert.ok(Math.abs(seg.on - 0.013) < 1e-9 && Math.abs(seg.off - 0.0078) < 1e-9, `floor from his voice (${seg.on})`);
  seg.tune(0.016, 0.001);
  assert.equal(seg.on, 0.012, "never under the level a frame counts as voiced");
  seg.tune(0, 0.004);
  assert.ok(Math.abs(seg.on - 0.016) < 1e-9, `no voice yet: from the room's noise (${seg.on})`);
  seg.tune(0, null);
  assert.equal(seg.on, 0.02, "neither known: the old floor");
}

// ── the ADAPTER end to end: a fake tap posts chunks, a stand-in embedder tells a low voice from a high one ──
// (zero crossings → one of two directions; the real CAM++ model is measured in the browser)
function harness(opts = {}) {
  let push = null, detached = 0;
  const seen = [], states = [], models = [];
  const embed = async (x) => {
    let zc = 0;
    for (let i = 1; i < x.length; i++) if ((x[i - 1] < 0) !== (x[i] < 0)) zc++;
    const hz = zc * SR / 2 / x.length;
    return normalize(Float32Array.from(hz < 200 ? [1, 0.05] : [0.2, 1]));
  };
  const an = { id: "mic" };
  const spk = new SpeakerID(() => an, () => SR, {
    minEnroll: 2, embed, resample: async (x) => x,
    tap: (_an, n, onChunk) => { push = (c) => onChunk(c); return () => { detached++; }; },
    onUtterance: (v) => seen.push(v), onState: (s) => states.push(s), onModel: (m) => models.push(m), ...opts,
  });
  spk.tick();                                   // attaches the tap
  const N = 512;
  const feed = (x) => { for (let o = 0; o + N <= x.length; o += N) push(x.slice(o, o + N)); };
  const say = async (hz, secs = 1, amp = 0.3) => {
    feed(sine(hz, amp, Math.round(secs * SR)));
    feed(new Float32Array(15 * N));             // silence closes the segment
    spk.tick();
    await spk._jobs;
  };
  return { spk, seen, states, models, say, feed, detached: () => detached };
}

{
  const h = harness();
  await h.say(120);
  await h.say(120);
  assert.ok(h.spk.enrolled(), "auto-enrollment completes after minEnroll segments");
  assert.ok(h.seen.slice(0, 2).every((v) => v.label === "enroll"), "the enrollment segments are labelled enroll");
  assert.ok(h.states.some((s) => s.enrolled), "and the enrolment is announced (the session keeps the voice)");
  assert.ok(h.spk.profiles.operator.rms.m > 0.1, "the profile keeps his loudness for the segmenter's floor");

  await h.say(120);
  let v = h.seen[h.seen.length - 1];
  assert.equal(v.label, "unsure", "NOT CALIBRATED: his own voice is «unsure» — nothing is judged yet");
  assert.ok(v.opScore > 0.99 && v.opDist.mean < 0.01, "but the cosine is measured and carried for calibration");
  assert.ok(v.features.dur > 0.9 && v.features.dur < 1.2 && typeof v.features.ms === "number",
    "with the segment's duration (trailing silence trimmed) and the model's time");
  await h.say(300);
  v = h.seen[h.seen.length - 1];
  assert.equal(v.label, "unsure", "and a stranger too: fail-open until the threshold is set");
  assert.ok(v.opScore < 0.5, "while the number already separates them");

  let thr = 0.6;
  h.spk.operatorThreshold = () => thr;          // the session reads the device's threshold per verdict
  await h.say(120);
  assert.equal(h.seen[h.seen.length - 1].label, "operator", "calibrated: his voice is his");
  thr = null;
  await h.say(120);
  assert.equal(h.seen[h.seen.length - 1].label, "unsure", "a threshold forgotten mid-session (voice re-learned) is read at once");
  thr = 0.6;
  await h.say(300);
  assert.equal(h.seen[h.seen.length - 1].label, "other", "calibrated: a stranger is another voice");

  const before = h.seen.length;
  await h.say(120, MIN_SEG_S * 0.6);
  assert.equal(h.seen.length, before, "a segment too short to embed gives no verdict (fail-open)");

  await h.say(300, MAX_SEG_S * 2 + 0.5);
  assert.ok(h.seen.length - before >= 2, "a voice that never pauses (a TV) is judged every MAX_SEG_S, not never");

  h.spk.stop();
  assert.equal(h.detached(), 1, "stop() takes the tap off the analyser");
}

// ── SUPPRESSION: the agent's own voice never becomes a segment (it would be enrolled as the operator) ──
{
  let botTalking = true;
  const h = harness({ suppressed: () => botTalking });
  await h.say(250);
  await h.say(250);
  assert.deepEqual(h.seen, [], "nothing is embedded while the agent is speaking");
  assert.ok(!h.spk.enrolled(), "and the agent's own voice can never be auto-enrolled as the operator");
  botTalking = false;
  await h.say(120);
  assert.equal(h.seen.length, 1, "once the agent is quiet, real speech is measured again");
}

// ── under a calibration label other than `alone` nothing is learned: the first segments would be the TV ──
{
  const h = harness({ isEnrollable: () => false });
  await h.say(250); await h.say(250); await h.say(250);
  assert.ok(!h.spk.enrolled() && h.seen.length === 0, "a session that may not enrol learns nobody and judges nothing");
}

// ── a profile of another kind passed in (the old fingerprint) is dropped, so he is learned again ──
{
  const h = harness({ profiles: { operator: { pitch: { m: 120, s: 10 }, centroid: { m: 900, s: 80 }, rms: { m: 0.1 } } } });
  assert.ok(!h.spk.enrolled(), "an acoustic profile from before the swap is not used");
}

// ── the level check: a mic quieter than the start floor is REPORTABLE, and the floor follows the room ──
{
  const h = harness();
  await h.say(120, 1, 0.019);                   // rms ≈ 0.0134, under the old fixed 0.02
  assert.equal(h.seen.length, 0, "before the room is measured the old floor stands: nothing is learned from noise");
  assert.ok(h.spk.peakRms() > 0 && h.spk.peakRms() < h.spk.startFloor(), "the peak is observed, below the floor");
  h.feed(new Float32Array(130 * 512)); h.spk.tick();   // a few seconds of a quiet room
  await h.say(120, 1, 0.019);
  await h.say(120, 1, 0.019);
  assert.ok(h.spk.enrolled(), "a voice under the old 0.02 floor is learned all the same");
}

// ── READY (operator 2026-11-23: he spoke and nothing happened for seconds): a training asks for its first sentence
//    only once the model is loaded, the tap attached and ~1 s of the room measured ──
{
  const h = harness();
  let ready = false;
  h.spk.ready().then(() => { ready = true; });
  await h.spk._embedder();                      // the model is in; the room is not measured yet
  await Promise.resolve();
  assert.ok(!ready && !h.spk.isReady(), "with the model loaded but the room unmeasured it is not ready");
  h.feed(new Float32Array(READY_CHUNKS * 512)); h.spk.tick();
  await Promise.resolve();
  assert.ok(ready && h.spk.isReady(), `after ${READY_CHUNKS} chunks of the room it is ready`);
}

// ── the wiring: session-lk.js runs it, logs the cosine with its calibration label, and stops it ──
{
  const src = readFileSync(new URL("../../../../frontend/app/services/session-lk.js", import.meta.url), "utf8");
  assert.ok(src.includes('from "../lib/speaker-id.js'), "session-lk imports the speaker module");
  assert.ok(/audio\.initMic\(stream\);[^\n]*\n\s*_startSpeakerShadow\(\);/.test(src),
    "the classifier is started inside start(), right after the mic analyser is built");
  assert.ok(/_stopHeartbeat\(\);[\s\S]{0,200}?_stopSpeakerShadow\(\);/.test(src),
    "it is stopped inside stop(), right after the heartbeat");
  assert.ok(/function _stopSpeakerShadow[\s\S]{0,300}_spk\.stop\(\)/.test(src), "and its tap leaves the analyser");
  assert.ok(src.includes('api.clientLog("🎙️ speaker"'), "every verdict is logged to observability");
  assert.ok(/cos: v\.opScore/.test(src) && /\n\s*calib, shadow: true/.test(src),
    "the cosine and the calibration label ride as FIELDS (the text is obfuscated in the log)");
  assert.ok(src.includes("operatorThreshold: () => vlock.threshold()"), "the device's threshold, read per verdict");
  assert.ok(src.includes("isEnrollable: () => vlock.enrollAllowed()"), "a tv / both calibration never enrols");
  assert.ok(/function _speakerShadowOn\(\) \{\s*try \{ return !!vlock\.calibLabel\(\) \|\| \(vlock\.voiceLock\(\) && vlock\.threshold\(\) != null\)/.test(src),
    "the model loads only where its verdict is read: a calibration, or the lock with a measured threshold");
  assert.ok(src.includes("_startSpeakerShadow(true);"), "a training starts it on purpose");
  assert.ok(/tr\.resolve\(r\.ok \? \{ \.\.\.r, restore \} : r\);\s*\n\s*if \(_spk && !_speakerShadowOn\(\)\) _stopSpeakerShadow\(\);/.test(src),
    "and once trained with nothing reading a verdict, the model stops");
  assert.ok(src.includes("vlock.labelUnderCalibration(v.label, calib)"), "under a calibration label the label decides");
  assert.ok(/suppressed:\s*\(\)\s*=>[^\n]*botSpeaking/.test(src), "the agent's own voice is suppressed");
  assert.ok(src.includes('"🎙️ speaker: armado"') && src.includes('"⚠️ speaker: no arrancó"'), "arming is said");
  assert.ok(src.includes('"🎙️ speaker: modelo"'), "the model's size and load time are said once");

  const lock = readFileSync(new URL("../../../../frontend/app/services/voice-lock.js", import.meta.url), "utf8");
  assert.ok(/label === "enroll" \|\| label === "unsure"\) return false/.test(lock),
    "an «unsure» verdict is never sent — the ear admits the turn (fail-open)");
  assert.ok(lock.includes("return isProfile(p) ? p : null"), "only a profile of this model is loaded");

  const api = readFileSync(new URL("../../../../server/voice_api.py", import.meta.url), "utf8");
  assert.ok(/"verdict",\s*"cos",\s*"dur",\s*"ms",\s*"calib",\s*"peak_rms",\s*"start_floor",\s*"ready_ms"\) if k in payload/.test(api),
    "the client-log route keeps the fields calibration and the level check read");
}

// ── the calibration label: alone → his, tv → another voice, both → nothing sent ──
{
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} };
  const vl = await import("../../../../frontend/app/services/voice-lock.js");
  assert.equal(vl.labelUnderCalibration("unsure", "alone"), "operator");
  assert.equal(vl.labelUnderCalibration("operator", "tv"), "other", "the TV never reaches the brain while measured");
  assert.equal(vl.labelUnderCalibration("operator", "both"), "unsure");
  assert.equal(vl.labelUnderCalibration("unsure", null), "unsure", "no label: the classifier's own verdict");
  assert.equal(vl.labelUnderCalibration("enroll", "tv"), "enroll", "an enrolment segment stays one");
  assert.equal(vl.threshold(), null, "no threshold stored → null (not calibrated)");
  assert.ok(vl.enrollAllowed(null) && vl.enrollAllowed("alone"), "his own session may learn his voice");
  assert.ok(!vl.enrollAllowed("tv") && !vl.enrollAllowed("both"), "a TV session never learns a voice");
}

// ── a re-learned or forgotten voice forgets the threshold measured against the old one ──
{
  globalThis.fetch = async () => ({ ok: true, json: async () => ({}) });   // the forget's audit event goes nowhere here
  const store = new Map([["zaelar_spk_threshold", "0.42"]]);
  globalThis.localStorage = { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k) };
  const vl = await import("../../../../frontend/app/services/voice-lock.js?fresh=1");
  assert.equal(vl.threshold(), 0.42, "the device's threshold is read");
  vl.saveProfile(buildProfile([normalize(Float32Array.from([1, 0]))]));
  assert.equal(vl.threshold(), null, "a newly learned voice voids the threshold — his own words could read «other»");
  store.set("zaelar_spk_threshold", "0.42");
  vl.forgetVoice();
  assert.equal(vl.threshold(), null, "and so does forgetting the voice");
  const lock = readFileSync(new URL("../../../../frontend/app/services/voice-lock.js", import.meta.url), "utf8");
  assert.ok(/export const lockWaits = \(\) => on\(\) && \(!enrolled\(\) \|\| !!calibLabel\(\)\)/.test(lock)
    && lock.includes('calibLabel() ? CALIB_KEY[calibLabel()]'),
    "under a calibration label the lock button waits and says what it does (tv: every voice ignored, his too)");
}

console.log("ok — speaker-id embedding (11 groups)");
