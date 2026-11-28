// Alert — top banner. Services raise it via store.showAlert(msg, onClick, { title, action, tone });
// clicking runs the callback and clears it. With `action` the callback is that labelled button and a × only closes it
// (an explanation he may just read: «only my voice» untrained); `tone: "info"` is not a failure, so not the risk red.
// (Most paths stay clean and use the orb 🚫 ring instead — this is the rare hard-failure banner.)
import { h } from "../core/dom.js?v=2";
import * as store from "../core/store.js?v=2";

const run = (e) => { e && e.stopPropagation && e.stopPropagation(); const a = store.alert(); store.hideAlert(); a && a.onClick && a.onClick(); };

export function Alert() {
  return h("div", {
    id: "alert", role: "alert",
    class: () => "alert" + (store.alert() ? " show" : "") + (store.alert() && store.alert().tone ? " " + store.alert().tone : ""),
    onClick: () => { const a = store.alert(); if (!a || !a.action) run(); },
  }, () => {
    const a = store.alert();
    if (!a) return "";
    if (!a.action && !a.title) return a.msg;
    return h("div", { class: "alert-box" },
      a.title ? h("div", { class: "alert-title" }, a.title) : null,
      h("div", { class: "alert-msg" }, a.msg),
      a.action ? h("div", { class: "alert-acts" },
        h("button", { type: "button", class: "alert-act", onClick: run }, a.action),
        h("button", { type: "button", class: "alert-x", "aria-label": "×",
                      onClick: (e) => { e.stopPropagation(); store.hideAlert(); } }, "×")) : null);
  });
}
