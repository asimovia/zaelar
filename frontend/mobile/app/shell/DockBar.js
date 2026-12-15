// DockBar.js — the phone's dock: THE one dock both shells mount (app/components/Dock.js), with what is the phone's own
// lent to it. The thumb reaches the bottom third, so this bar is the ONLY fixed chrome and --dock-h the one geometry the
// shell knows: every card and page ends at its top edge; on iOS it pads itself with the safe area (core/dock.css).
// The phone lends: the ☰ (the person and the setup — MenuSheet.js), the 💬 (its page, with the live count of running
// processes), the ▦ (its widgets launcher, AppsPane.js) and the PADLOCK (INI-090 S6.5): it locks the screen as it is —
// lit, deaf to touch, media playing (ui-lock.js); a 1 s hold locks and unlocks, a ring fills while held, a short tap
// says so. Mic and speaker are the dock's: the voice belongs to ONE device and the hand that opens them takes it there.
import { h, raw } from "../../../app/core/dom.js?v=2";
import * as store from "../../../app/core/store.js?v=2";
import * as api from "../../../app/services/api.js?v=2";
import { t } from "../../../app/core/i18n.js?v=1";
import { ProcessCount } from "../../../app/components/ProcessCount.js?v=1";
import { Dock, cls, sayAt } from "../../../app/components/Dock.js?v=1";
import { appsOpen, setAppsOpen } from "./AppsPane.js?v=2";
import { APPS_ICON, CHAT_ICON, LOCK_ICON, MENU_ICON, UNLOCK_ICON } from "../../../app/lib/icons.js?v=2";
import { uiLocked, setUiLocked, holdPress } from "./ui-lock.js?v=1";
import { connectorsOpen } from "./ConnectorsSheet.js?v=1";
import { accountOpen } from "./AccountSheet.js?v=1";

export function DockBar() {
  let keyEl = null;
  const tip = h("div", { class: "zm-tip", role: "status" });
  const say = (key) => { if (keyEl) sayAt(tip, keyEl, t(key)); setTimeout(() => tip.classList.remove("show"), 1500); };
  const key = holdPress({
    onDone: () => { const was = uiLocked(), now = setUiLocked(!was, "dock"); if (!was && !now) say("mobile.uilock_needs_agent"); },
    onShort: () => say(uiLocked() ? "mobile.uilock_hold_unlock" : "mobile.uilock_hold_lock"),
  });
  return Dock({
    extra: () => (uiLocked() ? " zm-locked" : ""),
    own: {
      menu: h("button", {
        class: () => cls(store.mobileMenuOpen() || store.mobileSettingsOpen() || store.mobileFeedbackOpen()
                         || connectorsOpen() || accountOpen()) + " zm-menu",
        "aria-label": () => t("mobile.menu"),
        onClick: () => { const v = !store.mobileMenuOpen(); store.setMobileMenuOpen(v); api.uiEvent("mobile:menu", { state: v ? "open" : "close" }); },
      }, raw(MENU_ICON)),
      // V2-822 — the chat carries the live count of RUNNING PROCESSES; with processes running it opens on that tab.
      chat: h("button", {
        class: () => cls(store.chatOpen()) + " zm-chat zm-thinks",
        "aria-label": () => (store.liveProcessCount() > 0 ? t("mobile.chat_processes", { n: store.liveProcessCount() }) : t("camera.chat_title")),
        onClick: () => {
          const v = !store.chatOpen();
          if (v) store.setChatTab(store.liveProcessCount() > 0 && store.chatTab() === "procesos" ? "procesos" : "chat");
          store.setChatOpen(v); api.uiEvent("mobile:chat", { state: v ? "open" : "close" });
        },
      }, raw(CHAT_ICON), ProcessCount({ as: "span" })),
      // THE PADLOCK: open and grey = touches act; closed and lit = locked. The one control above the lock's veil; it
      // holds on its own (`data-hold`), so the dock's long-press name does not cut across its ring.
      uilock: h("button", {
        class: () => cls(uiLocked()) + " zm-uilock" + (key.holding() ? " holding" : ""), "data-ctl": "uilock", "data-hold": "1",
        style: { "--zm-hold": key.ms + "ms" }, "aria-pressed": () => String(uiLocked()),
        "aria-label": () => t(uiLocked() ? "mobile.uilock_on" : "mobile.uilock_off"),
        ref: (el) => (keyEl = el), ...key.handlers,
      }, () => raw(uiLocked() ? LOCK_ICON : UNLOCK_ICON)),
      apps: h("button", {
        class: () => cls(appsOpen()), "data-ctl": "apps", "aria-label": () => t("mobile.apps"),
        onClick: () => { const v = !appsOpen(); setAppsOpen(v); api.uiEvent("mobile:apps", { state: v ? "open" : "close" }); },
      }, raw(APPS_ICON)),
    },
  });
}
