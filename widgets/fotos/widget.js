// fotos — a Google-Photos-style gallery, virtualized (V2-564).
//
// The operator's own worry: "if I start scrolling and there are a thousand photos on screen, that will eat a
// lot of memory". So this grid never mounts more <img> nodes than fit near the viewport — it computes ROWS
// (year headers and item rows) as a pure layout, then only creates/keeps DOM nodes for the rows within a
// buffer of the visible scroll range, recycling the rest. Two rules this file cannot break, same as every
// other widget: no fetch/WebSocket here (the Picker session and paging go through `ctx.action`, never a
// direct call), and every string that came from Google (a filename) is untrusted — textContent only.

import { bar as hbBar } from "/frontend/app/lib/toolbar.js";   // V2-882: the house bar
const STYLE_ID = "hb-fotos-style";

const CSS = `
.fts{display:flex;flex-direction:column;height:100%;min-height:0;font:13px/1.45 var(--sans,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif);color:var(--hb-ink,#0d1622)}
.fts-bar{padding:8px 10px;border-bottom:1px solid var(--hb-line,#eef1f6);flex:0 0 auto}
.fts-find{display:flex;align-items:center;gap:4px;background:var(--hb-bg-soft,#f5f7fb);border:1px solid var(--hb-line,#eef1f6);border-radius:8px;padding:3px 6px;flex:1 1 200px;min-width:120px}
.fts-find input{border:0;background:none;outline:none;font:inherit;color:var(--hb-ink,#0d1622);width:100%}
.fts-btn{border:1px solid var(--hb-line,#eef1f6);background:var(--hb-bg,#fff);color:var(--hb-ink,#0d1622);border-radius:8px;padding:3px 8px;cursor:pointer;font:inherit;line-height:1.6}
.fts-btn:hover{background:var(--hb-bg-soft,#f5f7fb)}
.fts-btn[disabled]{opacity:.4;cursor:default}
.fts-count{color:var(--hb-muted,#67707d);font-size:var(--fs-micro,12.75px);white-space:nowrap}
.fts-scroll{flex:1 1 auto;min-height:0;overflow:auto;position:relative}
.fts-canvas{position:relative}
.fts-year{position:absolute;left:0;right:0;font-weight:700;font-size:15px;padding:6px 10px;color:var(--hb-ink,#0d1622);background:var(--hb-bg,#fff)}
.fts-tile{position:absolute;border-radius:10px;overflow:hidden;background:var(--hb-bg-soft,#f5f7fb)}
.fts-tile img{width:100%;height:100%;object-fit:cover;display:block}
.fts-tile .ph{width:100%;height:100%;display:flex;align-items:center;justify-content:center;color:var(--hb-muted-2,#9aa4b2);font-size:20px}
.fts-note{margin:10px;padding:10px 12px;border-radius:10px;background:var(--hb-bg-soft,#f5f7fb);border:1px solid var(--hb-line,#eef1f6);color:var(--hb-muted,#67707d)}
.fts-note .hb-btn{margin-left:8px}
.fts-note.bad{border-color:var(--hb-risk,#d64545);color:var(--hb-risk,#d64545)}
.fts-cx{padding:16px;text-align:center}
.fts-cx p{margin:0 0 12px;color:var(--hb-muted,#67707d);font-size:12.5px}
`;

const TILE = 130;   // px, the TARGET tile: the real one is stretched so the columns fill the card exactly
let tile = TILE;    // the size this paint uses (recompute sets it)
const GAP = 6;
const HEADER_H = 30;

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = String(text);   // untrusted by default — never innerHTML
  return n;
}

// ── pure layout: items (already newest-first, grouped by year server-side) -> a list of ROWS ────────────
function buildRows(items, cols) {
  const rows = [];
  let y = 0;
  let curYear = null;
  let rowItems = [];
  const flushRow = () => {
    if (rowItems.length) { rows.push({ type: "items", top: y, h: tile, items: rowItems }); y += tile + GAP; rowItems = []; }
  };
  for (const it of items) {
    const yr = (it.taken_at || "").slice(0, 4) || "?";
    if (yr !== curYear) {
      flushRow();
      rows.push({ type: "header", top: y, h: HEADER_H, year: yr });
      y += HEADER_H;
      curYear = yr;
    }
    rowItems.push(it);
    if (rowItems.length === cols) flushRow();
  }
  flushRow();
  return { rows, total: y };
}

// ── i18n seam (V2-613 / V2-694): `ctx.t` for our own chrome, the literal as the FALLBACK ────────────────
// The fallback is, byte for byte, the string that used to be hardcoded here — so a widget rendered outside the
// engine (a render test, a headless DOM stub) shows exactly what it showed before, and only an engine with a
// bundle loaded shows the operator's own language.
let _T = null;
function tt(key, params, fb){
  try{
    if(_T){ const s=_T("widgets.fotos."+key, params); if(s && s!=="widgets.fotos."+key) return s; }
  }catch(_){}
  let s = fb;
  if(params) for(const k in params) s = s.split("{"+k+"}").join(String(params[k]));
  return s;
}

export function render(root, data, ctx) {
  _T = (ctx && typeof ctx.t === "function") ? ctx.t : null;
  if (!document.getElementById(STYLE_ID)) {
    const s = document.createElement("style");
    s.id = STYLE_ID;
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  const d = data || {};
  const act = async (name, payload) => {
    try { return ctx && ctx.action ? await ctx.action(name, payload || {}) : null; } catch (_) { return null; }
  };

  root.textContent = "";
  const wrap = el("div", "fts");
  root.appendChild(wrap);

  clearTimeout(root._ftsSay);                       // a paint invalidates what the previous one left armed
  if (root._ftsRO) { root._ftsRO.disconnect(); root._ftsRO = null; }
  const say = reporter(ctx, d, root);
  if (!d.connected && !d.total && !d.items?.length && !d.filter_key) {
    wrap.appendChild(connectPanel(d, act, ctx));
    say("", true);
    return;
  }

  wrap.appendChild(toolbar(d, act, ctx));
  wrap.appendChild(gallery(d, act, say, root));
}

// V2-884 — what the gallery SHOWS, said through the host's one door after every paint (with the revision it applied)
// and as HE scrolls: the filter on it ("" = none), how many photos it holds and the year at the top of what he sees.
function reporter(ctx, d, root) {
  let owed = false;                         // an applied report is owed until sent: a scroll never cancels it
  const f = d.active_filter || {}, items = d.items || [];
  const filter = d.filter_key ? [f.label, f.from && f.to ? `${f.from}..${f.to}` : f.from || f.to].filter(Boolean).join(" ") : "";
  return (year, applied) => {
    if (!ctx || typeof ctx.state !== "function") return;
    clearTimeout(root._ftsSay); owed = owed || applied;
    root._ftsSay = setTimeout(() => { try {
      Promise.resolve(ctx.state({ filter: filter.slice(0, 40), shown: Math.min(items.length, 9999),
        year: String(year || "").slice(0, 10) }, { of: d, ...(owed ? { applied: true } : {}) })).catch(() => {});
      owed = false;
    } catch (_) {} }, owed ? 0 : 300);
  };
}

// Not linked yet: the account is connected in the ⚙ Conectores section (the one door, 2026-10-04) — this
// card only says so and takes him there, on Google with Photos picked out.
function connectPanel(d, act, ctx) {
  const box = el("div", "fts-cx");
  box.appendChild(el("p", "", tt("not_connected", null, "Google Photos no está conectado todavía.")));
  const b = el("button", "hb-btn hb-btn--primary", tt("connect", null, "Conectar Google Photos"));   // the one action here
  b.onclick = () => ctx.openConnector("google-photos");
  box.appendChild(b);
  if (d.error) box.appendChild(el("p", "fts-note bad", tt("action_failed", null, "No se ha podido hacer"))).title = String(d.error);
  return box;
}

function toolbar(d, act, ctx) {
  const bar = el("div", "fts-bar"), lead = el("div", "hb-bar-lead"), aux = el("div", "hb-bar-aux"), tray = el("div", "hb-bar-tray");
  const find = el("div", "fts-find");
  const input = document.createElement("input");
  input.type = "text";
  input.placeholder = tt("search_ph", null, "fotos del año pasado, o de un viaje…");
  const f = d.active_filter || {};
  input.value = f.label || (f.from && f.to && f.from.slice(0, 4) === f.to.slice(0, 4) && f.from.endsWith("-01-01") && f.to.endsWith("-12-31") ? f.from.slice(0, 4) : "");
  find.appendChild(input);
  lead.appendChild(find);

  const searchBtn = el("button", "fts-btn", tt("search", null, "Buscar"));
  // What he types is a LABEL (a trip's name, part of a file name); a bare year is the one shape read as days, by its
  // FORMAT, never by words.
  searchBtn.onclick = () => { const q = input.value.trim(); if (!q) return;
    act("search", /^\d{4}$/.test(q) ? { from: `${q}-01-01`, to: `${q}-12-31` } : { label: q }); };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") searchBtn.click(); });
  lead.appendChild(searchBtn);

  if (d.active_filter && Object.keys(d.active_filter).length) {
    const clearBtn = el("button", "fts-btn", tt("clear_filter", null, "Quitar filtro"));
    clearBtn.onclick = () => act("clear_search", {});
    aux.appendChild(clearBtn);
  }

  const labelBtn = el("button", "fts-btn", tt("label_batch", null, "Etiquetar última tanda"));
  labelBtn.onclick = () => {
    const label = window.prompt(tt("label_prompt", null, "¿Qué nombre le pongo a la última tanda importada?"), "");
    if (label && label.trim()) act("label_batch", { label: label.trim() });
  };
  aux.appendChild(labelBtn);

  const addBtn = el("button", "fts-btn", tt("pick_more", null, "Elegir más fotos"));
  // `ctx.connect` opens Google's picker window INSIDE the click (one opened after an await is blocked in
  // silence) and watches the card for the batch landing.
  addBtn.onclick = async () => {
    if (!d.connected) return ctx.openConnector("google-photos");
    addBtn.disabled = true;
    await ctx.connect("pick", {}, {family: "fotos", onDone: () => { addBtn.disabled = false; }});
    addBtn.disabled = false;
  };
  aux.appendChild(addBtn);

  const n = d.filter_key ? (d.items || []).length : d.total || 0;
  aux.appendChild(el("span", "fts-count", tt("count", {n}, `${n} fotos`))); tray.appendChild(aux);
  bar.append(lead, tray); return hbBar(bar, { more: tt("more", null, "Más") });   // V2-882: the search leads, the rest steps aside
}

function gallery(d, act, say, root) {
  const wrap = el("div", "fts-scroll");
  const items = d.items || [];
  if (d.session_pending) {
    const note = wrap.appendChild(el("div", "fts-note", tt("waiting_picker", null, "Esperando a que termines de elegir en el selector de Google…")));
    // Asked by voice, the picker cannot open itself (a browser opens a window only inside a tap): this is HIS tap.
    if (d.picker_url && /^https:\/\//.test(d.picker_url)) {
      const a = el("a", "hb-btn hb-btn--primary hb-btn--sm", tt("open_picker", null, "Abrir el selector"));
      a.href = d.picker_url; a.target = "_blank"; a.rel = "noopener noreferrer";
      note.appendChild(a);
    }
  }
  if (!items.length) {
    const none = d.filter_key ? tt("no_match", null, "Ninguna foto importada encaja con este filtro.")
      : tt("empty", null, "Todavía no hay fotos importadas.");
    wrap.appendChild(el("div", "fts-note", d.session_pending ? "" : none));
    say("", true);
    return wrap;
  }

  const canvas = el("div", "fts-canvas");
  wrap.appendChild(canvas);

  // Column count depends on the card's actual width; recomputed on resize.
  let cols = 4;
  let layout = { rows: [], total: 0 };
  const mounted = new Map();   // row index -> DOM node, so we recycle rather than rebuild every scroll tick

  const recompute = () => {
    const w = wrap.clientWidth || 600;
    // The NEAREST column count to the target, tiles stretched to fill: flooring it left a third of a phone empty
    // (two 130px columns in 350px, V2-813); on a desktop card the density barely moves.
    cols = Math.max(2, Math.round((w + GAP) / (TILE + GAP)));
    tile = Math.floor((w - GAP * (cols - 1)) / cols);
    layout = buildRows(items, cols);
    canvas.style.height = layout.total + "px";
    for (const node of mounted.values()) node.remove();
    mounted.clear();
    paint();
  };

  const paint = () => {
    if (!wrap.isConnected) return;          // a gallery the next paint replaced reads and says nothing
    const viewTop = wrap.scrollTop;
    const viewH = wrap.clientHeight || 400;
    const buffer = viewH;   // one screen of buffer above/below, so scrolling doesn't pop tiles in visibly
    const lo = viewTop - buffer;
    const hi = viewTop + viewH + buffer;
    const keep = new Set();
    layout.rows.forEach((row, i) => {
      if (row.top + row.h < lo || row.top > hi) return;
      keep.add(i);
      if (mounted.has(i)) return;
      const node = row.type === "header" ? paintHeader(row) : paintRow(row, cols);
      mounted.set(i, node);
      canvas.appendChild(node);
    });
    for (const [i, node] of mounted) {
      if (!keep.has(i)) { node.remove(); mounted.delete(i); }
    }
    // Bottom sentinel: real infinite scroll, not a silent truncation.
    if (d.has_more && viewTop + viewH >= layout.total - viewH) act("more", {});
    const top = layout.rows.filter((r) => r.type === "header" && r.top <= viewTop + 8).pop() || layout.rows[0];
    say(top && top.year !== "?" ? top.year : "", !said); said = true;
  };
  let said = false;

  wrap.addEventListener("scroll", () => requestAnimationFrame(paint));
  const ro = root._ftsRO = new ResizeObserver(() => recompute());
  ro.observe(wrap);
  recompute();
  // Said once it is mounted, whatever its size: a gallery minimised or in a hidden tab never resizes, and it said
  // nothing (plan estado-UI V4). Its paint reads the data it just applied.
  queueMicrotask(() => { if (!said) paint(); });
  return wrap;
}

function paintHeader(row) {
  const h = el("div", "fts-year", row.year === "?" ? tt("no_date", null, "Sin fecha") : row.year);
  h.style.top = row.top + "px";
  return h;
}

function paintRow(row, cols) {
  const frag = document.createDocumentFragment();
  const holder = el("div");
  holder.style.position = "absolute";
  holder.style.top = row.top + "px";
  holder.style.left = "0";
  holder.style.right = "0";
  holder.style.height = tile + "px";
  row.items.forEach((it, idx) => {
    const t = el("div", "fts-tile");
    t.style.left = (idx * (tile + GAP)) + "px";
    t.style.top = "0";
    t.style.width = tile + "px";
    t.style.height = tile + "px";
    t.title = it.filename || "";
    if (it.thumb) {
      const img = document.createElement("img");
      img.loading = "lazy";
      img.src = it.thumb;
      img.alt = it.filename || "";
      t.appendChild(img);
    } else {
      t.appendChild(el("div", "ph", "🖼"));
    }
    holder.appendChild(t);
  });
  frag.appendChild(holder);
  return holder;
}
