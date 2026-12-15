// BarMenu — the desktop bar's ☰: THE ☰ both shells read (lib/menu-def.js), drawn as a short list that opens upward over
// the bar. Same entries in the same order as the phone's ☰ page; each id opens the desk's own door (a panel where the
// phone opens a page): Voice is Settings ▸ Voice, Connectors the settings' Connectors, Devices the computer's screen. Its
// quick switches are the ones the dock does not show at this width (`Dock.dockShows`), and the desk-only layout
// gestures over the widgets (`act`: hide · show · compact · fit) close the list. A click outside, Escape or ☰ closes it.
import { h, raw } from "../core/dom.js?v=2";
import { createSignal } from "../core/reactive.js?v=2";
import * as store from "../core/store.js?v=2";
import * as api from "../services/api.js?v=2";
import { t } from "../core/i18n.js?v=1";
import { noCredit } from "../core/account-link.js?v=3";
import { logOut, openAccount, topUpSection } from "../core/account-door.js?v=1";
import { ROWS, FOOT, QUICK, LAYOUT, entries } from "../lib/menu-def.js?v=1";
import { dockShows, cls } from "./Dock.js?v=1";
import { presenceOn, togglePresence } from "../presence/state.js?v=1";
import { lookCamera, setLookCamera } from "../presence/look-state.js?v=1";
import { voiceLock, lockTitleKey } from "../services/voice-lock.js?v=1";
import { pressLock } from "../services/voice-train.js?v=1";
import { VersionLabel } from "../update/VersionLabel.js?v=1";
import { MENU_ICON, ZAP_ICON, USER_ICON, FACE_ICON, GEAR_ICON, MIC_ICON, PLUG_ICON, DESKTOP_ICON, MESSAGE_SQUARE_ICON,
  LOG_OUT_ICON, CAMERA_ICON, VOICE_LOCK_ICON } from "../lib/icons.js?v=2";

export const BAR_MENU_CSS = `
  .wr-pop{position:fixed;bottom:calc(var(--wrail-h,58px) + 10px);z-index:9003;display:none;flex-direction:column;gap:1px;
    width:300px;max-height:calc(100vh - var(--wrail-h,58px) - 40px);overflow:auto;padding:6px;box-sizing:border-box;
    border-radius:var(--hb-r-m,10px);background:var(--hb-sidebar,#0E1014);border:1px solid var(--hb-line,rgba(255,255,255,.10));
    box-shadow:0 -6px 24px rgba(0,0,0,.35)}
  .wr-pop.open{display:flex}
  .wr-pop hr{border:0;border-top:1px solid var(--hb-line,rgba(255,255,255,.10));margin:4px 6px} .wr-pop hr+hr{display:none}
  .wr-prow{display:flex;align-items:center;gap:12px;min-height:40px;padding:4px 10px;border:0;border-radius:var(--hb-r-s,8px);
    background:transparent;cursor:pointer;text-align:left;font:500 13px/1.25 var(--sans,system-ui);color:var(--hb-ink,#F2F4F7)}
  .wr-prow:hover{background:var(--hb-hover,#242A34)}
  .wr-prow>i{flex:none;display:flex;color:var(--hb-muted,#A7AFBC)} .wr-prow>i svg{width:20px;height:20px}
  .wr-prow>span{flex:1 1 auto;min-width:0;display:flex;flex-direction:column}
  .wr-prow small{color:var(--hb-muted,#A7AFBC);font-weight:400}
  .wr-prow.sw::after{content:"";flex:none;width:30px;height:18px;border-radius:9px;background:var(--hb-line-strong,#3a404a);
    box-shadow:inset -12px 0 0 2px var(--hb-sidebar,#0E1014)}
  .wr-prow.sw.on::after{background:var(--hb-accent,#AE90FF);box-shadow:inset 12px 0 0 2px var(--hb-sidebar,#0E1014)}
  .wr-prow.sw.on>i{color:var(--hb-accent,#AE90FF)}
  .wr-prow:disabled{opacity:.4;cursor:default}
  .wr-pop .wr-ver{align-self:flex-start;margin:2px 10px 4px}
`;

/** `{ button, close }` — the ☰ for the bar's left edge. `act`: the desk's layout gestures by id, each `{ run, can }`. */
const [menuOpen, setMenuOpen] = createSignal(false);   // the ☰ list is open: its rows follow what they read only then

export function BarMenu(act = {}) {
  let pop = null;
  const setOpen = (on) => { pop.classList.toggle("open", on); setMenuOpen(on);
    if (on) pop.style.left = Math.max(8, button.getBoundingClientRect().left) + "px"; };
  const close = () => setOpen(false);
  const config = (detail) => { document.dispatchEvent(new CustomEvent("hb:open-config", { detail })); };
  const go = (fn) => () => { close(); fn(); };
  const row = (icon, title, sub, onClick, sw) => h("button", { class: () => "wr-prow" + (sw ? " sw" + (sw() ? " on" : "") : ""), "data-id": "",
    role: sw ? "menuitemcheckbox" : "menuitem", ...(sw ? { "aria-checked": () => String(sw()) } : {}), onClick },
    h("i", { "aria-hidden": "true" }, raw(icon)), h("span", null, title, sub ? h("small", null, sub) : null));
  const ROW = {
    energy: () => row(ZAP_ICON, () => t("energy.label"), () => { const e = store.energy();
      return e.known && e.balance != null ? String(Math.round(e.balance)) : "—"; }, go(() => openAccount(topUpSection()))),
    account: () => row(USER_ICON, () => t("mobile.account"), () => t("mobile.account_sub"), go(() => store.setAccountOpen(true))),
    face: () => row(FACE_ICON, () => t("presence.physical"), null, () => togglePresence("menu"), presenceOn),
    settings: () => row(GEAR_ICON, () => t("mobile.settings"), () => t("mobile.settings_sub"), go(() => store.setConfigOpen(true))),
    voice: () => row(MIC_ICON, () => t("mobile.voice"), () => store.voices()[store.voiceIdx()] || "",
      go(() => { store.setConfigInitialSection("voice"); store.setConfigOpen(true); })),
    connectors: () => row(PLUG_ICON, () => t("chat.tabConnectors"), () => t("mobile.connectors_sub"), go(() => config({ tab: "conectores" }))),
    devices: () => row(DESKTOP_ICON, () => t("mobile.devices"), null, go(() => store.setDaemonSetupOpen(true))),
    feedback: () => row(MESSAGE_SQUARE_ICON, () => t("feedback.title"), () => t("mobile.feedback_sub"), go(() => store.setFeedbackOpen(true))),
    logout: () => row(LOG_OUT_ICON, () => t("mobile.logout"), null, () => { api.uiEvent("bar:logout", {}); logOut(); }),
    cam: () => row(CAMERA_ICON, () => t("mobile.camera_switch"), null, () => setLookCamera(!lookCamera(), "menu"), lookCamera),
    lock: () => row(VOICE_LOCK_ICON, () => t("mobile.voice_lock_switch"), () => t(lockTitleKey({ teaches: true })), () => pressLock("menu"), voiceLock),
    cap: () => row(act.cap.icon, () => t(store.captionsOn() ? "orb.captions_hide" : "orb.captions_show"), null, act.cap.run, store.captionsOn),
  };
  for (const id of LAYOUT) if (act[id]) ROW[id] = () => { const b = row(act[id].icon, () => t(act[id].title), null, go(act[id].run));
    b.disabled = !act[id].can(); return b; };
  const shown = (id) => entries([id], "desk", { cloud: id === "energy" ? !!store.energy().cloud : !!store.cloudProfile(),
    free: noCredit(store.energy()), docked: dockShows }).length > 0;
  const each = (ids) => ids.map((id) => () => { if (!shown(id) || !ROW[id]) return null; menuOpen();
    const b = ROW[id](); b.dataset.id = id; return b; });
  pop = h("div", { class: "wr-pop", role: "menu", onClick: (e) => e.stopPropagation() },
    ...each(ROWS), ...each(FOOT), h("hr"), ...each(QUICK), h("hr"), ...each(LAYOUT), h("hr"),
    VersionLabel({ cls: "wr-ver" }));   // the phone's order: its rows, its foot, the quick switches, then the desk's own; the build last
  const button = h("button", { class: () => cls(menuOpen()) + " wr-menu", "aria-haspopup": "menu",
    "aria-expanded": () => String(menuOpen()), "aria-label": () => t("rail.menu"), title: () => t("rail.menu"),
    onClick: (e) => { e.stopPropagation(); setOpen(!pop.classList.contains("open")); } }, raw(MENU_ICON));
  document.body.append(pop);
  document.addEventListener("click", (e) => { if (!pop.contains(e.target) && e.target !== button) close(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  return { button, close };
}
