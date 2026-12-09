// The routes that ACT on his account, each one act the engine decided: send, unsend, read marks, older messages.
import path from 'path';
import { existsSync, readFileSync, unlinkSync } from 'fs';
import { execFileSync } from 'child_process';
import { tmpdir } from 'os';
import { randomBytes } from 'crypto';
import { MAX_TEXT, PART_GAP_MS, SEND_TIMEOUT_MS } from './settings.js';
import { isGroup, nowSeconds } from './ids.js';
import { wa, connected } from './state.js';
import * as book from './books.js';
import * as feed from './feed.js';

// Every acting route needs the link up: 503 otherwise, before anything is read.
export function needLink(req, res, next) {
  if (connected()) return next();
  res.status(503).json({ error: 'Not connected to WhatsApp' });
}

// One send through the socket, given up after SEND_TIMEOUT_MS: an upload can hang inside it.
export function deliver(chatId, content) {
  let timer;
  const late = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`send timed out after ${SEND_TIMEOUT_MS / 1000}s`)), SEND_TIMEOUT_MS);
  });
  return Promise.race([wa.sock.sendMessage(chatId, content), late]).finally(() => clearTimeout(timer));
}

// A long text goes in parts no longer than MAX_TEXT, cut at a line break, else a space, else anywhere.
export function parts(text, max = MAX_TEXT) {
  let rest = String(text || '');
  if (!rest) return [];
  if (!(max >= 1) || rest.length <= max) return [rest];
  const out = [];
  while (rest.length > max) {
    let cut = rest.lastIndexOf('\n', max);
    if (cut < max / 2) cut = rest.lastIndexOf(' ', max);
    if (cut < 1) cut = max;
    out.push(rest.slice(0, cut).trimEnd());
    rest = rest.slice(cut).trimStart();
  }
  if (rest) out.push(rest);
  return out;
}

const KIND_BY_EXT = { image: ['jpg', 'jpeg', 'png', 'webp', 'gif'], video: ['mp4', 'mov', 'avi', 'mkv', '3gp'],
                      audio: ['ogg', 'opus', 'mp3', 'wav', 'm4a'] };
const MIME = { jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp', gif: 'image/gif',
               mp4: 'video/mp4', mov: 'video/quicktime', avi: 'video/x-msvideo', mkv: 'video/x-matroska',
               '3gp': 'video/3gpp', pdf: 'application/pdf', doc: 'application/msword',
               docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
               xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' };

// WhatsApp draws a voice note only for ogg/opus: anything else is converted with ffmpeg when it is installed,
// and sent as a plain audio file when it is not.
function voiceNote(file, ext) {
  if (['ogg', 'opus'].includes(ext)) return { audio: readFileSync(file), mimetype: 'audio/ogg; codecs=opus', ptt: true };
  const out = path.join(tmpdir(), `zaelar_voice_${randomBytes(6).toString('hex')}.ogg`);
  try {
    execFileSync('ffmpeg', ['-y', '-i', file, '-ar', '48000', '-ac', '1', '-c:a', 'libopus', out],
                 { timeout: 30000, stdio: 'pipe' });
    return { audio: readFileSync(out), mimetype: 'audio/ogg; codecs=opus', ptt: true };
  } catch (err) {
    console.warn('[bridge] voice note not converted, sent as audio:', err.message);
    return { audio: readFileSync(file), mimetype: 'audio/mpeg', ptt: false };
  } finally {
    try { if (existsSync(out)) unlinkSync(out); } catch { /* temp file */ }
  }
}

function mediaContent(file, { mediaType, caption, fileName }) {
  const ext = file.toLowerCase().split('.').pop();
  const kind = mediaType || Object.keys(KIND_BY_EXT).find((k) => KIND_BY_EXT[k].includes(ext)) || 'document';
  const text = caption || undefined;
  if (kind === 'image') return { image: readFileSync(file), caption: text, mimetype: MIME[ext] || 'image/jpeg' };
  if (kind === 'video') return { video: readFileSync(file), caption: text, mimetype: MIME[ext] || 'video/mp4' };
  if (kind === 'audio') return voiceNote(file, ext);
  return { document: readFileSync(file), fileName: fileName || path.basename(file), caption: text,
           mimetype: MIME[ext] || 'application/octet-stream' };
}

// The key of someone else's message, as read marks need it: in a group, its sender too.
function theirKey(chatId, messageId, senderId) {
  const key = { remoteJid: chatId, id: messageId, fromMe: false };
  if (isGroup(chatId) && senderId) key.participant = senderId;
  return key;
}

const failed = (res, err, extra = {}) => res.status(500).json({ ...extra, error: String(err?.message || err) });

export function mountActs(app) {
  app.post('/send', needLink, async (req, res) => {
    const { chatId, message } = req.body || {};
    if (!chatId || !message) return res.status(400).json({ error: 'chatId and message are required' });
    try {
      const ids = [];
      const all = parts(message);
      for (const [i, text] of all.entries()) {
        const sent = await deliver(chatId, { text });
        if (sent?.key?.id) ids.push(sent.key.id);
        if (i < all.length - 1) await new Promise((r) => setTimeout(r, PART_GAP_MS));
      }
      res.json({ success: true, messageId: ids[ids.length - 1], messageIds: ids });
    } catch (err) { failed(res, err); }
  });

  // «Delete for everyone» of one of OUR messages: a revoke of its own key. WhatsApp's refusal is the answer.
  app.post('/delete', needLink, async (req, res) => {
    const { chatId, messageId } = req.body || {};
    if (!chatId || !messageId) return res.status(400).json({ error: 'chatId and messageId are required' });
    try {
      await deliver(chatId, { delete: { remoteJid: chatId, fromMe: true, id: messageId } });
      res.json({ success: true, deleted: messageId });
    } catch (err) { failed(res, err); }
  });

  app.post('/send-media', needLink, async (req, res) => {
    const { chatId, filePath } = req.body || {};
    if (!chatId || !filePath) return res.status(400).json({ error: 'chatId and filePath are required' });
    if (!existsSync(filePath)) return res.status(404).json({ error: `File not found: ${filePath}` });
    try {
      const sent = await deliver(chatId, mediaContent(filePath, req.body));
      res.json({ success: true, messageId: sent?.key?.id });
    } catch (err) { failed(res, err); }
  });

  // Mark messages read on the phone: { keys: [{chatId, messageId, senderId?}] } or one such key as the body.
  app.post('/mark-read', needLink, async (req, res) => {
    const given = Array.isArray(req.body?.keys) ? req.body.keys : (req.body?.chatId ? [req.body] : []);
    if (!given.length) return res.status(400).json({ error: 'chatId+messageId or keys[] required' });
    const keys = given.filter((k) => k?.chatId && k?.messageId).map((k) => theirKey(k.chatId, k.messageId, k.senderId));
    if (!keys.length) return res.status(400).json({ error: 'no valid keys (need chatId+messageId)' });
    try {
      await wa.sock.readMessages(keys);
      res.json({ success: true, marked: keys.length });
    } catch (err) { failed(res, err, { success: false }); }
  });

  // «Mark as unread»: WhatsApp marks the CHAT, anchored on one of its messages.
  app.post('/mark-unread', needLink, async (req, res) => {
    const { chatId, messageId, senderId, ts } = req.body || {};
    if (!chatId || !messageId) return res.status(400).json({ error: 'chatId and messageId are required' });
    try {
      const anchor = { key: theirKey(chatId, messageId, senderId), messageTimestamp: Number(ts) || nowSeconds() };
      await wa.sock.chatModify({ markRead: false, lastMessages: [anchor] }, chatId);
      book.noteChat(chatId, { unread: Math.max(1, book.chats.get(chatId)?.unread || 0) });
      res.json({ success: true });
    } catch (err) { failed(res, err, { success: false }); }
  });

  // Older messages of one chat. History lives on the PHONE: we can only ask it, it answers later (as scrollback
  // on GET /messages) or not at all, so the answer here is only that we asked.
  app.post('/history', needLink, async (req, res) => {
    const { chatId, oldestId, oldestTs, limit, oldestFromMe, includeAnchor } = req.body || {};
    if (!chatId || !oldestId) return res.status(400).json({ error: 'chatId and oldestId are required' });
    if (typeof wa.sock.fetchMessageHistory !== 'function') {
      return res.json({ available: false, requested: 0, error: 'this Baileys build has no fetchMessageHistory' });
    }
    try {
      const count = Math.max(1, Math.min(100, Number(limit) || 30));
      feed.expectScrollback(chatId);
      const row = book.chats.get(chatId);
      if (includeAnchor && row?.last && row.lastId === oldestId) {
        // The anchor itself never comes back from the phone: the book has it.
        const l = row.last;
        feed.messages.add({ messageId: oldestId, chatId, senderId: chatId, senderName: l.sender || row.name || '',
          chatName: (isGroup(chatId) && book.subjects.get(chatId)) || row.name || '', isGroup: isGroup(chatId),
          body: l.body || `[${l.mediaType} received]`, hasMedia: !!l.mediaType, mediaType: l.mediaType, mediaUrls: [],
          timestamp: l.ts, direction: l.fromMe ? 'out' : 'in', history: true });
      }
      const ts = Number(oldestTs) || 0;   // the phone wants milliseconds; callers speak seconds
      await wa.sock.fetchMessageHistory(count, { remoteJid: chatId, id: oldestId, fromMe: !!oldestFromMe },
                                        ts && ts < 1e12 ? Math.round(ts * 1000) : ts);
      res.json({ available: true, requested: count });
    } catch (err) { failed(res, err, { available: false }); }
  });
}
