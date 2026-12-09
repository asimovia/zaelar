// What this linked device has learnt about the account, kept next to the session so a restart forgets nothing.
// WhatsApp tells a linked device its chats and contacts once (at pairing) and then only what changes, and it
// cannot be asked for an address book; whatever the socket teaches us is written down here.
//   contacts  — who someone is: names, phone, link id        (zaelar-contacts.json)
//   chats     — the chat list: last message, unread, flags   (zaelar-chats.json)
//   phones    — link id → phone number                       (the session's lid-mapping files + what traffic shows)
//   subjects  — group id → subject
import path from 'path';
import { readFileSync, writeFileSync, readdirSync, mkdirSync } from 'fs';
import { SESSION_DIR } from './settings.js';
import { digits, isGroup, isLinked, isPhone, isListable } from './ids.js';
import { wa } from './state.js';

mkdirSync(SESSION_DIR, { recursive: true });

// A map of rows by id, loaded from one JSON file and written back two seconds after its last change.
class SavedMap extends Map {
  constructor(file) {
    super();
    this.file = path.join(SESSION_DIR, file);
    this.timer = null;
    try {
      for (const row of JSON.parse(readFileSync(this.file, 'utf8')) || []) if (row?.id) super.set(row.id, row);
    } catch { /* no file yet */ }
  }

  saveSoon() {
    if (this.timer) return;
    this.timer = setTimeout(() => {
      this.timer = null;
      try { writeFileSync(this.file, JSON.stringify([...this.values()])); }
      catch (err) { console.error(`[bridge] ${path.basename(this.file)} not written:`, err.message); }
    }, 2000);
  }
}

const given = (v) => v !== undefined && v !== null && v !== '';

// ── contacts ────────────────────────────────────────────────────────────────────────────────────────────────
export const contacts = new SavedMap('zaelar-contacts.json');
const WHO = ['name', 'notify', 'verifiedName', 'phoneNumber', 'lid'];   // a change here is news: it moves updatedAt
const KEPT = [...WHO, 'id', 'imgUrl', 'status'];

// Merge one contact update into its row. Updates are partial, so a field the update does not carry is kept.
export function noteContact(c) {
  if (!c?.id) return;
  const before = contacts.get(c.id) || {};
  const after = { ...before };
  for (const k of KEPT) if (given(c[k])) after[k] = c[k];
  const news = WHO.some((k) => String(after[k] ?? '') !== String(before[k] ?? ''));
  if (news) after.updatedAt = Date.now();
  contacts.set(c.id, after);
  if (news || after.imgUrl !== before.imgUrl || after.status !== before.status) contacts.saveSoon();
}

// ── phones behind link ids ──────────────────────────────────────────────────────────────────────────────────
const learnt = {};   // pairs seen in traffic; survive a re-read of the session files
export let phones = {};

function sessionPhones() {
  const out = {};
  try {
    // The session keeps one file per own phone number, «lid-mapping-<phone>.json», holding its link id.
    const files = readdirSync(SESSION_DIR).filter((name) => /^lid-mapping-\d+\.json$/.test(name));
    for (const name of files) {
      const linkId = JSON.parse(readFileSync(path.join(SESSION_DIR, name), 'utf8'));
      if (linkId) out[String(linkId)] = name.slice('lid-mapping-'.length, -'.json'.length);
    }
  } catch { /* unreadable session dir: nothing known */ }
  return out;
}

export function reloadPhones() { phones = { ...sessionPhones(), ...learnt }; }
reloadPhones();

function learnPhone(lidJid, phoneJid) {
  const lid = digits(lidJid);
  const phone = digits(phoneJid);
  if (!lid || !/^\d+$/.test(phone)) return;
  learnt[lid] = phone;
  phones[lid] = phone;
  noteContact({ id: `${lid}@lid`, phoneNumber: phone });
}

// Two addresses of the same person, in either order.
export function notePair(a, b) {
  if (isLinked(a) && isPhone(b)) learnPhone(a, b);
  else if (isLinked(b) && isPhone(a)) learnPhone(b, a);
}

export function phoneOf(jid) { return phones[digits(jid)] || ''; }

// The phone address behind any address: itself when it is one; for a link id, what the session's mapping knows
// (asked of its store when the map has not seen it). '' when nobody knows: never guessed.
export async function phoneAddress(jid) {
  if (!isLinked(jid)) return String(jid);
  let phone = phoneOf(jid);
  if (!phone) {
    try {
      const pn = await wa.sock?.signalRepository?.lidMapping?.getPNForLID?.(`${digits(jid)}@lid`);
      if (pn) { learnPhone(jid, pn); phone = digits(pn); }
    } catch { /* the store could not say */ }
  }
  return phone ? `${phone}@s.whatsapp.net` : '';
}

// Ask the session's mapping store, in the background, for the phones still missing behind these link ids.
const askedAt = new Map();
let asking = false;
export function findPhonesLater(jids) {
  const lookup = wa.sock?.signalRepository?.lidMapping;
  if (asking || typeof lookup?.getPNForLID !== 'function') return;
  const now = Date.now();
  const todo = [...new Set(jids)].filter((j) => isLinked(j) && !phoneOf(j) && now - (askedAt.get(j) || 0) > 600_000)
    .slice(0, 200);
  if (!todo.length) return;
  asking = true;
  setImmediate(async () => {
    try {
      for (const j of todo) {
        askedAt.set(j, Date.now());
        try { const pn = await lookup.getPNForLID(`${digits(j)}@lid`); if (pn) learnPhone(j, pn); } catch { /* next */ }
      }
    } finally { asking = false; }
  });
}

// ── group subjects ──────────────────────────────────────────────────────────────────────────────────────────
export const subjects = new Map();

// The subject of a group, asked once per group and process; a failed lookup is retried next time.
export async function subjectOf(groupId) {
  if (subjects.has(groupId)) return subjects.get(groupId);
  try {
    const subject = (await wa.sock.groupMetadata(groupId))?.subject || '';
    if (subject) subjects.set(groupId, subject);
    return subject;
  } catch { return ''; }
}

// ── chats ───────────────────────────────────────────────────────────────────────────────────────────────────
export const chats = new SavedMap('zaelar-chats.json');
export const leftGroups = new Set();   // groups just left: their «you left» notice must not list them again

// Merge what is known about one chat. `unread` is absolute (sync, read marks); `unreadDelta` is what a live
// message adds. The last message only moves forward, so an older page never repaints a newer row.
export function noteChat(id, p) {
  if (!isListable(id) || leftGroups.has(id)) return;
  const row = { ...(chats.get(id) || { id, isGroup: isGroup(id) }) };
  for (const k of ['name', 'archived', 'pinned', 'muted']) if (given(p[k])) row[k] = p[k];
  if (typeof p.unread === 'number') row.unread = Math.max(0, p.unread);
  if (typeof p.unreadDelta === 'number') row.unread = Math.max(0, (row.unread || 0) + p.unreadDelta);
  const ts = Number(p.ts) || 0;
  if (ts && ts >= (Number(row.ts) || 0)) {
    row.ts = ts;
    if (p.preview !== undefined) row.preview = String(p.preview || '').slice(0, 160);
    if (p.mediaType !== undefined) row.mediaType = p.mediaType || '';
    if (p.fromMe !== undefined) row.fromMe = !!p.fromMe;
    if (p.lastId) {
      // The whole last message: the phone answers a history request with what came BEFORE it, never itself,
      // and leaving a group needs its key as the anchor of the chat's deletion.
      row.lastId = p.lastId;
      row.last = { body: String(p.preview || '').slice(0, 4000), mediaType: p.mediaType || '', fromMe: !!p.fromMe,
                   sender: p.sender || '', ts, participant: p.participant || '' };
    }
  }
  chats.set(id, row);
  chats.saveSoon();
}

export function forgetChat(id) {
  chats.delete(id);
  subjects.delete(id);
  chats.saveSoon();
}

// The name a person reads for a chat: a group's subject; for a person, his saved name before the one they chose.
export function chatName(row) {
  if (row.isGroup) return subjects.get(row.id) || row.name;
  const c = contacts.get(row.id) || {};
  return c.name || row.name || c.notify || c.verifiedName;
}
