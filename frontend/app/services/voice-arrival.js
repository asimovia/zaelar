// ============================================================================
// voice-arrival.js — the page is ready only when the AGENT is in the room (V2-873).
// A room is dispatched an agent when it is born, to the workers registered then. A page that asked for its room
// while the engine's worker was still registering got a room nobody ever joined, and after the boot overlay's
// safety timeout it showed a ready agent that was not there. Two doors close it:
//   · the token door answers 503 `voice_starting` until the worker is registered — the page waits and asks again;
//   · a room the agent has not joined within AGENT_WAIT_MS is left and asked for again — any cause (a dispatch that
//     never came, an entrypoint that died) ends in a new room, never in «ready».
// Both are bounded; past the bound the page says the agent is not available.
// ============================================================================
export const STARTING_TRIES = 40;        // × STARTING_EVERY_MS ≈ 2 min of a worker registering
export const STARTING_EVERY_MS = 3000;
export const AGENT_WAIT_MS = 25000;      // a dispatched agent joins in seconds; past this the room is empty
export const AGENT_TRIES = 3;

/** What a token answer is: "token" · "starting" (the worker is not registered yet) · "no_credit" (the account is out
 *  of credit: the agent runs, it cannot think aloud — never the ⏻-off path) · "stopped" (any other refusal). */
export function tokenVerdict(res) {
  if (res && res.ok && res.token) return "token";
  if (res && res.error === "voice_starting") return "starting";
  if (res && res.error === "no_credit") return "no_credit";
  return "stopped";
}

/** Is an agent among the room's remote participants? */
export function agentPresent(room) {
  try {
    for (const p of (room && room.remoteParticipants ? room.remoteParticipants.values() : [])) {
      if (p && (p.isAgent || String(p.identity || "").startsWith("agent-"))) return true;
    }
  } catch (_) {}
  return false;
}

/** A bounded retry: `arm(fn)` schedules fn once more and says whether the bound allowed it; `reset()` on success. */
export function boundedRetry(max, everyMs, setT = setTimeout, clearT = clearTimeout) {
  let n = 0, timer = null;
  return {
    arm(fn) {
      if (n >= max) return false;
      n += 1;
      if (timer) clearT(timer);
      timer = setT(() => { timer = null; fn(); }, everyMs);
      return true;
    },
    reset() { n = 0; if (timer) clearT(timer); timer = null; },
    get tries() { return n; },
  };
}

/** Watch a connected room: no agent within `ms` → `onMissing()`. Returns the cancel (call it when the agent joins). */
export function watchAgent(room, onMissing, ms = AGENT_WAIT_MS, setT = setTimeout, clearT = clearTimeout) {
  if (agentPresent(room)) return () => {};
  const timer = setT(() => { if (!agentPresent(room)) onMissing(); }, ms);
  return () => clearT(timer);
}

/** What a page does when the engine says nobody holds a session for the line it typed: with no session of its own it
 *  starts one; holding a room the agent is not in — and not still waiting for it to arrive — it asks for a new room;
 *  while one is coming up it waits. The agent there with its typed door not open is waited for too, but no longer
 *  than an agent is waited for (`waitedMs`, AGENT_WAIT_MS): a session that ended while its agent stayed in the room
 *  never opens that door, and the line would wait in it until it aged out. */
export function onNoSession({ started = false, starting = false, watching = false, agent = false, waitedMs = 0 } = {}) {
  if (starting) return "wait";
  if (!started) return "start";
  if (agent) return waitedMs >= AGENT_WAIT_MS ? "reconnect" : "wait";
  return watching ? "wait" : "reconnect";
}

/** The outbox's `onNoSession` for a page: reads its state when asked and starts, asks for a new room, or waits —
 *  counting how long it has waited on an agent that is there (the count ends with any other answer). */
export function noSession(state, start, reconnect, log = () => {}, now = () => Date.now()) {
  let since = 0;
  return () => {
    const st = state() || {};
    if (st.agent && st.started && !st.starting) since = since || now(); else since = 0;
    const act = onNoSession({ ...st, waitedMs: since ? now() - since : 0 });
    if (act !== "wait") since = 0;
    if (act === "start") Promise.resolve(start()).catch(() => {});
    else if (act === "reconnect") {
      try {
        log(st.agent ? "🤖 the agent's typed door never opened" : "🤖 agent left the room",
            { text: "a typed line found no session", state: st.agent ? "typed_door_closed" : "agent_left" });
      } catch (_) {}
      Promise.resolve(reconnect()).catch(() => {});
    }
    return act;
  };
}

/** Is this participant an agent? (the same test `agentPresent` applies to the room) */
export function isAgent(p) {
  return !!(p && (p.isAgent || String(p.identity || "").startsWith("agent-")));
}

// ── ONE RECONNECTION POLICY, BOTH SHELLS (voz a tope V3, 2026-11-24) ────────────────────────────────────────────
// The person's INTENTION to have the voice (`want`) is not the session's state (`started`): a fallen room drops
// `started`, never the intention. The old desktop path tied the two — its retry ran only `if (started)`, right after a
// stop that cleared it, so a dropped room never came back — and the phone shell restarted from an effect that read
// `started`, so every drop (and every failed start) relaunched at once, with no backoff. One policy now: a room that
// fell while he wants the voice gets ONE `start()` per step of the backoff; the network coming back, or the page
// shown again, tries NOW; reaching the room resets the steps. Past the window it says so and keeps trying.
export const RECONNECT_BACKOFF_MS = [1000, 2000, 3000, 5000, 8000, 8000, 8000, 8000];   // ~43 s, a network switch

export function createReconnect({ want, start, onExhausted = () => {}, backoff = RECONNECT_BACKOFF_MS,
                                  setT = setTimeout, clearT = clearTimeout }) {
  let tries = 0, timer = null;
  const fire = () => { timer = null; if (want()) start(); };
  const cancel = () => { if (timer) clearT(timer); timer = null; };
  return {
    /** The room fell, or a start failed, while he wants the voice: one start after the next step. */
    schedule() {
      if (timer || !want()) return false;
      const ms = backoff[Math.min(tries, backoff.length - 1)];
      tries += 1;
      if (tries > backoff.length) onExhausted();
      timer = setT(fire, ms);
      return true;
    },
    /** The network is back / the page is visible again: try now instead of at the next step. */
    now(ms = 0) {
      if (!want()) return false;
      cancel(); tries = 0;
      timer = setT(fire, ms);
      return true;
    },
    /** The room is connected: the steps start again from the first. */
    connected() { tries = 0; cancel(); },
    cancel,
    get tries() { return tries; },
    get pending() { return !!timer; },
  };
}
