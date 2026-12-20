"""V2-961 §12.7 (L0) — the live ride fits the phone: it does not scroll, its controls are a row of the card's frame.

On the first real ride the controls were sticky over a scroller: they covered the heart-rate card, and a label
wrapped inside its button. Measured here in the phone shell's own geometry — its real stylesheets (`styles.css`, the
deck's), the host's top bar over the card and its dock under it — at 375×667 and 393×852, in Spanish and English,
on each live page (data · map · ghost) with a strap sending, a bike chosen and a segment entered:

- the body's content height is ≤ its box (nothing to scroll);
- no control's box intersects any card's box;
- every button's text fits its box, on one line;
- every card's bottom is inside its page (the page clips: a card cut by the edge is hidden as surely as one under a
  control); the countdown and the end question fit the same box.

On a wide card (from 1024 px the frame is the strip's rail beside the body) the state line and the controls are
still rows of the column that holds the body: under the page, as wide as it (#706 R4).
"""
from __future__ import annotations

import json
import mimetypes
import os
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

from tests.browser.unit.cycling.test_the_card_draws_inside_its_frame import filled_view  # noqa: E402
from widgets.check.paint import _HEAD, deck_css, file_for  # noqa: E402

_ENGINE = Path(__file__).resolve().parents[4]
SIZES = [(375, 667), (393, 852)]
LANGS = ["es", "en"]
PAGES = ["data", "map", "ghost"]

# The phone shell as it stands around a card: the deck's top bar (home · ‹ · title · › · ×), the card's scroller, the dock.
_SHELL = _HEAD + """<link rel="stylesheet" href="/f/mobile/app/styles.css">
<style>html,body{margin:0;padding:0;background:var(--hb-bg,#fff);color:var(--hb-ink,#0d1622);
  font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial}</style>
<style id="deck-css">%s</style>
<div class="zm-deck"><div class="zm-card live"><div class="zm-head"><button class="zm-hb">⌂</button><button class="zm-hb zm-nav">‹</button>
<button class="zm-ttl"><span class="zm-title">Cycling</span></button><button class="zm-hb zm-nav">›</button><button class="zm-hb">×</button></div>
<div class="zm-scroll"><div id="host"></div></div></div></div>
<nav class="zm-dock"></nav>
"""

_RENDER = """async ([d, words, lang]) => {
  const mod = await import('/widgets/cycling/widget.js');
  const dev = { details: async () => ({ sensors: {} }), activity: async () => ({ error: 'no_sensors' }) };
  await mod.render(document.getElementById('host'), d, { device: async () => dev, lang, top() {}, close() {},
    state: async () => ({}), action: async (name, payload) => { (window.calls ||= []).push([name, payload]); return { ok: true }; }, t: (k, p) => { let s = words[k] ?? k;
      for (const x in (p || {})) s = s.split('{' + x + '}').join(String(p[x])); return s; }, running: true });
}"""

_MEASURE = """() => {
  const host = document.getElementById('host'), body = host.querySelector('.cy-body');
  const seen = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const ctrls = [...host.querySelectorAll('.cy-actions button')].filter(seen);
  const page = [...host.querySelectorAll('.cy-lpage')].find((p) => !p.hidden);
  const cards = page ? [...page.children].filter(seen) : [];
  const hit = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
  const overlaps = [];
  for (const c of ctrls) for (const k of cards) if (hit(c.getBoundingClientRect(), k.getBoundingClientRect())) overlaps.push(c.className + ' × ' + k.className);
  const unfit = [...host.querySelectorAll('button, select')].filter(seen).filter((b) => {
    const o = b.getBoundingClientRect(), w = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {                 // each run of text: one line, inside the button
      if (!n.textContent.trim()) continue;
      const r = document.createRange(); r.selectNodeContents(n);
      const rects = [...r.getClientRects()].filter((x) => x.width > 0);
      if (new Set(rects.map((x) => Math.round(x.top))).size > 1) return true;
      if (rects.some((x) => x.left < o.left - 0.5 || x.right > o.right + 0.5)) return true;
    }
    return b.scrollWidth > b.clientWidth + 1;
  }).map((b) => b.textContent.trim());
  const pb = page && page.getBoundingClientRect();
  const cut = cards.filter((k) => k.getBoundingClientRect().bottom > pb.bottom + 0.5).map((k) => k.className);
  const ov = host.querySelector('.cy-overlay'), bb = body.getBoundingClientRect();
  const ovOut = ov && !ov.hidden ? [...ov.querySelectorAll('*')].filter(seen)
    .filter((e) => { const r = e.getBoundingClientRect(); return r.bottom > bb.bottom + 0.5 || r.top < bb.top - 0.5; })
    .map((e) => e.className || e.tagName) : [];
  const a = host.querySelector('.cy-actions').getBoundingClientRect();
  return { scroll: body.scrollHeight - body.clientHeight, overlaps, unfit, controls: ctrls.length, cards: cards.length,
           page: page && page.className, cut, ovOut, under: a.top >= bb.bottom - 0.5, wide: Math.abs(a.width - bb.width) <= 1 };
}"""


def _words(lang: str) -> dict:
    return json.loads((_ENGINE / "i18n" / "genesis" / lang / "ui.json").read_text(encoding="utf-8"))


def _riding(cyc) -> dict:
    """A ride in flight with a strap sending, a bike chosen and a segment entered, on a filled store."""
    from widgets.cycling import bikes as BK
    view = filled_view(cyc)
    BK.a_add_bike("add_bike", {"name": "Roadie", "kind": "pedal"})
    view["bikes"] = cyc.view_data()["bikes"]
    import time
    now = time.time() * 1000
    view.update(status="running", ui={"view": "recording", "n": 900})
    view["current"] = {
        "id": 9, "owner": None, "countdown_until_ms": now - 60_000, "started_ms": now - 1_800_000, "paused": False,
        "elapsed_s": 1740, "distance_km": 12.34, "speed_kmh": 27.4, "avg_speed_kmh": 25.5, "max_speed_kmh": 41.2,
        "altitude_m": 212, "heart_rate": 151, "has_heart_rate": True, "zone": {"min": 130, "max": 150},
        "zone_status": "above", "has_location": True, "fix_age_s": 1, "idle_s": 1, "last_sample_ms": now - 1000,
        "auto_paused": False, "lap": {"n": 2, "elapsed_s": 312}, "stale_after_s": 15,
        "route": [[41.40, 2.10], [41.41, 2.11]], "last": [41.41, 2.11], "events": [], "bike_id": view["bikes"][0]["id"],
        "ghost": {"inside": [{"n": 1, "id": 1, "name": "Hill climb number 1", "distance_m": 1900, "entered_ms": now - 60_000, "dist_accum": 700}],
                  "nearby": [], "selected": 1, "approach": None,
                  "active": {"id": 1, "name": "Hill climb number 1", "distance_m": 1900, "entered_ms": now - 60_000, "dist_accum": 700},
                  "attempts": [{"id": 5, "time_sec": 300, "is_pr": True, "session_name": "Morning loop 1", "kind": "pedal"}]}}
    return view


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        yield b
        b.close()


def _page(browser, w, h):
    ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True)
    page = ctx.new_page()

    def route(r):
        path = r.request.url.split("://", 1)[1].split("/", 1)[1].split("?")[0]
        if path in ("page", ""):
            return r.fulfill(status=200, body=_SHELL % deck_css(), headers={"content-type": "text/html"})
        fp = file_for(path, os.path.join(str(_ENGINE), "widgets", "cycling"), "cycling")
        if not fp or not os.path.isfile(fp):
            return r.fulfill(status=404, body="")
        with open(fp, "rb") as fh:
            r.fulfill(status=200, body=fh.read(), headers={"content-type": mimetypes.guess_type(fp)[0] or "text/plain"})

    page.route("**/*", route)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://widgets.test/page", wait_until="load")
    return ctx, page, errors


@pytest.mark.parametrize("w, h", SIZES)
@pytest.mark.parametrize("lang", LANGS)
def test_every_live_page_fits_with_its_controls_outside_the_scroller(cyc, browser, w, h, lang):
    view, words = _riding(cyc), _words(lang)
    ctx, page, errors = _page(browser, w, h)
    try:
        for part in PAGES:
            view = {**view, "ui": {"view": "recording", "n": view["ui"]["n"] + 1, "part": part}}
            page.evaluate(_RENDER, [view, words, lang])
            page.wait_for_timeout(120)
            m = page.evaluate(_MEASURE)
            assert m["controls"] == 3 and m["cards"] and part in m["page"], (part, m)
            assert m["scroll"] <= 1, (w, h, lang, part, m)                       # the live ride does not scroll
            assert not m["overlaps"], (w, h, lang, part, m)                      # no control over a card
            assert not m["unfit"], (w, h, lang, part, m)                         # every label fits its button
            tabs = page.evaluate("() => [...document.querySelectorAll('#host .cy-pages [role=tab]')].map((b) => b.getAttribute('aria-label'))")
            assert tabs == [words[f"widgets.cycling.name_{k}"] for k in ("data", "map", "ghost")], tabs          # 3 pages
            home = page.evaluate("() => { const b = document.querySelector('#host .cy-pages .cy-page-home'); return [b.getAttribute('role'), b.getAttribute('aria-label')]; }")
            assert home == [None, words["widgets.cycling.name_menu"]], home      # Home: a button that leaves, not a tab
            assert not m["cut"], (w, h, lang, part, m)                           # no card cut by the page's edge
            assert page.evaluate("() => !document.querySelector('#host .cy-actions').closest('[data-hb-scroller]')"), part
        assert not errors, errors
    finally:
        ctx.close()


def _over(page, view, words, lang, key):
    """The countdown (a ride whose countdown has not ended) or the end question (the state Stop sets)."""
    if key == "countdown":
        import time
        view = {**view, "current": {**view["current"], "countdown_until_ms": time.time() * 1000 + 4000}}
    view = {**view, "ui": {"view": "recording", "n": view["ui"]["n"] + 1, "part": "data"}}
    page.evaluate("async (k) => { const R = await import('/widgets/cycling/js/ride.js'); R.S.endPrompt = k; }",
                  None if key == "countdown" else key)
    page.evaluate(_RENDER, [view, words, lang])
    page.wait_for_timeout(120)
    return page.evaluate(_MEASURE)


@pytest.mark.parametrize("w, h", SIZES)
@pytest.mark.parametrize("lang", LANGS)
def test_the_countdown_and_the_end_question_fit_the_same_box(cyc, browser, w, h, lang):
    view, words = _riding(cyc), _words(lang)
    ctx, page, errors = _page(browser, w, h)
    try:
        for key in ("countdown", "main", "confirm"):
            m = _over(page, view, words, lang, key)
            assert m["scroll"] <= 1 and not m["ovOut"] and not m["unfit"], (w, h, lang, key, m)
        assert not errors, errors
    finally:
        ctx.close()


@pytest.mark.parametrize("lang", LANGS)
def test_on_a_wide_card_the_state_line_and_the_controls_stay_rows_under_the_page(cyc, browser, lang):
    view, words = _riding(cyc), _words(lang)
    view["current"] = {**view["current"], "owner": "another-screen"}        # a desktop viewer: the state line is up
    ctx, page, errors = _page(browser, 1280, 800)
    try:
        for part in PAGES:
            view = {**view, "ui": {"view": "recording", "n": view["ui"]["n"] + 1, "part": part}}
            page.evaluate(_RENDER, [view, words, lang])
            page.wait_for_timeout(120)
            m = page.evaluate(_MEASURE)
            assert m["under"] and m["wide"], (part, m)              # under the page, as wide as it — not a column
            assert m["scroll"] <= 1 and not m["overlaps"] and not m["unfit"] and not m["cut"], (part, m)
            st = page.evaluate("""() => { const s = [...document.querySelectorAll('#host .cy-state, #host .cy-segbar')]
                .find((e) => !e.hidden && getComputedStyle(e).display !== 'none').getBoundingClientRect(),
              b = document.querySelector('#host .cy-body').getBoundingClientRect();
              return { above: s.bottom <= b.top + 0.5, wide: Math.abs(s.width - b.width) <= 1, h: s.height }; }""")
            assert st["above"] and st["wide"] and st["h"] > 0, (part, st)
        assert not errors, errors
    finally:
        ctx.close()


@pytest.mark.parametrize("lang, looking", [("es", "Buscando Polar H10"), ("en", "Looking for Polar H10")])
def test_the_heart_card_follows_the_strap_chosen_or_the_bpm_arriving(cyc, browser, lang, looking):
    """V2-961 L0c (amends §12.6 and #706 item 4): the heart card follows «a strap is chosen on the recording phone»
    (the phone app's `saved_strap`, carried by the claim) OR «bpm is arriving», never bpm alone — on the first real ride
    the band never connected and the card said «no strap» for four different states. Chosen and silent: the card stays
    and says it is looking for it; none chosen: no card, no heart cell; bpm arriving: the number."""
    view, words = _riding(cyc), _words(lang)
    ctx, page, errors = _page(browser, 393, 852)
    read = """() => { const c = document.querySelector('#host .cy-hrz');
      return { shown: !c.hidden, num: c.querySelector('.cy-hr-num').textContent, unit: c.querySelector('.cy-hr-unit').textContent }; }"""
    try:
        for cur, want in (
            ({"heart_rate": 151, "has_heart_rate": True, "strap": {"name": "Polar H10"}}, {"shown": True, "num": "151"}),
            ({"heart_rate": None, "has_heart_rate": False, "strap": {"name": "Polar H10"}}, {"shown": True, "unit": looking}),
            ({"heart_rate": None, "has_heart_rate": False, "strap": None}, {"shown": False}),
        ):
            view = {**view, "ui": {"view": "recording", "n": view["ui"]["n"] + 1, "part": "data"},
                    "current": {**view["current"], **cur}}
            page.evaluate(_RENDER, [view, words, lang])
            page.wait_for_timeout(80)
            got = page.evaluate(read)
            assert {k: got[k] for k in want} == want, (cur, got)
        assert not errors, errors
    finally:
        ctx.close()


@pytest.mark.parametrize("button,action", [("pause", "pause"), ("lap", "lap"), ("end", "stop")])
@pytest.mark.parametrize("gesture", ["replace", "refresh", "click"])
def test_activation_stays_with_the_displayed_recording(cyc, browser, button, action, gesture):
    view, words = _riding(cyc), _words("en")
    ctx, page, errors = _page(browser, 1024, 800)
    try:
        page.evaluate(_RENDER, [view, words, "en"])
        key = page.locator(".cy-actions .cy-" + button)
        page.evaluate("window.calls = []")
        if gesture == "click":
            key.evaluate("el => el.click()")  # Activation without a pointer or a preceding key event.
        else:
            key.focus()
            page.keyboard.down("Space")
            if gesture == "replace":
                view["current"]["id"] += 1
            page.evaluate(_RENDER, [view, words, "en"])
            page.keyboard.up("Space")
            if gesture == "replace":
                assert page.evaluate("window.calls") == []
                key.press("Space")
        assert page.evaluate("window.calls") == [[action, {"recording": view["current"]["id"]}]]
        assert not errors, errors
    finally:
        ctx.close()
