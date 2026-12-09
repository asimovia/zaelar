// Cycling — a sheet: a panel that slides up from the bottom of the CARD over a scrim, for a setting the home only
// names in one line or one chip (the zone, the bike, the heart-rate source, the GPS). It lives inside the widget's
// root (`position:absolute`, scrim included): never fixed, no viewport units, so it stays in the card on every host.
// One open at a time; a tap on the scrim, ✕ or Escape closes it. Its content is built when it opens, and `fill` may
// return a patch the screen calls with each push while the sheet is open.

import { tt, txt, btn } from "./util.js";

let OPEN = null, PATCH = null;

export function closeSheet() {
  if (!OPEN) return;
  const s = OPEN; OPEN = null; PATCH = null;
  try { s.remove(); } catch (_) { /* the host emptied the card */ }
}

// `fill(body, close)` builds what the sheet holds; it may patch it later (a strap found, a fix taken).
export function openSheet(root, title, fill) {
  closeSheet();
  const scrim = txt("div", "cy-scrim");
  scrim.onclick = (e) => { if (e.target === scrim) closeSheet(); };
  const panel = txt("div", "cy-sheet");
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", title);
  const head = txt("div", "cy-sheet-head");
  head.setAttribute("data-strip", "1");
  head.appendChild(txt("h3", "cy-h3 cy-flush", title));
  head.appendChild(btn("cy-link", "✕", closeSheet, tt("close", null, "Close")));
  panel.appendChild(head);
  const body = txt("div", "cy-sheet-body");
  panel.appendChild(body);
  scrim.appendChild(panel);
  scrim.tabIndex = -1;
  scrim.onkeydown = (e) => { if (e.key === "Escape") closeSheet(); };
  root.appendChild(scrim);
  OPEN = scrim;
  PATCH = fill(body, closeSheet) || null;
  try { scrim.focus({ preventScroll: true }); } catch (_) { /* a host without focus */ }
  return body;
}

export function patchSheet(d) { if (OPEN && PATCH) PATCH(d); }
