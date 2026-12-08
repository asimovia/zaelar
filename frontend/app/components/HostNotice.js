// ============================================================================
// HostNotice.js — the one line the HOST may show about the account itself (2026-12-07).
//
// The engine knows nothing about the account a host wraps around it. So it does not decide anything: it asks its own
// origin, `GET /__account/notice?lang=`, and draws what comes back — `{ notice: { text, action?: { label, href } } }` —
// at the top of the screen, or nothing. A self-hosted engine has no such host: the request finds no JSON, and nothing
// is drawn. The words, the language and the rule that shows them belong to the host.
//
// It asks when the shell starts, when the language changes and when the app comes back to the foreground. The action
// opens the host's page in the same view. Both shells mount this one component (system-surfaces.js and the phone's
// mobile-surfaces.js): one rule. Its CSS is shared (core/shared-surfaces.css); the phone only places it.
// ============================================================================

import { h } from "../core/dom.js?v=2";
import { createSignal, createEffect } from "../core/reactive.js?v=2";
import * as store from "../core/store.js?v=2";

export const NOTICE_PATH = "/__account/notice";

/** What the host answered → a notice to draw, or null. PURE — exported for the test. Only an https link is followed. */
export function parseNotice(body) {
  const n = body && typeof body === "object" ? body.notice : null;
  if (!n || typeof n.text !== "string" || !n.text.trim()) return null;
  const a = n.action;
  const action = a && typeof a.label === "string" && typeof a.href === "string" && /^https:\/\//.test(a.href)
    ? { label: a.label, href: a.href } : null;
  return { text: n.text.trim(), action };
}

export async function fetchNotice(lang, fetchFn = globalThis.fetch) {
  try {
    const r = await fetchFn(`${NOTICE_PATH}?lang=${encodeURIComponent(lang || "en")}`, { credentials: "same-origin", cache: "no-store" });
    if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) return null;
    return parseNotice(await r.json());
  } catch (_) {
    return null;
  }
}

export function HostNotice() {
  const [notice, setNotice] = createSignal(null);
  const ask = () => fetchNotice(store.lang()).then((n) => {
    setNotice(n);
    try { document.documentElement.classList.toggle("host-note-on", !!n); } catch (_) {}
  });
  createEffect(() => { store.lang(); ask(); });
  try { document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") ask(); }); } catch (_) {}

  return h("div", { class: () => "host-note" + (notice() ? " show" : ""), role: "region", "aria-live": "polite" },
    () => {
      const n = notice();
      if (!n) return "";
      return h("div", { class: "host-note-in" },
        h("p", { class: "host-note-t" }, n.text),
        n.action ? h("a", { class: "host-note-a", href: n.action.href }, n.action.label) : null);
    });
}
