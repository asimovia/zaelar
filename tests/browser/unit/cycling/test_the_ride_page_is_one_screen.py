"""V2-961 P4a — one saved ride's page is ONE kit screen at its address (view `ride`, the ride, `part`).

Mounted in the phone deck's real stylesheets with a made-up ride read through the widget's own `ride_detail`: its
sections are parts switched by the kit's one strip (the address follows, the card reports `ride`); the charts share
one scrubber that moves the map's cursor and rewrites the three values without drawing a line again; a push that
brings no new read patches nothing; the saved laps are shown under the splits.
"""
from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.browser.unit.cycling.conftest import straight_track  # noqa: E402
from tests.browser.unit.cycling.test_the_card_draws_inside_its_frame import filled_view, phone_page  # noqa: E402,F401
from widgets.cycling import segments as SG, tracks  # noqa: E402

_HARNESS = """async ([base, det]) => {
  const host = document.getElementById('host');
  window.__states = []; window.__calls = [];
  const ctx = { device: async () => ({ details: async () => (window.__desk ? { platform: 'web', form: 'desktop', sensors: {} } : { sensors: {} }),
      location: async () => ({ error: 'x' }) }), t: null, lang: 'en',
    close() {}, top() {}, running: true, state: async (p) => { window.__states.push(p); return {}; },
    action: async (name, p) => { window.__calls.push([name, p]);
      if (name !== 'ride_detail') return { ok: true };
      if (!window.__hold) return det;
      return new Promise((ok) => { window.__release = () => ok({ ...det }); }); } };
  const mod = await import('/widgets/cycling/widget.js');
  let n = 100, last = base.ui;
  window.__show = async (ui) => { last = { ...ui, n: ++n }; await mod.render(host, { ...base, ui: last }, ctx); };
  window.__push = async (rev) => { if (rev) base = { ...base, saved_rev: rev }; await mod.render(host, { ...base, ui: last }, ctx); };   // the same address, pushed again
  await mod.render(host, base, ctx);
}"""


def _ride(cyc):
    track = straight_track(120, 6.0, hr=128, climb_per_pt=0.4, slow=(40, 70, 0.6))
    db = cyc._load()
    rid = SG._next_id(db, "session")
    db["sessions"].append({"id": rid, "status": "done", "name": "River loop", "started_at": track[0]["ts"],
                           "ended_at": track[-1]["ts"], "distance_km": 3.2, "duration_sec": 595, "avg_speed_kmh": 19.4,
                           "max_speed_kmh": 21.6, "avg_hr": 131, "max_hr": 134, "elevation_gain_m": 48,
                           "laps": [{"n": 1, "duration_sec": 300, "distance_km": 1.8}, {"n": 2, "duration_sec": 295, "distance_km": 1.4}]})
    cyc._save(db)
    tracks.append(rid, track)
    return rid, cyc.apply_action("ride_detail", {"ride": "River loop"})


def _state(page):
    page.wait_for_timeout(80)
    return page.evaluate("""() => { const h = document.querySelector('#host');
      const vis = (s) => [...h.querySelectorAll(s)].filter((e) => e.offsetParent !== null);
      return { screen: (window.__states.at(-1) || {}).screen, on: (h.querySelector('.cy-ptab.is-on') || {}).textContent,
        parts: vis('.cy-ptab').length, strip: h.querySelector('.cy-ptabs').getAttribute('role'), charts: vis('.cy-chart').length,
        vals: vis('.cy-chart-val').map((e) => e.textContent), stats: vis('.cy-stats-4 .cy-stat').length,
        zones: [...h.querySelectorAll('.cy-zbar.is-share .cy-zseg')].map((e) => e.getBoundingClientRect().width),
        zrows: [...h.querySelectorAll('.cy-zrow')].filter((e) => e.getBoundingClientRect().height > 0).length,
        loading: vis('.cy-muted').some((e) => e.textContent === 'Loading…'), laps: vis('.cy-split-n').map((e) => e.textContent).filter((t) => t.startsWith('Lap')),
        cursor: (() => { const c = h.querySelector('.cy-cursor'); return c && c.getAttribute('visibility') === 'visible' ? c.getAttribute('cx') + ',' + c.getAttribute('cy') : null; })(),
        reads: window.__calls.filter((c) => c[0] === 'ride_detail').length }; }""")


def test_the_ride_page_switches_its_parts_and_scrubs_without_drawing_again(cyc, phone_page):
    page = phone_page
    rid, det = _ride(cyc)
    assert det["ok"] and len(det["series"]) == 120 and det["zones"]
    hr = det["cols"].index("hr")
    for r in det["series"][50:60]:
        r[hr] = None                                                     # a hole in the heart rate
    page.evaluate(_HARNESS, [filled_view(cyc), det])
    page.evaluate("(r) => window.__show({view: 'ride', ride: r})", rid)
    s = _state(page)
    assert (s["screen"], s["on"], s["parts"], s["strip"], s["stats"]) == ("ride", "Figures", 4, "tablist", 8), s
    timed = [z["sec"] > 0 for z in det["zones"]]
    assert len(s["zones"]) == 5 and all(w > 0 for w, t in zip(s["zones"], timed) if t) and any(timed), s   # measured widths
    assert s["zrows"] == sum(timed) < 5, s                               # a zone with no time has no box
    assert s["cursor"] is None and s["charts"] == 0, s

    page.locator("#host .cy-ptab", has_text="Charts").click()
    s = _state(page)
    assert (s["screen"], s["on"], s["charts"]) == ("ride", "Charts", 3) and s["cursor"] is not None, s
    page.evaluate("""() => { window.__keep = [...document.querySelectorAll('#host .cy-chart-line, #host .cy-tile, #host .cy-band')];
      window.__pts = window.__keep.map((e) => e.getAttribute('points') || e.getAttribute('d')); }""")
    moves = page.evaluate("() => (document.querySelector('#host .cy-ch-hr .cy-chart-line').getAttribute('d').match(/M/g) || []).length")
    assert moves == 2, "the heart-rate line is not broken across its hole"
    before = s
    page.locator("#host .cy-charts").scroll_into_view_if_needed()
    box = page.locator("#host .cy-charts").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)   # pointer down/up: one scrub
    s = _state(page)
    assert s["vals"] != before["vals"] and s["cursor"] != before["cursor"], (before, s)
    page.evaluate("() => window.__push()")                                            # a push with no new read
    s2 = _state(page)
    assert s2["vals"] == s["vals"] and s2["reads"] == 1, s2
    same = page.evaluate("""() => { const now = [...document.querySelectorAll('#host .cy-chart-line, #host .cy-tile, #host .cy-band')];
      return now.length === window.__keep.length && now.every((e, i) => e === window.__keep[i] && (e.getAttribute('points') || e.getAttribute('d')) === window.__pts[i]); }""")
    assert same, "a scrub or a push drew a line or a tile again"
    # ANY saved ride moved (a rename elsewhere, a town filled in): while the new read is out the page keeps what it has
    page.evaluate("() => { window.__hold = true; window.__map = document.querySelector('#host .cy-mapbox-ride'); }")
    page.evaluate("() => window.__push('rev-2')")
    s3 = _state(page)
    kept = page.evaluate("""() => document.querySelector('#host .cy-mapbox-ride') === window.__map
      && document.querySelector('#host .cy-chart-line') === window.__keep.find((e) => e.matches('.cy-chart-line'))""")
    assert s3["reads"] == 2 and not s3["loading"] and s3["charts"] == 3 and kept, s3
    page.evaluate("() => window.__release()")
    s4 = _state(page)
    assert not s4["loading"] and s4["on"] == "Charts" and s4["charts"] == 3, s4

    page.locator("#host .cy-ptab", has_text="Splits").click()
    s = _state(page)
    assert s["on"] == "Splits" and s["laps"] == ["Lap 1", "Lap 2"] and s["cursor"] is None, s
    page.locator("#host .cy-ptab", has_text="Figures").click()
    assert _state(page)["on"] == "Figures"
    assert not page._errors, page._errors


def test_a_trim_is_marked_in_time_asked_once_undone_where_it_can_be_and_export_is_offered_only_on_a_desktop(cyc, phone_page):
    page = phone_page
    rid, det = _ride(cyc)
    det["trimmable"] = True
    page.evaluate(_HARNESS, [filled_view(cyc), det])
    page.evaluate("(r) => window.__show({view: 'ride', ride: r})", rid)
    _state(page)
    assert page.locator("#host .cy-btn2", has_text="Export GPX").count() == 0         # a phone: no file hand-off
    page.locator("#host .cy-ptab", has_text="Charts").click()
    _state(page)
    for frac, mark in ((0.3, "Start here"), (0.8, "End here")):
        page.locator("#host .cy-charts").scroll_into_view_if_needed()
        box = page.locator("#host .cy-charts").bounding_box()
        page.mouse.click(box["x"] + box["width"] * frac, box["y"] + box["height"] * 0.5)
        page.locator("#host .cy-trim .cy-btn2", has_text=mark).click()
    cut = page.locator("#host .cy-trim .cy-cta")
    cut.click()
    page.wait_for_timeout(60)
    assert not [c for c in page.evaluate("() => window.__calls") if c[0] == "trim_ride"]   # asked once first
    cut.click()
    page.wait_for_timeout(80)
    sent = [c[1] for c in page.evaluate("() => window.__calls") if c[0] == "trim_ride"]
    ts = {r[det["cols"].index("t")] for r in det["series"]}
    assert len(sent) == 1 and sent[0]["ride"] == str(rid), sent
    assert sent[0]["from_s"] in ts and sent[0]["to_s"] in ts and 0 < sent[0]["from_s"] < sent[0]["to_s"], sent   # TIME
    assert page.locator("#host .cy-trim .cy-btn2", has_text="Undo the cuts").count() == 0   # nothing to put back yet

    det["restorable"] = True                                                          # the way back, where there is one
    page.evaluate(_HARNESS, [{**filled_view(cyc), "saved_rev": "cut"}, det])          # the saved rides moved: read again
    page.evaluate("() => window.__show({view: 'history'})")
    page.evaluate("(r) => window.__show({view: 'ride', ride: r})", rid)
    _state(page)
    page.locator("#host .cy-ptab", has_text="Charts").click()
    undo = "() => { const b = document.querySelector('#host .cy-trim > .cy-btn2'); const t = b && b.textContent; if (b) b.click(); return t; }"
    page.wait_for_function("() => !!document.querySelector('#host .cy-trim > .cy-btn2')")
    assert page.evaluate(undo) == "Undo the cuts"
    page.wait_for_timeout(60)
    assert not [c for c in page.evaluate("() => window.__calls") if c[0] == "restore_ride"]   # asked once first
    page.evaluate(undo)
    page.wait_for_timeout(80)
    assert [c[1] for c in page.evaluate("() => window.__calls") if c[0] == "restore_ride"] == [{"ride": str(rid)}]

    page.evaluate("() => { window.__desk = true; }")                                  # a desktop browser
    page.evaluate("(r) => window.__show({view: 'history'})", rid)
    page.evaluate("(r) => window.__show({view: 'ride', ride: r})", rid)
    _state(page)
    page.locator("#host .cy-ptab", has_text="Figures").click()
    page.wait_for_timeout(80)
    page.locator("#host .cy-btn2", has_text="Export GPX").click()
    page.wait_for_timeout(80)
    assert [c for c in page.evaluate("() => window.__calls") if c[0] == "ride_gpx"]
    assert not page._errors, page._errors
