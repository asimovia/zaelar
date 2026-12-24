"""His places: saved from where he is on a trip, and said on the way when he asked to be told (V2-980-T6).

- `learn here` takes the trip's last beat only when he is stopped or it is seconds old (moving: refused, «when you
  stop»); with no trip it is refused. With no name of his the place takes the road's, numbered without asking him,
  and keeps the way he was going there. Its position goes to disk because he asked; the trip's stays in memory.
- `tell` says it on the way; «don't tell me about X» changes only that one, told apart by its number.
- Ahead, a place with `tell` within 400 m of the line and on his side is an item of its own (not a source: no gap):
  never across the motorway, beside the route's start, at his destination or behind him.
- On the card it is said once, about 3 km ahead, alone, through `announce` kind place (his mute keeps it quiet).
Disarms (named in the tests): a moving beat 30 s old taken; the way not compared; the ends not left out; the place
grouped with an alert.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from widgets.map import beside, navigation, places, roads
from tests.browser.unit.widgets.state_card import card_page, mount, push  # noqa: F401

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone(timedelta(hours=1))).timestamp()
LINE = [[-3.0, round(40.0 + i * 0.001, 3)] for i in range(301)]          # the A-9 north, 40.000 → 40.300
STEPS = [{"name": "Autovía", "ref": "A-9", "type": "depart", "modifier": "", "exit": None, "points": LINE},
         {"name": "", "ref": "", "type": "arrive", "modifier": "", "exit": None, "points": [LINE[-1]]}]
DEV = "mobile:nav"
EAST = -2.997                     # ~255 m east of the line: a service area on his side going north


@pytest.fixture
def trip(monkeypatch):
    clock = [NOW]
    monkeypatch.setattr(navigation.time, "time", lambda: clock[0])
    monkeypatch.setattr(places, "_text", lambda key, fallback: fallback)
    navigation._HERE.clear()
    navigation._remember("r1", STEPS)
    db = {"guidance": {"trip": "t1", "dev": DEV, "name": "North", "lat": 40.3, "lon": -3.0, "mode": "driving"},
          "saved": [], "places": [], "mode": "driving", "origin": None, "updated": 1}
    def beat(lat, stopped=False):
        return navigation.trip_act("road_beat", db, {"trip": "t1", "route": "r1", "dev": DEV, "stopped": stopped,
                                   "at": {"lat": lat, "lon": EAST}}, get=None, stamp=lambda x: 1, save=lambda _: None,
                                   location_on=lambda: True, fetch=lambda url, **_: {"status": 503, "text": ""})
    def learn(p, action="learn"):
        try:
            return places.change(action, db, p, lambda row: row.get("id"), lambda a: {"lat": 40.1, "lon": EAST}, None,
                                 lambda x: 1)
        except places.Refusal as exc:
            return {"refused": str(exc)}
    yield db, clock, beat, learn
    navigation._HERE.clear()


def test_save_where_he_is_only_stopped_or_seconds_old_and_named_by_his_road(trip):
    db, clock, beat, learn = trip
    assert learn({"here": True}) == {"refused": "here_unknown"}, "a trip with no beat yet: when you stop"
    beat(40.15)
    clock[0] += 30
    assert learn({"here": True}) == {"refused": "here_unknown"}, "moving, a beat 30 s old is not where he is"
    beat(40.15, stopped=True)
    clock[0] += 45                                          # stopped, its beat under a minute old: where he is
    first = learn({"here": True})["place"]
    assert first["name"] == "Stop on the A-9" and first["way"] == 0 and first["tell"] is True, first
    assert (first["lat"], first["lon"]) == (40.15, EAST)
    beat(40.2)                                              # moving again, a beat seconds old
    clock[0] += 5
    second = learn({"here": True})["place"]
    assert second["name"] == "Stop on the A-9 2", "two stops on one road, told apart without asking him"
    assert learn({"here": True, "name": "Área de Medinaceli"})["place"]["name"] == "Área de Medinaceli"
    assert "at" not in db["guidance"], "the trip's position stays in memory: only the place he asked for is saved"


def test_with_no_trip_where_he_is_is_refused_and_said(trip):
    db, _, _, learn = trip
    db.pop("guidance")
    assert learn({"here": True}) == {"refused": "here_no_trip"}


def test_dont_tell_me_about_one_changes_only_that_one(trip):
    """«No me avises de X» / «avísame de X»: his setting on that one place (`place_voice`), by id or by its saved name;
    a name he has not saved is refused; `learn` never sets it — where he is is told, any other place not until he asks."""
    db, clock, beat, learn = trip
    beat(40.15, stopped=True)
    learn({"here": True})
    learn({"here": True})
    one, two = db["saved"]
    quiet = learn({"placeId": two["placeId"]}, "quiet_place")
    assert quiet["place"]["tell"] is False and quiet["told_on_route"] is False, "his receipt says it will not be told"
    assert one["tell"] is True and two["tell"] is False and two["way"] == 0, "the other kept, its way kept"
    assert learn({"name": "stop on the a-9"}, "quiet_place")["place"] is one and one["tell"] is False, "by its name"
    assert learn({"name": "Ana's house"}, "tell_place") == {"refused": "place_not_saved"}, "not his: refused, said"
    assert len(db["saved"]) == 2
    home = learn({"address": "Calle Mayor 1", "name": "Home", "tell": True})
    assert home["told_on_route"] is False and home["place"]["tell"] is False, "learn never takes a tell: not until he asks"
    told = learn({"name": "Home"}, "tell_place")
    assert told["told_on_route"] is True and "will announce" in told["status"], "a setting, never «passed»"
    assert learn({"placeId": home["place"]["placeId"], "name": "Home", "aliases": ["casa"]})["place"]["tell"] is True, \
        "an edit keeps his setting"


def _place(name, lat, lon=EAST, way=0, tell=True):
    return {"placeId": f"plc_{name}", "name": name, "aliases": [], "lat": lat, "lon": lon, "tell": tell,
            **({"way": way} if way is not None else {})}


def test_ahead_his_places_on_his_side_never_at_the_ends_or_behind():
    route = roads.prepare(STEPS)
    saved = [_place("area", 40.15), _place("across", 40.16, lon=-3.003, way=180), _place("quiet", 40.17, tell=False),
             _place("home", 40.0005), _place("work", 40.2995), _place("mum", 40.25), _place("passed", 40.05),
             _place("by address", 40.18, way=None)]
    here = roads.position(route, (40.1, -3.0))
    got = {x["name"]: x for x in beside.places(route, here, saved, [(40.25, -3.0)])}
    assert set(got) == {"area", "by address"}, sorted(got)
    assert got["area"]["way"] == "yours" and 5500 <= got["area"]["ahead"] <= 5600 and got["area"]["reach"] == 3000
    assert got["by address"]["way"] == "unconfirmed", "saved by address: no way of his, still on his route"


def test_the_heartbeat_gives_his_places_and_no_gap_for_them(trip):
    db, _, beat, _ = trip
    db["saved"] = [_place("area", 40.15)]
    got = beat(40.1)
    assert [x["id"] for x in got["items"]] == ["place:plc_area"], got["items"]
    assert all(g["gives"] != "place" for g in got["gaps"]), "a place is no source: it counts in no gap"
    told = navigation.trip_act("road_ahead", db, {}, get=None, stamp=lambda x: 1, save=lambda _: None,
                               location_on=lambda: True, fetch=lambda url, **_: {"status": 503, "text": ""})
    assert told["ahead"][0] == {"what": "his saved place «area»", "km_ahead": 5.6}, "his place: its name and distance"


def test_on_the_card_his_place_is_said_once_about_3_km_ahead_alone(card_page):
    # at 216 km/h an alert's minute (3.6 km) reaches 200 m past his place before the place's own 3 km: still apart
    pg = card_page
    route = {"ok": True, "route": "r1", "distance": 33000, "duration": 1300, "steps": STEPS}
    place = beside.places(roads.prepare(STEPS), roads.position(roads.prepare(STEPS), None), [_place("Área Norte", 40.15)],
                         [])[0]
    alert = {"id": "dgt:a", "kind": "accident", "road": "A-9", "way": "yours", "lat": 40.152, "lon": -3.0,
             "left": place["left"] - 200, "end": place["left"] - 200, "inside": False, "ahead": 0, "since": None,
             "source": "DGT", "said": True}
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""([route, items]) => {
      window.said = []; window.beats = [];
      window.__ctx.screen = async () => 'mobile:nav';
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async (name, p) => name === 'directions' ? route
        : name === 'road_beat' ? (window.beats.push(p), {ok: true, items})
        : (name === 'announce' && p.kind && p.kind !== 'guidance' && window.said.push(p), {ok: true});
      window.__mod.render(document.getElementById('w'), {places: [], guidance: {name: 'North', lat: 40.3, lon: -3.0,
        trip: 't1', dev: 'mobile:nav', mode: 'driving'}}, window.__ctx);
    }""", [route, [place, alert]])
    pg.wait_for_function("() => !!window.fix", timeout=3000)
    heard = []
    for i in range(0, 200):
        lat = round(40.0 + i * 0.001, 3)
        for _ in range(2 if i < 3 else 1):
            pg.evaluate("f => window.fix(f)", {"lat": lat, "lon": -3.0, "accuracy": 5, "speed": 60, "heading": 0})
            pg.wait_for_timeout(15)
        heard += [{**s, "at": lat} for s in pg.evaluate("n => window.said.slice(n)", len(heard))]
    mine = [h for h in heard if h["kind"] == "place"]
    assert len(mine) == 1 and mine[0]["text"].replace(",", ".") in ("In 3 km: Área Norte", "In 2.9 km: Área Norte"), mine
    assert 40.122 <= mine[0]["at"] <= 40.125, "said once, as it comes within 3 km (fixes every ~111 m)"
    assert [h["step"] for h in heard if h["kind"] == "alert"] == ["dgt:a"], "the alert apart: never one warning with it"


def test_the_screen_beats_when_he_stops_and_when_he_moves_again(card_page):
    pg = card_page
    route = {"ok": True, "route": "r1", "distance": 33000, "duration": 1300, "steps": STEPS}
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""(route) => {
      window.beats = []; let now = 1_000_000; Date.now = () => now; window.tick = ms => { now += ms; };
      window.__ctx.screen = async () => 'mobile:nav';
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async (name, p) => name === 'directions' ? route
        : name === 'road_beat' ? (window.beats.push(p.stopped), {ok: true, items: []}) : {ok: true};
      window.__mod.render(document.getElementById('w'), {places: [], guidance: {name: 'North', lat: 40.3, lon: -3.0,
        trip: 't1', dev: 'mobile:nav', mode: 'driving'}}, window.__ctx);
    }""", route)
    pg.wait_for_function("() => !!window.fix", timeout=3000)
    def fix(speed, ms=2000):
        pg.evaluate("([ms, f]) => { window.tick(ms); window.fix(f); }", [ms, {"lat": 40.05, "lon": -3.0, "accuracy": 5,
                                                                          "speed": speed, "heading": 0}])
        pg.wait_for_timeout(30)
    for _ in range(3):
        fix(25)
    for _ in range(8):                                       # under 1 m/s: a stop beat once 15 s passed since the last
        fix(0)
    for _ in range(3):
        fix(15)
    beats = pg.evaluate("() => window.beats")
    assert beats[0] is False and beats.count(True) == 1 and beats[-1] is False and len(beats) == 3, beats


def test_a_browser_that_never_gives_speed_is_not_stopped_while_he_drives(card_page):
    """`speed: null` on every fix: unknown is never «stopped»; his speed is read off his metres along the route."""
    pg = card_page
    route = {"ok": True, "route": "r1", "distance": 33000, "duration": 1300, "steps": STEPS}
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""(route) => {
      window.beats = []; let now = 1_000_000; Date.now = () => now; window.tick = ms => { now += ms; };
      window.__ctx.screen = async () => 'mobile:nav';
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async (name, p) => name === 'directions' ? route
        : name === 'road_beat' ? (window.beats.push(p.stopped), {ok: true, items: []}) : {ok: true};
      window.__mod.render(document.getElementById('w'), {places: [], guidance: {name: 'North', lat: 40.3, lon: -3.0,
        trip: 't1', dev: 'mobile:nav', mode: 'driving'}}, window.__ctx);
    }""", route)
    pg.wait_for_function("() => !!window.fix", timeout=3000)
    lat = 40.02
    def fix(step_m, ms=2000):
        nonlocal lat
        lat += step_m / 111_195
        pg.evaluate("([ms, f]) => { window.tick(ms); window.fix(f); }", [ms, {"lat": lat, "lon": -3.0, "accuracy": 5,
                                                                          "speed": None, "heading": None}])
        pg.wait_for_timeout(30)
    for _ in range(15):                                      # 30 s at 25 m/s, no speed given
        fix(50)
    assert True not in pg.evaluate("() => window.beats"), "driving with no speed given never reads as stopped"
    for _ in range(12):                                      # 24 s standing still
        fix(0)
    for _ in range(6):                                       # off again
        fix(50)
    beats = pg.evaluate("() => window.beats")
    assert beats.count(True) == 1 and beats[-1] is False, beats


@pytest.fixture
def his_store(tmp_path, monkeypatch):
    from widgets import state, store
    from widgets.map import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    old = {"placeId": "plc_old00001", "name": "Área Norte", "aliases": [], "address": "", "lat": 40.1, "lon": EAST}
    store.save("map", {**data._load(), "saved": [old]})        # saved before this change: it has no `tell`
    yield data
    state._reset_for_tests()


def test_on_the_card_each_saved_place_has_its_notice_toggle(his_store, card_page):
    """Voice does not reach «no me avises de X» today: the card's own button does, on every saved place."""
    data = his_store
    pg = card_page
    mount(pg, "map", data.view_data(), DEV, act=True)
    button = "article.mapsaved button.mapnotice"
    pg.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = true)")
    assert pg.get_attribute(button, "aria-pressed") == "false" and pg.inner_text(button) == "Notice on the way: off"
    assert pg.inner_text("article.mapsaved small") == "", "saved before, by no `here`: nothing said of where"
    pg.click(button)
    pg.wait_for_timeout(300)
    assert data._load()["saved"][0]["tell"] is True, "the place itself changed"
    push(pg, data.view_data())
    pg.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = true)")
    assert pg.get_attribute(button, "aria-pressed") == "true" and pg.inner_text(button) == "Notice on the way: on"
    pg.click(button)
    pg.wait_for_timeout(300)
    assert data._load()["saved"][0]["tell"] is False and len(data._load()["saved"]) == 1, "quiet: it stays saved"


def test_a_stop_is_where_he_is_only_while_the_screen_keeps_beating(trip):
    """Stopped, the screen beats every 30 s; a stop whose last beat is over 60 s old is not where he is: a screen that
    went silent (locked, then he drove off) is refused and said, never his point of minutes ago."""
    db, clock, beat, learn = trip
    beat(40.15, stopped=True)
    clock[0] += 45
    assert learn({"here": True})["place"]["name"] == "Stop on the A-9", "a beat 45 s old, stopped: where he is"
    clock[0] += 30                                           # 75 s with no beat
    assert learn({"here": True}) == {"refused": "here_unknown"}, "a silent screen is no stop"


def test_stopped_the_screen_beats_every_30_s_and_a_lost_state_beat_is_sent_again_at_once(card_page):
    """The beat of «moving again» lost (a tunnel): sent again within 5 s, never three minutes later, and one at a
    time; stopped, a beat every 30 s, so the engine's 60 s holds while he stands."""
    pg = card_page
    route = {"ok": True, "route": "r1", "distance": 33000, "duration": 1300, "steps": STEPS}
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""(route) => {
      window.beats = []; window.fail = false; window.open = 0; window.most = 0;
      let now = 1_000_000; Date.now = () => now; window.tick = ms => { now += ms; };
      window.__ctx.screen = async () => 'mobile:nav';
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async (name, p) => {
        if(name === 'directions') return route;
        if(name !== 'road_beat') return {ok: true};
        window.open++; window.most = Math.max(window.most, window.open);
        await new Promise(r => setTimeout(r, 5)); window.open--;
        window.beats.push([p.stopped, window.fail]);
        if(window.fail) throw new Error('no network');
        return {ok: true, items: []};
      };
      window.__mod.render(document.getElementById('w'), {places: [], guidance: {name: 'North', lat: 40.3, lon: -3.0,
        trip: 't1', dev: 'mobile:nav', mode: 'driving'}}, window.__ctx);
    }""", route)
    pg.wait_for_function("() => !!window.fix", timeout=3000)
    def fix(speed, ms=2000):
        pg.evaluate("([ms, f]) => { window.tick(ms); window.fix(f); }", [ms, {"lat": 40.05, "lon": -3.0, "accuracy": 5,
                                                                          "speed": speed, "heading": 0}])
        pg.wait_for_timeout(30)
    fix(25)
    for _ in range(9):                                       # 18 s standing: the stop beat
        fix(0)
    for _ in range(16):                                      # 32 s more standing: one more beat, every 30 s
        fix(0)
    stops = [b for b in pg.evaluate("() => window.beats") if b[0] is True]
    assert len(stops) == 2, pg.evaluate("() => window.beats")
    pg.evaluate("() => { window.fail = true; }")
    fix(15)                                                  # off again: its beat lost
    pg.evaluate("() => { window.fail = false; }")
    fix(15, 5000)                                            # the next fix past the 5 s between tries
    beats = pg.evaluate("() => window.beats")
    assert beats[-2:] == [[False, True], [False, False]], beats
    assert pg.evaluate("() => window.most") == 1, "one beat at a time"


def test_a_beat_the_engine_refuses_is_tried_again_every_5_s_never_on_every_fix(card_page):
    """The engine answering no (`location_off`) while he stands: the stop's beat goes at once, then at most every 5 s,
    never once a second on every fix."""
    pg = card_page
    route = {"ok": True, "route": "r1", "distance": 33000, "duration": 1300, "steps": STEPS}
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""(route) => {
      window.beats = []; let now = 1_000_000; Date.now = () => now; window.tick = ms => { now += ms; };
      window.__ctx.screen = async () => 'mobile:nav';
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async (name, p) => name === 'directions' ? route
        : name === 'road_beat' ? (window.beats.push([now, p.stopped]), {ok: false, error: 'location_off'}) : {ok: true};
      window.__mod.render(document.getElementById('w'), {places: [], guidance: {name: 'North', lat: 40.3, lon: -3.0,
        trip: 't1', dev: 'mobile:nav', mode: 'driving'}}, window.__ctx);
    }""", route)
    pg.wait_for_function("() => !!window.fix", timeout=3000)
    def fix(speed):
        pg.evaluate("([ms, f]) => { window.tick(ms); window.fix(f); }", [1000, {"lat": 40.05, "lon": -3.0, "accuracy": 5,
                                                                          "speed": speed, "heading": 0}])
        pg.wait_for_timeout(20)
    for _ in range(16):                                      # 16 s driving: past the stop-and-go gap
        fix(25)
    start = pg.evaluate("() => window.beats.length")
    fix(0)                                                   # he stops: its beat at once
    first = pg.evaluate("() => window.beats.at(-1)")
    for _ in range(29):                                      # 30 s standing, a fix a second, every beat refused
        fix(0)
    stops = pg.evaluate("() => window.beats").__getitem__(slice(start, None))
    assert stops[0] == first and first[1] is True, stops
    assert 5 <= len(stops) <= 7, f"{len(stops)} beats in 30 s"


def test_in_the_saved_list_a_place_saved_where_he_was_says_so(his_store, card_page):
    """A `here` save has no address: its row says «Saved where you were», so a wrong one is seen and fixed there."""
    data = his_store
    db = data._load()
    db["saved"].append({"placeId": "plc_here0001", "name": "Ana's house", "aliases": [], "address": "", "lat": 40.2,
                        "lon": EAST, "tell": True, "way": None})
    from widgets import store
    store.save("map", db)
    mount(card_page, "map", data.view_data(), DEV)
    rows = card_page.eval_on_selector_all("article.mapsaved", "a => a.map(x => [x.querySelector('strong').textContent, x.querySelector('small').textContent])")
    assert rows == [["Área Norte", ""], ["Ana's house", "Saved where you were"]], rows


@pytest.mark.parametrize("way", [90, None])
def test_renaming_a_place_saved_where_he_was_keeps_its_way_and_a_new_point_drops_it(trip, way):
    """A rename or new aliases keep the place's point and so its way («Parada en la A-2» → «Área Norte»); a new
    address is another point: its way goes with the old one."""
    db, _, _, learn = trip
    db["saved"] = [{"placeId": "plc_here0001", "name": "Stop on the A-2", "aliases": [], "address": "", "lat": 40.1,
                    "lon": EAST, "tell": True, "way": way}]
    row = db["saved"][0]
    learn({"placeId": row["placeId"], "name": "Área Norte"})
    learn({"placeId": row["placeId"], "name": "Área Norte", "aliases": ["la del norte"]})
    assert "way" in row and row["way"] == way and row["name"] == "Área Norte", row
    learn({"placeId": row["placeId"], "name": "Área Norte", "address": "Calle Mayor 1"})
    assert "way" not in row, "a new point has no way of his"
