// What a message says: its text, its media kind, and (for a live message) its media saved to disk.
import path from 'path';
import { mkdirSync, writeFileSync } from 'fs';
import { randomBytes } from 'crypto';
import { downloadMediaMessage } from '@whiskeysockets/baileys';
import { MEDIA_DIRS, MEDIA_MAX_BYTES } from './settings.js';
import { wa, log } from './state.js';

// Envelopes WhatsApp wraps a message in (disappearing, view once, a document with a caption): the content is inside.
const ENVELOPES = ['ephemeralMessage', 'viewOnceMessage', 'viewOnceMessageV2', 'viewOnceMessageV2Extension',
                   'documentWithCaptionMessage'];

export function inner(msg) {
  let c = msg?.message || {};
  for (let depth = 0; depth < 4; depth += 1) {
    const env = ENVELOPES.find((k) => c[k]?.message);
    if (!env) break;
    c = c[env].message;
  }
  return c.templateMessage?.hydratedTemplate || c.buttonsMessage || c.listMessage || c;
}

// Media kinds, the field each lives in, where its file goes and the extension of its mimetype.
const MEDIA = [
  { field: 'imageMessage', kind: 'image', dir: 'image', prefix: 'img',
    ext: (m) => ({ 'image/png': '.png', 'image/webp': '.webp', 'image/gif': '.gif' }[m] || '.jpg') },
  { field: 'videoMessage', kind: 'video', dir: 'document', prefix: 'vid', ext: (m) => (m.includes('mp4') ? '.mp4' : '.mkv') },
  { field: 'audioMessage', kind: 'audio', dir: 'audio', prefix: 'aud', ext: (m) => (m.includes('mp4') ? '.m4a' : '.ogg') },
  { field: 'documentMessage', kind: 'document', dir: 'document', prefix: 'doc', ext: () => '' },
  { field: 'stickerMessage', kind: 'sticker', dir: null },
];

function mediaOf(content) {
  const spec = MEDIA.find((s) => content[s.field]);
  if (!spec) return null;
  const node = content[spec.field];
  const kind = spec.kind === 'audio' && node.ptt ? 'ptt' : spec.kind;   // a voice note is audio marked ptt
  return { spec, node, kind };
}

// Text and media kind, downloading nothing: what a chat row, a scrollback line or the past needs.
export function gist(msg) {
  const c = inner(msg);
  const media = mediaOf(c);
  if (media) return { body: media.node.caption || '', mediaType: media.kind };
  return { body: c.conversation || c.extendedTextMessage?.text || '', mediaType: '' };
}

// A body that is never empty: media without a caption reads as «[kind received]».
export function bodyOf(g) {
  return g.body || (g.mediaType ? `[${g.mediaType} received]` : '');
}

function overCap(node) {
  const size = Number(node?.fileLength?.toString?.() ?? node?.fileLength ?? 0);
  return MEDIA_MAX_BYTES > 0 && Number.isFinite(size) && size > MEDIA_MAX_BYTES;
}

// Save a live message's media file and return its path, or '' when it is not saved (a sticker, over the cap,
// or the download failed — its kind still travels).
export async function saveMedia(msg) {
  const media = mediaOf(inner(msg));
  if (!media?.spec.dir) return '';
  const { spec, node } = media;
  if (overCap(node)) return '';
  try {
    const bytes = await downloadMediaMessage(msg, 'buffer', {}, { logger: log, reuploadRequest: wa.sock.updateMediaMessage });
    const dir = MEDIA_DIRS[spec.dir];
    mkdirSync(dir, { recursive: true });
    const tag = randomBytes(6).toString('hex');
    const name = spec.field === 'documentMessage'
      ? `${spec.prefix}_${tag}_${path.basename(node.fileName || 'document').replace(/[^a-zA-Z0-9._-]/g, '_')}`
      : `${spec.prefix}_${tag}${spec.ext(String(node.mimetype || ''))}`;
    const file = path.join(dir, name);
    writeFileSync(file, bytes);
    return file;
  } catch (err) {
    console.error(`[bridge] ${spec.kind} not saved:`, err.message);
    return '';
  }
}
