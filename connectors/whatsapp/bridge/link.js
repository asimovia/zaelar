// The link to WhatsApp: one Baileys socket on the saved session, and what each of its events changes.
// This device only OBSERVES: every message travels to the engine with its direction; nothing here answers.
import { makeWASocket, useMultiFileAuthState, DisconnectReason, fetchLatestBaileysVersion } from '@whiskeysockets/baileys';
import qrTerminal from 'qrcode-terminal';
import QRCode from 'qrcode';
import { SESSION_DIR, DEVICE_NAME, DEBUG } from './settings.js';
import { isGroup, isListable, seconds, digits } from './ids.js';
import { wa, log } from './state.js';
import * as book from './books.js';
import * as feed from './feed.js';
import { gist, bodyOf, saveMedia } from './content.js';

const HISTORY_ON_DEMAND = 6;   // the syncType of a page the phone sends because we asked for it

function trace(event) { if (DEBUG) console.log(JSON.stringify(event)); }

// The fields every message event carries; a live one adds its media files and whether it is scrollback.
function messageEvent(m, g, chatName, extra) {
  const senderId = m.key.participant || m.key.remoteJid;
  return {
    messageId: m.key.id, chatId: m.key.remoteJid, senderId,
    senderName: m.pushName || digits(senderId), chatName, isGroup: isGroup(m.key.remoteJid),
    body: bodyOf(g), hasMedia: !!g.mediaType, mediaType: g.mediaType, mediaUrls: [],
    timestamp: seconds(m.messageTimestamp), direction: m.key.fromMe ? 'out' : 'in', ...extra,
  };
}

function storedName(chatId) {
  return isGroup(chatId) ? (book.subjects.get(chatId) || digits(chatId)) : (book.chats.get(chatId)?.name || '');
}

// Every real message moves its chat in the list, ours and groups included.
function moveChat(m, g) {
  const id = m.key.remoteJid;
  book.noteChat(id, {
    ts: seconds(m.messageTimestamp), preview: g.body, mediaType: g.mediaType, fromMe: !!m.key.fromMe,
    lastId: m.key.id, sender: m.key.fromMe ? '' : (m.pushName || ''), participant: m.key.participant || '',
    name: !isGroup(id) && !m.key.fromMe ? m.pushName : undefined,
  });
}

async function onMessages({ messages, type }) {
  if (type !== 'notify' && type !== 'append') return;
  for (const m of messages || []) {
    book.notePair(m.key?.remoteJid, m.key?.remoteJidAlt);
    book.notePair(m.key?.participant, m.key?.participantAlt);
    if (!m.message) continue;
    const chatId = m.key.remoteJid;
    const g = gist(m);
    if (g.body || g.mediaType) moveChat(m, g);
    trace({ event: 'upsert', type, fromMe: !!m.key.fromMe, chatId, keys: Object.keys(m.message) });
    // What he sends himself to a group or a status is not forwarded; a sticker alone carries nothing to read.
    if (m.key.fromMe && (isGroup(chatId) || !isListable(chatId))) continue;
    if (!g.body && (!g.mediaType || g.mediaType === 'sticker')) continue;
    const file = await saveMedia(m);
    const name = isGroup(chatId) ? ((await book.subjectOf(chatId)) || digits(chatId))
                                 : (m.pushName || digits(m.key.participant || chatId));
    feed.messages.add(messageEvent(m, g, name, {
      mediaUrls: file ? [file] : [],
      history: type === 'append' && feed.isScrollback(chatId),
    }));
  }
}

// The history sync. At pairing it carries the account's chats and past (to the archive, through GET /sync); later
// it is how the phone answers a request for older messages of one chat (scrollback, through GET /messages).
function onHistory({ chats, contacts, messages, syncType, lidPnMappings }) {
  for (const p of lidPnMappings || []) book.notePair(p?.lid, p?.pn);
  console.log(JSON.stringify({ event: 'history', syncType, chats: (chats || []).length,
                               messages: (messages || []).length }));
  (contacts || []).forEach(book.noteContact);
  for (const c of chats || []) {
    const last = c.messages?.[0]?.message;
    const g = last ? gist(last) : null;
    book.noteChat(c.id, {
      name: c.name || c.displayName || '', unread: typeof c.unreadCount === 'number' ? c.unreadCount : undefined,
      archived: c.archived === true || undefined, pinned: c.pinned ? true : undefined,
      muted: Number(c.muteEndTime || 0) > Date.now() / 1000 || undefined,
      ts: seconds(c.conversationTimestamp) || (last ? seconds(last.messageTimestamp) : 0),
      preview: g?.body, mediaType: g?.mediaType, fromMe: last ? !!last.key?.fromMe : undefined,
      lastId: last?.key?.id, sender: last?.pushName || '', participant: last?.key?.participant || '',
    });
  }
  const onDemand = syncType === HISTORY_ON_DEMAND;
  for (const m of messages || []) {
    const chatId = m?.key?.remoteJid;
    if (!m?.message || !isListable(chatId)) continue;
    const g = gist(m);
    if (!g.body && !g.mediaType) continue;
    if (onDemand) {
      feed.messages.add(messageEvent(m, g, storedName(chatId), { history: true }));
    } else {
      const ev = messageEvent(m, g, isGroup(chatId) ? (book.subjects.get(chatId) || '') : storedName(chatId), {});
      if (m.key.fromMe) ev.senderName = '';
      feed.past.add(ev);
    }
  }
}

function onChatChanges(updates) {
  for (const u of updates || []) {
    const id = u?.id;
    if (!id || id.includes('status')) continue;
    const n = u.unreadCount;
    // A live message reports +n; read on any device reports 0; «mark as unread» reports -1.
    if (n === 0) book.noteChat(id, { unread: 0 });
    else if (n === -1) book.noteChat(id, { unread: Math.max(1, book.chats.get(id)?.unread || 0) });
    else if (typeof n === 'number' && n > 0) book.noteChat(id, { unreadDelta: n });
    if (u.archived !== undefined || u.pinned !== undefined) {
      book.noteChat(id, { archived: u.archived === true || undefined, pinned: u.pinned ? true : undefined });
      const row = book.chats.get(id);
      if (row && u.archived === false) { delete row.archived; book.chats.saveSoon(); }
    }
    // Read elsewhere is a whole-chat signal: only a counter back at zero says it.
    if (n === 0 || n === null) feed.reads.add({ chatId: id, at: Math.floor(Date.now() / 1000) });
  }
}

let groupsListed = false;
async function listGroups() {
  if (groupsListed) return;
  try {
    for (const g of Object.values((await wa.sock.groupFetchAllParticipating()) || {})) {
      if (!g?.id) continue;
      if (g.subject) book.subjects.set(g.id, g.subject);
      book.noteChat(g.id, { name: g.subject || '' });
    }
    groupsListed = true;
  } catch (err) { console.error('[bridge] groups not listed:', err.message); }
}

function onConnection({ connection, lastDisconnect, qr }) {
  if (qr) {
    console.log('\nScan this code in WhatsApp → Linked devices:\n');
    qrTerminal.generate(qr, { small: true });
    QRCode.toDataURL(qr, { margin: 1, width: 320 }).then((uri) => { wa.qr = uri; }).catch(() => {});
  }
  if (connection === 'open') {
    wa.status = 'connected';
    wa.qr = null;
    console.log('WhatsApp connected');
    listGroups();
  } else if (connection === 'close') {
    wa.status = 'disconnected';
    const code = lastDisconnect?.error?.output?.statusCode;
    if (code === DisconnectReason.loggedOut) {
      console.log('WhatsApp logged this device out: it has to be linked again.');
      process.exit(1);
    }
    // 515 is WhatsApp asking for a restart, usual right after pairing.
    console.log(`WhatsApp connection closed (${code}); reconnecting`);
    setTimeout(connect, code === DisconnectReason.restartRequired ? 1000 : 3000);
  }
}

export async function connect() {
  const { state, saveCreds } = await useMultiFileAuthState(SESSION_DIR);
  const { version } = await fetchLatestBaileysVersion();
  const sock = makeWASocket({
    version, auth: state, logger: log, printQRInTerminal: false,
    browser: [DEVICE_NAME, 'Chrome', '120.0'],      // the phone lists the device as «Chrome (Zaelar)»
    syncFullHistory: false, markOnlineOnConnect: false,
    // Needed to finish a retry handshake for a message we never stored: an empty one is enough.
    getMessage: async () => ({ conversation: '' }),
  });
  wa.sock = sock;
  // The session's keys change as it runs: written every time, or the next start cannot log in.
  sock.ev.on('creds.update', () => { saveCreds(); book.reloadPhones(); });
  sock.ev.on('connection.update', onConnection);
  sock.ev.on('messages.upsert', onMessages);
  sock.ev.on('contacts.upsert', (rows) => (rows || []).forEach(book.noteContact));
  sock.ev.on('contacts.update', (rows) => (rows || []).forEach(book.noteContact));
  sock.ev.on('lid-mapping.update', (m) => [].concat(m || []).forEach((p) => book.notePair(p?.lid, p?.pn)));
  sock.ev.on('messaging-history.set', onHistory);
  sock.ev.on('chats.upsert', (rows) => (rows || []).forEach((c) => book.noteChat(c.id, {
    name: c.name || '', ts: seconds(c.conversationTimestamp) })));
  sock.ev.on('chats.update', onChatChanges);
}
