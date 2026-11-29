// Verify a minisign signature of the update manifest with NOTHING installed — the macOS half of `get.sh` (I-03).
//
//   osascript -l JavaScript verify_manifest.js <public key file> <file> <file.minisig>
//
// WHY JAVASCRIPT FOR AUTOMATION. `get.sh` runs on a Mac that has, as far as we may assume, only what Apple ships:
// no `minisign`, no real `python3` (the one on PATH is a stub that offers to install the developer tools), and a
// LibreSSL with neither Ed25519 nor BLAKE2b. `osascript -l JavaScript` is on every Mac since 10.10 and its
// JavaScriptCore has BigInt, which is all Ed25519 verification needs. So the manifest is ALWAYS verified, not only
// when somebody happened to install `minisign`.
//
// The algorithm is the daemon's own (`daemon/update/minisign.py` + `ed25519.py`), line for line: only the
// prehashed `ED` form, the trusted comment covered by the second signature, the key id must match. Verification
// handles only public values, so the textbook big-integer formulas are correct. The hash constants are DERIVED
// (cube and square roots of the first primes) rather than typed, so a typo cannot hide in eighty hex numbers.
//
// Exit 0 and prints "ok <trusted comment>" only for a complete, valid signature; anything else throws, which makes
// `osascript` exit non-zero. The same file runs under Node (`node verify_manifest.js …`) for the test suite.
"use strict";

const M64 = (1n << 64n) - 1n;

// ── constants, derived ────────────────────────────────────────────────────────────────────────────────────────
function iroot(n, k) {   // floor(n ** (1/k)) for BigInt n ≥ 0
  if (n < 2n) return n;
  let x = 1n << BigInt(Math.ceil(n.toString(2).length / Number(k)) + 1);
  for (;;) {
    const y = ((k - 1n) * x + n / x ** (k - 1n)) / k;
    if (y >= x) return x;
    x = y;
  }
}
function primes(count) {
  const out = [];
  for (let n = 2; out.length < count; n++) if (out.every((p) => n % p)) out.push(n);
  return out;
}
const P80 = primes(80);
const K512 = P80.map((p) => iroot(BigInt(p) << 192n, 3n) & M64);        // frac(cbrt(p)) · 2^64
const IV512 = P80.slice(0, 8).map((p) => iroot(BigInt(p) << 128n, 2n) & M64);   // frac(sqrt(p)) · 2^64

const rotr = (x, n) => ((x >> n) | (x << (64n - n))) & M64;

function wordsBE(bytes, off) {
  let v = 0n;
  for (let i = 0; i < 8; i++) v = (v << 8n) | BigInt(bytes[off + i]);
  return v;
}
function wordsLE(bytes, off) {
  let v = 0n;
  for (let i = 7; i >= 0; i--) v = (v << 8n) | BigInt(bytes[off + i]);
  return v;
}

// ── SHA-512 (FIPS 180-4) ──────────────────────────────────────────────────────────────────────────────────────
function sha512(msg) {
  const len = msg.length;
  const padLen = ((len + 17 + 127) >> 7) << 7;
  const buf = new Uint8Array(padLen);
  buf.set(msg);
  buf[len] = 0x80;
  let bits = BigInt(len) * 8n;
  for (let i = padLen - 1; bits > 0n; i--, bits >>= 8n) buf[i] = Number(bits & 0xffn);
  const h = IV512.slice();
  const w = new Array(80);
  for (let off = 0; off < padLen; off += 128) {
    for (let t = 0; t < 16; t++) w[t] = wordsBE(buf, off + t * 8);
    for (let t = 16; t < 80; t++) {
      const s0 = rotr(w[t - 15], 1n) ^ rotr(w[t - 15], 8n) ^ (w[t - 15] >> 7n);
      const s1 = rotr(w[t - 2], 19n) ^ rotr(w[t - 2], 61n) ^ (w[t - 2] >> 6n);
      w[t] = (w[t - 16] + s0 + w[t - 7] + s1) & M64;
    }
    let [a, b, c, d, e, f, g, hh] = h;
    for (let t = 0; t < 80; t++) {
      const S1 = rotr(e, 14n) ^ rotr(e, 18n) ^ rotr(e, 41n);
      const ch = (e & f) ^ (~e & M64 & g);
      const t1 = (hh + S1 + ch + K512[t] + w[t]) & M64;
      const S0 = rotr(a, 28n) ^ rotr(a, 34n) ^ rotr(a, 39n);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const t2 = (S0 + maj) & M64;
      hh = g; g = f; f = e; e = (d + t1) & M64; d = c; c = b; b = a; a = (t1 + t2) & M64;
    }
    [a, b, c, d, e, f, g, hh].forEach((v, i) => { h[i] = (h[i] + v) & M64; });
  }
  const out = new Uint8Array(64);
  h.forEach((v, i) => { for (let j = 0; j < 8; j++) out[i * 8 + j] = Number((v >> BigInt(56 - 8 * j)) & 0xffn); });
  return out;
}

// ── BLAKE2b-512, unkeyed (RFC 7693) ───────────────────────────────────────────────────────────────────────────
const SIGMA = [
  [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], [14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3],
  [11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4], [7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8],
  [9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13], [2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9],
  [12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11], [13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10],
  [6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5], [10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0],
];

function blake2b512(msg) {
  const h = IV512.slice();
  h[0] ^= 0x01010040n;   // digest length 64, no key, fanout 1, depth 1
  const blocks = Math.max(1, Math.ceil(msg.length / 128));
  for (let b = 0; b < blocks; b++) {
    const block = new Uint8Array(128);
    block.set(msg.subarray(b * 128, Math.min(msg.length, b * 128 + 128)));
    const last = b === blocks - 1;
    const counter = BigInt(last ? msg.length : (b + 1) * 128);
    const m = [];
    for (let i = 0; i < 16; i++) m.push(wordsLE(block, i * 8));
    const v = h.concat(IV512);
    v[12] ^= counter & M64;
    v[13] ^= counter >> 64n;
    if (last) v[14] ^= M64;
    const G = (a, bb, c, d, x, y) => {
      v[a] = (v[a] + v[bb] + x) & M64; v[d] = rotr(v[d] ^ v[a], 32n);
      v[c] = (v[c] + v[d]) & M64; v[bb] = rotr(v[bb] ^ v[c], 24n);
      v[a] = (v[a] + v[bb] + y) & M64; v[d] = rotr(v[d] ^ v[a], 16n);
      v[c] = (v[c] + v[d]) & M64; v[bb] = rotr(v[bb] ^ v[c], 63n);
    };
    for (let r = 0; r < 12; r++) {
      const s = SIGMA[r % 10];
      G(0, 4, 8, 12, m[s[0]], m[s[1]]); G(1, 5, 9, 13, m[s[2]], m[s[3]]);
      G(2, 6, 10, 14, m[s[4]], m[s[5]]); G(3, 7, 11, 15, m[s[6]], m[s[7]]);
      G(0, 5, 10, 15, m[s[8]], m[s[9]]); G(1, 6, 11, 12, m[s[10]], m[s[11]]);
      G(2, 7, 8, 13, m[s[12]], m[s[13]]); G(3, 4, 9, 14, m[s[14]], m[s[15]]);
    }
    for (let i = 0; i < 8; i++) h[i] ^= v[i] ^ v[i + 8];
  }
  const out = new Uint8Array(64);
  h.forEach((w, i) => { for (let j = 0; j < 8; j++) out[i * 8 + j] = Number((w >> BigInt(8 * j)) & 0xffn); });
  return out;
}

// ── Ed25519 verification (RFC 8032 §5.1.7) ────────────────────────────────────────────────────────────────────
const P = (1n << 255n) - 19n;
const L = (1n << 252n) + 27742317777372353535851937790883648493n;
const mod = (a) => ((a % P) + P) % P;
function pow(b, e) {
  let r = 1n; b = mod(b);
  for (; e > 0n; e >>= 1n) { if (e & 1n) r = r * b % P; b = b * b % P; }
  return r;
}
const inv = (x) => pow(x, P - 2n);
const D = mod(-121665n * inv(121666n));
const SQRT_M1 = pow(2n, (P - 1n) / 4n);

function add(p1, p2) {
  const [x1, y1, z1, t1] = p1, [x2, y2, z2, t2] = p2;
  const a = mod((y1 - x1) * (y2 - x2)), b = mod((y1 + x1) * (y2 + x2));
  const c = mod(t1 * 2n * D * t2), d = mod(z1 * 2n * z2);
  const e = b - a, f = d - c, g = d + c, h = b + a;
  return [mod(e * f), mod(g * h), mod(f * g), mod(e * h)];
}
function mul(s, pt) {
  let q = [0n, 1n, 1n, 0n];
  for (; s > 0n; s >>= 1n) { if (s & 1n) q = add(q, pt); pt = add(pt, pt); }
  return q;
}
const equal = (a, b) => mod(a[0] * b[2] - b[0] * a[2]) === 0n && mod(a[1] * b[2] - b[1] * a[2]) === 0n;
const leInt = (bytes) => bytes.reduceRight((acc, v) => (acc << 8n) | BigInt(v), 0n);

function recoverX(y, sign) {
  if (y >= P) return null;
  const x2 = mod((y * y - 1n) * inv(D * y * y + 1n));
  if (x2 === 0n) return sign ? null : 0n;
  let x = pow(x2, (P + 3n) / 8n);
  if (mod(x * x - x2) !== 0n) x = mod(x * SQRT_M1);
  if (mod(x * x - x2) !== 0n) return null;
  if (Number(x & 1n) !== sign) x = P - x;
  return x;
}
function decompress(raw) {
  if (raw.length !== 32) return null;
  let y = leInt(raw);
  const sign = Number(y >> 255n);
  y &= (1n << 255n) - 1n;
  const x = recoverX(y, sign);
  return x === null ? null : [x, y, 1n, mod(x * y)];
}
const GY = mod(4n * inv(5n));
const G = [recoverX(GY, 0), GY, 1n, mod(recoverX(GY, 0) * GY)];

function concat(...parts) {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}
function ed25519Verify(pub, msg, sig) {
  if (pub.length !== 32 || sig.length !== 64) return false;
  const A = decompress(pub), rRaw = sig.subarray(0, 32), R = decompress(rRaw);
  if (!A || !R) return false;
  const s = leInt(sig.subarray(32));
  if (s >= L) return false;
  const h = leInt(sha512(concat(rRaw, pub, msg))) % L;
  return equal(mul(s, G), add(R, mul(h, A)));
}

// ── minisign ──────────────────────────────────────────────────────────────────────────────────────────────────
const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
function b64(text, what) {
  const s = text.trim();
  if (!/^[A-Za-z0-9+/]*={0,2}$/.test(s) || s.length % 4) throw new Error(`${what} is not valid base64`);
  const out = [];
  let buf = 0, bits = 0;
  for (const ch of s.replace(/=+$/, "")) {
    buf = (buf << 6) | B64.indexOf(ch); bits += 6;
    if (bits >= 8) { bits -= 8; out.push((buf >> bits) & 0xff); }
  }
  return Uint8Array.from(out);
}
const utf8 = (s) => Uint8Array.from(unescape(encodeURIComponent(s)), (c) => c.charCodeAt(0));
const sameBytes = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);

function verify(publicKeyText, data, signatureText) {
  const keyLines = publicKeyText.split(/\r?\n/).map((l) => l.trim())
    .filter((l) => l && !l.toLowerCase().startsWith("untrusted comment:"));
  if (keyLines.length !== 1) throw new Error("the public key must be exactly one base64 line");
  const key = b64(keyLines[0], "the public key");
  if (key.length !== 42 || key[0] !== 0x45 || key[1] !== 0x64) throw new Error("not a minisign Ed25519 key");
  const lines = signatureText.split(/\r?\n/);
  if (lines.length < 4) throw new Error("the signature file is incomplete");
  if (!lines[0].toLowerCase().startsWith("untrusted comment:")) throw new Error("no comment line");
  const raw = b64(lines[1], "the signature");
  if (raw.length !== 74) throw new Error("the signature has the wrong length");
  if (raw[0] !== 0x45 || raw[1] !== 0x44) throw new Error("only prehashed (ED) minisign signatures are accepted");
  if (!sameBytes(raw.subarray(2, 10), key.subarray(2, 10))) throw new Error("signed by another key");
  const prefix = "trusted comment: ";
  if (!lines[2].startsWith(prefix)) throw new Error("the signature file has no trusted comment");
  const comment = lines[2].slice(prefix.length);
  const globalSig = b64(lines[3], "the comment signature");
  if (globalSig.length !== 64) throw new Error("the comment signature has the wrong length");
  const pub = key.subarray(10), sig = raw.subarray(10);
  if (!ed25519Verify(pub, blake2b512(data), sig)) throw new Error("the signature does not match the file");
  if (!ed25519Verify(pub, concat(sig, utf8(comment)), globalSig)) throw new Error("the trusted comment was altered");
  return comment;
}

// ── entry points: JXA (`osascript -l JavaScript`) and Node ────────────────────────────────────────────────────
function main(args, readBytes, readText) {
  if (args.length !== 3) throw new Error("usage: verify_manifest.js <public key> <file> <file.minisig>");
  return "ok " + verify(readText(args[0]), readBytes(args[1]), readText(args[2]));
}

// eslint-disable-next-line no-unused-vars
function run(argv) {   // osascript calls this with the arguments after the script path
  ObjC.import("Foundation");
  const readBytes = (path) => {
    const d = $.NSData.dataWithContentsOfFile(path);
    if (d.isNil()) throw new Error(`cannot read ${path}`);
    const text = d.base64EncodedStringWithOptions(0).js;
    return text ? b64(text, path) : new Uint8Array(0);
  };
  const readText = (path) => {
    const s = $.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null);
    if (s.isNil()) throw new Error(`cannot read ${path}`);
    return s.js;
  };
  return main(argv, readBytes, readText);
}

if (typeof module !== "undefined" && typeof require === "function" && require.main === module) {
  const fs = require("fs");
  try {
    console.log(main(process.argv.slice(2), (p) => new Uint8Array(fs.readFileSync(p)), (p) => fs.readFileSync(p, "utf8")));
  } catch (e) {
    console.error("refused: " + e.message);
    process.exit(1);
  }
}
if (typeof module !== "undefined") module.exports = { sha512, blake2b512, ed25519Verify, verify };
