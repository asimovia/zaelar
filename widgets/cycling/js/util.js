// Cycling — shared helpers of the card: the translation helper, DOM builders, number and date formats.

let _T = null;
let _lang = "en";
export function setT(ctx) {
  _T = (ctx && typeof ctx.t === "function") ? ctx.t : null;
  try { _lang = (ctx && ctx.lang) || "en"; } catch (_) { _lang = "en"; }
}
export function lang() { return _lang; }

export function tt(key, params, fb) {
  try { if (_T) { const s = _T("widgets.cycling." + key, params); if (s && s !== "widgets.cycling." + key) return s; } } catch (_) {}
  let s = fb;
  if (params) for (const k in params) s = s.split("{" + k + "}").join(String(params[k]));
  return s;
}

export function txt(tag, cls, s) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (s != null) e.textContent = s;
  return e;
}

export function btn(cls, label, onclick, title) {
  const b = txt("button", cls, label);
  b.type = "button";
  if (title) { b.title = title; b.setAttribute("aria-label", title); }
  if (onclick) b.onclick = onclick;
  return b;
}

// A destructive button that asks once in place: the first tap turns it into «Sure?», the second does it.
export function confirmBtn(cls, label, onConfirm, title) {
  const b = btn(cls, label, null, title);
  let armed = false, timer = null;
  b.onclick = (e) => {
    if (e && e.stopPropagation) e.stopPropagation();
    if (!armed) {
      armed = true; b.textContent = tt("sure", null, "Sure?"); b.classList.add("is-armed");
      timer = setTimeout(() => { armed = false; b.textContent = label; b.classList.remove("is-armed"); }, 4000);
      return;
    }
    clearTimeout(timer); onConfirm();
  };
  return b;
}

export const dash = "–";

export function fmtSec(sec) {
  const s0 = Math.max(0, Math.round(Number(sec) || 0));
  const h = Math.floor(s0 / 3600), m = Math.floor((s0 % 3600) / 60), s = s0 % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : String(m)) + ":" + String(s).padStart(2, "0");
}
export function fmtKm(km) { return (Math.round((Number(km) || 0) * 100) / 100).toFixed(2); }
export function fmtDelta(sec) {           // a segment delta: under a minute «32s», else «1:03»
  const r = Math.round(Math.abs(Number(sec) || 0));
  if (r < 60) return r + "s";
  return Math.floor(r / 60) + ":" + String(r % 60).padStart(2, "0");
}
export function avgKmh(distM, timeSec) {  // over the segment's CANONICAL distance: a better time is a better mean
  if (!distM || !timeSec) return dash;
  return ((distM / 1000) / (timeSec / 3600)).toFixed(1);
}
export function date(iso, opts) {
  try { return new Intl.DateTimeFormat(_lang, opts).format(new Date(iso)); } catch (_) { return String(iso || "").slice(0, 10); }
}
export function rideTitle(r) {
  return (r && r.name) || date(r && r.started_at, { weekday: "short", day: "numeric", month: "short" });
}

export function stat(value, label, cls) {
  const c = txt("div", "cy-stat" + (cls ? " " + cls : ""));
  c.appendChild(txt("div", "cy-lbl", label));
  c.appendChild(txt("div", "cy-stat-val", value));
  return c;
}

// A figure cell of the ride screens: a small upper-case label over a big tabular number (with an optional unit).
// A long value (a time past the hour) takes the smaller step, so it stays inside its cell on a phone.
export function fig(cls, label, value, unit, valCls = "cy-big") {
  const c = txt("div", cls);
  c.appendChild(txt("div", "cy-lbl", label));
  const long = (t) => valCls + (String(t).length > 5 ? " is-long" : "");
  const v = txt("div", long(value)), n = txt("span", null, value);
  v.appendChild(n);
  if (unit) v.appendChild(txt("span", "cy-unit", unit));
  c.appendChild(v);
  c.set = (t) => { n.textContent = t; v.className = long(t); };
  return c;
}

// The page header: «←» to where back goes (said in its label), the title (or what the caller puts there), actions.
export function topbar(backLabel, onBack, middle, ...right) {
  const bar = txt("header", "cy-topbar");
  bar.setAttribute("data-strip", "1");
  bar.appendChild(btn("cy-link", "←", onBack, backLabel));
  bar.appendChild(typeof middle === "string" ? txt("h2", "cy-h2", middle) : middle);
  for (const r of right) if (r) bar.appendChild(r);
  return bar;
}

// The header of a page about ONE thing he named (a ride, a segment): back, its title renamed in place (✎ → a field,
// Enter or ✓ saves, Escape leaves it), and its delete, asked once.
export function titleBar(nav, onBack, title, placeholder, rename, del, delLabel) {
  const wrap = txt("div", "cy-title-wrap");
  if (nav.local.editingName) {
    const inp = document.createElement("input");
    inp.className = "cy-title-input"; inp.value = title.value || ""; inp.maxLength = 60; inp.placeholder = placeholder;
    const save = async () => { nav.local.editingName = false; await rename(inp.value.trim()); nav.repaint(); };
    inp.onkeydown = (e) => { if (e.key === "Enter") save(); if (e.key === "Escape") { nav.local.editingName = false; nav.repaint(); } };
    wrap.appendChild(inp);
    wrap.appendChild(btn("cy-link cy-sm", "✓", save, tt("save_name", null, "Save")));
  } else {
    wrap.appendChild(txt("h3", "cy-title", title.shown));
    wrap.appendChild(btn("cy-link cy-sm", "✎", () => { nav.local.editingName = true; nav.repaint(); }, tt("rename", null, "Rename")));
  }
  return topbar(tt("back", null, "Back"), onBack, wrap, confirmBtn("cy-link cy-danger", "🗑", del, delLabel));
}

// A line icon (24×24, stroke = the text colour) from its shapes: ["p", d] a path, ["c", cx, cy, r, filled?] a circle.
const SVG_NS = "http://www.w3.org/2000/svg";
export function icon(shapes, width = 2) {
  const svg = document.createElementNS(SVG_NS, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": width,
    "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, String(v));
  for (const sh of shapes) {
    const e = document.createElementNS(SVG_NS, sh[0] === "p" ? "path" : "circle");
    if (sh[0] === "p") e.setAttribute("d", sh[1]);
    else { e.setAttribute("cx", sh[1]); e.setAttribute("cy", sh[2]); e.setAttribute("r", sh[3]); if (sh[4]) e.setAttribute("fill", "currentColor"); }
    svg.appendChild(e);
  }
  return svg;
}

// A light: a level (green/yellow/red/gray) said by colour AND by shape, never by colour alone.
export function light(level) {
  const shape = { green: "●", yellow: "▲", red: "■", gray: "○" }[level] || "○";
  return txt("span", "cy-light cy-light-" + (level || "gray"), shape);
}

// A small line chart (heart rate, elevation) as an SVG: [[x, y], …].
export function sparkline(points, cls) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "cy-spark " + (cls || ""));
  svg.setAttribute("viewBox", "0 0 100 30");
  svg.setAttribute("preserveAspectRatio", "none");
  if (!points || points.length < 2) return svg;
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const sx = (x) => ((x - x0) / Math.max(1e-9, x1 - x0)) * 100, sy = (y) => 28 - ((y - y0) / Math.max(1e-9, y1 - y0)) * 26;
  const pl = document.createElementNS(NS, "polyline");
  pl.setAttribute("points", points.map((p) => sx(p[0]).toFixed(2) + "," + sy(p[1]).toFixed(2)).join(" "));
  pl.setAttribute("vector-effect", "non-scaling-stroke");
  svg.appendChild(pl);
  return svg;
}
