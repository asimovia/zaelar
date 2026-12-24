"""A guided trip is drawn in the view he chose, and only drawn (V2-980-T4).

- `set_view {driving|overview}` is one act for his words and his tap: it changes how the trip is drawn, never the route,
  its mode or its voice. It holds for the trip: repeating the order keeps it, a new trip opens in `driving`.
- `set_mode` is how he travels and `set_view` how the map is drawn: each one's description names the other.
- The card draws `overview` with the whole route in view and stops following; `driving` follows him again, with a
  zoom set by speed and the turn ahead and his +/- on top. It reports the view it draws (`report.view`).
- The camera's numbers (`js/drive.js`): his GPS course while moving, else the road's bearing, never the compass; a
  closer zoom in town and near a turn.
- On the card: his arrow glides between two fixes and turns the short way, a speed wavering around a zoom level's
  middle does not flip the raster's zoom, and the arrow is filled, edged and at least the size of the dot.
Disarms (named in the tests): a view the map does not have; a view with no trip; a trip changed by a view; the zoom
rounded with no margin (it flips with the speed); the arrow drawn at once on each fix.
"""
from __future__ import annotations

import pytest

from widgets import runtime, store
from tests.browser.unit.widgets.state_card import card_page, mount  # noqa: F401

DEV = "mobile:nav"


@pytest.fixture
def mapa(tmp_path, monkeypatch):
    from widgets.map import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(data, "_location_on", lambda: True)
    store.save("map", {**data._load(), "places": []})
    return data


def test_the_view_is_his_for_the_trip_and_changes_only_the_drawing(mapa):
    assert mapa.apply_action("set_view", {"view": "overview"})["error"] == "no_route_guided", "a view with no trip"
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    before = store.load("map", {})["guidance"]
    assert mapa.apply_action("set_view", {"view": "tilted"})["error"] == "bad_view", "a view the map does not have"
    assert mapa.apply_action("set_view", {"view": "overview"}) == {"ok": True, "view": "overview"}
    after = store.load("map", {})["guidance"]
    assert after.pop("view") == "overview" and after == before, "a view changes the drawing, never the trip"
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    assert store.load("map", {})["guidance"]["view"] == "overview", "repeating the order keeps his view"
    assert mapa.apply_action("navigate", {"destination": "3.001,1.001", "dev": DEV})["ok"]
    assert "view" not in store.load("map", {})["guidance"], "a new trip opens in the driving view"


def test_how_he_travels_and_how_it_is_drawn_name_each_other():
    acts = runtime.get("map")["actions"]
    assert acts["set_view"]["on"] == ["route"] and acts["set_view"]["done_when"]["field"] == "report.view"
    assert "set_mode" in acts["set_view"]["desc"] and "set_view" in acts["set_mode"]["desc"]


def _drive(pg):
    """The page's own `js/drive.js`, as the card imports it."""
    pg.evaluate("async o => { window.__drive = await import(o + '/widgets/map/js/drive.js'); }", pg._hb_origin)


def test_the_camera_reads_his_course_the_road_and_the_turn(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, DEV)
    _drive(pg)
    got = pg.evaluate("""() => { const d = window.__drive; return {
      moving: d.course({speed: 14, heading: 92}, 10), slow: d.course({speed: 1, heading: 200}, 10),
      none: d.course({speed: 0}, null), north: d.bearing([1, 2], [1, 2.001]), east: d.bearing([1, 2], [1.001, 2]),
      town: d.zoomFor(8, 2000), motorway: d.zoomFor(33, 5000), turn: d.zoomFor(33, 50), plus: d.zoomFor(8, 2000, 1)}; }""")
    assert got["moving"] == 92 and got["slow"] == 10 and got["none"] is None, "his course moving, the road's when slow"
    assert round(got["north"]) == 0 and round(got["east"]) == 90
    assert got["motorway"] < got["town"] and got["turn"] > got["motorway"], "wider when fast, closer at a turn"
    assert got["plus"] == pytest.approx(got["town"] + 1), "his +/- is an offset on the driving zoom"


_TRIP = {"name": "Garden", "lat": 2.03, "lon": 1.01, "trip": "t1", "dev": DEV}
_ROUTE = """{ok:true, route:'r1', distance:4500, duration:400, steps:[
  {type:'depart', name:'Road', points:[[1,2],[1,2.03]]},
  {type:'turn', modifier:'right', name:'Park', points:[[1,2.03],[1.01,2.03]]},
  {type:'arrive', name:'', points:[[1.01,2.03]]}]}"""


def test_the_card_draws_the_view_he_chose_and_reports_it(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""([trip, route]) => {
      window.reports = []; window.acts = [];
      window.__ctx.state = patch => { window.reports.push(patch); };
      window.__ctx.screen = async () => 'mobile:nav';
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async (name, p) => (window.acts.push([name, p]),
        name === 'directions' ? eval('(' + route + ')') : {ok: true});
      window.draw = view => window.__mod.render(document.getElementById('w'), {places: [], guidance: {...trip, view}}, window.__ctx);
      window.draw(undefined);
    }""", [_TRIP, _ROUTE])
    pg.wait_for_function("() => !!window.fix", timeout=3000)
    pg.evaluate("() => window.fix({lat: 2.0001, lon: 1, accuracy: 4, speed: 12, heading: 0})")
    pg.wait_for_timeout(300)
    seen = lambda: pg.evaluate("() => window.reports.filter(r => 'view' in r).at(-1)")  # noqa: E731
    assert seen()["view"] == "driving" and seen()["navigation"] == "guiding"
    pg.locator(".mapview-switch").click()
    assert pg.evaluate("() => window.acts.at(-1)") == ["set_view", {"view": "overview"}], "his tap, the same door"
    pg.evaluate("() => window.draw('overview')")                 # the data push that act causes
    pg.wait_for_timeout(200)
    assert seen()["view"] == "overview"
    ends = pg.evaluate("""() => { const v = document.querySelector('.mapview').getBoundingClientRect();
      const pts = document.querySelector('.maptrack polyline').getAttribute('points').trim().split(' ').map(p => p.split(',').map(Number));
      return pts.every(([x, y]) => x >= 0 && y >= 0 && x <= v.width && y <= v.height); }""")
    assert ends, "the whole route is in view"
    assert seen()["zoom"] < 15, "framed wider than any driving zoom"
    pg.evaluate("() => window.draw('driving')")
    pg.wait_for_timeout(200)
    assert seen()["view"] == "driving" and seen()["zoom"] >= 15, "back to following, at a driving zoom"


def _guided(pg, view="driving"):
    """The card guiding the long route on its own screen, fixes fed by the test (`window.fix`)."""
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""([trip, route, view]) => {
      window.reports = [];
      window.__ctx.state = patch => { window.reports.push(patch); };
      window.__ctx.screen = async () => 'mobile:nav';
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async (name) => name === 'directions' ? eval('(' + route + ')') : {ok: true};
      window.__mod.render(document.getElementById('w'), {places: [], guidance: {...trip, view}}, window.__ctx);
    }""", [_TRIP, _ROUTE, view])
    pg.wait_for_function("() => !!window.fix", timeout=3000)


_ARROW = """() => { const a = document.querySelector('.maptrack .maparrow'); if(!a) return null;
  const m = /translate\\(([-\\d.]+) ([-\\d.]+)\\) rotate\\(([-\\d.]+)\\)/.exec(a.getAttribute('transform'));
  const b = a.getBoundingClientRect(), c = getComputedStyle(a);
  return {x: +m[1], y: +m[2], up: +m[3], w: b.width, h: b.height, fill: c.fill, stroke: c.stroke}; }"""


def test_his_arrow_glides_between_fixes_on_the_card_and_turns_the_short_way(card_page):
    pg = card_page
    _guided(pg, "overview")                                  # the camera stays: the arrow is what moves
    pg.evaluate("() => window.fix({lat: 2.0001, lon: 1, accuracy: 4, speed: 12, heading: 350})")
    pg.wait_for_timeout(1200)
    a = pg.evaluate(_ARROW)
    pg.evaluate("() => window.fix({lat: 2.0021, lon: 1, accuracy: 4, speed: 12, heading: 10})")   # ~220 m on
    pg.wait_for_timeout(250)
    mid = pg.evaluate(_ARROW)
    pg.wait_for_timeout(1500)
    b = pg.evaluate(_ARROW)
    assert b["y"] < mid["y"] < a["y"], f"between two fixes the arrow is between them: {a} {mid} {b}"
    assert mid["up"] > 350 or mid["up"] < 10, "350° to 10° turns through north"
    assert b["up"] == pytest.approx(10)


def test_a_wavering_speed_does_not_flip_the_zoom(card_page):
    pg = card_page
    _guided(pg)
    zooms = []
    for i in range(10):                                      # around 36 km/h, where the driving zoom is 16.5
        pg.evaluate("s => window.fix({lat: 2.0001, lon: 1, accuracy: 4, speed: s, heading: 0})", 9.6 if i % 2 else 10.4)
        pg.wait_for_timeout(120)
        zooms.append(pg.evaluate("() => document.getElementById('w')._hbMapCam.z"))
    assert sum(a != b for a, b in zip(zooms, zooms[1:])) == 0, f"the zoom held its level: {zooms}"
    pg.evaluate("() => window.fix({lat: 2.0001, lon: 1, accuracy: 4, speed: 33, heading: 0})")   # a motorway: it moves
    pg.wait_for_timeout(150)
    assert pg.evaluate("() => document.getElementById('w')._hbMapCam.z") < zooms[-1]


def test_his_arrow_reads_at_a_glance(card_page):
    pg = card_page
    _guided(pg)
    pg.evaluate("() => window.fix({lat: 2.0001, lon: 1, accuracy: 4, speed: 12, heading: 0})")
    pg.wait_for_timeout(300)
    a = pg.evaluate(_ARROW)
    assert a and min(a["w"], a["h"]) >= 22, f"filled and at least the dot's size: {a}"
    assert a["stroke"] in ("rgb(255, 255, 255)", "#fff"), "a light edge over any tile"
    assert not pg.evaluate("() => !!document.querySelector('.maptrack circle:not(.mapzone):not([display=none])')"), "the arrow, not a dot"


def test_a_frame_only_slides_the_drawing_it_never_redraws_the_route(card_page):
    pg = card_page
    _guided(pg)
    pg.evaluate("() => window.fix({lat: 2.0001, lon: 1, accuracy: 4, speed: 12, heading: 0})")
    pg.wait_for_timeout(1200)
    pg.evaluate("""() => { window.__line = document.querySelector('.maptrack polyline'); window.__moved = [];
      const layer = document.querySelector('.maplayer');
      new MutationObserver(() => window.__moved.push(layer.style.transform)).observe(layer, {attributes: true}); }""")
    pg.evaluate("() => window.fix({lat: 2.0003, lon: 1, accuracy: 4, speed: 12, heading: 0})")   # its whole drawing
    pg.evaluate("() => { window.__line = document.querySelector('.maptrack polyline'); window.__moved = []; }")
    pg.wait_for_timeout(400)                                 # frames of the glide that follows
    got = pg.evaluate("() => ({same: window.__line === document.querySelector('.maptrack polyline'),"
                      " slid: window.__moved.filter(t => t.startsWith('translate')).length})")
    assert got["slid"] >= 3, f"the frames slide the layer: {got}"
    assert got["same"], "a frame never draws the route line again"
    edge = pg.evaluate("""() => { const v = document.querySelector('.mapview'), a = v.querySelector(':scope > .mapattr');
      const layer = document.querySelector('.maplayer'), svg = layer.querySelector('.maptrack');
      const before = a.getBoundingClientRect().top;
      layer.style.transform = 'translate(0px,-120px)';      // slid as a glide does, past the view's edge
      return {line: getComputedStyle(svg).overflow, attrStays: a.getBoundingClientRect().top === before,
              attrInLayer: !!layer.querySelector('.mapattr')}; }""")
    assert edge["line"] == "visible", "a slid route line is not cut at the drawing's old edge"
    assert edge["attrStays"] and not edge["attrInLayer"], "the attribution stays fixed on the view"


def test_each_tap_of_his_zoom_moves_exactly_one_level(card_page):
    pg = card_page
    _guided(pg)
    z = lambda: pg.evaluate("() => document.getElementById('w')._hbMapCam.z")  # noqa: E731
    pg.evaluate("() => window.fix({lat: 2.0001, lon: 1, accuracy: 4, speed: 8, heading: 0})")      # 16.8: level 17
    pg.wait_for_timeout(300)
    pg.evaluate("() => window.fix({lat: 2.0002, lon: 1, accuracy: 4, speed: 11.5, heading: 0})")   # 16.3: held at 17
    pg.wait_for_timeout(300)
    assert z() == 17
    seen = []
    for name in ("Zoom in", "Zoom out", "Zoom out"):
        pg.get_by_role("button", name=name).click()
        pg.wait_for_timeout(150)
        seen.append(z())
    assert seen == [18, 17, 16], f"each tap one level: {seen}"
