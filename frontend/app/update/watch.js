// ============================================================================
// update/watch.js — DOES THIS TAB NEED TO RELOAD?  (V2-553)
//
// The state half of the update module: no DOM, no styling, no imports from the app beyond the reactive
// primitives. `UpdateSurface.js` renders what this decides. Both shells (desktop and mobile PWA) use it.
//
// HOW IT KNOWS. `GET /api/update` answers with the running engine's `build` (the number a person is shown)
// and its `ui_rev` (a digest of the frontend bytes the browser executes — see `update/__init__.py`). This tab's
// BASELINE is the stamp its own document was served with (INI-102-T21); a shell with no stamp takes the FIRST
// answer. Any answer with a different `ui_rev` means
// the running engine no longer serves what this tab is executing → reload.
//
// This is why a backend-only change does NOT nag: the build number climbs, the badge updates in place, and
// `ui_rev` never moves, so no bar appears. Exactly the operator's rule («si solo se ha tocado algo del
// backend obviamente no hace falta»), decided by measurement instead of by guessing from the version.
//
// THE RESIDUAL RACE (a restart between the page being served and the first check) is closed by the stamp.
//
// WHY A POLL AND NOT THE SSE STREAM: see the note in `update/api.py`. Short version — a hidden tab is not
// polled at all, a visible one costs ~200 bytes against a fully cached dict, and it is the only mechanism
// that still works for a PWA whose tab has been backgrounded for hours.
import { createSignal } from "../core/reactive.js?v=2";
import { asleep } from "../services/presence.js?v=1";
import { inNativeApp } from "../core/native.js?v=1";
import { DEVICE } from "../services/api.js?v=2";

// INI-102-T21 — what THIS tab runs is what its own document was stamped with when served (`update/client.py`), never
// the engine's first answer; it says so at open and reconnect (`/events`) and on coming back (`at=foreground`).
const _own = globalThis.document?.querySelector?.('meta[name="zaelar-ui"]');
const OWN = { ui: _own?.content || "", b: _own?.dataset?.build || "" };
const TAB = Math.random().toString(36).slice(2, 10);
export function declare(at, dev = "") {   // `dev` only when given: the stream's URL already names its screen
  const mode = inNativeApp() ? "app" : (globalThis.matchMedia?.("(display-mode: standalone)")?.matches || globalThis.navigator?.standalone) ? "installed" : "browser";
  return new URLSearchParams({ at, ...(dev ? { dev } : {}), tab: TAB, ...OWN, shell: String(globalThis.location?.pathname || "").startsWith("/m") ? "mobile" : "desktop", mode }).toString();
}

const POLL_MS = 20000;

const [build, setBuild] = createSignal(0);
const [stale, setStale] = createSignal(false);
const [info, setInfo] = createSignal(null);
export { build, stale, info };

let _baseline = OWN.ui || null;   // the ui_rev this tab is RUNNING: its own stamp; a shell without one, the first answer
let _dismissed = "";      // a revision the operator waved away — until the NEXT one arrives
let _iv = null;
let _reloadOnReturn = false;
/** The PHONE shell: coming back to the foreground with a newer frontend reloads instead of showing the bar. Nothing is
 *  in his hand at that instant, and an app resumed from the background otherwise runs the screen of a release ago
 *  until he taps — measured 2026-11-19: a release changed the phone's home and his app, alive since the build before,
 *  kept the old one. The desktop keeps the bar (a reload there may cut what he is typing). */
export function reloadOnReturn(on = true) { _reloadOnReturn = !!on; }

export async function check(at = "") {
  let s;
  try {
    const r = await fetch("/api/update" + (at ? "?" + declare(at, DEVICE) : ""), { cache: "no-store" });
    if (!r.ok) return;                       // 503 on a cold start, 401 mid-session: silence, never alarm
    s = await r.json();
  } catch (_) { return; }                    // engine restarting → the absence of an answer is not news
  setInfo(s);
  if (typeof s.build === "number" && s.build > 0) setBuild(s.build);
  const rev = String(s.ui_rev || "");
  // "unknown" is the module's sentinel for «I could not read my own frontend». Treating it as a change
  // would nag forever with a reload that fixes nothing.
  if (!rev || rev === "unknown") return;
  if (_baseline === null) { _baseline = rev; return; }
  setStale(rev !== _baseline && rev !== _dismissed);
}

// Waved away for THIS revision only. Deliberately not persisted: the fix for staleness is a reload, and a
// reload clears this by definition — while a dismissal remembered across reloads could hide a real update
// forever. The next different revision brings the bar straight back.
export function dismiss() {
  const s = info();
  _dismissed = (s && s.ui_rev) || "";
  setStale(false);
}

export function applyUpdate() { try { location.reload(); } catch (_) {} }

export function startUpdateWatch(ms = POLL_MS) {
  if (_iv) return;
  check();
  _iv = setInterval(() => { if (document.visibilityState !== "hidden" && !asleep()) check(); }, ms);   // V2-872
  // Coming back to a tab left open for hours is the moment the answer is most likely to have changed, and
  // the moment the operator is actually looking. Check then, without shortening the interval for everyone.
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") check("foreground").then(() => { if (_reloadOnReturn && stale()) applyUpdate(); });
  });
}

// Test seam only: lets a harness re-baseline between navigations without reloading the module.
export function __reset() { _baseline = OWN.ui || null; _dismissed = ""; setStale(false); }
