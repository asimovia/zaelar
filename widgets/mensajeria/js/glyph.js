// js/glyph.js — The stroke icons and the platforms' own marks the one inbox draws (V2-955 M3). No emoji on screen.
import { BRAND_SVG, PLAT, SVG_NS } from "./state.js";

const P = {
  search: [["circle", {cx: 11, cy: 11, r: 8}], ["path", {d: "m21 21-4.3-4.3"}]],
  plug: [["path", {d: "M12 22v-5"}], ["path", {d: "M9 8V2"}], ["path", {d: "M15 8V2"}], ["path", {d: "M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"}]],
  pen: [["path", {d: "M12 20h9"}], ["path", {d: "M16.4 3.6a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"}]],
  more: [["circle", {cx: 12, cy: 5, r: 1}], ["circle", {cx: 12, cy: 12, r: 1}], ["circle", {cx: 12, cy: 19, r: 1}]],
  back: [["path", {d: "m12 19-7-7 7-7"}], ["path", {d: "M19 12H5"}]],
  clip: [["path", {d: "m21.4 11.1-9.2 9.2a6 6 0 0 1-8.5-8.5l8.6-8.6a4 4 0 0 1 5.7 5.7l-8.6 8.6a2 2 0 0 1-2.8-2.8l8.5-8.5"}]],
  send: [["path", {d: "m22 2-7 20-4-9-9-4Z"}], ["path", {d: "M22 2 11 13"}]],
  x: [["path", {d: "M18 6 6 18"}], ["path", {d: "m6 6 12 12"}]],
  check: [["path", {d: "M20 6 9 17l-5-5"}]],
  clock: [["circle", {cx: 12, cy: 12, r: 10}], ["path", {d: "M12 6v6l4 2"}]],
  down: [["path", {d: "m6 9 6 6 6-6"}]], up: [["path", {d: "m18 15-6-6-6 6"}]],
  arrowDown: [["path", {d: "M12 5v14"}], ["path", {d: "m19 12-7 7-7-7"}]],
  img: [["rect", {x: 3, y: 3, width: 18, height: 18, rx: 2}], ["circle", {cx: 9, cy: 9, r: 2}], ["path", {d: "m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"}]],
  mic: [["path", {d: "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"}], ["path", {d: "M19 10v2a7 7 0 0 1-14 0v-2"}], ["path", {d: "M12 19v3"}]],
  file: [["path", {d: "M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"}], ["path", {d: "M14 2v4a2 2 0 0 0 2 2h4"}]],
  bellOff: [["path", {d: "M8.7 3A6 6 0 0 1 18 8a21.3 21.3 0 0 0 .6 5"}], ["path", {d: "M17 17H3s3-2 3-9a4.7 4.7 0 0 1 .3-1.7"}], ["path", {d: "M10.3 21a1.9 1.9 0 0 0 3.4 0"}], ["path", {d: "m2 2 20 20"}]],
  bell: [["path", {d: "M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"}], ["path", {d: "M10.3 21a1.9 1.9 0 0 0 3.4 0"}]],
  users: [["path", {d: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"}], ["circle", {cx: 9, cy: 7, r: 4}], ["path", {d: "M22 21v-2a4 4 0 0 0-3-3.9"}], ["path", {d: "M16 3.1a4 4 0 0 1 0 7.8"}]],
  mega: [["path", {d: "m3 11 18-5v12L3 14v-3z"}], ["path", {d: "M11.6 16.8a3 3 0 1 1-5.8-1.6"}]],
  reply: [["path", {d: "m9 17-5-5 5-5"}], ["path", {d: "M20 18v-2a4 4 0 0 0-4-4H4"}]],
  copy: [["rect", {x: 8, y: 8, width: 14, height: 14, rx: 2}], ["path", {d: "M4 16a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2"}]],
  eyeOff: [["path", {d: "M9.9 4.2A10 10 0 0 1 22 12a13 13 0 0 1-1.7 2.7"}], ["path", {d: "M6.6 6.6A13.5 13.5 0 0 0 2 12s3 7 10 7a9.7 9.7 0 0 0 5.4-1.6"}], ["path", {d: "m2 2 20 20"}]],
  trash: [["path", {d: "M3 6h18"}], ["path", {d: "M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"}], ["path", {d: "M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"}]],
  alert: [["circle", {cx: 12, cy: 12, r: 10}], ["path", {d: "M12 8v4"}], ["path", {d: "M12 16h.01"}]],
  mailOpen: [["path", {d: "M21.2 8.4c.5.38.8.97.8 1.6v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V10a2 2 0 0 1 .8-1.6l8-6a2 2 0 0 1 2.4 0l8 6Z"}], ["path", {d: "m22 10-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 10"}]],
  mail: [["rect", {x: 2, y: 4, width: 20, height: 16, rx: 2}], ["path", {d: "m22 7-10 6L2 7"}]],
  gear: [["circle", {cx: 12, cy: 12, r: 3}], ["path", {d: "M12 2v3M12 19v3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M2 12h3M19 12h3M4.9 19.1 7 17M17 7l2.1-2.1"}]],
  checks: [["path", {d: "M18 6 7 17l-5-5"}], ["path", {d: "m22 10-7.5 7.5L13 16"}]],
  contact: [["circle", {cx: 12, cy: 8, r: 5}], ["path", {d: "M20 21a8 8 0 0 0-16 0"}]],
  play: [["polygon", {points: "6 3 20 12 6 21 6 3"}]],
  cam: [["path", {d: "M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3Z"}], ["circle", {cx: 12, cy: 13, r: 3}]],
  paste: [["rect", {x: 8, y: 2, width: 8, height: 4, rx: 1}], ["path", {d: "M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"}]],
  sched: [["path", {d: "M21 7.5V6a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h3.5"}], ["path", {d: "M16 2v4M8 2v4M3 10h5"}], ["circle", {cx: 16, cy: 16, r: 6}], ["path", {d: "M16 14v2.2l1.6 1"}]],
  lock: [["rect", {x: 3, y: 11, width: 18, height: 11, rx: 2}], ["path", {d: "M7 11V7a5 5 0 0 1 10 0v4"}]],
};

export function icon(name){
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "mxi"); svg.setAttribute("aria-hidden", "true");
  for(const [tag, attrs] of (P[name] || [])){
    const s = document.createElementNS(SVG_NS, tag);
    for(const k in attrs) s.setAttribute(k, attrs[k]);
    svg.appendChild(s);
  }
  return svg;
}

// A platform's own mark in its own colour (`PLAT[p].bg`); a platform with no mark of its own wears a letter.
export function brand(platform){
  const b = BRAND_SVG[platform];
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "mxbr"); svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("viewBox", b ? b.viewBox : "0 0 24 24");
  const p = document.createElementNS(SVG_NS, "path");
  p.setAttribute("d", b ? b.path : "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Z");
  p.style.fill = (PLAT[platform] || {}).bg || "currentColor";
  svg.appendChild(p);
  return svg;
}
