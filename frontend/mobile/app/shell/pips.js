// pips.js — the deck's PAGE SWITCHER on the HOME (V2-876 D-B, P-15, P-17): one pip for the home and one per open app,
// the current one lit, a producing one glowing; a TAP on a pip goes there. It shows ONLY on the home: with an app in
// front, its top bar already says where you are (⌂ ‹ name k/n › ×), and a row between the app and the dock made every
// app look as if it stopped short of the bottom. On the home it floats over the empty ground above the dock and takes
// no height. The deck's own swipe never starts on this row (Deck.js lists `.zm-pips` among what owns a sideways drag).
// More than MAX apps collapse into a window of MAX around the current one plus a counter of the open apps.
import { t } from "../../../app/core/i18n.js?v=1";

const MAX = 5;

/** Repaint the row for `deck` (its order, its position, what produces). */
export function paintPips(deck, row, homeIco) {
  const n = deck.order.length;
  deck.stage.classList.toggle("has-pips", n >= 1 && deck.at < 0);   // the home only
  const from = n <= MAX ? 0 : Math.max(0, Math.min(n - MAX, deck.at - Math.floor(MAX / 2)));
  const ks = [-1]; for (let k = from; k < Math.min(n, from + MAX); k++) ks.push(k);
  // The SAME buttons while the set is the same: a repaint never swaps the node under a finger.
  const key = n < 1 ? "" : deck.order.join("|") + "@" + from;
  if (row.dataset.key !== key) {
    row.dataset.key = key;
    row.replaceChildren(...(n < 1 ? [] : ks.map((k) => {
      const b = document.createElement("button");
      b.dataset.k = String(k);
      b.onclick = () => (k < 0 ? deck.home() : deck._goTo(k, 0));
      if (k < 0) { b.innerHTML = homeIco; b.setAttribute("aria-label", t("mobile.home")); }
      return b;
    })));
    if (n > MAX) row.append(Object.assign(document.createElement("span"), { className: "zm-pipn" }));
  }
  for (const b of row.querySelectorAll(".zm-pip, button")) {
    const k = Number(b.dataset.k), w = k >= 0 && deck.cards.get(deck.order[k]);
    b.className = "zm-pip" + (k < 0 ? " home" : "") + (w && deck._producing(w) ? " prod" : "") + (k === deck.at ? " on" : "");
    if (k >= 0) b.setAttribute("aria-label", (w && w.titleEl.textContent) || deck.order[k]);
  }
  const c = row.querySelector(".zm-pipn");
  if (c) c.textContent = String(n);                             // the row shows on the home only: how many are open
}
