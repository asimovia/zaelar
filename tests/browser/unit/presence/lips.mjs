// lips.mjs — the face's lip sync listens on the page's audio graph (node, stubs). argv[2] = the talking-avatar folder,
// argv[3] = the presence folder. Prints one JSON line.
import { readFile } from "node:fs/promises";
const vendor = new URL("file://" + process.argv[2].replace(/\/?$/, "/"));
const presence = new URL("file://" + process.argv[3].replace(/\/?$/, "/"));

let opened = 0, closed = false, port = null;
globalThis.AudioContext = class { constructor() { opened++; this.state = "suspended"; this.sampleRate = 48000;
  this.audioWorklet = { addModule: async () => {} }; } createMediaStreamSource() { return { connect: (n) => n, disconnect() {} }; }
  resume() { return Promise.resolve(); } close() { return Promise.resolve(); } };
globalThis.AudioWorkletNode = class { constructor() { this.port = port = { onmessage: null }; } disconnect() {} };
globalThis.fetch = async (url) => { const b = await readFile(new URL(url)); return { ok: true, arrayBuffer: async () => b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength) }; };
const page = { state: "running", sampleRate: 48000, currentTime: 0, outputLatency: 0, audioWorklet: { addModule: async () => {} },
  createMediaStreamSource: () => ({ connect: (n) => n, disconnect() {} }), close() { closed = true; return Promise.resolve(); } };

const { TalkingAvatar } = await import(new URL("TalkingAvatar.js", vendor).href);
const avatar = new TalkingAvatar({ container: {}, createRenderer: () => ({ ready: null, dispose() {} }), context: () => page, onError: () => {} });
const stream = { getAudioTracks: () => [{}] };
await avatar.observeStream(stream);
const before = typeof avatar.capturing === "function" ? avatar.capturing() : null;
if (port && port.onmessage) port.onmessage({ data: { time: 0, samples: new Float32Array(1024) } });
const after = typeof avatar.capturing === "function" ? avatar.capturing() : null;
avatar.dispose();

// the «speaking» state with no level: the mouth still opens and closes
const { createRig } = await import(new URL("rig.js?v=1", presence).href);
const { babble } = await import(new URL("face.js?v=1", presence).href);
const rig = createRig(); const opens = [];
for (let i = 0; i < 120; i++) opens.push(rig.update(1000 / 60, { visemes: babble(i / 60), mode: "speaking" }).open);
console.log(JSON.stringify({ opened, borrowed: avatar.context === page, closed, before, after,
  openRange: Math.max(...opens) - Math.min(...opens) }));
