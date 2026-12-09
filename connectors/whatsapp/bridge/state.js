import pino from 'pino';

// The one live connection, shared by the socket side (link.js) and the HTTP side (http.js, acts.js, groups.js).
export const wa = {
  sock: null,                 // the Baileys socket while one exists
  status: 'disconnected',     // 'connected' once WhatsApp accepted the session
  qr: null,                   // the pairing QR as a PNG data-URI while the device is waiting to be linked
};

export function connected() {
  return !!wa.sock && wa.status === 'connected';
}

// Baileys logs through this; only warnings and errors reach the engine's output.
export const log = pino({ level: 'warn' });
