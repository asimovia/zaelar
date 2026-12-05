"""widgets/check/paint_js.py — what the paint level asks the PAGE: the two measurements, as the scripts they are.

`MEASURE` is the box (does anything push the card sideways, escape it, or come out too small to tap);
`AUDIT` is the words (each text's size and its contrast against the ground it is really drawn on).
One copy: the browser suites that measure the shipped catalog import these.
"""

MIN_TAP = 40           # the shell's own rule is 44; 40 leaves room for a border-box rounding, not for a design
MIN_INPUT_FONT = 16    # below this iOS zooms on focus
SIZE_FLOOR = 12.0      # no text under this, in real px
CONTRAST_BODY = 4.5    # WCAG AA; large text (>=24px, or >=18.66px at weight 700) needs 3

MEASURE = """(root) => {
  const scroll = root.parentElement;
  const vw = window.innerWidth;
  const over = Math.max(0, scroll.scrollWidth - scroll.clientWidth);
  // WHO sticks out, and whether it is inside a box that scrolls on its own (which is legitimate: a wide table
  // in an overflow-x:auto wrapper is the correct answer, a wide table that pushes the page is not).
  const escapees = [];
  for (const el of root.querySelectorAll('*')) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    if (r.right <= vw + 1 && r.left >= -1) continue;
    let scrollable = false;
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      const ox = getComputedStyle(p).overflowX;
      if ((ox === 'auto' || ox === 'scroll') && p.clientWidth <= vw + 1) { scrollable = true; break; }
    }
    if (scrollable) continue;
    escapees.push({ tag: el.tagName.toLowerCase(), cls: String(el.className || '').slice(0, 40),
                    left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width) });
  }
  const small = [];
  for (const el of root.querySelectorAll('button, a[href], input, select, textarea, [role=button], [onclick]')) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;          // hidden controls are not tap targets
    if (Math.min(r.width, r.height) < %(MIN_TAP)d)
      small.push({ tag: el.tagName.toLowerCase(), cls: String(el.className || '').slice(0, 30),
                   w: Math.round(r.width), h: Math.round(r.height) });
  }
  const tinyInputs = [];
  for (const el of root.querySelectorAll('input, textarea, select')) {
    const fs = parseFloat(getComputedStyle(el).fontSize) || 0;
    if (fs && fs < %(MIN_INPUT_FONT)d)
      tinyInputs.push({ tag: el.tagName.toLowerCase(), cls: String(el.className || '').slice(0, 30), fs });
  }
  return { over, escapees: escapees.slice(0, 6), nEscapees: escapees.length,
           small: small.slice(0, 6), nSmall: small.length, tinyInputs: tinyInputs.slice(0, 4),
           painted: root.getBoundingClientRect().height > 0, html: root.innerHTML.length };
}"""

AUDIT = r"""(root) => {
  root = root || document;
  const px = v => parseFloat(v) || 0;
  // A color-mix() resolves to `color(srgb 0.54 0.44 0.89 / .5)` — components 0..1, NOT 0..255. Reading it
  // with the rgb() parser turns a lilac into near-black and invents a failure that is not there.
  const parse = c => {
    c = (c || '').trim(); if (!c || c === 'transparent') return null;
    const m = c.match(/-?[\d.]+(?:e-?\d+)?%?/g); if (!m) return null;
    const num = (v, scale) => v.endsWith('%') ? parseFloat(v) / 100 * scale : parseFloat(v);
    if (/^color\(/.test(c)) {
      if (!/^color\(\s*srgb/.test(c)) return null;       // another space would need a real conversion
      return {r: num(m[0],1)*255, g: num(m[1],1)*255, b: num(m[2],1)*255,
              a: m.length > 3 ? num(m[3],1) : 1};
    }
    return {r: num(m[0],255), g: num(m[1],255), b: num(m[2],255), a: m.length > 3 ? num(m[3],1) : 1};
  };
  const over = (fg, bg) => ({r: fg.r*fg.a + bg.r*(1-fg.a), g: fg.g*fg.a + bg.g*(1-fg.a),
                             b: fg.b*fg.a + bg.b*(1-fg.a), a: 1});
  const lin = c => { c /= 255; return c <= .04045 ? c/12.92 : Math.pow((c+.055)/1.055, 2.4); };
  const lum = c => .2126*lin(c.r) + .7152*lin(c.g) + .0722*lin(c.b);
  const ratio = (a, b) => { const la = lum(a), lb = lum(b);
    return (Math.max(la,lb) + .05) / (Math.min(la,lb) + .05); };
  // the ground a glyph is really drawn on: every translucent layer up to the page, composited bottom-up
  const ground = el => {
    const stack = []; let n = el;
    while (n && n.nodeType === 1) { const c = parse(getComputedStyle(n).backgroundColor);
      if (c && c.a > 0) { stack.push(c); if (c.a === 1) break; } n = n.parentElement; }
    let base = {r:0, g:0, b:0, a:1};
    for (let i = stack.length - 1; i >= 0; i--) base = over(stack[i], base);
    return base;
  };
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const name = el => (el.className && typeof el.className === 'string'
      ? '.' + el.className.split(/\s+/).filter(Boolean).slice(0,2).join('.') : el.tagName);
  const out = [], seen = new Set();
  root.querySelectorAll('*').forEach(el => {
    // only elements with their OWN text, so a wrapper is never reported for its children's words
    let own = ''; for (const n of el.childNodes) if (n.nodeType === 3) own += n.textContent;
    own = own.trim(); if (own.length < 2 || !vis(el)) return;
    let p = el, chain = 1;
    while (p && p.nodeType === 1) { chain *= px(getComputedStyle(p).opacity) || 1; p = p.parentElement; }
    if (chain < .05) return;                              // deliberately hidden, not deliberately faint
    const s = getComputedStyle(el);
    let fg = parse(s.color); if (!fg) return;
    const bg = ground(el);
    fg = over({...fg, a: fg.a * chain}, bg);               // an ancestor's opacity dims the INK, not the rule
    const size = px(s.fontSize), weight = +s.fontWeight || 400;
    const large = size >= 24 || (size >= 18.66 && weight >= 700);
    const key = name(el) + '|' + Math.round(size) + '|' + own.slice(0, 12);
    if (seen.has(key)) return; seen.add(key);
    const classes = (el.className && typeof el.className === 'string')
        ? el.className.split(/\s+/).filter(Boolean) : [];
    out.push({what: name(el) + ' « ' + own.replace(/\s+/g,' ').slice(0,30) + ' »', classes,
              size: +size.toFixed(1), weight, ratio: +ratio(fg, bg).toFixed(2),
              floor: large ? 3 : 4.5,
              fg: `rgb(${fg.r|0},${fg.g|0},${fg.b|0})`, bg: `rgb(${bg.r|0},${bg.g|0},${bg.b|0})`});
  });
  return out;
}"""
