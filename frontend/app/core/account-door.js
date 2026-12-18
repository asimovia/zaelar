// account-door.js — the ONE way from the agent to the account page, arriving SIGNED IN (INI-089-T1).
//
// A link to the account page carries no identity: it relies on the session cookie the browser holds for the account's
// site. A link that LEAVES the agent's cookie jar arrives without it, and «go to my account» asks for the password again
// (operator, 2026-12-13): the native app's WebView opens the system browser, and so does a page installed on the home
// screen; no container check can list them all. The class: every account link carries its own one-time sign-in when
// the deployment's front door mints one (`POST /__account/handoff`, answered on the agent's own origin like
// `/__account/logout`, so the session cookie goes along); where it lands in the same jar the ticket costs nothing. A
// self-hosted engine has no such door: the request finds no JSON and the plain link stays.
//
// The ticket is asked BEFORE the tap (a native window opens only inside the tap's gesture), on the first read of a link;
// it is single-use and short-lived, so a tap spends it and the next read asks for another. Every account link in both
// shells comes from here, so the rule lives once — and so does V2-870's: no #buy inside the native app.
import { createSignal, createEffect } from "./reactive.js?v=2";
import * as store from "./store.js?v=2";
import { inNativeApp } from "./native.js?v=1";
import { accountLink, logoutLink, parseTicket, ticketLink } from "./account-link.js?v=3";

export const HANDOFF_PATH = "/__account/handoff";
const SPARE_MS = 60_000;          // a ticket this close to its end is not handed out
const RETRY_MS = 5 * 60_000;      // a door that answered nothing is not asked again before this

const [ticket, setTicket] = createSignal(null);
let asking = false, quietUntil = 0, expiry = 0;

// A wait armed from the SERVER's expiry is cut to the platform's longest timer (2^31-1 ms: a longer one fires AT ONCE,
// and the ticket died on arrival), and `until` is read again when it fires.
function expireWhenDue() {
  const tk = ticket(), wait = tk ? tk.until - SPARE_MS - Date.now() : 0;
  if (tk && wait <= 0) setTicket(null); else if (tk) expiry = setTimeout(expireWhenDue, Math.min(wait, 2 ** 31 - 1));
}

/** Ask the front door for a ticket. Quiet on any failure (no door: self-host, signed out, offline). */
export function askTicket(fetchFn = globalThis.fetch) {
  if (asking || Date.now() < quietUntil || typeof fetchFn !== "function") return;
  asking = true;
  fetchFn(HANDOFF_PATH, { method: "POST", credentials: "same-origin", cache: "no-store",
    headers: { "content-type": "application/json" }, body: "{}" })
    .then((r) => (r.ok && (r.headers.get("content-type") || "").includes("json") ? r.json() : null))
    .then((b) => {
      const tk = parseTicket(b);
      if (!tk) { quietUntil = Date.now() + RETRY_MS; return; }
      setTicket(tk); clearTimeout(expiry); expireWhenDue();
    })
    .catch(() => { quietUntil = Date.now() + RETRY_MS; })
    .finally(() => { asking = false; });
}

/** The account page at `section` ("" = its overview) as a link that arrives signed in wherever it opens. Reactive:
 *  read it inside an `href` and the link swaps to the ticket's as soon as one arrives. "" without an account page. */
export function accountHref(section = "") {
  const plain = accountLink(store.accountUrl(), section);
  if (!plain) return plain;
  const tk = ticket();
  if (!tk || tk.until - SPARE_MS <= Date.now()) { askTicket(); return plain; }
  return ticketLink(tk, section);
}

/** The section a top-up opens: the Energy one, except inside the native app (V2-870: no purchase path in the app). */
export const topUpSection = () => (inNativeApp() ? "" : "buy");

/** Ask for a ticket while `open()` is true — for a page whose buttons open the account by `openAccount` (no `href` to
 *  read until the tap). */
export function warmTicket(open) {
  createEffect(() => { if (open()) accountHref(); });
}

/** A tap on an account link: the ticket it carried is spent, the next read asks for a fresh one. */
export function spendTicket() { if (ticket()) setTicket(null); }

/** Open the account page at `section` in a new window, from a tap. */
export function openAccount(section = "") {
  const u = accountHref(section);
  if (!u) return;
  spendTicket();
  window.open(u, "_blank", "noopener");
}

/** Sign out of this device, from either shell's ☰: a same-origin POST the deployment's front door answers (it revokes
 *  the session and clears its cookie), then the shell reloads and the front door asks to sign in again. Same origin on
 *  purpose (a front door refuses cross-origin writes); its redirect is not followed — the reload is the one navigation. */
export async function logOut() {
  const u = logoutLink(store.accountUrl());
  if (u) await fetch(u, { method: "POST", credentials: "same-origin", redirect: "manual" }).catch(() => {});
  location.replace(location.pathname || "/");
}
