// The routes that READ: what arrived, what the device knows, and its health. None of them changes WhatsApp.
import * as book from './books.js';
import * as feed from './feed.js';
import { digits, isGroup, isLinked, isSelf, canPost } from './ids.js';
import { wa } from './state.js';

export function mountReads(app, scriptHash) {
  app.get('/messages', (req, res) => res.json(feed.messages.take()));
  app.get('/reads', (req, res) => res.json(feed.reads.take()));
  app.get('/sync', (req, res) => res.json(feed.past.take(2000)));   // the pairing past, oldest first

  // The address book known so far — a snapshot, never drained: WhatsApp cannot be asked for all of it, so
  // `partial` is always true. `?since=<ms>` returns only rows whose identity changed after it; `now` is the next cursor.
  app.get('/contacts', (req, res) => {
    const all = [...book.contacts.values()];
    const since = Number(req.query.since);
    const rows = req.query.since !== undefined && Number.isFinite(since)
      ? all.filter((c) => (Number(c.updatedAt) || 0) > since) : all;
    const withPhone = rows.map((c) => {
      if (c.phoneNumber) return c;
      const phone = book.phoneOf(isLinked(c.id) ? c.id : c.lid);
      return phone ? { ...c, phoneNumber: phone } : c;
    });
    book.findPhonesLater(all.filter((c) => !c.phoneNumber).map((c) => c.id));
    res.json({ contacts: withPhone, now: Date.now(), partial: true,
               groups: [...book.subjects].map(([id, subject]) => ({ id, subject })) });
  });

  // One page of the chat list, newest first. `before` (unix seconds) walks back; `kind` is person | group.
  // `complete` means the book holds nothing older — and the book starts at pairing.
  app.get('/chats', (req, res) => {
    const before = Number(req.query.before) || Infinity;
    const limit = Math.max(1, Math.min(2000, Number(req.query.limit) || 20));
    const kind = String(req.query.kind || '');
    const rows = [...book.chats.values()]
      .filter((c) => (Number(c.ts) || 0) < before && (!kind || (kind === 'group') === !!c.isGroup))
      .sort((a, b) => (Number(b.ts) || 0) - (Number(a.ts) || 0));
    const page = rows.slice(0, limit).map(({ last, ...row }) => {
      // A chat addressed by link id carries the phone behind it: the key that finds the person in his contacts.
      const phoneNumber = book.contacts.get(row.id)?.phoneNumber || (isLinked(row.id) ? book.phoneOf(row.id) : '');
      return { ...row, name: book.chatName(row) || digits(row.id), ...(phoneNumber ? { phoneNumber } : {}) };
    });
    book.findPhonesLater(page.filter((c) => !c.phoneNumber).map((c) => c.id));
    res.json({ chats: page, complete: rows.length <= limit, known: book.chats.size });
  });

  // One chat. For a group, its members as the phone's «Group info» lists them, and whether he may post in it.
  app.get('/chat/:id', async (req, res) => {
    const id = req.params.id;
    if (isGroup(id) && wa.sock) {
      try {
        const md = await wa.sock.groupMetadata(id);
        const members = [];
        for (const p of md.participants || []) {
          const pj = p.phoneNumber || (await book.phoneAddress(p.id));
          const c = book.contacts.get(p.id) || (pj && book.contacts.get(pj)) || {};
          members.push({ id: p.id, phone: pj ? digits(pj) : '', name: c.name || c.notify || c.verifiedName || '',
                         admin: p.admin === 'superadmin' ? 'owner' : (p.admin ? 'admin' : ''),
                         ...(isSelf(p, wa.sock.user) ? { me: true } : {}) });
        }
        return res.json({ name: md.subject, isGroup: true, participants: (md.participants || []).map((p) => p.id),
                          members, canWrite: canPost(md, wa.sock.user) });
      } catch { /* answered below without members */ }
    }
    res.json({ name: digits(id), isGroup: isGroup(id), participants: [] });
  });

  app.get('/health', (req, res) => res.json({
    status: wa.status, queueLength: feed.messages.length, uptime: process.uptime(), scriptHash, qr: wa.qr,
  }));
}
