// Cycling — the ONE chart builder of the card: a column of a ride's series drawn as a line over distance, with a
// cursor (a vertical rule and a dot) and the value it reads. Built once; `at(i)` moves the cursor and rewrites the
// value, `band(i, j)` shades the stretch between two rows (none with a null) — neither draws the line again. `scrub(host, rows, onAt)` turns a finger or a pointer sideways over `host`
// into a row index (the host is a horizontal pan zone: the phone deck does not page on it).

import { txt } from "./util.js";

const NS = "http://www.w3.org/2000/svg", W = 1000, H = 100;
const el = (tag, cls) => { const e = document.createElementNS(NS, tag); if (cls) e.setAttribute("class", cls); return e; };

// rows: the series; ax: {x, y} its columns (distance, the figure drawn); label: its name; fmt(v): the value as read
// (a dash when there is none). The line breaks where a row has no value: nothing is drawn across a hole.
export function chart(host, rows, ax, { cls, label, fmt }) {
  const col = ax.y;
  const box = txt("div", "cy-chart " + (cls || "")), head = txt("div", "cy-chart-head");
  const val = txt("span", "cy-chart-val");
  head.appendChild(txt("span", "cy-chart-lbl", label)); head.appendChild(val);
  box.appendChild(head);
  const svg = el("svg", "cy-chart-svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("preserveAspectRatio", "none");
  const km = rows.length ? rows[rows.length - 1][ax.x] || 1 : 1;
  const vs = rows.map((r) => r[col]).filter((v) => v != null);
  const lo = vs.length ? Math.min(...vs) : 0, hi = vs.length ? Math.max(...vs) : 1, span = hi - lo || 1;
  const x = (r) => (r[ax.x] / km) * W, y = (v) => H - 4 - ((v - lo) / span) * (H - 8);
  const line = el("path", "cy-chart-line");
  let pen = "M";
  line.setAttribute("d", rows.map((r) => {
    if (r[col] == null) { pen = "M"; return ""; }
    const s = pen + x(r).toFixed(1) + "," + y(r[col]).toFixed(1); pen = "L"; return s;
  }).join(""));
  const rule = el("line", "cy-chart-rule"), dot = el("circle", "cy-chart-dot"), shade = el("rect", "cy-chart-band");
  rule.setAttribute("y1", 0); rule.setAttribute("y2", H); dot.setAttribute("r", 3);
  shade.setAttribute("y", 0); shade.setAttribute("height", H); shade.setAttribute("width", 0);
  svg.appendChild(shade); svg.appendChild(line); svg.appendChild(rule); svg.appendChild(dot);
  box.appendChild(svg);
  host.appendChild(box);
  const at = (i) => {
    const r = rows[Math.max(0, Math.min(rows.length - 1, i))];
    if (!r) return;
    const cx = x(r).toFixed(1);
    rule.setAttribute("x1", cx); rule.setAttribute("x2", cx);
    dot.setAttribute("cx", cx); dot.setAttribute("cy", r[col] != null ? y(r[col]).toFixed(1) : -10);
    val.textContent = fmt(r[col]);
  };
  const band = (i, j) => {
    const a = rows[i], b = rows[j];
    shade.setAttribute("x", a && b ? x(a).toFixed(1) : 0); shade.setAttribute("width", a && b ? Math.max(0, x(b) - x(a)).toFixed(1) : 0);
  };
  return { at, band, empty: !vs.length };
}

// The row under a pointer: the nearest by distance to where it is across `host`.
export function scrub(host, rows, xc, onAt) {
  host.setAttribute("data-hpan", "");
  const km = rows.length ? rows[rows.length - 1][xc] || 1 : 1;
  const pick = (e) => {
    const r = host.getBoundingClientRect(), w = r.width || host.clientWidth || 1;
    const want = Math.max(0, Math.min(1, (e.clientX - r.left) / w)) * km;
    let lo = 0, hi = rows.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (rows[m][xc] < want) lo = m + 1; else hi = m; }
    onAt(lo > 0 && want - rows[lo - 1][xc] < rows[lo][xc] - want ? lo - 1 : lo);
  };
  let on = false;
  host.onpointerdown = (e) => { on = true; try { host.setPointerCapture(e.pointerId); } catch (_) {} pick(e); };
  host.onpointermove = (e) => { if (on) pick(e); };
  host.onpointerup = host.onpointercancel = () => { on = false; };
}
