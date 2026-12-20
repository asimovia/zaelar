"""The map says what each screen pins, which place is picked and how close he looks (V2-884 C8 step 5).

A shared app: the computer can show the whole set while the phone is zoomed onto one pin. The brain read only the
store (`places`, `selected`) and could not tell a picked pin from one he had zoomed into by hand. The card says
`places` (how many pinned), `selected` (the picked one by name, "" = none) and `zoom` (his hand on +/−) after every
paint; `show`/`select` are `?ordered` on each screen until that screen acks them. Two screen pairs; the rendered card
through the real reporter into the real door. Invented places. Disarms (named in the test): the card that never
reports → a line nothing confirms; `selected` following only `selected` → a new set of places reads as the old pick;
the zoom not said on his hand → the line keeps the old zoom.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from voice import screens
from widgets import state, state_decl, state_render, store
from tests.browser.unit.widgets.state_card import card_page, click, deliver, mount, posts, push, settle  # noqa: F401
from tests.on_screen import show, unconfirmed

ENGINE = pathlib.Path(__file__).resolve().parents[4]
PAIRS = [("desktop:aaa", "mobile:bbb"), ("desktop:aaa", "desktop:bbb")]
PLACES = [{"name": "Casa Lumbre", "lat": 40.41, "lon": -3.70, "address": "Calle Inventada 1"},
          {"name": "Mesón del Arco", "lat": 40.42, "lon": -3.71, "address": "Plaza Inventada 2"}]


@pytest.fixture
def mapa(tmp_path, monkeypatch):
    from server import canvas_api
    from widgets.map import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    screens._reset_for_tests()
    store.save("map", {**data._load(), "places": PLACES, "selected": 0, "title": "Cenas"})

    def on(a, b):
        for d in (a, b):
            screens.attach(d)
        show({a: ["map"], b: ["map"]})
    yield data, on
    state._reset_for_tests()
    screens._reset_for_tests()


def _say(dev, n, full=False, **fields):
    return state.report("map", {"dev": dev, "mount": "m1", "n": n, "full": full or n == 1, "patch": fields,
                                "ack": state.stamp("map")})[0]


def test_the_map_declares_its_state_and_it_is_shared():
    man = json.loads((ENGINE / "widgets/map/manifest.json").read_text())
    assert man["screens"] == "shared" and state_decl.problem(man) is None and "adopt" not in json.dumps(man["state"])


@pytest.mark.parametrize("a,b", PAIRS)
def test_two_screens_each_its_pick_and_zoom_and_a_pick_waits_for_each_ack(mapa, a, b):
    data, on = mapa
    on(a, b)
    assert unconfirmed(state_render.clause("map"))
    assert _say(a, 1, places=2, selected="", zoom=12) == 200 and _say(b, 1, places=2, selected="", zoom=16) == 200
    assert state_render.clause("map", dev=a).endswith(": places=2, zoom=12")
    assert state_render.clause("map", dev=b).endswith(": places=2, zoom=16")
    assert data.apply_action("select", {"placeId": data.place_id(PLACES[1])})["ok"]
    for d in (a, b):
        assert "selected=?ordered" in state_render.clause("map", dev=d) and "places=?ordered" not in \
            state_render.clause("map", dev=d), f"select read wrong on {d}"
    assert _say(a, 2, full=True, places=2, selected="Mesón del Arco", zoom=12) == 200
    assert state_render.clause("map", dev=a).endswith(': places=2, selected="Mesón del Arco", zoom=12')
    assert "selected=?ordered" in state_render.clause("map", dev=b), "one screen's ack confirmed the other"
    db = data._load(); db["places"] = PLACES[:1]; store.save("map", db)                # a new set of places
    assert "selected=?ordered" in state_render.clause("map", dev=a), "a new set read as the old pick"


def test_the_rendered_map_says_its_pins_pick_and_zoom_through_the_door(mapa, card_page):
    data, on = mapa
    a, b = PAIRS[0]
    on(a, b)
    mount(card_page, "map", {**data.view_data(), "_rev": state.stamp("map")}, a)
    sent = posts(card_page)
    assert sent and sent[0]["full"] and sent[0]["patch"]["places"] == 2 and sent[0]["patch"]["selected"] == "", sent
    deliver("map", sent)
    z0 = sent[-1]["patch"]["zoom"] if "zoom" in sent[-1]["patch"] else sent[0]["patch"]["zoom"]
    click(card_page, ".mapctl button")                                                 # his hand: +
    sent = posts(card_page)
    assert sent and sent[-1]["patch"] == {"zoom": z0 + 1}, f"his zoom was not said: {sent}"
    deliver("map", sent)
    data.apply_action("select", {"placeId": data.place_id(PLACES[0])})                                      # the voice: pick the first
    push(card_page, {**data.view_data(), "_rev": state.stamp("map")})
    deliver("map", posts(card_page))
    assert f'selected="Casa Lumbre", zoom={z0 + 1}' in state_render.clause("map", dev=a), state_render.clause("map", dev=a)
    after = state_render.clause("map", dev=a)                       # the dust settles (step-5 audit P1-1)
    settle(card_page, "map")
    assert state_render.clause("map", dev=a) == after, "a previous paint spoke after the last one"


def test_a_resized_card_says_the_zoom_it_refitted(mapa, card_page):
    """Step-5 audit P3: with the camera at home, a resized card refits the zoom on relayout and the line kept the old
    one. The observer's relayout says it."""
    data, on = mapa
    a, b = PAIRS[0]
    on(a, b)
    mount(card_page, "map", {**data.view_data(), "_rev": state.stamp("map")}, a)
    settle(card_page, "map")
    z0 = state_render.read("map", dev=a)["surfaces"][0]["fields"]["zoom"]
    card_page.evaluate("() => { document.getElementById('w').style.width = '240px'; document.getElementById('w').style.height = '200px'; }")
    settle(card_page, "map")
    z1 = state_render.read("map", dev=a)["surfaces"][0]["fields"]["zoom"]
    assert z1 < z0, f"a narrower card refits the zoom and the line kept {z0}: {z1}"


@pytest.mark.parametrize("width,finish", [(340, "arrive"), (980, "stop")])
def test_the_map_follows_a_fix_and_stops_watching_on_stop(card_page, width, finish):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:nav")
    pg.evaluate("""width => {
      window.fix = null; window.stopped = false;
      window.__ctx.device = async () => ({ watchLocation(cb) {
        window.fix = cb; return () => { window.stopped = true; };
      }});
      window.__ctx.action = async () => ({ok:true, distance:220, duration:60, steps:[
        {type:'depart', name:'Road', points:[[1,2],[1,2.001]]},
        {type:'turn', modifier:'right', name:'Park', points:[[1,2.001],[1.001,2.001]]},
        {type:'arrive', name:'', points:[[1.001,2.001]]}
      ]});
      const w = document.getElementById('w');
      w.style.width = width + 'px';
      window.__mod.render(w, {places:[], guidance:{name:'Garden', lat:2.001, lon:1.001, trip:'a'}}, window.__ctx);
    }""", width)
    assert not pg.evaluate("() => !!window.fix"), "a shared screen must not turn its GPS on by itself"
    start = pg.get_by_role("button", name="Start GPS")
    assert start.is_disabled()
    pg.locator(".mapguide input[type=checkbox]").check(timeout=1500)
    start.click(timeout=1500)
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2,lon:1,accuracy:4})")
    pg.wait_for_selector(".mapguide:has-text('Turn right · Park')", timeout=2000)
    assert pg.locator(".mapview svg polyline:not(.maphalo)").count() == 1
    pg.evaluate("""() => {
      window.originalFix = window.fix;
      window.tiles = [...document.querySelectorAll(".maptile")];
    }""")
    pg.evaluate("() => window.fix({lat:2.00005,lon:1,accuracy:4})")
    assert pg.evaluate("() => window.tiles.some(tile => tile.isConnected)"), "a GPS fix reloaded the tile grid"
    for blue, ground in [("rgb(76, 154, 255)", "rgb(22, 25, 30)"), ("rgb(31, 94, 255)", "rgb(255, 255, 255)")]:
        colors = pg.evaluate("""([blue,ground]) => {
          const root = document.querySelector(".hb-map");
          root.style.setProperty("--hb-c-blue",blue);
          root.style.setProperty("--canvas",ground);
          return [...root.querySelectorAll(".maptrack polyline")].map(line => getComputedStyle(line).stroke);
        }""", [blue, ground])
        assert colors == [ground, blue]

    push(pg, {"_rev": 2, "places": [], "guidance": {"name": "Garden", "lat": 2.001, "lon": 1.001, "trip": "a"}})
    assert pg.evaluate("() => !window.stopped && window.originalFix === window.fix")
    assert "Park" in pg.locator(".mapguide").inner_text()
    assert pg.locator(".mapview svg polyline:not(.maphalo)").count() == 1
    pg.evaluate("() => document.querySelector('.mapview').style.display = 'none'")
    pg.wait_for_function("() => window.stopped", timeout=2500)
    pg.evaluate("""() => {
      window.stopped = false;
      window.__ctx.action = async action => ({ok:action !== 'directions'});
      document.querySelector('.mapview').style.display = '';
    }""")
    pg.wait_for_function("() => window.originalFix !== window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2.00005,lon:1,accuracy:4})")
    assert "Park" in pg.locator(".mapguide").inner_text()
    if finish == "arrive":
        pg.evaluate("() => window.fix({lat:2.001,lon:1.001,accuracy:4})")
        pg.wait_for_selector(".mapguide:has-text('Arrived')", timeout=2000)
    else:
        pg.get_by_role("button", name="Stop").click(timeout=1500)
        assert not pg.locator(".mapguide").count(), "a successful stop returns to the pins even before a push"
    assert pg.evaluate("() => window.stopped")


@pytest.mark.parametrize("return_leg", [[2.0002], [2.00097, 2.00094, 2.00091, 2.00088]])
def test_guidance_keeps_progress_on_the_same_road_back(card_page, return_leg):
    pg = card_page
    mount(pg, "map", {"places": []}, "desktop:nav")
    pg.evaluate("""() => {
      window.fix = null;
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async () => ({ok:true, distance:330, duration:60, steps:[
        {type:'depart', name:'Road', points:[[1,2],[1,2.001]]},
        {type:'turn', modifier:'uturn', name:'Return', points:[[1,2.001],[1,2]]},
        {type:'turn', modifier:'left', name:'Station', points:[[1,2],[1.001,2]]},
        {type:'arrive', name:'', points:[[1.001,2]]}
      ]});
      window.__mod.render(document.getElementById('w'),
        {places:[], guidance:{name:'Garden', lat:2, lon:1.001, trip:'b'}}, window.__ctx);
    }""")
    start = pg.get_by_role("button", name="Start GPS")
    assert start.is_disabled()
    pg.locator(".mapguide input[type=checkbox]").check(timeout=1500)
    start.click(timeout=1500)
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2.0002,lon:1,accuracy:4})")
    pg.wait_for_selector(".mapguide:has-text('Return')", timeout=2000)
    pg.evaluate("() => window.fix({lat:2.001,lon:1,accuracy:4})")
    for lat in return_leg:
        pg.evaluate("lat => window.fix({lat,lon:1,accuracy:4})", lat)
    assert "Station" in pg.locator(".mapguide").inner_text()


@pytest.mark.parametrize("gap", [0, 115])
def test_voice_reads_the_current_turn_only_while_guiding(card_page, mapa, gap):
    data, on = mapa
    dev, other = PAIRS[0]
    on(dev, other)
    assert data.apply_action("navigate", {"destination": "2.001,1.001"})["ok"]
    pg = card_page
    mount(pg, "map", {**data.view_data(), "_rev": state.stamp("map")}, dev)
    pg.evaluate("""gap => {
      window.fix = null;
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async () => ({ok:true, road_end_gap_m:gap, distance:220, duration:60, steps:[
        {type:'depart', name:'Road', points:[[1,2],[1,2.001]]},
        {type:'roundabout', modifier:'right', exit:3, name:'Park', points:[[1,2.001],[1.001,2.001]]},
        {type:'arrive', name:'', points:[[1.001,2.001]]}
      ]});
    }""", gap)
    start = pg.get_by_role("button", name="Start GPS")
    assert start.is_disabled()
    pg.locator(".mapguide input[type=checkbox]").check(timeout=1500)
    start.click(timeout=1500)
    pg.wait_for_function("() => !!window.fix", timeout=2000)

    def fix(lat, lon, accuracy=4):
        pg.evaluate("p => window.fix(p)", {"lat": lat, "lon": lon, "accuracy": accuracy})
        pg.wait_for_timeout(250)
        sent = posts(pg)
        assert all(status == 200 for status in deliver("map", sent))
        return state_render.read("map", dev=dev)["surfaces"][0]["fields"], sent

    fields, _ = fix(2, 1)
    assert fields["navigation"] == "guiding"
    assert fields["maneuver"] == "Exit 3 · Park"
    assert "Exit 3" in state_render.clause("map", dev=dev)
    assert "2.001" not in str(fields)
    _, sent = fix(2.00005, 1)
    assert not any("maneuver" in item["patch"] for item in sent)
    fields, _ = fix(2.00008, 1.003)
    assert fields["navigation"] == "routing" and not fields["maneuver"]
    fields, _ = fix(2.00008, 1, 100)
    assert fields["navigation"] == "locating" and not fields["maneuver"]
    fields, _ = fix(2.0002, 1)
    assert fields["maneuver"] == "Exit 3 · Park"
    fields, _ = fix(2.001, 1.001)
    assert fields["navigation"] == ("road_end" if gap else "arrived") and not fields["maneuver"]
    if gap:
        assert "115" in pg.locator(".mapguide").inner_text()


def test_saved_pin_aliases_device_and_safe_removal_are_shared_actions(card_page):
    pg = card_page
    data = {"places": [{**PLACES[0], "id": "p1"}], "selected": 1,
            "saved": [{"placeId": "s1", "name": "Park", "aliases": ["Picnic"], "address": "Green Road"}],
            "mode": "walking", "providers": [{"provider": "osrm", "status": "ok", "ms": 45}]}
    mount(pg, "map", data, "mobile:test")
    pg.evaluate("""() => {
      document.querySelector('#w').style.width='330px';
      window.acts = [];
      window.__ctx.device = async () => ({location: async () => ({lat:2,lon:1})});
      window.__ctx.action = async (n,p) => { window.acts.push([n,p]); return {ok:true}; };
    }""")
    pg.locator(".mapplanner > summary").click(timeout=1500)
    assert "Picnic" in pg.locator(".mapsaved").inner_text()
    assert pg.evaluate("() => document.querySelector('.mapdrawer').scrollWidth <= 330")
    pg.locator(".mapsaved .mapvisit").click(timeout=1500)
    assert pg.evaluate("() => window.acts.pop()") == ["navigate", {"placeId": "s1"}]
    pg.locator(".mapsaved .mapremove summary").click(timeout=1500)
    assert not pg.evaluate("() => window.acts")
    pg.locator(".mapsaved .mapremove button").click(timeout=1500)
    assert pg.evaluate("() => window.acts.pop()") == ["forget", {"placeId": "s1"}]
    pg.locator(".maplearn summary").click(timeout=1500)
    form = pg.locator(".maplearn form")
    form.locator("[name=name]").fill("Lake")
    form.locator("[name=aliases]").fill("North, South")
    form.locator("[value=pin]").click(timeout=1500)
    assert pg.evaluate("() => window.acts.pop()") == ["learn", {"name": "Lake", "aliases": ["North","South"], "placeId": "p1"}]
    form.locator("[name=name]").fill("Here")
    form.locator("[value=gps]").click(timeout=1500)
    assert pg.evaluate("() => window.acts.pop()") == ["learn", {"name":"Here", "aliases":[], "point":{"lat":2, "lon":1}}]
    pg.locator(".maporigin summary").click(timeout=1500)
    pg.locator(".maporigin [value=gps]").click(timeout=1500)
    assert pg.evaluate("() => window.acts.pop()")[0] == "set_origin"
    pg.locator(".mapservice summary").click(timeout=1500)
    assert "OSRM" in pg.locator(".mapservice").inner_text()


def test_transfer_to_an_external_provider_is_explicit_and_never_uses_gps(card_page):
    pg = card_page
    mount(pg, "map", {"places": [], "mode":"transit", "guidance":{"name":"Museum", "trip":"b",
          "lat":2, "lon":1, "mode":"transit", "origin":{"name":"Station","lat":1,"lon":1},
          "links":{"google":"https://www.google.com/maps/dir/?destination=Museum",
                   "apple":"https://maps.apple.com.example.org/"}}}, "desktop:test")
    assert not pg.get_by_role("button", name="Start GPS").count()
    assert "Station" in pg.locator(".mapguide").inner_text()
    assert "Museum" in pg.locator(".mapguide").inner_text()
    assert pg.locator(".maplinks a").count() == 1
    assert pg.locator(".maplinks a").get_attribute("rel") == "noopener noreferrer"


def test_saved_alias_reaches_the_chosen_travel_mode_on_a_narrow_spanish_card(mapa, card_page):
    data, on = mapa
    dev, other = PAIRS[0]
    on(dev, other)
    assert data.apply_action("learn", {"name":"Park", "aliases":["Picnic"], "point":{"lat":2, "lon":1}})["ok"]
    assert data.apply_action("set_origin", {"name":"Museum", "point":{"lat":3, "lon":2}})["ok"]
    pg = card_page
    mount(pg, "map", data.view_data(), dev, act=True)
    pack = json.loads((ENGINE / "i18n/genesis/es/ui.json").read_text())
    pg.evaluate("""pack => {
        document.querySelector('#w').style.width='320px';
        window.__ctx.t = (key, values) => Object.entries(values || {}).reduce(
          (s,[k,v]) => s.replace('{'+k+'}',v),pack[key] || key);
    }""", {k:v for k,v in pack.items() if k.startswith("widgets.map.")})
    push(pg, data.view_data())
    pg.locator(".maptools select").select_option("transit")
    pg.wait_for_selector(".maptools select:enabled",timeout=1500)
    assert data.view_data()["mode"] == "transit"
    pg.locator(".mapnav input").fill("Picnic")
    pg.locator(".mapnav button").click(timeout=1500)
    pg.wait_for_selector(".mapnav:not([aria-busy])",timeout=1500)
    trip = data.view_data()
    assert trip["guidance"]["name"] == "Park"
    push(pg, trip)
    assert "Enlaces desde Museum" in pg.locator(".mapguide").inner_text()
    assert pg.locator(".maplinks a").count() == 2
    assert pg.locator(".mapguide").evaluate("el => el.scrollWidth <= 320")
    assert pg.locator(".mapview").evaluate("el => el.clientHeight >= 350")


@pytest.mark.parametrize("language,label", [("en","Map and navigation"), ("es","Mapa y navegación")])
def test_the_map_keeps_its_spoken_aliases_in_both_languages(monkeypatch, language, label):
    from widgets import registry
    monkeypatch.setenv("ZAELAR_LANGUAGE", language)
    item = registry.widget_identity(json.loads((ENGINE / "widgets/map/manifest.json").read_text()))
    assert item["name"] == label
    assert {"map", "mapa"}.issubset(item["aliases"])


@pytest.mark.parametrize("outcome", ["declined", "offline", "accepted", "replaced"])
def test_stop_waits_for_the_matching_trip_receipt(card_page, outcome):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:nav")
    pg.evaluate("""() => {
      window.phases = [];
      window.__ctx.state = patch => phases.push(patch.navigation);
      window.trip = name => window.__mod.render(document.getElementById('w'),
        {places:[], guidance:{name, lat:2, lon:1, trip:name}}, window.__ctx);
      window.__ctx.action = (action, payload) => new Promise((resolve, reject) => {
        window.reply = result => result === 'offline' ? reject(new Error('offline')) :
          resolve({ok: result !== 'declined' && action === 'stop_navigation' && payload.trip === 'Garden'});
      });
      trip('Garden');
    }""")
    stop = pg.get_by_role("button", name="Stop")
    stop.click(timeout=1500)
    assert "idle" not in pg.evaluate("phases")
    assert stop.is_disabled()
    if outcome == "replaced":
        pg.evaluate("trip('Park')")
    pg.evaluate("result => reply(result)", outcome)
    if outcome == "accepted":
        assert pg.evaluate("phases.at(-1)") == "idle"
        assert not pg.locator(".mapguide").count()
    else:
        assert "idle" not in pg.evaluate("phases")
        assert pg.evaluate("phases.at(-1)") == ("ready" if outcome == "replaced" else "unavailable")
        assert stop.is_enabled()
