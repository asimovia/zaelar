// Cycling — the ONE chart builder of the card: a column of a ride's series drawn as a line over distance, with a
// cursor (a vertical rule and a dot) and the value it reads. Built once; `at(i)` moves the cursor and rewrites the
// value — it never draws the line again. `scrub(host, rows, onAt)` turns a finger or a pointer sideways over `host`
// into a row index (the host is a horizontal pan zone: the phone deck does not page on it).

import { txt } from "./util.js";

const NS = "http://www.w3.org/2000/svg", W = 1000, H = 100;
const el = (tag, cls) => { const e = document.createElementNS(NS, tag); if (cls) e.setAttribute("class", cls); return e; };

// rows: the series; col: the column drawn; label: its name; fmt(v): the value as read (a dash when there is none).
export function chart(host, rows, col, { cls, label, fmt }) {
  const box = txt("div", "cy-chart " + (cls || "")), head = txt("div", "cy-chart-head");
  const val = txt("span", "cy-chart-val");
  head.appendChild(txt("span", "cy-chart-lbl", label)); head.appendChild(val);
  box.appendChild(head);
  const svg = el("svg", "cy-chart-svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("preserveAspectRatio", "none");
  const km = rows.length ? rows[rows.length - 1][0] || 1 : 1;
  const vs = rows.map((r) => r[col]).filter((v) => v != null);
  const lo = vs.length ? Math.min(...vs) : 0, hi = vs.length ? Math.max(...vs) : 1, span = hi - lo || 1;
  const x = (r) => (r[0] / km) * W, y = (v) => H - 4 - ((v - lo) / span) * (H - 8);
  const line = el("polyline", "cy-chart-line");
  line.setAttribute("points", rows.filter((r) => r[col] != null).map((r) => x(r).toFixed(1) + "," + y(r[col]).toFixed(1)).join(" "));
  const rule = el("line", "cy-chart-rule"), dot = el("circle", "cy-chart-dot");
  rule.setAttribute("y1", 0); rule.setAttribute("y2", H); dot.setAttribute("r", 3);
  svg.appendChild(line); svg.appendChild(rule); svg.appendChild(dot);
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
  return { at, empty: !vs.length };
}

// The row under a pointer: the nearest by distance to where it is across `host`.
export function scrub(host, rows, onAt) {
  host.setAttribute("data-hpan", "");
  const km = rows.length ? rows[rows.length - 1][0] || 1 : 1;
  const pick = (e) => {
    const r = host.getBoundingClientRect(), w = r.width || host.clientWidth || 1;
    const want = Math.max(0, Math.min(1, (e.clientX - r.left) / w)) * km;
    let lo = 0, hi = rows.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (rows[m][0] < want) lo = m + 1; else hi = m; }
    onAt(lo > 0 && want - rows[lo - 1][0] < rows[lo][0] - want ? lo - 1 : lo);
  };
  let on = false;
  host.onpointerdown = (e) => { on = true; try { host.setPointerCapture(e.pointerId); } catch (_) {} pick(e); };
  host.onpointermove = (e) => { if (on) pick(e); };
  host.onpointerup = host.onpointercancel = () => { on = false; };
}
