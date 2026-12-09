// Cycling — the view kit: the card's frame and its screens. The ROOT (the host's box) holds no control of its own:
// one frame with the strip (`role="tablist"`, outside the scroller) and the body (`data-hb-scroller`), and every
// screen draws inside the body. A host stylesheet that reshapes a box holding controls (the phone shell's touch
// floor wraps one) never reaches the root's layout this way.
//
// A screen is { mount(box, args), update(box, args), unmount(box) }: mounted ONCE while it stays on, patched on each
// data push. Every screen is written that way: there is no clear-and-paint adapter left.

import { txt, btn } from "./util.js";

// The frame, built once per host element: kept while the host keeps it, rebuilt if the host emptied it.
export function frame(el) {
  if (el._cy && el.firstChild === el._cy.frame) return el._cy;
  el.textContent = "";
  const f = txt("div", "cy-frame");
  const strip = txt("div", "cy-nav");
  strip.setAttribute("data-strip", "1");
  // The column that holds the body: a screen's own rows (the live ride's pages, state line and controls) go here,
  // so they stay rows on a wide card, where the frame is the strip's rail beside this column.
  const main = txt("div", "cy-main");
  const body = txt("div", "cy-body");
  body.setAttribute("data-hb-scroller", "1");
  main.appendChild(body); f.appendChild(strip); f.appendChild(main);
  el.appendChild(f);
  el._cy = { frame: f, strip, main, body, key: null, screen: null, box: null };
  return el._cy;
}

// Show `screen` under `key` (an address): the same key patches the mounted screen, another one unmounts the old
// screen and mounts the new one in a fresh box at the top of the body.
export function show(fr, key, screen, args) {
  if (fr.key === key && fr.screen === screen && fr.box) { screen.update(fr.box, args); return false; }
  if (fr.screen && fr.box) fr.screen.unmount(fr.box);
  fr.body.textContent = "";
  fr.box = txt("div", "cy-screen");
  fr.body.appendChild(fr.box);
  fr.key = key; fr.screen = screen;
  try { fr.body.scrollTop = 0; } catch (_) { /* a host without layout */ }
  screen.mount(fr.box, args);
  return true;
}

// One strip of tabs (every strip of the card is a call of this): its buttons built once on `host`, their selection,
// words and flags patched on every call. items: [{ id, base, label, flag, ico }] — `base` the class (and the prefix of
// its `-ico` / `-lbl` parts), `flag` an extra class the caller decides, `ico` a text or a function giving a node.
export function tabs(host, items, selected, go) {
  host.setAttribute("role", "tablist");
  host._go = go;
  if (!host._tabs) host._tabs = new Map(items.map((it) => {
    const b = btn(null, null, () => host._go(it.id)); b.setAttribute("role", "tab");
    const ico = txt("span", it.base + "-ico"), i = typeof it.ico === "function" ? it.ico() : it.ico;
    if (i && i.nodeType) ico.appendChild(i); else ico.textContent = i || "";
    b.appendChild(ico); b.appendChild(txt("span", it.base + "-lbl"));
    host.appendChild(b);
    return [it.id, b];
  }));
  for (const it of items) {
    const b = host._tabs.get(it.id), on = it.id === selected;
    b.className = it.base + (it.flag ? " " + it.flag : "") + (on ? " is-on" : "");
    b.setAttribute("aria-selected", on ? "true" : "false");
    b.lastChild.textContent = it.label; b.title = it.label; b.setAttribute("aria-label", it.label);
  }
}
