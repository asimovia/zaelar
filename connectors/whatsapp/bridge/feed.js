// What the engine collects from the bridge, one queue per kind, each drained by its own GET:
//   messages — live messages, and scrollback the engine asked for (`history: true`)     GET /messages
//   reads    — chats the person read on another device (the unread counter reached 0)   GET /reads
//   past     — the account's past as the phone sends it once, at pairing               GET /sync
// A read is not a message and the past is not news: kept apart so neither reaches triage.

class Queue {
  constructor(cap) { this.cap = cap; this.items = []; }

  get length() { return this.items.length; }

  // The oldest items go when the queue is over its cap.
  add(item) {
    this.items.push(item);
    if (this.items.length > this.cap) this.items.splice(0, this.items.length - this.cap);
  }

  take(n = this.items.length) { return this.items.splice(0, n); }
}

// Pages of «load previous» land among the live messages, so the queue holds several polls' worth.
export const messages = new Queue(2000);
export const reads = new Queue(2000);
export const past = new Queue(100000);

// Chats the engine has just asked the phone for older messages. The phone answers with ordinary appends; inside
// this window they are scrollback, never something that just arrived.
const asked = new Map();
const WINDOW_MS = 60_000;

export function expectScrollback(chatId) { asked.set(chatId, Date.now() + WINDOW_MS); }

export function isScrollback(chatId) {
  const until = asked.get(chatId);
  if (until && Date.now() <= until) return true;
  asked.delete(chatId);
  return false;
}
