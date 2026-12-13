// EnergyNotice — the ONE card that says how the account's credit stands, never a modal (V2-785, INI-089-T1).
//
// Until 2026-10-22 running out was only SPOKEN; then a modal said it, over everything (V2-785); on 2026-11-19 a corner
// card warned under 5 % (EnergyLow.js). Since INI-089 running out does not stop the agent — it enters the free mode, and
// the modal blocked the very widgets that still work by hand. So one card, in a corner, nothing under it blocked
// (operator, 2026-12-13), with three faces chosen by WHAT HAPPENED:
//   · "low"    — under the low share of the cycle (`account-link.creditLevel`): it warns, with the top-up;
//   · "out"    — the account has no credit: «from now on you are on the free version», Top up · Change subscription ·
//                Free (Free, or doing nothing, leaves it on the free bar — the rule of INI-089);
//   · "paused" — the lease could not be renewed, the account's state unknown (V2-801): no top-up, never «empty».
// It also wears the level on the page (`html[data-credit]`): the voice waves and the battery read that one word, so the
// share is never repeated in a stylesheet. Every account button goes through `core/account-door.js` (signed in).
//
// SHARED by both shells (desktop `system-surfaces.js`, phone `mobile-surfaces.js`); CSS in `core/shared-surfaces.css`.
import { h } from "../core/dom.js?v=2";
import { createSignal, createEffect } from "../core/reactive.js?v=2";
import * as store from "../core/store.js?v=2";
import { t } from "../core/i18n.js?v=1";
import * as api from "../services/api.js?v=2";
import { creditLevel, noticeReason, noticeKind, LOW_SHARE } from "../core/account-link.js?v=3";
import { accountHref, spendTicket, topUpSection } from "../core/account-door.js?v=1";
import { inNativeApp } from "../core/native.js?v=1";   // V2-870: no purchase path inside the app

/** Which face the card shows, or "" for none. Pure: the decision the rendered test relies on. */
export function noticeFace(energy, closedFor = "", lowClosed = false) {
  if (noticeReason(energy, closedFor)) return noticeKind(energy);
  const lv = creditLevel(energy);
  return (lv === "low" || lv === "critical") && !lowClosed ? "low" : "";
}

export function EnergyNotice() {
  const [lowClosed, setLowClosed] = createSignal(false);
  const face = () => noticeFace(store.energy(), store.energyNoticeClosed(), lowClosed());
  createEffect(() => {
    const lv = creditLevel(store.energy());
    if (!lv) setLowClosed(false);                     // back above the line: the next drop warns again
    try { if (lv) document.documentElement.dataset.credit = lv; else delete document.documentElement.dataset.credit; } catch (_) {}
  });
  const close = (how = "close") => {
    const f = face();
    api.uiEvent("energy:notice_close", { kind: f, how });
    if (f === "low") setLowClosed(true);
    else store.setEnergyNoticeClosed(noticeReason(store.energy()));
  };
  const go = (section, what, off) => h("a", {
    class: "en-btn" + (what === "top_up" ? " primary" : ""),
    href: () => accountHref(section()) || null,
    hidden: () => !store.accountUrl() || off(),
    target: "_blank", rel: "noopener",
    onClick: () => { spendTicket(); api.uiEvent("energy:top_up", { kind: face(), what }); },
  }, () => t(inNativeApp() ? "energy.out.account" : what === "plan" ? "energy.out.plan" : "energy.out.top_up"));
  const pct = String(Math.round(LOW_SHARE * 100));
  return h("div", { class: () => "en-card " + (face() || "none") + (face() ? " on" : ""), role: "status", "aria-live": "polite" },
    h("div", { class: "en-mark", "aria-hidden": "true" }, "⚡"),
    h("div", { class: "en-text" },
      h("strong", { class: "en-title" }, () => (face() ? t(`energy.${face()}.title`, { pct }) : "")),
      h("p", { class: "en-body" }, () => (face() ? t(`energy.${face()}.body` + (inNativeApp() && face() === "out" ? "_app" : "")) : "")),
      h("div", { class: "en-actions", hidden: () => face() === "paused" },
        go(topUpSection, "top_up", () => false),
        go(() => "plans", "plan", () => face() !== "out" || inNativeApp()),
        h("button", { class: "en-btn en-free", type: "button", hidden: () => face() !== "out", onClick: () => close("free") },
          () => t("energy.out.free")),
      ),
    ),
    h("button", { class: "en-x", type: "button", "aria-label": () => t("energy.out.close"), onClick: () => close() }, "×"),
  );
}
