#!/usr/bin/env node
// Zaelar's WhatsApp bridge: a linked device of the person's account, served to the engine over loopback HTTP.
// The engine starts it (connectors/whatsapp/bridge_proc.py) and talks to it through connectors/whatsapp/client.py.
//
//   node bridge.js --port <port> --session <dir>
//
// The session directory holds the pairing; with it the bridge reconnects without a new QR.
// Routes: reads.js (what arrived, what the device knows, health) · acts.js (send, unsend, read marks, older
// messages) · groups.js (his groups). The socket and its events: link.js.
import express from 'express';
import path from 'path';
import { readFileSync, readdirSync } from 'fs';
import { createHash } from 'crypto';
import { fileURLToPath } from 'url';
import { PORT, SESSION_DIR } from './settings.js';
import { connect } from './link.js';
import { mountReads } from './reads.js';
import { mountActs } from './acts.js';
import { mountGroups } from './groups.js';

// The hash of the code this process runs (every .js here, by name): /health reports it, and the engine retires
// a bridge whose hash is not the one on disk, so an update never keeps serving old code.
const HERE = path.dirname(fileURLToPath(import.meta.url));
const digest = createHash('sha256');
for (const f of readdirSync(HERE).filter((n) => n.endsWith('.js')).sort()) digest.update(readFileSync(path.join(HERE, f)));
const SCRIPT_HASH = digest.digest('hex').slice(0, 16);

// Loopback only, and only for a loopback Host header: a page in a browser on this machine cannot reach the bridge
// through a name that resolves to 127.0.0.1 (DNS rebinding).
const LOOPBACK = new Set(['localhost', '127.0.0.1', '::1']);

function hostName(header) {
  const h = String(header || '').trim().toLowerCase();
  if (h.startsWith('[')) return h.slice(1, h.indexOf(']'));
  const colon = h.lastIndexOf(':');
  return colon > 0 && h.indexOf(':') === colon ? h.slice(0, colon) : h;
}

const app = express();
app.use((req, res, next) => (LOOPBACK.has(hostName(req.headers.host)) ? next()
  : res.status(400).json({ error: 'The bridge answers loopback hosts only.' })));
app.use(express.json());
mountReads(app, SCRIPT_HASH);
mountActs(app);
mountGroups(app);

app.listen(PORT, '127.0.0.1', () => {
  console.log(`WhatsApp bridge on 127.0.0.1:${PORT} · session ${SESSION_DIR}`);
  connect().catch((err) => { console.error('[bridge] WhatsApp link failed to start:', err); process.exit(1); });
});
