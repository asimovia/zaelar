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
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

from widgets.check.paint import _CARD_PAGE, _PHONE_PAGE, deck_css, file_for  # noqa: E402

W, H = 393, 852
_ENGINE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))


def _iso(days_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def filled_view(cyc) -> dict:
    """Eight made-up rides (the last ones this week) and three segments, written in the store's own format and read
    back by `view_data()`."""
    db = cyc._load()
    db["sessions"] = [{"id": i, "status": "done", "name": f"Morning loop {i}", "locality": "Riverside",
                       "started_at": _iso((8 - i) * 1.5 + 0.1), "ended_at": _iso((8 - i) * 1.5 + 0.05),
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
  const pageOf = (d) => ({ ok: true, rows: (d.rides || []).map((r) => ({ ...r, month: String(r.started_at).slice(0, 7), kind: null,
    pr: false, path: '' })), next: null, matching: (d.rides || []).length, years: [2026], months: {} });
  const dev = { details: async () => ({ sensors: {} }), location: async () => ({ error: 'unavailable' }) };
  const ctx = { action: async (a) => (a === 'rides_page' ? pageOf(data) : { ok: true }), device: async () => dev, state: async () => ({}), t: null, lang: 'en',
    close() {}, top() { const b = document.querySelector('#host .cy-body'); if (b) b.scrollTop = 0; }, running: true };
  const mod = await import('/widgets/cycling/widget.js');
  await mod.render(host, data, ctx);
}"""

_MEASURE = """() => {
  const card = document.querySelector('.zm-scroll, #card').getBoundingClientRect();
  const root = document.getElementById('host');
  const body = root.querySelector('[data-hb-scroller]');
  const seen = (e) => { const r = e.getBoundingClientRect(); return !!(r.width || r.height); };
  const out = (e) => { const r = e.getBoundingClientRect(); return seen(e) && (r.right > card.right + 1 || r.left < card.left - 1); };
  const box = root.querySelector('.cy-screen');
  const count = (sel) => [...box.querySelectorAll(sel)].filter(seen).length;
  const h = (sel) => Math.round(box.querySelector(sel).getBoundingClientRect().height);
  return { out: [...box.querySelectorAll('*')].filter(out).map((e) => e.className), start: count('.cy-start'), startH: h('.cy-start'),
    chips: count('.cy-chip'), chipRows: new Set([...box.querySelectorAll('.cy-chip')].map((c) => Math.round(c.getBoundingClientRect().top))).size,
    chipH: h('.cy-chip'), zone: count('.cy-zline'), week: count('.cy-week'), bars: count('.cy-bar'), last: count('.cy-last .cy-hrow'),
    segs: count('.cy-hseg'), empty: count('.cy-empty'), shown: [...box.children].filter(seen).length,
    zoneText: box.querySelector('.cy-zline-v').textContent, weekKm: box.querySelector('.cy-wfig-n').textContent,
    hasBody: !!body, cardScrolls: (() => { const c = document.querySelector('.zm-scroll, #card'); return c.scrollHeight > c.clientHeight + 1; })(),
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


def test_the_filled_home_shows_its_parts_inside_the_phone_card(cyc, phone_page):
    view = filled_view(cyc)
    assert len(view["rides"]) == 8 and len(view["segments"]) == 3 and view["week"]["rides"] >= 1
    phone_page.evaluate(_MOUNT, view)
    phone_page.wait_for_timeout(150)
    m = phone_page.evaluate(_MEASURE)
    assert not phone_page._errors, phone_page._errors
    assert (m["start"], m["chips"], m["chipRows"], m["zone"], m["week"], m["bars"], m["last"], m["segs"], m["empty"]) == \
        (1, 3, 1, 1, 1, 7, 1, 3, 0), m
    assert m["startH"] >= 64 and m["chipH"] >= 48, m     # Start 64 px, every chip a touch target
    assert m["zoneText"].endswith("bpm") and "·" in m["zoneText"], m   # the zone is ONE line
    assert m["weekKm"] not in ("", "0"), m              # this week reads totals(period)
    assert m["out"] == [], m                            # nothing wider than the card
    assert m["rootControls"] == 0 and m["hasBody"] and not m["cardScrolls"], m


def test_with_no_ride_the_home_is_one_sentence_start_and_its_chips(cyc, phone_page):
    phone_page.evaluate(_MOUNT, cyc.view_data())          # the chips are Start's status (the only door to the strap)
    phone_page.wait_for_timeout(100)
    m = phone_page.evaluate(_MEASURE)
    assert (m["empty"], m["start"], m["chips"], m["zone"], m["week"], m["last"], m["segs"]) == (1, 1, 3, 0, 0, 0, 0), m
    assert m["shown"] == 3, m
    assert not phone_page._errors, phone_page._errors


# ── A push patches the home: the same nodes, new values (V2-961 §6) ─────────────────────────────────────────────────

def test_a_push_patches_the_same_nodes_of_the_home(cyc, phone_page):
    view = filled_view(cyc)
    page = phone_page
    page.evaluate(_HARNESS, view)
    page.wait_for_timeout(100)
    page.evaluate("""() => { window.__nodes = [...document.querySelectorAll('#host .cy-screen *')];
      window.__nodes.forEach((n, i) => { n.__mark = i; }); }""")
    pushed = {**view, "rides": [{**view["rides"][0], "name": "Evening sprint"}] + view["rides"][1:],
              "segments": [{**view["segments"][0], "attempts": 99, "name": "The long drag"}] + view["segments"][1:],
              "week": {**view["week"], "km": 123.4}}
    page.evaluate("(d) => window.__data(d)", pushed)
    page.wait_for_timeout(60)
    got = page.evaluate("""() => { const now = [...document.querySelectorAll('#host .cy-screen *')];
      return { same: now.length === window.__nodes.length && now.every((n, i) => n === window.__nodes[i]),
        last: document.querySelector('#host .cy-last .cy-hrow strong').textContent,
        seg: document.querySelector('#host .cy-hseg .cy-hseg-n').textContent,
        km: document.querySelector('#host .cy-wfig-n').textContent }; }""")
    assert got["same"], got                             # no node rebuilt
    assert got["last"].startswith("Evening sprint") and got["seg"] == "The long drag" and got["km"] == "123.4", got
    # Setup is mount-once too: a push that leaves the bikes as they were keeps every node; a renamed bike redraws
    # ITS row only (the disarm: the guard sees a node that changed)
    bikes = {**pushed, "bikes": [{"id": 1, "name": "Road", "kind": "pedal", "rides": 3}, {"id": 2, "name": "Volt", "kind": "electric", "rides": 0}]}
    page.evaluate("(d) => window.__data({...d, ui: {view: 'setup', part: 'bikes', n: 1e9}})", bikes)
    page.evaluate("() => { window.__nodes = [...document.querySelectorAll('#host .cy-screen *')]; }")
    page.evaluate("(d) => window.__data({...d, week: {...d.week, km: 9.9}, ui: {view: 'setup', part: 'bikes', n: 1e9}})", bikes)
    assert page.evaluate("""() => [...document.querySelectorAll('#host .cy-screen *')].every((n, i) => n === window.__nodes[i])""")
    renamed = {**bikes, "bikes": [{**bikes["bikes"][0], "name": "Gravel"}, bikes["bikes"][1]]}
    page.evaluate("(d) => window.__data({...d, ui: {view: 'setup', part: 'bikes', n: 1e9}})", renamed)
    moved = page.evaluate("""() => { const now = [...document.querySelectorAll('#host .cy-screen *')];
      return [now.filter((n) => !window.__nodes.includes(n)).length, document.querySelectorAll('#host .cy-bike').length,
        window.__nodes.filter((n) => n.closest && n.closest('.cy-bike') && !n.isConnected).length]; }""")
    assert moved[0] > 0 and moved[1] == 2, moved                          # one row redrawn, two rows on
    assert not page._errors, page._errors


# ── The age: ONE number wherever the card shows it (the zone's line and its field) ─────────────────────────────────

def test_the_zone_sheet_shows_the_age_the_zones_were_worked_out_from(cyc, phone_page):
    view = filled_view(cyc)
    assert view["zone"]["age"] is None and view["zone"]["defaults"]["age"] == 30     # unset: the engine's default
    page = phone_page
    page.evaluate(_HARNESS, view)
    _tap(page, ".cy-zline")
    page.wait_for_timeout(300)                          # past the slide-up
    got = page.evaluate("""() => { const s = document.querySelector('#host .cy-sheet');
      const card = document.querySelector('.zm-scroll').getBoundingClientRect(), r = s.getBoundingClientRect();
      return { sub: s.querySelector('.cy-muted').textContent, age: s.querySelectorAll('input')[2].value,
        inside: r.left >= card.left - 1 && r.right <= card.right + 1 && r.bottom <= card.bottom + 1 }; }""")
    assert got["sub"].startswith("Age 30") and got["age"] == "30" and got["inside"], got
    _tap(page, ".cy-pill", "Z3")
    assert "set_zone" in page.evaluate("() => window.__calls")
    _tap(page, ".cy-sheet-head .cy-link")
    assert page.evaluate("() => !document.querySelector('#host .cy-sheet')")
    _tap(page, ".cy-chip-bike")                         # a tap outside the panel closes it too
    page.wait_for_timeout(250)
    page.mouse.click(196, 40)
    assert page.evaluate("() => !document.querySelector('#host .cy-sheet')")


# ── Every screen is reached by `show` and by taps; back is a stack; a recorded ride still goes start → save ─────────

_HARNESS = """async (base) => {
  const host = document.getElementById('host');
  const pageOf = (d) => ({ ok: true, rows: (d.rides || []).map((r) => ({ ...r, month: String(r.started_at).slice(0, 7), kind: null,
    pr: false, path: '' })), next: null, matching: (d.rides || []).length, years: [2026], months: {} });
  window.__calls = []; window.__states = [];
  const ride = { ok: true, ride: { id: 3, name: 'Morning loop 3', started_at: '2026-11-13T08:00:00Z', distance_km: 20,
      duration_sec: 3600 }, route: [[41.4, 2.1, 10], [41.41, 2.1, 12], [41.42, 2.1, 14]], hr: [], elevation: [], stats: null,
    splits: [], attempts: [], gaps: [], trackpoint_count: 3 };
  const seg = { ok: true, segment: { id: 2, name: 'Hill climb number 2', distance_m: 2000, pr_time_sec: 302,
      start_lat: 41.4, start_lng: 2.1, end_lat: 41.41, end_lng: 2.11 }, polyline: [], attempts: [] };
  const dev = { details: async () => ({ sensors: {} }), location: async () => ({ error: 'unavailable' }) };
  const ctx = { device: async () => dev, t: null, lang: 'en', close() {}, top() { const b = document.querySelector('#host .cy-body'); if (b) b.scrollTop = 0; }, running: true,
    state: async (p) => { window.__states.push(p); return {}; },
    action: async (name, p) => { window.__calls.push(name);
      return name === 'ride_detail' ? ride : name === 'segment_detail' ? seg : name === 'rides_page' ? pageOf(base)
        : name === 'segments_page' ? { ok: true, rows: base.segments || [], next: null, total: (base.segments || []).length } : { ok: true }; } };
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
    rootControls: [...root.querySelectorAll(':scope > *, :scope > .cy-frame > *, :scope > .cy-frame > .cy-main > *')]
      .filter((c) => c.matches('button, a[href], input, select')).length }; }"""


def _seen(page):
    page.wait_for_timeout(60)
    return page.evaluate(_SEEN)


def _tap(page, selector, text=None):
    loc = page.locator(f"#host {selector} >> visible=true")       # what he can tap: a hidden node takes no room
    if text:
        loc = loc.filter(has_text=text)
    loc.first.click()


def _hold(page, selector, ms=1100):
    """A press held `ms` on the page's own clock: the hold's timer runs on it, no real second is waited."""
    if not getattr(page, "_clocked", False):
        page.clock.install()
        page._clocked = True
    page.dispatch_event(f"#host {selector}", "pointerdown")
    page.clock.run_for(ms)
    page.dispatch_event(f"#host {selector}", "pointerup")


# An overlay of the live ride (countdown, end question) covers the screen from under its Back row to the bottom of the
# body, and nothing else of the screen is drawn.
_COVERS = """() => { const b = document.querySelector('#host .cy-body').getBoundingClientRect();
  const box = document.querySelector('#host .cy-screen'), o = box.querySelector('.cy-overlay');
  if (!o || o.hidden) return 'no overlay';                 // the live screen has no bar of its own (§12.1): the whole body
  const r = o.getBoundingClientRect();
  const others = [...box.children].filter((c) => c !== o && (c.getBoundingClientRect().height > 0)).map((c) => c.className);
  return r.top <= b.top + 16 && r.bottom >= b.bottom - 16 && !others.length || others; }"""


def test_every_screen_is_reached_by_show_and_by_taps(cyc, phone_page):
    view = filled_view(cyc)
    page = phone_page
    page.evaluate(_HARNESS, view)
    tabs = {"menu": "Home", "history": "Rides", "ride": "Rides", "editor": "Rides", "segments": "Segments",
            "segment": "Segments", "setup": "Setup"}
    for v, tab in tabs.items():                          # by `show`: the triple the store keeps in `ui`
        page.evaluate("(ui) => window.__show(ui)", {"view": v, "ride": 3, "segment": 2})
        s = _seen(page)
        assert (s["screen"], s["tab"], s["strip"], s["rootControls"]) == (v, tab, True, 0), (v, s)
    assert not page._errors, page._errors

    page.evaluate("() => window.__show({view: 'menu'})")
    _tap(page, ".cy-tab", "Rides")                       # by taps, through the strip and the screens
    assert _seen(page)["screen"] == "history"
    page.wait_for_selector("#host .cy-rrow .cy-ropen")
    _tap(page, ".cy-rrow .cy-ropen")
    assert _seen(page)["screen"] == "ride"
    _tap(page, ".cy-btn2", "Create a segment")
    assert _seen(page)["screen"] == "editor"
    _tap(page, ".cy-topbar .cy-link")                    # back is a stack: the ride, then the list he came from
    assert _seen(page)["screen"] == "ride"
    _tap(page, ".cy-topbar .cy-link")
    assert _seen(page)["screen"] == "history"
    _tap(page, ".cy-tab", "Home")
    assert _seen(page)["screen"] == "menu"
    _tap(page, ".cy-hseg")
    assert _seen(page)["screen"] == "segment"
    _tap(page, ".cy-topbar .cy-link")
    assert _seen(page)["screen"] == "menu"
    _tap(page, ".cy-hsegs .cy-hsec-head .cy-link")      # «All segments →»
    assert _seen(page)["screen"] == "segments"
    _tap(page, ".cy-segrow")
    assert _seen(page)["screen"] == "segment"
    _tap(page, ".cy-topbar .cy-link")
    assert _seen(page)["screen"] == "segments"
    _tap(page, ".cy-tab-gear")
    assert (_seen(page)["screen"], _seen(page)["tab"]) == ("setup", "Setup")
    for part in ("heart", "zones", "options", "bikes"):  # its parts, switched in place by its strip
        _tap(page, ".cy-ptab", {"heart": "Heart rate", "zones": "Zones", "options": "Options", "bikes": "Bikes"}[part])
        assert page.evaluate("(p) => !document.querySelector('#host .cy-su-' + p).hidden", part)
    # leaving a thing that no longer exists REPLACES its address: delete the ride on its page, Back is the home
    _tap(page, ".cy-tab", "Home")
    _tap(page, ".cy-last .cy-hrow")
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
      const words = { 'widgets.cycling.name_menu': 'Inicio', 'widgets.cycling.name_history': 'Rutas', 'widgets.cycling.name_segments': 'Segmentos',
        'widgets.cycling.name_stats': 'Estadísticas', 'widgets.cycling.name_setup': 'Ajustes' };
      await mod.render(document.getElementById('host'), { ...window.__base, ui: { view: 'menu', n: 1 } },
        { device: async () => ({ details: async () => ({ sensors: {} }) }), lang: 'es', top() { const b = document.querySelector('#host .cy-body'); if (b) b.scrollTop = 0; }, state: async () => ({}),
          action: async () => ({ ok: true }), t: (k) => words[k] || k }); }""")
    labels = page.evaluate("() => [...document.querySelectorAll('#host .cy-tab-lbl')].map((e) => e.textContent)")
    assert labels == ["Inicio", "Rutas", "Segmentos", "Estadísticas", "Ajustes"], labels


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
    # he may leave the live ride without stopping it, by Home at the head of its strip (§12.1): the strip comes back
    # with the pill that returns to it
    assert page.evaluate("() => document.querySelector('#host .cy-pages').firstChild.getAttribute('aria-label')") == "Home"
    _tap(page, ".cy-page-home")
    pill = page.evaluate("""() => { const p = document.querySelector('#host .cy-pillbar');
      return { shown: !p.hidden && p.getBoundingClientRect().height >= 48, text: p.textContent }; }""")
    s = _seen(page)
    assert (s["screen"], s["strip"]) == ("menu", True) and pill == {"shown": True, "text": "Recording · Return to ride"}, (s, pill)
    page.evaluate("(d) => window.__data(d)", running)    # a push while away keeps him where he is
    assert _seen(page)["screen"] == "menu"
    assert "stop" not in page.evaluate("() => window.__calls")
    _tap(page, ".cy-recpill")
    assert _seen(page)["screen"] == "recording"
    fits = """(sel) => { const card = document.querySelector('.zm-scroll').getBoundingClientRect();
      const box = document.querySelector('#host .cy-screen');
      const wide = [...box.querySelectorAll('*')].filter((e) => { const r = e.getBoundingClientRect();
        return (r.width || r.height) && (r.right > card.right + 1 || r.left < card.left - 1); }).length;
      const r = document.querySelector('#host ' + sel).getBoundingClientRect();
      return { wide, inside: r.top >= card.top - 1 && r.bottom <= card.bottom + 1 }; }"""
    assert page.evaluate(fits, ".cy-end") == {"wide": 0, "inside": True}
    assert page.evaluate("() => [...document.querySelectorAll('#host .cy-xl')].every((b) => b.getBoundingClientRect().height >= 56)")   # §12.7: a row of the frame
    _tap(page, ".cy-end")                               # a tap is not enough: Stop is held for a second
    assert page.evaluate("() => document.querySelector('#host .cy-overlay').hidden")
    _hold(page, ".cy-end")
    assert page.evaluate(_COVERS) is True               # the end question covers the screen under its Back row
    assert page.evaluate("() => window.__calls").count("stop") == 1   # held: stop holds the ride, saves nothing
    assert "save" not in page.evaluate("() => window.__calls")
    assert page.evaluate(fits, ".cy-end-save") == {"wide": 0, "inside": True}
    _tap(page, ".cy-end-discard")                       # discard asks once; its «no» goes back to the choice
    _tap(page, ".cy-end-save")                          # «NO, GO BACK» wears the save colour
    assert page.evaluate("() => !!document.querySelector('#host .cy-end-continue')")
    assert "discard" not in page.evaluate("() => window.__calls")
    held = {**running, "held": True, "current": {**running["current"], "held": True, "paused": True}}
    page.evaluate("(d) => window.__data(d)", held)      # the store says held: the same choice, still up
    _tap(page, ".cy-end-save")
    page.wait_for_timeout(60)
    assert "save" in page.evaluate("() => window.__calls")
    page.evaluate("() => window.__show({view: 'history'})")   # the store says the ride is over: the card follows
    s = _seen(page)
    assert (s["screen"], s["strip"]) == ("history", True), s
    assert page.evaluate("() => document.querySelector('#host .cy-pillbar').hidden")   # the ride is over: no pill
    assert not page._errors, page._errors


# ── The strip is a row of tabs on a phone or a tablet and a rail on a wide card (widths of the CARD) ─────────────────

def test_a_viewer_shows_the_same_choice_when_the_store_holds_the_ride(cyc, phone_page):
    """Held by voice or by another screen: this screen shows the one choice from the store's `held`, its Continue
    calls resume, a tick before the push never raises the choice again, and the choice goes when the store says the
    ride is no longer held."""
    page = phone_page
    page.evaluate(_HARNESS, filled_view(cyc))
    held = page.evaluate("""() => { const now = Date.now(); return { ...window.__base, status: 'running', held: true, paused: true,
      ui: { view: 'recording', n: 900 }, current: { id: 9, owner: 'another-screen', held: true, countdown_until_ms: now - 10000,
      started_ms: now - 10000, paused: true, elapsed_s: 10, distance_km: 0.05, speed_kmh: 0, avg_speed_kmh: 18,
      max_speed_kmh: 22, altitude_m: 12, heart_rate: null, has_heart_rate: false, zone: { min: 120, max: 140 },
      zone_status: 'idle', has_location: true, route: [], last: [41.4, 2.1], events: [], ghost: { inside: [], nearby: [],
      selected: null, approach: null, active: null, attempts: [] } } }; }""")
    page.evaluate("(d) => window.__data(d)", held)
    assert page.evaluate(_COVERS) is True and page.evaluate("() => !!document.querySelector('#host .cy-end-continue')")
    _tap(page, ".cy-end-continue")
    page.wait_for_timeout(60)
    assert "resume" in page.evaluate("() => window.__calls") and "stop" not in page.evaluate("() => window.__calls")
    page.evaluate("(d) => window.__data(d)", held)       # a tick before the push: his answer is in flight, no choice
    page.wait_for_timeout(60)
    assert page.evaluate("() => document.querySelector('#host .cy-overlay').hidden")
    page.evaluate("(d) => window.__data(d)", {**held, "held": False, "paused": False,
                                               "current": {**held["current"], "held": False, "paused": False}})
    assert page.evaluate("() => document.querySelector('#host .cy-overlay').hidden")
    page.evaluate("(d) => window.__data(d)", held)       # held again from elsewhere: the choice comes back
    assert page.evaluate("() => !document.querySelector('#host .cy-overlay').hidden")
    assert not page._errors, page._errors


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
            page.evaluate(_MOUNT, view)                    # the home first: nothing wider than the card
            home = page.evaluate(_MEASURE)
            assert home["out"] == [] and home["chipRows"] == 1 and home["segs"] == 3, (w, home)
            page.evaluate(_MOUNT, {**view, "ui": {"view": "history", "n": 1}})
            page.wait_for_selector("#host .cy-rrow")
            got[w] = page.evaluate("""() => { const tabs = [...document.querySelectorAll('#host .cy-tab')]
              .map((t) => t.getBoundingClientRect()); const body = document.querySelector('#host .cy-body').getBoundingClientRect();
              return { rows: new Set(tabs.map((r) => Math.round(r.top))).size, cols: new Set(tabs.map((r) => Math.round(r.left))).size,
                bodyRight: tabs.every((r) => r.right <= body.left || r.bottom <= body.top), over: document.scrollingElement.scrollWidth - innerWidth,
                bodyScrolls: (() => { const b = document.querySelector('#host .cy-body'); return b.scrollHeight > b.clientHeight; })(),
                cardScrolls: (() => { const c = document.getElementById('card'); return c.scrollHeight > c.clientHeight + 1; })() }; }""")
        b.close()
    assert (got[820]["rows"], got[820]["cols"], got[820]["over"]) == (1, 5, 0), got
    assert (got[1280]["rows"], got[1280]["cols"], got[1280]["over"]) == (5, 1, 0), got
    for w in (820, 1280):                               # the declared scroller scrolls, the card does not
        assert got[w]["bodyScrolls"] and not got[w]["cardScrolls"], (w, got[w]["bodyScrolls"], got[w]["cardScrolls"])
    assert got[1280]["bodyRight"] and got[820]["bodyRight"], got


# ── No legacy screen (V2-961 B10, zero at P7) ───────────────────────────────────────────────────────────────────────
# Every screen is mount-once (mount, update, unmount); the clear-and-paint adapter is gone from js/kit.js.

def test_no_screen_is_left_on_the_legacy_adapter(phone_page):
    got = phone_page.evaluate("""async () => { const m = await import('/widgets/cycling/widget.js');
      const k = await import('/widgets/cycling/js/kit.js');
      return { legacy: Object.entries(m.SCREENS).filter(([, s]) => s.legacy || !s.update || !s.mount).map(([n]) => n),
        all: Object.keys(m.SCREENS), adapter: typeof k.legacy }; }""")
    assert set(got["all"]) >= {"menu", "history", "ride", "editor", "segments", "segment", "stats", "setup", "recording"}, got
    assert got["legacy"] == [] and got["adapter"] == "undefined", got
