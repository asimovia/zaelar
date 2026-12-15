"""V2-961 P3a — the live ride is ONE screen on the kit, its three pages (data · map · ghost) its `part`.

Measured in the phone deck's real stylesheets at 393×852: the countdown covers the screen under its Back row; the
pages are switched by a `role=tablist` strip outside the scroller, in place (the screen is never mounted again and the
switch adds nothing to back); a 5-s push patches text and positions only — the speed figure, the map's tiles and its
drawing are the same nodes after it, while the trace and his dot moved.
"""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

from tests.browser.unit.cycling.test_the_card_draws_inside_its_frame import (  # noqa: E402,F401
    _COVERS, _HARNESS, _seen, _tap, filled_view, phone_page)

_RUN = """(o) => { const now = Date.now(); return { ...window.__base, status: 'running', ui: { view: 'recording', n: o.n },
  current: { id: 9, owner: null, countdown_until_ms: now + o.cd, started_ms: now - 10000, paused: false, elapsed_s: 10,
    distance_km: 0.05 + o.km, speed_kmh: o.v, avg_speed_kmh: 18, max_speed_kmh: 22, altitude_m: 12, heart_rate: 131,
    has_heart_rate: true, zone: { min: 120, max: 140 }, zone_status: 'in', has_location: true,
    fix_age_s: o.age ?? 1, idle_s: o.idle ?? 1, last_sample_ms: 7, auto_paused: false, lap: o.lap ?? null, stale_after_s: 15, unfinished_after_s: 600,
    route: [[41.4, 2.1], [41.4 + o.km / 111, 2.1]], last: [41.4 + o.km / 111, 2.1], events: [],
    ghost: o.ga == null ? { inside: [], nearby: [], selected: null, approach: null, active: null, attempts: [] }
      : { inside: [], nearby: [], selected: 1, approach: null, attempts: [{ id: 5, time_sec: 300, is_pr: true, session_name: 'Prior' }],
          active: { id: 1, name: 'Climb', entered_ms: now - 30000, distance_m: 1500, dist_accum: o.ga } } } }; }"""

_NODES = """() => { const box = document.querySelector('#host .cy-screen'); window.__box = window.__box || box;
  const tiles = [...box.querySelectorAll('.cy-livemap .cy-tile')];
  return { box: window.__box === box, tiles: tiles.length, svg: box.querySelector('.cy-livemap .cy-ovl'),
    dot: (box.querySelector('.cy-livemap circle.cy-me') || {}).getAttribute?.('cy'),
    speed: box.querySelector('.cy-sp-int'), speedText: box.querySelector('.cy-sp-int').textContent,
    tileNodes: tiles }; }"""


def _push(page, n, cd=-5000, km=0.0, v=20, ga=None, **more):
    page.evaluate(f"(o) => window.__data(({_RUN})(o))", {"n": n, "cd": cd, "km": km, "v": v, "ga": ga, **more})
    page.wait_for_timeout(80)


def test_the_countdown_covers_the_screen(cyc, phone_page):
    page = phone_page
    page.evaluate(_HARNESS, filled_view(cyc))
    _push(page, 900, cd=4000)
    assert page.evaluate(_COVERS) is True
    assert page.evaluate("() => document.querySelector('#host .cy-cd-num').textContent") in ("4", "5")
    # disarm: with the overlay not taking the screen, the reader sees the pages under it
    page.evaluate("() => document.querySelector('#host .cy-screen').classList.remove('is-over')")
    assert page.evaluate(_COVERS) is not True
    assert not page._errors, page._errors


def test_the_pages_switch_in_place_and_a_push_patches_the_same_nodes(cyc, phone_page):
    page = phone_page
    page.evaluate(_HARNESS, filled_view(cyc))
    _push(page, 900)
    strip = page.evaluate("""() => { const p = document.querySelector('#host .cy-pages');
      return { role: p.querySelector('.cy-page-tabs').getAttribute('role'), inBody: !!p.closest('[data-hb-scroller]'), shown: !p.hidden,
        tabs: [...p.querySelectorAll('[role=tab]')].length, on: p.querySelector('.is-on').textContent }; }""")
    assert strip == {"role": "tablist", "inBody": False, "shown": True, "tabs": 3, "on": "Riding"}, strip   # Home is a button before them

    first = page.evaluate("() => { const n = (" + _NODES + ")(); window.__speed = n.speed; return n.speedText; }")
    assert first == "20"
    _push(page, 900, v=31.4)                                 # a push on the data page: the same figure, new text
    assert page.evaluate("() => { const n = (" + _NODES + ")(); return [n.box, n.speed === window.__speed, n.speedText]; }") == [True, True, "31"]

    _tap(page, ".cy-page", "Map")
    assert _seen(page)["screen"] == "map"                    # a live page reports itself: the address `show` takes
    page.wait_for_timeout(120)
    before = page.evaluate("() => { const n = (" + _NODES + ")(); window.__tiles = n.tileNodes; window.__svg = n.svg; return [n.box, n.tiles, n.dot]; }")
    assert before[0] is True and before[1] > 0, before
    _push(page, 900, km=0.02)                                # he rode 20 m: the dot and the trace move, nothing is redrawn
    after = page.evaluate("""() => { const n = (""" + _NODES + """)();
      return [n.box, n.tileNodes.length === window.__tiles.length && n.tileNodes.every((t, i) => t === window.__tiles[i]),
        n.svg === window.__svg, n.dot]; }""")
    assert after[:3] == [True, True, True] and after[3] != before[2], (before, after)

    # At «near» he rides 150 m: the map takes a new view, and a tile it still shows is the same node (none reloads)
    _tap(page, ".cy-pill", "Near")
    _push(page, 900, km=0.02)
    page.evaluate("() => { window.__near = new Map([...document.querySelectorAll('#host .cy-livemap .cy-tile')].map((t) => [t.src, t])); }")
    _push(page, 900, km=0.17)
    kept = page.evaluate("""() => { const now = [...document.querySelectorAll('#host .cy-livemap .cy-tile')];
      const both = now.filter((t) => window.__near.has(t.src));
      return { both: both.length, same: both.every((t) => window.__near.get(t.src) === t),
        moved: now.length !== window.__near.size || now.some((t) => !window.__near.has(t.src)) }; }""")
    assert kept["both"] > 0 and kept["same"] and kept["moved"], kept

    _tap(page, ".cy-page", "Ghost")
    assert page.evaluate("() => document.querySelector('#host .cy-lghost').hidden === false && document.querySelector('#host .cy-lmap').hidden")
    _push(page, 900, ga=300)                                 # in a segment: the bar, his mark and the rival's dot
    page.evaluate("""() => { const b = document.querySelector('#host .cy-gbar'); window.__g = [b, b.querySelector('.cy-gbar-me'),
      b.querySelector('.cy-gdot')]; window.__gl = window.__g[1].style.left; }""")
    _push(page, 900, ga=600)
    ghost = page.evaluate("""() => { const b = document.querySelector('#host .cy-gbar');
      return [b === window.__g[0], b.querySelector('.cy-gbar-me') === window.__g[1], b.querySelector('.cy-gdot') === window.__g[2],
        !!window.__g[2], window.__g[1].style.left !== window.__gl]; }""")
    assert ghost == [True, True, True, True, True], ghost
    on = page.evaluate("() => [...document.querySelectorAll('#host .cy-pages [role=tab]')].map((b) => b.getAttribute('aria-selected'))")
    assert on == ["false", "false", "true"], on              # Home leads the strip as a button, never a tab
    _tap(page, ".cy-page-home")                              # a way out that leaves the ride recording
    assert _seen(page)["screen"] == "menu" and "stop" not in page.evaluate("() => window.__calls || []")
    _tap(page, ".cy-recpill")                                # the pill lands on the page he left
    assert page.evaluate("() => document.querySelector('#host .cy-lghost').hidden === false")
    assert not page._errors, page._errors


def test_the_pages_turn_by_their_strip_never_by_a_swipe():
    src = (Path(__file__).resolve().parents[4] / "widgets" / "cycling" / "js" / "live.js").read_text(encoding="utf-8")
    assert not any(w in src for w in ("touchstart", "touchmove", "pointermove")), "a page turns only by its tab"


# ── The browser half of the replay: the same made-up ride through the phone's door ──────────────────────────────────
# The file's samples are handed to `ride.js` by a fake `ctx.device().activity()`, exactly as the phone's sensors hand
# them; the card's own queue sends them through `samples` on its 5-s beat (the page's clock is driven), the card's
# Pause button pauses, and Stop held then SAVE saves. What is saved equals `replay/golden.json`.

_PHONE = """async (base) => {
  const host = document.getElementById('host');
  const avail = { available: true };
  const dev = { details: async () => ({ platform: 'ios', background_sessions: true, sensors: { location: avail, heart_rate: avail, altitude: avail } }),
    activity: async (o, cb) => { window.__cb = cb; return { background: true, stop: async () => {} }; } };
  const ctx = { device: async () => dev, t: null, lang: 'en', close() {}, top() { const b = document.querySelector('#host .cy-body'); if (b) b.scrollTop = 0; },
    running: true, state: async () => ({}), action: async (name, p) => window.py(name, p || {}) };
  const mod = await import('/widgets/cycling/widget.js');
  window.__data = async (d) => { await mod.render(host, d, ctx); };
  await mod.render(host, base, ctx);
}"""


@pytest.fixture
def pyclock(monkeypatch, cyc):
    import time as _time
    from tests.browser.unit.cycling import replay
    now = [replay.T0]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    return now


def test_the_replayed_ride_through_the_card_saves_the_golden_figures(cyc, pyclock, phone_page):
    import json
    from datetime import datetime, timezone
    from tests.browser.unit.cycling import replay
    page, ride = phone_page, replay.load()
    replay.seed(cyc, ride, auto_pause=True)                  # the card plays the ride with its options on
    stops: list = []
    seen: set = set()

    def py(name, payload):
        r = cyc.apply_action(name, payload)
        if name == "save":
            stops.append(r)
        return json.loads(json.dumps(r, default=str))

    page.expose_function("py", py)
    page.clock.install(time=datetime.fromtimestamp(replay.T0 / 1000, timezone.utc))
    page.evaluate(_PHONE, cyc.view_data())
    at, events = 0, []

    def to(ms):                                              # the page's clock follows the file's
        nonlocal at
        if ms > at:
            page.clock.run_for(ms - at)
            at = ms

    for st in ride["steps"]:
        to(st["at"])
        pyclock[0] = replay.T0 + st["at"]
        a = st["action"]
        if a == "start":
            assert cyc.apply_action("start", {}).get("ok")
            continue
        if a == "claim":                                     # the phone sees the ride, starts its sensors, claims it
            page.evaluate("(d) => window.__data(d)", cyc.view_data())
            page.wait_for_function("() => !!window.__cb")
        elif a == "samples":
            page.evaluate("(b) => b.forEach((s) => window.__cb(s))", replay.samples_at(st["samples"]))
            to(st["at"] + 5000)                              # the card's 5-s beat sends the queue
            events = replay.observe(cyc, seen) or events
        elif a == "lap":
            page.locator("#host .cy-lap").click()            # the card's own Lap
            page.wait_for_function("() => true")
            assert cyc.view_data().get("lap") == 1
        elif a in ("pause", "resume"):
            page.locator("#host .cy-pause").click()          # the card's own button
            page.wait_for_function("() => true")
            assert (cyc.view_data().get("current") or {}).get("paused") == (a == "pause"), a
        elif a == "stop":
            page.dispatch_event("#host .cy-end", "pointerdown")
            to(st["at"] + 1100)                              # held for a second: stop holds the ride
            for _ in range(50):
                if cyc.view_data()["held"]:
                    break
                page.wait_for_timeout(20)
            assert cyc.view_data()["held"] is True
            page.evaluate("(d) => window.__data(d)", cyc.view_data())
            page.locator("#host .cy-end-save").click()
            page.wait_for_function("() => true")
            for _ in range(50):
                if stops:
                    break
                page.wait_for_timeout(20)
            break
        page.evaluate("(d) => window.__data(d)", cyc.view_data())
    assert stops, "the card never saved the ride"
    with open(replay.GOLDEN, encoding="utf-8") as f:
        assert replay.figures(cyc, stops[0], events, seen) == json.load(f)["on"]
    assert not page._errors, page._errors


def test_lap_a_stale_speed_and_a_silent_ride_on_the_live_screen(cyc, phone_page):
    """§12.5/§12.6: a stale fix shows 0 dimmed, never a dash; a ride nobody feeds has no face of its own — this screen
    (not the recorder) is a viewer whose one state line says since when nothing came, with the normal controls."""
    page = phone_page
    page.evaluate(_HARNESS, filled_view(cyc))
    _push(page, 900, v=24.6)
    sp = "() => document.querySelector('#host .cy-sp-int').textContent"
    assert page.evaluate(sp) == "24" and page.evaluate("() => document.querySelector('#host .cy-lapline').hidden")
    _tap(page, ".cy-lap")                                    # Lap is the recorder's action, nothing local
    page.wait_for_timeout(40)
    assert "lap" in page.evaluate("() => window.__calls")
    _push(page, 900, v=24.6, lap={"n": 2, "elapsed_s": 75})
    assert page.evaluate("() => document.querySelector('#host .cy-lapline').textContent") == "Lap 2 · 1:15"
    _push(page, 900, v=24.6, age=16)                         # the last fix is 16 s old: no speed «now»
    assert page.evaluate(sp) == "0", page.evaluate(sp)       # 0, dimmed — never «–»
    assert page.evaluate("() => document.querySelector('#host .cy-lspeed').classList.contains('is-dim')")
    figs = page.evaluate("() => [...document.querySelectorAll('#host .cy-big, #host .cy-gd-val, #host .cy-sp-int, #host .cy-hr-num')].map((e) => e.textContent)")
    assert figs and all(f.strip() and f[0].isdigit() for f in figs), figs        # every figure is a number
    assert page.evaluate("() => getComputedStyle(document.querySelector('#host .cy-end')).touchAction") == "none"
    _push(page, 900, idle=700)                               # nothing for 11 min: no face, the state line says it
    state = page.evaluate("""() => { const s = document.querySelector('#host .cy-state');
      return { text: s.textContent, shown: !s.hidden, warn: s.classList.contains('is-warn'),
               over: !document.querySelector('#host .cy-overlay').hidden,
               controls: [...document.querySelectorAll('#host .cy-actions button')].filter((b) => b.offsetParent).length }; }""")
    assert state["text"].startswith("No data since ") and state["shown"] and state["warn"], state
    assert not state["over"] and state["controls"] == 3, state
    assert not page._errors, page._errors


def test_the_controls_fit_a_phone_in_the_longest_language(cyc, phone_page):
    """At 393 px in Spanish (the longest bundle) every control's label fits its button: on a narrow card Stop takes
    its own row under Pause and Lap; a label is one line inside its box."""
    import json
    words = json.loads((Path(__file__).resolve().parents[4] / "i18n" / "genesis" / "es" / "ui.json").read_text())
    page = phone_page
    page.evaluate(_HARNESS, filled_view(cyc))
    run = page.evaluate(f"(o) => ({_RUN})(o)", {"n": 900, "cd": -5000, "km": 0.0, "v": 20, "ga": None, "lap": 2})
    page.evaluate("""async ([d, words]) => { const mod = await import('/widgets/cycling/widget.js');
      await mod.render(document.getElementById('host'), d, { device: async () => ({ details: async () => ({ sensors: {} }) }),
        lang: 'es', top() {}, state: async () => ({}), action: async () => ({ ok: true }), t: (k) => words[k] || k }); }""", [run, words])
    page.wait_for_timeout(80)
    got = page.evaluate("""() => [...document.querySelectorAll('#host .cy-actions .cy-xl')].map((b) => {
      const r = document.createRange(); r.selectNodeContents(b);
      const lines = new Set([...r.getClientRects()].map((x) => Math.round(x.top))).size, t = r.getBoundingClientRect(), o = b.getBoundingClientRect();
      return { t: b.textContent, fits: lines === 1 && t.left >= o.left && t.right <= o.right && b.scrollWidth <= b.clientWidth }; })""")
    assert [g["t"] for g in got] == ["⏸ PAUSAR", "VUELTA", "■ Mantén para terminar"], got
    assert all(g["fits"] for g in got), got
    assert not page._errors, page._errors
