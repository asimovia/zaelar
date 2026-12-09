// The routes for HIS groups, one act per call: create, members and their role, subject or description, the invite
// link (read when asked, or revoked), and leaving. Nothing else of a group's surface is opened here: no joining by
// link or code, no reading another group's link, nothing in bulk, no communities.
// Members always go to WhatsApp as PHONE addresses (a link-id participant is refused); one whose phone the session
// does not know is named back (422 no_phone), never guessed.
import { isGroup, digits, nowSeconds, refusalStatus } from './ids.js';
import { wa } from './state.js';
import * as book from './books.js';
import { needLink } from './acts.js';

const addresses = (list) => (list || []).filter((p) => typeof p === 'string' && p.includes('@'));

// Each address with the phone address behind it; those nobody knows apart.
async function withPhones(list) {
  const known = [];
  const unknown = [];
  for (const p of addresses(list)) {
    const phone = await book.phoneAddress(p);
    if (phone) known.push([p, phone]); else unknown.push(p);
  }
  return { known, unknown };
}

// A group act WhatsApp refused: 403 not_admin when he is not one of its admins, 500 with its text otherwise.
function refused(res, err) {
  const status = refusalStatus(err);
  res.status(status).json({ error: status === 403 ? 'not_admin' : err.message });
}

function needGroup(id, res, what = 'chatId (…@g.us) is required') {
  if (isGroup(id)) return true;
  res.status(400).json({ error: what });
  return false;
}

export function mountGroups(app) {
  app.post('/group', needLink, async (req, res) => {
    const { subject, participants } = req.body || {};
    if (!subject || !addresses(participants).length) {
      return res.status(400).json({ error: 'subject and at least one participant are required' });
    }
    const { known, unknown } = await withPhones(participants);
    if (unknown.length) return res.status(422).json({ error: 'no_phone', unknown });
    try {
      const md = await wa.sock.groupCreate(String(subject).slice(0, 100), known.map(([, phone]) => phone));
      const name = md.subject || subject;
      book.subjects.set(md.id, name);
      book.noteChat(md.id, { name, ts: nowSeconds() });
      res.json({ id: md.id, subject: name });
    } catch (err) { res.status(500).json({ error: err.message }); }
  });

  // add | remove people, or promote | demote them, as the group's admin. WhatsApp answers per person: anyone it
  // did not take (not admin, privacy, not on WhatsApp) is named back.
  app.post('/group/participants', needLink, async (req, res) => {
    const { chatId, action, participants } = req.body || {};
    const id = String(chatId || '');
    if (!isGroup(id) || !['add', 'remove', 'promote', 'demote'].includes(action)) {
      return res.status(400).json({ error: 'chatId (…@g.us) and action add | remove | promote | demote are required' });
    }
    const { known, unknown } = await withPhones(participants);
    if (unknown.length || !known.length) return res.status(422).json({ error: 'no_phone', unknown });
    try {
      const answer = await wa.sock.groupParticipantsUpdate(id, known.map(([, phone]) => phone), action);
      const notTaken = (answer || []).filter((r) => String(r.status) !== '200')
        .map((r) => (known.find(([, phone]) => digits(phone) === digits(r.jid)) || [r.jid])[0]);
      if (notTaken.length) return res.status(422).json({ error: 'not_taken', unknown: notTaken });
      res.json({ id, done: known.length });
    } catch (err) { refused(res, err); }
  });

  // Its subject OR its description, one per call.
  app.post('/group/update', needLink, async (req, res) => {
    const { chatId, subject, description } = req.body || {};
    const id = String(chatId || '');
    const asked = [subject, description].filter((v) => typeof v === 'string').length;
    if (!isGroup(id) || asked !== 1) {
      return res.status(400).json({ error: 'chatId (…@g.us) and ONE of subject | description are required' });
    }
    try {
      if (typeof subject === 'string') await wa.sock.groupUpdateSubject(id, subject);
      else await wa.sock.groupUpdateDescription(id, description || undefined);
      res.json({ id, done: true });
    } catch (err) { refused(res, err); }
  });

  app.get('/group/invite/:id', needLink, async (req, res) => {
    const id = String(req.params.id || '');
    if (!needGroup(id, res, 'a group id (…@g.us) is required')) return;
    try { res.json({ id, code: await wa.sock.groupInviteCode(id) }); } catch (err) { refused(res, err); }
  });

  // The old link stops working; the new code is not returned (a link is read only when asked for).
  app.post('/group/invite/revoke', needLink, async (req, res) => {
    const id = String(req.body?.chatId || '');
    if (!needGroup(id, res)) return;
    try {
      await wa.sock.groupRevokeInvite(id);
      res.json({ id, revoked: true });
    } catch (err) { refused(res, err); }
  });

  // Leave the group and delete its chat, as «Exit group» + «Delete group» on the phone. Deleting needs the chat's
  // last message as anchor, so it is best effort (`deleted: false` with `why`); the chat leaves the book either way.
  app.post('/group/leave', needLink, async (req, res) => {
    const id = String(req.body?.chatId || '');
    if (!needGroup(id, res, 'chatId must be a group id (…@g.us)')) return;
    try { await wa.sock.groupLeave(id); } catch (err) { return res.status(500).json({ error: err.message }); }
    book.leftGroups.add(id);
    const row = book.chats.get(id) || {};
    const last = row.last || {};
    let deleted = false;
    let why = '';
    try {
      const key = { remoteJid: id, id: row.lastId, fromMe: !!last.fromMe };
      if (!last.fromMe && last.participant) key.participant = last.participant;
      if (!row.lastId || (!key.fromMe && !key.participant)) throw new Error('no anchor message for this chat');
      const at = Number(last.ts || row.ts) || nowSeconds();
      await wa.sock.chatModify({ delete: true, lastMessages: [{ key, messageTimestamp: at }] }, id);
      deleted = true;
    } catch (err) { why = String(err?.message || err); }
    book.forgetChat(id);
    res.json({ left: true, deleted, ...(why ? { why } : {}) });
  });
}
