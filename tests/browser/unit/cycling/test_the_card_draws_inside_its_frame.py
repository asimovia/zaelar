"""V2-961 P0 — the cycling home, mounted inside the phone deck's REAL stylesheets with a FILLED store.

The phone showed zone, Start, bike and readiness and nothing under them. The class: the widget's ROOT is the host's
box (`.zm-scroll > *`, which gets a definite height), and a root that is a column flex container holding a control
as a DIRECT child is matched by the shell's touch-floor rule (`:has(> button)` → `flex-wrap:wrap`): what does not fit
goes to a second column the scroller clips. The rule that holds now: the root holds no control of its own — a strip
(`role="tablist"`, outside the scroller) and a body (`data-hb-scroller`) — and every screen draws inside the body.

Measured here, not read from the CSS: with eight made-up rides and three segments (from the widget's own
`view_data()` on a temp store), every row of rides and segments and the home's last element sit inside the card's
width, and the body is the box that scrolls.
"""
from __future__ import annotations

import mimetypes
import os

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

from widgets.check.paint import _CARD_PAGE, _PHONE_PAGE, deck_css, file_for  # noqa: E402

W, H = 393, 852
_ENGINE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))


def filled_view(cyc) -> dict:
    """Eight made-up rides and three segments, written in the store's own format and read back by `view_data()`."""
    db = cyc._load()
    db["sessions"] = [{"id": i, "status": "done", "name": f"Morning loop {i}", "locality": "Riverside",
                       "started_at": f"2026-11-{10 + i:02d}T08:00:00.000Z", "ended_at": f"2026-11-{10 + i:02d}T09:10:00.000Z",
                       "duration_sec": 4200, "distance_km": 30.5 + i, "avg_speed_kmh": 26.1, "max_speed_kmh": 48.2,
                       "avg_hr": 131, "max_hr": 164, "elevation_gain_m": 320, "weather_temp_c": 14,
                       "start_lat": None, "start_lng": None, "bike_id": None} for i in range(1, 9)]
    db["segments"] = [{"id": n, "name": f"Hill climb number {n}", "distance_m": 1800 + n * 100, "pr_time_sec": 300 + n,
                       "pr_session_id": 1, "attempts": n, "start_lat": 41.4, "start_lng": 2.1, "end_lat": 41.41,
                       "end_lng": 2.11, "created_at": "2026-11-01T08:00:00.000Z"} for n in range(1, 4)]
    db["next_id"].update(session=9, segment=4, attempt=1)
    cyc._save(db)
    return cyc.view_data()


_MOUNT = """async (data) => {
  const host = document.getElementById('host');
  const dev = { details: async () => ({ sensors: {} }), location: async () => ({ error: 'unavailable' }) };
  const ctx = { action: async () => ({ ok: true }), device: async () => dev, state: async () => ({}), t: null, lang: 'en',
    close() {}, top() {}, running: true };
  const mod = await import('/widgets/cycling/widget.js');
  await mod.render(host, data, ctx);
}"""

_MEASURE = """() => {
  const card = document.querySelector('.zm-scroll').getBoundingClientRect();
  const root = document.getElementById('host');
  const body = root.querySelector('[data-hb-scroller]');
  const out = (e) => { const r = e.getBoundingClientRect();
    return !!(r.width || r.height) && (r.right > card.right + 1 || r.left < card.left - 1); };
  const rows = [...root.querySelectorAll('.cy-hrow, .cy-segcard')];
  let last = body || root; while (last.lastElementChild) last = last.lastElementChild;
  return { rows: rows.length, rowsOut: rows.filter(out).length, lastOut: out(last), lastCls: String(last.className),
    hasBody: !!body, bodyScrolls: !!body && body.scrollHeight > body.clientHeight,
    cardScrolls: document.querySelector('.zm-scroll').scrollHeight > document.querySelector('.zm-scroll').clientHeight + 1,
    rootControls: [...root.children].filter((c) => c.matches('button, a[href], input, select')).length };
}"""


@pytest.fixture()
def phone_page():
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(viewport={"width": W, "height": H}, has_touch=True, is_mobile=True)
        page = ctx.new_page()

        def route(r):
            path = r.request.url.split("://", 1)[1].split("/", 1)[1].split("?")[0]
            if path in ("page", ""):
                return r.fulfill(status=200, body=_PHONE_PAGE % deck_css(), headers={"content-type": "text/html"})
            fp = file_for(path, os.path.join(_ENGINE, "widgets", "cycling"), "cycling")
            if not fp or not os.path.isfile(fp):
                return r.fulfill(status=404, body="")
            with open(fp, "rb") as fh:
                r.fulfill(status=200, body=fh.read(), headers={"content-type": mimetypes.guess_type(fp)[0] or "text/plain"})

        page.route("**/*", route)
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("http://widgets.test/page", wait_until="load")
        page._errors = errors
        yield page
        b.close()


def test_the_filled_home_shows_its_rides_segments_and_strap_inside_the_phone_card(cyc, phone_page):
    view = filled_view(cyc)
    assert len(view["rides"]) == 8 and len(view["segments"]) == 3
    phone_page.evaluate(_MOUNT, view)
    phone_page.wait_for_timeout(150)
    m = phone_page.evaluate(_MEASURE)
    assert not phone_page._errors, phone_page._errors
    assert m["rows"] == 6 + 3, m                       # six rides on the home, every segment
    assert m["rowsOut"] == 0 and not m["lastOut"], m    # nothing went to a clipped second column
    assert m["rootControls"] == 0, m                    # the root holds no control of its own
    assert m["hasBody"] and m["bodyScrolls"] and not m["cardScrolls"], m   # the declared scroller is the one that scrolls


# ── Every screen is reached by `show` and by taps; back is a stack; a recorded ride still goes start → save ─────────

_HARNESS = """async (base) => {
  const host = document.getElementById('host');
  window.__calls = []; window.__states = [];
  const ride = { ok: true, ride: { id: 3, name: 'Morning loop 3', started_at: '2026-11-13T08:00:00Z', distance_km: 20,
      duration_sec: 3600 }, route: [[41.4, 2.1, 10], [41.41, 2.1, 12], [41.42, 2.1, 14]], hr: [], elevation: [], stats: null,
    splits: [], attempts: [], gaps: [], trackpoint_count: 3 };
  const seg = { ok: true, segment: { id: 2, name: 'Hill climb number 2', distance_m: 2000, pr_time_sec: 302,
      start_lat: 41.4, start_lng: 2.1, end_lat: 41.41, end_lng: 2.11 }, polyline: [], attempts: [] };
  const dev = { details: async () => ({ sensors: {} }), location: async () => ({ error: 'unavailable' }) };
  const ctx = { device: async () => dev, t: null, lang: 'en', close() {}, top() {}, running: true,
    state: async (p) => { window.__states.push(p); return {}; },
    action: async (name, p) => { window.__calls.push(name);
      return name === 'ride_detail' ? ride : name === 'segment_detail' ? seg : { ok: true }; } };
  const mod = await import('/widgets/cycling/widget.js');
  let n = 100;
  window.__base = base;
  window.__show = async (ui) => { await mod.render(host, { ...base, ui: { ...ui, n: ++n } }, ctx); };
  window.__data = async (d) => { await mod.render(host, d, ctx); };
  await mod.render(host, base, ctx);
}"""

_SEEN = """() => { const root = document.getElementById('host');
  const on = root.querySelector('.cy-tab.is-on .cy-tab-lbl');
  const strip = root.querySelector('.cy-nav');
  return { screen: (window.__states.at(-1) || {}).screen, tab: on ? on.textContent : '', strip: !strip.hidden,
    rootControls: [...root.querySelectorAll(':scope > *, :scope > .cy-frame > *')]
      .filter((c) => c.matches('button, a[href], input, select')).length }; }"""


def _seen(page):
    page.wait_for_timeout(60)
    return page.evaluate(_SEEN)


def _tap(page, selector, text=None):
    loc = page.locator(f"#host {selector}")
    if text:
        loc = loc.filter(has_text=text)
    loc.first.click()


def test_every_screen_is_reached_by_show_and_by_taps(cyc, phone_page):
    view = filled_view(cyc)
    page = phone_page
    page.evaluate(_HARNESS, view)
    tabs = {"menu": "Ride", "history": "Rides", "ride": "Rides", "editor": "Rides", "segments": "Ride",
            "segment": "Ride", "bikes": "Bikes"}
    for v, tab in tabs.items():                          # by `show`: the triple the store keeps in `ui`
        page.evaluate("(ui) => window.__show(ui)", {"view": v, "ride": 3, "segment": 2})
        s = _seen(page)
        assert (s["screen"], s["tab"], s["strip"], s["rootControls"]) == (v, tab, True, 0), (v, s)
    assert not page._errors, page._errors

    page.evaluate("() => window.__show({view: 'menu'})")
    _tap(page, ".cy-tab", "Rides")                       # by taps, through the strip and the screens
    assert _seen(page)["screen"] == "history"
    _tap(page, ".cy-hist .cy-rowbtn")
    assert _seen(page)["screen"] == "ride"
    _tap(page, ".cy-btn2", "Create a segment")
    assert _seen(page)["screen"] == "editor"
    _tap(page, ".cy-topbar .cy-link")                    # back is a stack: the ride, then the list he came from
    assert _seen(page)["screen"] == "ride"
    _tap(page, ".cy-topbar .cy-link")
    assert _seen(page)["screen"] == "history"
    _tap(page, ".cy-tab", "Ride")
    assert _seen(page)["screen"] == "menu"
    _tap(page, ".cy-segcard")
    assert _seen(page)["screen"] == "segment"
    _tap(page, ".cy-topbar .cy-link")
    assert _seen(page)["screen"] == "menu"
    _tap(page, ".cy-col-head .cy-link", "Create")
    assert _seen(page)["screen"] == "segments"
    _tap(page, ".cy-tab-gear")
    assert (_seen(page)["screen"], _seen(page)["tab"]) == ("bikes", "Bikes")
    # leaving a thing that no longer exists REPLACES its address: delete the ride on its page, Back is the home
    _tap(page, ".cy-tab", "Ride")
    _tap(page, ".cy-hrow .cy-rowbtn")
    assert _seen(page)["screen"] == "ride"
    _tap(page, ".cy-topbar .cy-danger")
    _tap(page, ".cy-topbar .cy-danger")                  # «Sure?», then it goes
    assert _seen(page)["screen"] == "history"
    _tap(page, ".cy-topbar .cy-link")
    assert _seen(page)["screen"] == "menu"
    assert not page._errors, page._errors


def test_the_strip_speaks_the_language_it_is_switched_to(cyc, phone_page):
    page = phone_page
    page.evaluate(_HARNESS, filled_view(cyc))
    page.evaluate("""() => window.__data({ ...window.__base, ui: { view: 'menu', n: 1 } })""")
    page.evaluate("""async () => { const mod = await import('/widgets/cycling/widget.js');
      const words = { 'widgets.cycling.tab_ride': 'Rodar', 'widgets.cycling.rides': 'Rutas', 'widgets.cycling.bikes': 'Bicis' };
      await mod.render(document.getElementById('host'), { ...window.__base, ui: { view: 'menu', n: 1 } },
        { device: async () => ({ details: async () => ({ sensors: {} }) }), lang: 'es', top() {}, state: async () => ({}),
          action: async () => ({ ok: true }), t: (k) => words[k] || k }); }""")
    labels = page.evaluate("() => [...document.querySelectorAll('#host .cy-tab-lbl')].map((e) => e.textContent)")
    assert labels == ["Rodar", "Rutas", "Bicis"], labels


def test_a_recorded_ride_takes_the_whole_card_and_is_saved(cyc, phone_page):
    view = filled_view(cyc)
    page = phone_page
    page.evaluate(_HARNESS, view)
    running = page.evaluate("""() => { const now = Date.now(); return { ...window.__base, status: 'running',
      ui: { view: 'recording', n: 900 }, current: { id: 9, owner: null, countdown_until_ms: now - 10000, started_ms: now - 10000,
      paused: false, elapsed_s: 10, distance_km: 0.05, speed_kmh: 20, avg_speed_kmh: 18, max_speed_kmh: 22, altitude_m: 12,
      heart_rate: null, has_heart_rate: false, zone: { min: 120, max: 140 }, zone_status: 'idle', has_location: true,
      route: [], last: [41.4, 2.1], events: [], ghost: { inside: [], nearby: [], selected: null, approach: null, active: null,
      attempts: [] } } }; }""")
    page.evaluate("(d) => window.__data(d)", running)
    s = _seen(page)
    assert (s["screen"], s["strip"], s["rootControls"]) == ("recording", False, 0), s
    fits = """(sel) => { const card = document.querySelector('.zm-scroll').getBoundingClientRect();
      const box = document.querySelector('#host .cy-screen');
      const wide = [...box.querySelectorAll('*')].filter((e) => { const r = e.getBoundingClientRect();
        return (r.width || r.height) && (r.right > card.right + 1 || r.left < card.left - 1); }).length;
      const r = document.querySelector('#host ' + sel).getBoundingClientRect();
      return { wide, inside: r.top >= card.top - 1 && r.bottom <= card.bottom + 1 }; }"""
    assert page.evaluate(fits, ".cy-end") == {"wide": 0, "inside": True}
    _tap(page, ".cy-end")
    assert page.evaluate(fits, ".cy-end-save") == {"wide": 0, "inside": True}
    _tap(page, ".cy-end-save")
    page.wait_for_timeout(60)
    assert "stop" in page.evaluate("() => window.__calls")
    page.evaluate("() => window.__show({view: 'history'})")   # the store says the ride is over: the card follows
    s = _seen(page)
    assert (s["screen"], s["strip"]) == ("history", True), s
    assert not page._errors, page._errors


# ── The strip is a row of tabs on a phone or a tablet and a rail on a wide card (widths of the CARD) ─────────────────

def test_the_strip_is_tabs_on_a_narrow_card_and_a_rail_on_a_wide_one(cyc):
    view = filled_view(cyc)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        got = {}
        for w in (820, 1280):
            page = b.new_context(viewport={"width": w, "height": 520}).new_page()   # shorter than the list

            def route(r):
                path = r.request.url.split("://", 1)[1].split("/", 1)[1].split("?")[0]
                if path in ("page", ""):
                    return r.fulfill(status=200, body=_CARD_PAGE, headers={"content-type": "text/html"})
                fp = file_for(path, os.path.join(_ENGINE, "widgets", "cycling"), "cycling")
                if not fp or not os.path.isfile(fp):
                    return r.fulfill(status=404, body="")
                with open(fp, "rb") as fh:
                    r.fulfill(status=200, body=fh.read(),
                              headers={"content-type": mimetypes.guess_type(fp)[0] or "text/plain"})

            page.route("**/*", route)
            page.goto("http://widgets.test/page", wait_until="load")
            page.evaluate(_MOUNT, {**view, "ui": {"view": "history", "n": 1}})
            got[w] = page.evaluate("""() => { const tabs = [...document.querySelectorAll('#host .cy-tab')]
              .map((t) => t.getBoundingClientRect()); const body = document.querySelector('#host .cy-body').getBoundingClientRect();
              return { rows: new Set(tabs.map((r) => Math.round(r.top))).size, cols: new Set(tabs.map((r) => Math.round(r.left))).size,
                bodyRight: tabs.every((r) => r.right <= body.left || r.bottom <= body.top), over: document.scrollingElement.scrollWidth - innerWidth,
                bodyScrolls: (() => { const b = document.querySelector('#host .cy-body'); return b.scrollHeight > b.clientHeight; })(),
                cardScrolls: (() => { const c = document.getElementById('card'); return c.scrollHeight > c.clientHeight + 1; })() }; }""")
        b.close()
    assert (got[820]["rows"], got[820]["cols"], got[820]["over"]) == (1, 3, 0), got
    assert (got[1280]["rows"], got[1280]["cols"], got[1280]["over"]) == (3, 1, 0), got
    for w in (820, 1280):                               # the declared scroller scrolls, the card does not
        assert got[w]["bodyScrolls"] and not got[w]["cardScrolls"], (w, got[w]["bodyScrolls"], got[w]["cardScrolls"])
    assert got[1280]["bodyRight"] and got[820]["bodyRight"], got


# ── The legacy screens only go down (V2-961 B10) ───────────────────────────────────────────────────────────────────
# A screen not yet written mount-once runs through ONE adapter (`legacy` in js/kit.js: its update clears and paints).
# Each phase that rewrites a screen on the kit lowers this number in the same PR; it is zero at the last phase.
LEGACY_SCREENS_MAX = 9


def test_the_legacy_screens_only_go_down():
    import re
    src = open(os.path.join(_ENGINE, "widgets", "cycling", "widget.js"), encoding="utf-8").read()
    block = src[src.index("const SCREENS = {"):]
    block = block[:block.index("\n};")]
    rows = re.findall(r"^  (\w+): (\w+)\(", block, re.M)
    assert rows and {name for name, _ in rows} >= {"menu", "history", "ride", "editor", "segments", "segment", "bikes",
                                                   "recording"}
    legacy = [name for name, how in rows if how in ("legacy", "page", "detailed")]
    assert len(legacy) <= LEGACY_SCREENS_MAX, f"a screen went back to the legacy adapter: {legacy}"
    # disarm: the reader sees a legacy row
    assert re.findall(r"^  (\w+): (\w+)\(", "  x: page((a) => a),", re.M) == [("x", "page")]
