// account-door.js — the ONE way from the agent to the account page, arriving SIGNED IN (INI-089-T1).
//
// A link to the account page carries no identity: it relies on the session cookie the browser holds for the account's
// site. In a browser that is the same jar the agent's page uses, and the page opens signed in. Inside the native app it
// is not: the app's WebView holds the cookie, and the link leaves for the system browser, which has none — so «go to my
// account» asked for the password again (operator, 2026-12-13). The class: a link that LEAVES the agent's cookie jar
// must carry its own one-time sign-in. The deployment's front door mints it (`POST /__account/handoff`, answered on the
// agent's own origin like `/__account/logout`, so the session cookie goes along); a self-hosted engine has no such door,
// the request finds no JSON and the plain link stays.
//
// The ticket is asked BEFORE the tap (a native window opens only inside the tap's gesture), on the first read of a link
// that needs it; it is single-use and short-lived, so a tap spends it and the next read asks for another. Every account
// link in both shells comes from here, so the rule lives once — and so does V2-870's: no #buy inside the native app.
import { createSignal, createEffect } from "./reactive.js?v=2";
import * as store from "./store.js?v=2";
import { inNativeApp } from "./native.js?v=1";
import { accountLink, parseTicket, ticketLink } from "./account-link.js?v=3";

export const HANDOFF_PATH = "/__account/handoff";
const SPARE_MS = 60_000;          // a ticket this close to its end is not handed out
const RETRY_MS = 5 * 60_000;      // a door that answered nothing is not asked again before this

const [ticket, setTicket] = createSignal(null);
let asking = false, quietUntil = 0, expiry = 0;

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
      setTicket(tk);
      clearTimeout(expiry);
      expiry = setTimeout(() => setTicket(null), Math.max(0, tk.until - SPARE_MS - Date.now()));
    })
    .catch(() => { quietUntil = Date.now() + RETRY_MS; })
    .finally(() => { asking = false; });
}

/** The account page at `section` ("" = its overview) as a link that arrives signed in where it has to. Reactive: read
 *  it inside an `href` and the link swaps to the ticket's as soon as one arrives. "" without an account page. */
export function accountHref(section = "") {
  const plain = accountLink(store.accountUrl(), section);
  if (!plain || !inNativeApp()) return plain;
  const tk = ticket();
  if (!tk || tk.until - SPARE_MS <= Date.now()) { askTicket(); return plain; }
  return ticketLink(tk, section);
}

/** The section a top-up opens: the Energy one, except inside the native app (V2-870: no purchase path in the app). */
export const topUpSection = () => (inNativeApp() ? "" : "buy");

/** Ask for a ticket while `open()` is true — for a page whose buttons open the account by `openAccount` (no `href` to
 *  read until the tap). */
export function warmTicket(open) {
  createEffect(() => { if (open() && inNativeApp()) accountHref(); });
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
