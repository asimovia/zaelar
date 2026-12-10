// screen-awake.js — while the agent is ON, the screen never turns off by itself (INI-090 S6.3, V2-964 P3).
//
// The operator's rule: the agent on (`store.powerOff()` false) holds the screen on; ⏻ off releases it. He can still lock
// the screen by hand and the agent keeps working behind — nothing here prevents that. ONE holder for both shells
// (imported by `screens.js`): inside the phone app the native keep-awake (`ZaelarNative.screen.keepAwake`, the
// ZaelarScreen plugin, iOS and Android), else the Screen Wake Lock API. The browser drops its lock whenever the page
// hides; it is asked again when the page comes back. One `client` event per change. Nothing here knows a widget.
import * as api from "./api.js?v=2";
import * as store from "../core/store.js?v=2";
import { createEffect } from "../core/reactive.js?v=2";

let _lock = null, _native = false, _asking = false, _installed = false;
const _bridge = () => { const s = globalThis.ZaelarNative && globalThis.ZaelarNative.screen;
  return s && typeof s.keepAwake === "function" ? s : null; };
const _log = (state, text) => { try { api.clientLog("☀ screen kept on", { state, text }); } catch (_) {} };

async function _hold() {
  const b = _bridge();
  if (b) { if (!_native) { _native = true; await Promise.resolve(b.keepAwake(true)).catch(() => {}); _log("held", "native"); } return; }
  const wl = globalThis.navigator && globalThis.navigator.wakeLock;
  if (!wl || (_lock && !_lock.released) || _asking || globalThis.document?.visibilityState === "hidden") return;
  _asking = true;
  try {
    const l = await wl.request("screen");
    if (store.powerOff()) { await l.release().catch(() => {}); return; }   // ⏻ came while it was asked: never held
    _lock = l; _log("held", "wake lock");
  }
  catch (e) { _lock = null; _log("refused", (e && e.message) || "no wake lock"); }
  finally { _asking = false; }
}

async function _release() {
  const b = _bridge();   // always: the native flag outlives a reload of the shell, `_native` does not
  if (b) { const was = _native; _native = false; await Promise.resolve(b.keepAwake(false)).catch(() => {}); if (was) _log("released", "native"); }
  if (_lock) { const l = _lock; _lock = null; if (!l.released) await l.release().catch(() => {}); _log("released", "wake lock"); }
}

/** Hold or release by the agent's power, now. */
export const apply = () => (store.powerOff() ? _release() : _hold());

export function install() {
  if (_installed) return;
  _installed = true;
  createEffect(() => { store.powerOff(); apply(); });
  globalThis.document?.addEventListener?.("visibilitychange", () => { if (document.visibilityState === "visible") apply(); });
}

if (globalThis.document) install();   // imported by `screens.js`, which both shells (desktop, phone) import
