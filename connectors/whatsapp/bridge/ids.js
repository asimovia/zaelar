// WhatsApp addresses («jids») and timestamps, as plain functions.
//   person by phone   34600000000@s.whatsapp.net   (a device suffix may follow the number: 34600000000:7@…)
//   person by link id 123456789@lid
//   group             120363…@g.us

export const PHONE = '@s.whatsapp.net';
export const LINKED = '@lid';
export const GROUP = '@g.us';

// The number of an address, without server or device: «123:4@lid» → «123».
export function digits(jid) {
  return String(jid || '').split('@')[0].split(':')[0];
}

export function isGroup(jid) { return String(jid || '').endsWith(GROUP); }
export function isLinked(jid) { return String(jid || '').endsWith(LINKED); }
export function isPhone(jid) { return String(jid || '').endsWith(PHONE); }

// Chats a person keeps in his list: not status broadcasts, channels or broadcast lists.
export function isListable(jid) {
  const id = String(jid || '');
  return !!id && !id.includes('status') && !id.endsWith('@newsletter') && !id.endsWith('@broadcast');
}

// Unix seconds from whatever the socket hands over: a number, a protobuf Long, or its JSON form {low, high}.
export function seconds(v) {
  if (typeof v === 'number') return v;
  if (v && typeof v.toNumber === 'function') return v.toNumber();
  if (v && typeof v === 'object' && 'low' in v) return (v.low >>> 0) + (v.high >>> 0) * 2 ** 32;
  return Number(v) || 0;
}

export function nowSeconds() { return Math.floor(Date.now() / 1000); }

// Is this participant (of a group's metadata) the person himself, by his phone or his link id?
export function isSelf(participant, me) {
  if (!participant) return false;
  const own = new Set([digits(me?.id), digits(me?.lid)].filter(Boolean));
  return own.has(digits(participant.id)) || (!!participant.phoneNumber && own.has(digits(participant.phoneNumber)));
}

// May he post in this group? An «only admins can send» group (`announce`) is open to its admins only; when his own
// row cannot be found the answer is unknown (null), never a guess.
export function canPost(metadata, me) {
  if (!metadata || !metadata.announce) return true;
  const row = (metadata.participants || []).find((p) => isSelf(p, me));
  return row ? !!row.admin : null;
}

// WhatsApp refuses a group act of a non-admin with 401 «not-authorized» or 403 «forbidden»: both answer 403.
export function refusalStatus(err) {
  const code = Number(err?.data || err?.output?.statusCode || 0);
  const text = String(err?.message || '').toLowerCase();
  return [401, 403].includes(code) || ['forbidden', 'not-authorized'].includes(text) ? 403 : 500;
}
