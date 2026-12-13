// account-link.js — the link to an account page (when ZAELAR_ACCOUNT_URL is set), built from the ONE url the engine knows (V2-785).
//
// The engine owns the url (`nucleo/energy/account.account_url`, env `ZAELAR_ACCOUNT_URL`) and hands it to the
// interface in `/api/config` and `/api/energy`. Nothing here carries its own literal: until 2026-10-22 the desktop
// had one and the phone had a RELATIVE "/account", which in a hosted deployment pointed at the agent's own origin —
// a page that does not exist. Pure, so it is tested without a browser.

/** `url` + optional `#fragment` (replacing any fragment it had). Empty url → "" (self-host: no account page). */
export function accountLink(url, fragment = "") {
  const base = String(url || "").trim().split("#")[0];
  if (!base) return "";
  return fragment ? `${base}#${fragment}` : base;
}

/** Where «Log out» posts: a path on the AGENT'S OWN origin, answered by the deployment's front door (it revokes the
 *  session and clears the cookie it set). Not the account service's endpoint beside the account page: that is
 *  another origin, and a front door that refuses cross-origin writes refuses it — the error was swallowed and the
 *  reload signed the person straight back in. Empty url → "" (self-host: no account, nobody to sign out of). */
export const LOGOUT_PATH = "/__account/logout";
export function logoutLink(url) {
  return String(url || "").trim() ? LOGOUT_PATH : "";
}

/** The reason the out-of-energy notice should be open for, or "" when it should not. Pure: the decision the
 *  rendered test (and anyone reading the notice) relies on. A notice the person closed stays closed for THAT
 *  reason; a new exhaustion (a different reason, or after the balance recovers and runs out again) opens it again. */
export function noticeReason(energy, closedFor = "") {
  const e = energy || {};
  if (!e.cloud || !e.exhausted) return "";
  const reason = String(e.exhausted.reason || "exhausted");
  return reason === closedFor ? "" : reason;
}

/** FREE MODE (INI-089): the account is out of credit — a state of its Energy lease, never of ⏻. The agent keeps
 *  running and everything manual keeps working; what THINKS aloud (chat, voice, mic, speaker, voice recognition, wake
 *  word) leaves the bar, which offers the top-up instead. Comes back by itself when the engine clears the state. Pure. */
export function noCredit(energy) {
  const e = energy || {};
  return !!(e.cloud && e.exhausted);
}

/** The reasons that mean the ACCOUNT cannot spend — the engine's `nucleo/energy/limits.py::ACCOUNT_EMPTY`, the one
 *  list both sides read (V2-801). Any other reason (a lease that could not be renewed) stopped the agent without
 *  knowing the account's state. */
export const ACCOUNT_EMPTY = new Set(["energy_denied", "balance_depleted"]);

/** Which notice to paint: "out" (the account has no Energy — copy and Top up) or "paused" (stopped, account state
 *  not claimed, no Top up). Pure. "out" needs BOTH a reason that means it AND a battery that does not contradict
 *  it: a known balance above zero never shows «your account has no Energy» (the modal once said empty while the
 *  battery showed most of the plan lit). */
export function noticeKind(energy) {
  const e = energy || {};
  const reason = String((e.exhausted && e.exhausted.reason) || "");
  const showsEnergy = !!e.known && Number(e.balance) > 0;
  return ACCOUNT_EMPTY.has(reason) && !showsEnergy ? "out" : "paused";
}

/** The free bar's way back, as an `energy.free.` key: "upgrade" with no `plan.tier` above 0, else "add_credit". */
export const creditAction = (energy) => (Number(((energy || {}).plan || {}).tier) > 0 ? "add_credit" : "upgrade");

/** THE CREDIT LEVEL (INI-089-T1): the ONE place the shares are declared. Every surface that shows how much credit is
 *  left — the notice, the battery, the phone's line, the voice waves — reads this word, never a share of its own.
 *  "" = enough or not known, "low" = under LOW_SHARE of the cycle, "critical" = under CRITICAL_SHARE, "out" = no
 *  credit (the free mode). Pure. */
export const LOW_SHARE = 0.05;
export const CRITICAL_SHARE = 0.01;
export function creditLevel(energy) {
  const e = energy || {};
  if (noCredit(e)) return "out";
  const bal = Number(e.balance), cap = Number(e.capacity);
  if (!e.cloud || !e.known || !(cap > 0) || !Number.isFinite(bal) || bal <= 0) return "";
  return bal < cap * CRITICAL_SHARE ? "critical" : bal < cap * LOW_SHARE ? "low" : "";
}

/** The front door's one-time sign-in for the account page (INI-089-T1) → `{ url, until }` or null. Only an https url
 *  is followed. Pure. */
export function parseTicket(body, now = Date.now()) {
  const b = body && typeof body === "object" ? body : {};
  const until = Date.parse(b.expires_at || "");
  if (typeof b.url !== "string" || !/^https:\/\//.test(b.url) || !(until > now)) return null;
  return { url: b.url, until };
}

/** The ticket's url opening the account page at `section`. Pure. */
export function ticketLink(ticket, section = "") {
  const s = String(section || "").replace(/[^a-z]/g, "");
  return s ? `${ticket.url}${ticket.url.includes("?") ? "&" : "?"}to=${s}` : ticket.url;
}
