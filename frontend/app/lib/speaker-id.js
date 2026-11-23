// ============================================================================
// speaker-id.js — browser-side speaker recognition (V2-651; the speaker embedding, INI-078 item 4).
//
// THE BROWSER CARRIES THE COST (operator's directive): the voiceprint is computed HERE and only a label
// ("operator" | "other" | "known:<id>" | "unsure") + a score cross the wire, never the audio.
//
// Per speech segment: a SPEAKER EMBEDDING (CAM++, 3D-Speaker, VoxCeleb, int8 ONNX, 512 dims —
// `frontend/vendor/campplus/`), compared by cosine against the enrolled voices (a MAP: the operator and any known
// household voice). It replaced an acoustic vote (pitch, centroid, loudness) that could not tell him from a TV,
// behind THIS SAME interface. It gates nothing itself: the voice process decides (voice/voice_lock.py).
//
// FAIL-OPEN UNTIL CALIBRATED: with no threshold (`operatorThreshold: null`) every verdict is "unsure", which the
// caller does not send. The threshold is read from three labelled sessions by `python -m voice.voice_lock calibrate`.
//
// The pure core has no browser globals (unit-tested in Node); the adapter taps the mic analyser with an AudioWorklet
// and runs the model on the onnxruntime-web the page already loads for the VAD.
// ============================================================================

export const MODEL_ID = "campplus-voxceleb-int8";
export const MODEL_URL = "/static/vendor/campplus/campplus_sv_en_voxceleb_int8.onnx.gz";
// SHA-256 of the INFLATED model (it ships gzipped: the raw file is over the repository's 5 MB file limit).
export const MODEL_SHA256 = "01efc11a057856e2cc5e745de632b615508268a9c8885c1640c96998c2157e3f";
const ORT_WASM_PATH = "/static/vad/";
export const MIN_SEG_S = 0.6;     // shorter segments give no verdict (an embedding of a «sí» is noise) — fail-open
export const MAX_SEG_S = 4;       // a voice that never pauses (a TV) is judged every 4 s, never later (~100 ms of model per s)
export const READY_CHUNKS = 30;  // ~1 s of 32 ms chunks: the room measured before a training asks for a sentence

// ---- pure core (no browser globals; unit-tested) ---------------------------------------------

// RMS of a time-domain frame (Float32Array in [-1,1]).
export function rmsOf(td) {
  let s = 0;
  for (let i = 0; i < td.length; i++) s += td[i] * td[i];
  return Math.sqrt(s / (td.length || 1));
}

// Kaldi log-mel fbank, as the model was trained on (16 kHz, 25/10 ms, DC removed, pre-emphasis 0.97, Povey window,
// 512-point power, 80 bins from 20 Hz, no dither, snip edges), minus each bin's mean (`global-mean`). Unit-tested
// against kaldi-native-fbank.
export const FB = { sr: 16000, len: 400, shift: 160, nfft: 512, bins: 80, lo: 20, preemph: 0.97 };
const FLT_EPS = 1.1920928955078125e-7;
let _banks = null, _win = null;
const melOf = (f) => 1127 * Math.log(1 + f / 700);
function banks() {
  if (_banks) return _banks;
  const nf = FB.nfft / 2, hz = FB.sr / FB.nfft;
  const lo = melOf(FB.lo), d = (melOf(FB.sr / 2) - lo) / (FB.bins + 1);
  _banks = [];
  for (let b = 0; b < FB.bins; b++) {
    const l = lo + b * d, c = l + d, r = c + d, w = [];
    let start = -1;
    for (let i = 0; i < nf; i++) {
      const m = melOf(i * hz);
      if (m > l && m < r) { if (start < 0) start = i; w.push(m <= c ? (m - l) / (c - l) : (r - m) / (r - c)); }
    }
    _banks.push({ start, w: Float64Array.from(w) });
  }
  _win = new Float64Array(FB.len);
  for (let i = 0; i < FB.len; i++) _win[i] = Math.pow(0.5 - 0.5 * Math.cos(2 * Math.PI * i / (FB.len - 1)), 0.85);
  return _banks;
}

// In-place radix-2 FFT (re, im of length a power of two).
function fft(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const a = -2 * Math.PI / len, wr = Math.cos(a), wi = Math.sin(a);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let k = 0; k < len / 2; k++) {
        const p = i + k, q = p + len / 2;
        const tr = re[q] * cr - im[q] * ci, ti = re[q] * ci + im[q] * cr;
        re[q] = re[p] - tr; im[q] = im[p] - ti; re[p] += tr; im[p] += ti;
        const nr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = nr;
      }
    }
  }
}

// 16 kHz samples in [-1,1] → {data: Float32Array(frames*80), frames}. Fewer than one frame → frames 0.
export function fbank(x) {
  const bk = banks();
  const frames = x.length >= FB.len ? 1 + Math.floor((x.length - FB.len) / FB.shift) : 0;
  const out = new Float32Array(frames * FB.bins);
  const re = new Float64Array(FB.nfft), im = new Float64Array(FB.nfft);
  for (let t = 0; t < frames; t++) {
    const o = t * FB.shift;
    let mean = 0;
    for (let i = 0; i < FB.len; i++) mean += x[o + i];
    mean /= FB.len;
    for (let i = 0; i < FB.len; i++) re[i] = x[o + i] - mean;
    for (let i = FB.len - 1; i > 0; i--) re[i] -= FB.preemph * re[i - 1];
    re[0] -= FB.preemph * re[0];
    for (let i = 0; i < FB.len; i++) re[i] *= _win[i];
    re.fill(0, FB.len); im.fill(0);
    fft(re, im);
    for (let b = 0; b < FB.bins; b++) {
      const { start, w } = bk[b];
      let e = 0;
      for (let k = 0; k < w.length; k++) { const i = start + k; e += w[k] * (re[i] * re[i] + im[i] * im[i]); }
      out[t * FB.bins + b] = Math.log(Math.max(e, FLT_EPS));
    }
  }
  for (let b = 0; b < FB.bins && frames; b++) {
    let m = 0;
    for (let t = 0; t < frames; t++) m += out[t * FB.bins + b];
    m /= frames;
    for (let t = 0; t < frames; t++) out[t * FB.bins + b] -= m;
  }
  return { data: out, frames };
}

export function normalize(v) {
  const n = Math.sqrt(v.reduce((s, x) => s + x * x, 0)) || 1;
  return Float32Array.from(v, (x) => x / n);
}

// A voice PROFILE: the normalised mean of its enrolment embeddings (+ its loudness, which tunes the segmenter).
export function buildProfile(embs, rms = 0) {
  const dim = embs.length ? embs[0].length : 0, m = new Float32Array(dim);
  for (const e of embs) for (let i = 0; i < dim; i++) m[i] += e[i];
  return { kind: MODEL_ID, vec: Array.from(normalize(m), (v) => +v.toFixed(5)), n: embs.length, rms: { m: rms } };
}
// A profile of THIS model (an acoustic one kept from before the swap, or another model's, is not).
export const isProfile = (p) => !!(p && p.kind === MODEL_ID && Array.isArray(p.vec) && p.vec.length);

// Cosine of an embedding to a profile, -1..1 (higher = more like this voice); 0 when they cannot be compared.
export function matchScore(e, p) {
  if (!e || !isProfile(p) || e.length !== p.vec.length) return 0;
  let s = 0;
  for (let i = 0; i < e.length; i++) s += e[i] * p.vec[i];
  return s;
}

// The continuous distance (1 − cosine) the log carries: 0 = his voice exactly, 1 = unrelated.
export function distancesTo(e, p) {
  if (!e || !isProfile(p)) return null;
  return { mean: 1 - matchScore(e, p) };
}

// Classify an embedding against a MAP {id: profile}. Returns the best {id, score} and the runner-up gap.
export function classify(e, profiles) {
  let best = { id: null, score: -Infinity }, second = -Infinity;
  for (const [id, p] of Object.entries(profiles || {})) {
    const s = matchScore(e, p);
    if (s > best.score) { second = best.score; best = { id, score: s }; }
    else if (s > second) { second = s; }
  }
  if (best.id === null) return { id: null, score: 0, gap: 0 };
  return { id: best.id, score: best.score, gap: second === -Infinity ? best.score : best.score - second };
}

// The verdict from the best match and the threshold. No threshold (not calibrated) → "unsure", never a guess.
export function labelFor(best, threshold) {
  if (threshold == null || !Number.isFinite(threshold)) return "unsure";
  return best && best.id && best.score >= threshold ? best.id : "other";
}

// Energy segmenter (pure): per-frame rms → "start" / "end" (the LiveKit engine gives the browser no VAD signal).
export class Segmenter {
  constructor(opts = {}) {
    this.on = opts.onFloor ?? 0.02;     // rms to start counting speech
    this.off = opts.offFloor ?? 0.012;  // rms below which we count silence
    this.startFrames = opts.startFrames ?? 3;   // consecutive loud frames to open a segment
    this.hangFrames = opts.hangFrames ?? 10;    // consecutive quiet frames to close it
    this._loud = 0; this._quiet = 0; this._in = false;
  }
  // Returns "start" | "end" | null for this frame.
  feed(rms) {
    if (!this._in) {
      if (rms >= this.on) { if (++this._loud >= this.startFrames) { this._in = true; this._loud = 0; this._quiet = 0; return "start"; } }
      else this._loud = 0;
      return null;
    }
    if (rms < this.off) { if (++this._quiet >= this.hangFrames) { this._in = false; this._quiet = 0; return "end"; } }
    else this._quiet = 0;
    return null;
  }
  active() { return this._in; }
  reset() { this._loud = 0; this._quiet = 0; this._in = false; }
  // The start floor follows the voice (a fixed 0.02 never opened on his mic): half his enrolled loudness, else 4× the
  // room's noise — never under 0.012 nor 2× the noise, never over 0.02 (neither known: 0.02). Silence at 0.6 of it.
  tune(profileRms, noise = null) {
    const want = profileRms > 0 ? 0.5 * profileRms : noise != null ? 4 * noise : 0.02;
    this.on = Math.min(0.02, Math.max(0.012, 2 * (noise || 0), want));
    this.off = 0.6 * this.on;
  }
}

// ---- browser adapter (AudioWorklet tap + onnxruntime-web) ------------------------------------

// The tap: an AudioWorklet that posts the mic's samples in chunks of `n` (≈32 ms, the segmenter's frame).
const WORKLET = `class ZaelarSpkTap extends AudioWorkletProcessor {
  constructor(o) { super(); this.n = o.processorOptions.n; this.b = new Float32Array(this.n); this.i = 0; }
  process(ins) {
    const x = ins[0] && ins[0][0];
    if (x) for (let k = 0; k < x.length; k++) { this.b[this.i++] = x[k]; if (this.i === this.n) { this.port.postMessage(this.b.slice(0)); this.i = 0; } }
    return true;
  }
}
registerProcessor("zaelar-spk-tap", ZaelarSpkTap);`;
const _worklets = new WeakSet();
async function workletTap(an, n, onChunk) {
  const ac = an.context;
  if (!ac || !ac.audioWorklet) throw new Error("AudioWorklet unavailable");
  if (!_worklets.has(ac)) {
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
    try { await ac.audioWorklet.addModule(url); } finally { URL.revokeObjectURL(url); }
    _worklets.add(ac);
  }
  const node = new AudioWorkletNode(ac, "zaelar-spk-tap", { numberOfInputs: 1, numberOfOutputs: 0, processorOptions: { n } });
  node.port.onmessage = (e) => onChunk(e.data);
  an.connect(node);
  return () => { try { an.disconnect(node); } catch (_) {} node.port.onmessage = null; };
}

// The browser's own resampler, to the model's 16 kHz.
export async function resampleTo16k(x, sr) {
  const n = Math.max(1, Math.round(x.length * FB.sr / sr));
  const oac = new OfflineAudioContext(1, n, FB.sr);
  const b = oac.createBuffer(1, x.length, sr);
  b.copyToChannel(x, 0);
  const s = oac.createBufferSource();
  s.buffer = b; s.connect(oac.destination); s.start();
  return (await oac.startRendering()).getChannelData(0);
}

// The model on onnxruntime-web: `embed(x16) → normalised Float32Array(512)`, plus what loading it cost.
export async function loadEmbedder(url = MODEL_URL) {
  const ort = globalThis.ort;
  if (!ort || !ort.InferenceSession) throw new Error("onnxruntime-web is not loaded on this page");
  if (!ort.env.wasm.wasmPaths) ort.env.wasm.wasmPaths = ORT_WASM_PATH;
  const t0 = performance.now();
  const res = await fetch(url);
  if (!res.ok) throw new Error(`speaker model: HTTP ${res.status}`);
  const bytes = new Uint8Array(await new Response(res.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
  const hex = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), (b) => b.toString(16).padStart(2, "0")).join("");
  if (hex !== MODEL_SHA256) throw new Error("speaker model does not match its pinned hash");
  const s = await ort.InferenceSession.create(bytes, { executionProviders: ["wasm"] });
  const loadMs = performance.now() - t0;
  const embed = async (x16) => {
    const f = fbank(x16);
    const out = await s.run({ [s.inputNames[0]]: new ort.Tensor("float32", f.data, [1, f.frames, FB.bins]) });
    return normalize(out[s.outputNames[0]].data);
  };
  return { embed, loadMs, bytes: bytes.length };
}

// SpeakerID taps the live mic analyser, self-segments, auto-enrolls the operator's first speech segments, embeds
// and classifies every later segment, and hands each verdict to `onUtterance`. It NEVER gates or blocks anything.
export class SpeakerID {
  // getAnalyser: () => AnalyserNode|null   ·   getSampleRate: () => number
  // Seams for tests: `tap(an, n, onChunk) → detach`, `embed(x16) → Promise<Float32Array>`, `resample(x, sr)`.
  constructor(getAnalyser, getSampleRate, opts = {}) {
    this.getAnalyser = getAnalyser;
    this.getSampleRate = getSampleRate;
    this.minEnroll = opts.minEnroll ?? 4;        // operator segments to finish auto-enrollment
    this.operatorThreshold = opts.operatorThreshold ?? null;   // cosine (or a reader of it); null = not calibrated
    this.onUtterance = opts.onUtterance || (() => {});
    this.onState = opts.onState || (() => {});
    this.onModel = opts.onModel || (() => {});   // once: {ok, loadMs, bytes, model} | {ok: false, error}
    this.isEnrollable = opts.isEnrollable || (() => true);
    // SUPPRESSION: the agent's own voice (back through his mic) must never become a segment — it could be enrolled.
    this.suppressed = opts.suppressed || (() => false);
    this.profiles = {};                          // {operator: profile, "known:<id>": profile, ...}
    for (const [id, p] of Object.entries(opts.profiles || {})) if (isProfile(p)) this.profiles[id] = p;
    this._tap = opts.tap || workletTap;
    this._embedFn = opts.embed || null;
    this._resample = opts.resample || resampleTo16k;
    this.modelUrl = opts.modelUrl || MODEL_URL;
    this._seg = new Segmenter(opts);
    this._fixed = opts.onFloor != null;
    this._an = null; this._detach = null; this._sr = 0;
    this._q = []; this._pre = []; this._buf = []; this._bufN = 0;
    this._enroll = []; this._enrollRms = [];
    this._jobs = Promise.resolve(); this._pending = 0; this._embedP = null;
    this._peakRms = 0; this._noise = 0; this._heard = 0;   // loudest chunk · the room's floor and chunks it rests on
    this._model = false; this._readyWaits = [];            // the model loaded · who waits for `ready()`
    this._retune();
  }

  // READY = the model is loaded, the tap is on the analyser and ~1 s of the room is measured (the start floor then
  // follows the room instead of the fixed 0.02 a quiet mic never reaches). A training asks for its first sentence
  // only then: before it, words he says open nothing, or are judged against a floor that is not his room's.
  isReady() { return this._model && !!this._detach && this._heard >= READY_CHUNKS; }
  ready() { return this.isReady() ? Promise.resolve() : new Promise((r) => this._readyWaits.push(r)); }
  _checkReady() {
    if (!this._readyWaits.length || !this.isReady()) return;
    this._retune();
    for (const r of this._readyWaits.splice(0)) { try { r(); } catch (_) {} }
  }

  _retune() {
    if (this._fixed) return;
    const p = this.profiles.operator;
    this._seg.tune(p && p.rms ? p.rms.m : 0, this._heard >= READY_CHUNKS ? this._noise : null);
  }

  enrolled() { return !!this.profiles.operator; }
  peakRms() { return this._peakRms; }
  startFloor() { return this._seg.on; }

  // Call from a render loop while the mic is live: (re)attaches the tap and processes the chunks it posted.
  tick() {
    const an = this.getAnalyser && this.getAnalyser();
    if (an !== this._an) this._attach(an);
    if (this.suppressed()) {                     // the agent is talking: drop anything in flight, listen to nothing
      this._q.length = 0;
      if (this._seg.active() || this._buf.length) { this._seg.reset(); this._buf = []; this._bufN = 0; }
      return;
    }
    while (this._q.length) this._feed(this._q.shift());
    this._checkReady();
  }

  _attach(an) {
    if (this._detach) { try { this._detach(); } catch (_) {} this._detach = null; }
    this._an = an; this._q = []; this._buf = []; this._bufN = 0; this._seg.reset();
    if (!an) return;
    this._sr = this.getSampleRate() || 48000;
    const n = 128 * Math.max(1, Math.round(this._sr * 0.032 / 128));
    const maxQ = Math.ceil(10 * this._sr / n);   // a throttled background tab keeps at most ~10 s queued
    Promise.resolve(this._tap(an, n, (c) => { this._q.push(c); if (this._q.length > maxQ) this._q.shift(); }))
      .then((d) => { if (this._an === an) this._detach = d; else if (d) d(); })
      .catch((e) => this.onModel({ ok: false, error: `tap: ${(e && e.message) || e}` }));
    this._embedder().catch(() => {});           // load the model now, not on the first verdict
  }

  _embedder() {
    if (!this._embedP) {
      this._embedP = (this._embedFn ? Promise.resolve(this._embedFn)
        : loadEmbedder(this.modelUrl).then(({ embed, loadMs, bytes }) => {
          this.onModel({ ok: true, model: MODEL_ID, loadMs, bytes });
          return embed;
        }, (e) => { this.onModel({ ok: false, error: String((e && e.message) || e) }); throw e; }))
        .then((embed) => { this._model = true; return embed; });
    }
    return this._embedP;
  }

  _feed(chunk) {
    const rms = rmsOf(chunk);
    if (rms > this._peakRms) this._peakRms = rms;
    if (!this._seg.active()) {
      this._noise = this._heard++ && rms > this._noise ? this._noise + 0.002 * (rms - this._noise) : rms;
      if (!(this._heard % 60)) this._retune();
    }
    this._pre.push(chunk);
    if (this._pre.length > this._seg.startFrames) this._pre.shift();
    const ev = this._seg.feed(rms);
    if (ev === "start") { this._buf = this._pre.slice(); this._bufN = this._buf.reduce((s, c) => s + c.length, 0); }
    else if (this._seg.active()) {
      this._buf.push(chunk); this._bufN += chunk.length;
      if (this._bufN >= MAX_SEG_S * this._sr) this._close(0);
    }
    if (ev === "end") this._close(this._seg.hangFrames - 1);   // the trailing silence is not his voice
  }

  _close(trim) {
    const buf = trim > 0 ? this._buf.slice(0, Math.max(0, this._buf.length - trim)) : this._buf;
    this._buf = []; this._bufN = 0;
    const n = buf.reduce((s, c) => s + c.length, 0);
    if (n < MIN_SEG_S * this._sr || this._pending >= 2) return;   // too short to judge, or the model is behind
    const x = new Float32Array(n);
    let o = 0;
    for (const c of buf) { x.set(c, o); o += c.length; }
    const sr = this._sr;
    this._pending++;
    this._jobs = this._jobs.then(() => this._judge(x, sr)).catch(() => {}).finally(() => { this._pending--; });
  }

  async _judge(x, sr) {
    const x16 = sr === FB.sr ? x : await this._resample(x, sr);
    const embed = await this._embedder();
    const t0 = performance.now();
    const e = await embed(x16);
    const features = { rms: rmsOf(x), dur: x16.length / FB.sr, ms: performance.now() - t0 };
    if (!this.profiles.operator) {               // ENROLLMENT: learn the operator's first segments
      if (!this.isEnrollable()) return;
      this._enroll.push(e); this._enrollRms.push(features.rms);
      this.onState({ enrolling: true, count: this._enroll.length, need: this.minEnroll });
      if (this._enroll.length >= this.minEnroll) {
        const rms = this._enrollRms.reduce((a, b) => a + b, 0) / this._enrollRms.length;
        this.profiles.operator = buildProfile(this._enroll, rms);
        this._enroll = []; this._enrollRms = [];
        this._retune();
        this.onState({ enrolling: false, enrolled: true });
      }
      this.onUtterance({ label: "enroll", score: 0, features });
      return;
    }
    const best = classify(e, this.profiles);
    const thr = this.operatorThreshold;
    const label = labelFor(best, typeof thr === "function" ? thr() : thr);
    const opScore = matchScore(e, this.profiles.operator);
    this.onUtterance({ label, score: best.score, opScore, opDist: distancesTo(e, this.profiles.operator),
      matched: best.id, gap: best.gap, features });
  }

  // Stop listening: the tap leaves the analyser (the session's stop; a new SpeakerID starts afresh).
  stop() { this._attach(null); }

  addProfile(id, profile) { if (isProfile(profile)) { this.profiles[id] = profile; this._retune(); } }
  reset() {
    this._enroll = []; this._enrollRms = []; this._buf = []; this._bufN = 0; this._q = [];
    this._seg.reset(); this.profiles = {}; this._retune();
  }
}
