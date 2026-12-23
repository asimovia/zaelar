"""What is on the road ahead is read from the public sources, kept to his road and his way, and said once (V2-980-T5).

Recorded data (`road_ahead/`): a few real rows of each source (DGT situations and cameras, SCT), moved onto one
synthetic road, the A-9 north of 40.000,-3.000, at fixed times (now: 2026-12-23 12:00 +01:00).
- Matching: an item is kept on HIS road (its name among the route's refs) within 100 m of the line, never on the other
  carriageway, never on a crossing road 20 m off, never on his road 300 m away.
- Each kind is drawn and said for its own time from its last version: a stopped vehicle said 2 h and drawn 6 h, an
  accident said 6 h and drawn 24 h; a closed lane or road said while active up to 30 days, drawn after that.
- A way not confirmed is drawn and answered, never said, except a closure and a fixed camera (their rows say so).
- A stretch (the DGT gives `to` before `from`) is told by its start, the nearest point ahead of him; inside it (its
  start behind, its end ahead) it is said as inside; with no named way it runs from → to. Of one kind within 300 m,
  the one that can be said wins, then the one whose source moved last: an old one only drawn never hides a fresh one.
- The sources are read at once within one budget, one read under way per source that nobody waits for: one that
  hangs is told by its last good read with its own hour while its row keeps it, else unread; the others still told.
- An average speed camera with one end off the route is not his. His position lives in the process, never on disk
  (state.json, history/), and goes after 15 min with no beat. The answer's hour is its incidents', never the
  cameras' of yesterday.
- Where no source covers the route, or its source did not answer, the answer says there is no data: never «clear».
- The act is the trip's heartbeat (the screen's position, kept with the trip, gone when it ends, when he arrives and
  when his location switch is off) and his question; with his location switch off nothing is read.
- On the card, a simulated trip says each item once, about 2 km or a minute ahead, two in one stretch as one warning,
  and nothing old, of the other carriageway or of another road.
Disarms (named in the tests): matching by distance only; the other carriageway kept; a stopped vehicle said 6 h; a
closure's unconfirmed way silenced; the warning said on every fix; a stretch's points in file order, first match; the
first item of a place kept; the position kept at arrival.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from widgets.map import navigation, roads
from tests.browser.unit.widgets.state_card import card_page, mount  # noqa: F401

HERE = Path(__file__).parent / "road_ahead"
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone(timedelta(hours=1))).timestamp()
TEXT = {"dgt": "dgt.xml", "dgt-cameras": "cameras.xml", "sct": "sct.xml"}
# The A-9 north from 40.000 to 40.300 (~33 km), a point every ~111 m, as OSRM gives its steps.
LINE = [[-3.0, round(40.0 + i * 0.001, 3)] for i in range(301)]
STEPS = [{"name": "Autovía", "ref": "A-9", "type": "depart", "modifier": "", "exit": None, "points": LINE},
         {"name": "", "ref": "", "type": "arrive", "modifier": "", "exit": None, "points": [LINE[-1]]}]
DEV = "mobile:nav"


def _sources(ok=True):
    return [(s, {"at": NOW, "ok": ok, "items": list(s["read"]((HERE / TEXT[s["id"]]).read_text())) if ok else []})
            for s in roads.SOURCES]


def _ahead(now=NOW, at=(40.0, -3.0), sources=None):
    return {x["id"]: x for x in roads.ahead(roads.prepare(STEPS), at, sources or _sources(), now=now)["items"]}


def test_only_his_road_and_his_way_within_reach_of_the_line_are_kept():
    got = _ahead()
    assert "dgt:s-yours" in got and got["dgt:s-yours"]["way"] == "yours"
    assert "dgt:s-against" not in got, "the other carriageway is never his"
    assert "dgt:s-cross" not in got, "a crossing road 20 m off is another road"
    assert "cam:GUID_CVM_T3" not in got and got["cam:GUID_CVM_T2"]["way"] == "yours", "a section camera's way is from → to"
    off = {**next(iter(_sources()[0][1]["items"])), "id": "dgt:off", "points": [(40.11, -2.9965)]}    # his road, 300 m away
    assert "dgt:off" not in _ahead(sources=[(roads.SOURCES[0], {"at": NOW, "ok": True, "items": [off]})])
    assert all(x["ahead"] >= 0 for x in got.values()) and "dgt:s-yours" not in _ahead(at=(40.05, -3.0)), "only ahead"


def test_each_kind_is_drawn_and_said_for_its_own_time():
    got = _ahead()
    said = {k: v["said"] for k, v in got.items()}
    assert said == {"dgt:s-yours": True, "dgt:s-new": True, "dgt:a-fresh": True, "dgt:a-old": False,
                    "cam:GUID_CABINA_T1": True, "dgt:c-loose": True, "dgt:l-stale": False, "dgt:l-yours": True,
                    "cam:GUID_CVM_T2": True, "dgt:c-long": True, "dgt:s-sure": True}, said
    assert got["dgt:c-loose"]["way"] == "unconfirmed" and got["cam:GUID_CABINA_T1"]["way"] == "unconfirmed"
    later = _ahead(now=NOW + 5 * 3600)
    assert "dgt:s-new" in later and not later["dgt:s-new"]["said"], "a stopped vehicle: said 2 h, drawn 6 h"
    assert "dgt:s-new" not in _ahead(now=NOW + 6.5 * 3600), "a stopped vehicle is drawn 6 h, no more"
    later = _ahead(now=NOW + 6 * 3600)
    assert later["dgt:a-fresh"]["said"] is False and "dgt:a-fresh" in later, "an accident: said 6 h, drawn 24 h"


def test_a_stretch_is_told_by_where_it_starts_and_inside_it_as_inside():
    got = _ahead()                                          # the DGT gives `to` before `from`, as its file does
    assert 5400 <= got["dgt:c-long"]["ahead"] <= 5700, f"told by its start, never its end: {got['dgt:c-long']}"
    assert got["dgt:c-long"]["way"] == "yours", "a stretch with no named way takes its from → to"
    assert got["dgt:c-loose"]["way"] == "unconfirmed", "one point has no way"
    inside = _ahead(at=(40.10, -3.0))["dgt:c-long"]
    assert inside["inside"] and inside["ahead"] == 0 and inside["end"] > 0, f"inside it, said as inside: {inside}"


def test_a_fresh_item_is_not_hidden_by_an_old_one_beside_it():
    got = _ahead()
    assert "dgt:s-new" in got and got["dgt:s-new"]["said"], "12 min old, 85 m from one of 4 h: the one said wins"
    assert "dgt:s-old" not in got, "one place, one item"
    assert "dgt:s-sure" in got and got["dgt:s-sure"]["said"] and "dgt:s-loose" not in got, \
        "6 min old with no way, 85 m from one of 30 min his way: the one said (age AND way) wins"


def test_an_average_speed_camera_whose_start_is_off_the_route_is_not_his():
    got = _ahead()                                       # the route joins its section past its first camera
    assert "cam:GUID_CVM_T4" not in got, "a section he enters midway never measures him: no distance, no mark"
    assert _ahead()["cam:GUID_CVM_T2"]["said"], "both its ends on the route: said"


def _settled():
    import time as clock
    while any(lock.locked() for lock in roads._locks.values()):   # a read left running in its thread ends first
        clock.sleep(0.02)
    roads._cache.clear(), roads._failed.clear()


def _slow(gate, calls):
    def fetch(url, **_):
        calls.append(url)
        if "SituationPublication" in url and len(calls) > 1:
            gate.wait(5)                                   # the DGT drips past every budget
        return {"status": 200, "text": (HERE / TEXT[next(s["id"] for s in roads.SOURCES if s["url"] == url)]).read_text()}
    return fetch


def test_a_late_source_is_told_by_its_last_good_read_with_its_own_hour(monkeypatch):
    import threading
    _settled()
    clock, gate, calls = [NOW], threading.Event(), []
    monkeypatch.setattr(roads.time, "time", lambda: clock[0])
    dgt = next(s for s in roads.SOURCES if s["id"] == "dgt")
    assert roads.fresh(dgt, _slow(gate, calls))["ok"]
    monkeypatch.setattr(roads, "BUDGET_S", roads.BUDGET_S)        # (a failing assertion still frees the read below)
    import atexit; atexit.register(gate.set)
    clock[0] = NOW + dgt["period"] + 20                   # stale: a new read, and it is late
    got = {s["id"]: g for s, g in roads.for_route(roads.prepare(STEPS), _slow(gate, calls), budget=0.3)}
    assert got["dgt"]["ok"] and got["dgt"]["at"] == NOW and got["dgt"]["items"], "late: the last good read, with ITS hour"
    clock[0] = NOW + dgt["keep"] + 1                       # too old to tell
    assert not {s["id"]: g for s, g in roads.for_route(roads.prepare(STEPS), _slow(gate, calls), budget=0.3)}["dgt"]["ok"]
    gate.set()
    _settled()


def test_one_read_at_a_time_per_source_and_nobody_waits_for_it(monkeypatch):
    import threading, time as clock
    roads._cache.clear(), roads._failed.clear()
    gate, calls = threading.Event(), []
    dgt = next(s for s in roads.SOURCES if s["id"] == "dgt")
    roads.fresh(dgt, _slow(gate, calls))
    roads._cache[dgt["id"]]["at"] -= dgt["period"] + 1                # stale
    threading.Thread(target=roads.fresh, args=(dgt, _slow(gate, calls)), daemon=True).start()
    clock.sleep(0.1)
    start = clock.time()
    again = roads.fresh(dgt, _slow(gate, calls))                       # a read is under way
    assert clock.time() - start < 0.2, "nobody waits for a read under way"
    assert again["ok"] and len(calls) == 2, "it gets the last good read; no second read starts"
    gate.set()
    _settled()


def test_a_source_that_hangs_is_unread_and_the_others_are_still_told():
    import time
    roads._cache.clear(), roads._failed.clear()
    def fetch(url, **_):
        if "SituationPublication" in url:
            time.sleep(3)                                   # the DGT hangs past the shared budget
        return {"status": 200, "text": (HERE / TEXT[next(s["id"] for s in roads.SOURCES if s["url"] == url)]).read_text()}
    start = time.time()
    got = roads.for_route(roads.prepare(STEPS), fetch, budget=1.0)
    assert time.time() - start < 1.6, "the sources are read at once, within one budget"
    state = {s["id"]: g["ok"] for s, g in got}
    assert state == {"dgt": False, "dgt-cameras": True}, state
    _settled()


def test_where_no_source_covers_or_answers_it_is_said_never_a_clear_road():
    basque = [{"points": [[-2.93, 43.26], [-2.5, 43.28], [-1.98, 43.32]], "ref": "AP-8"}, {"points": [[-1.98, 43.32]]}]
    route = roads.prepare(basque)
    gaps = {(g["gives"], g["why"]) for g in roads.ahead(route, None, [], now=NOW)["gaps"]}
    assert gaps == {("incidents", "no_source"), ("cameras", "no_source")}, gaps
    unread = roads.ahead(roads.prepare(STEPS), (40.0, -3.0), _sources(ok=False), now=NOW)
    assert {(g["gives"], g["why"]) for g in unread["gaps"]} == {("incidents", "unread"), ("cameras", "unread")}
    told = navigation._told({**unread, "t": NOW})
    assert told["ahead"] == [] and len(told["no_data"]) == 2 and "never that the road is clear" in told["status"]


@pytest.fixture
def trip(monkeypatch):
    roads._cache.clear(), roads._failed.clear()
    monkeypatch.setattr(roads.time, "time", lambda: NOW)
    fetch = lambda url, **_: {"status": 200, "text": (HERE / TEXT[next(s["id"] for s in roads.SOURCES  # noqa: E731
                                                                         if s["url"] == url)]).read_text()}
    navigation._remember("r1", STEPS)
    db = {"guidance": {"trip": "t1", "dev": DEV, "name": "North", "lat": 40.3, "lon": -3.0, "mode": "driving"}}
    act = lambda p, on=True: navigation.trip_act("road_beat" if p else "road_ahead", db, p, get=None, stamp=lambda x: 1,  # noqa: E731
                                                 save=lambda _: None, location_on=lambda: on, fetch=fetch)
    navigation._HERE.clear()
    yield db, act
    roads._cache.clear(), roads._failed.clear(), navigation._HERE.clear()


def test_the_act_is_the_trips_heartbeat_and_his_question(trip):
    db, act = trip
    beat = act({"trip": "t1", "route": "r1", "dev": DEV, "at": {"lat": 40.0, "lon": -3.0}})
    assert beat["ok"] and beat["items"][0]["id"] == "dgt:s-yours" and navigation._HERE["t1"]["at"]["lat"] == 40.0
    assert act({"trip": "t0", "route": "r1", "dev": DEV, "at": {"lat": 40.0, "lon": -3.0}})["ok"] is False
    asked = act({})                                         # his words: the same list, with its source and hour
    first = asked["ahead"][0]
    assert first["what"] == "stopped vehicle" and first["source"] == "DGT" and first["since"] and first["km_ahead"] == 2.2
    assert asked["no_data"] == [] and asked["sources"] == ["DGT"]
    assert act({}, on=False) == {"ok": False, "error": "location_off"}, "his switch off: nothing is read"
    act({"trip": "t1", "route": "r1", "dev": DEV, "at": {"lat": 40.0, "lon": -3.0}})
    navigation.trip_act("stop_navigation", db, {"trip": "t1"}, get=None, stamp=lambda x: 1, save=lambda _: None,
                        location_on=lambda: True)
    assert not navigation._HERE and "guidance" not in db and act({})["error"] == "no_route_guided", "the trip's end takes its position"


def test_a_position_with_no_beat_for_a_while_is_not_used_and_goes(trip, monkeypatch):
    db, act = trip
    act({"trip": "t1", "route": "r1", "dev": DEV, "at": {"lat": 40.0, "lon": -3.0}})
    later = NOW + navigation.POSITION_S + 1                 # his card closed, his phone died: no beat since
    monkeypatch.setattr(roads.time, "time", lambda: later)
    assert act({})["error"] == "no_position_yet", "an old position does not answer"
    assert "t1" not in navigation._HERE, "and it goes"
    act({"trip": "t1", "route": "r1", "dev": DEV, "at": {"lat": 40.0, "lon": -3.0}})
    db["guidance"]["trip"] = "t2"                           # another trip: the last one's position goes
    assert act({})["error"] == "no_position_yet" and not navigation._HERE


def test_his_position_never_reaches_the_disk_and_his_question_still_answers(monkeypatch, tmp_path):
    from widgets import store
    roads._cache.clear(), roads._failed.clear(), getattr(navigation, "_HERE", {}).clear()
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(roads.time, "time", lambda: NOW)
    fetch = lambda url, **_: {"status": 200, "text": (HERE / TEXT[next(s["id"] for s in roads.SOURCES  # noqa: E731
                                                                         if s["url"] == url)]).read_text()}
    navigation._remember("r1", STEPS)
    db = {"guidance": {"trip": "t1", "dev": DEV, "name": "North", "lat": 40.3, "lon": -3.0, "mode": "driving"}}
    save = lambda row: store.save("map", row)          # noqa: E731
    save(db), save({**db, "updated": 1})                # a state and its history, as a trip leaves them
    act = lambda name, p: navigation.trip_act(name, db, p, get=None, stamp=lambda x: 1, save=save,  # noqa: E731
                                              location_on=lambda: True, fetch=fetch)
    for _ in range(3):
        assert act("road_beat", {"trip": "t1", "route": "r1", "dev": DEV, "at": {"lat": 40.0123, "lon": -3.0}})["ok"]
    on_disk = " ".join(p.read_text() for p in tmp_path.rglob("*.json"))
    assert on_disk and "40.0123" not in on_disk and '"at"' not in on_disk, "his position stays off state.json and history/"
    assert act("road_ahead", {})["ahead"][0]["what"] == "stopped vehicle", "and his question still answers"
    navigation._HERE.clear(), roads._cache.clear()


def test_the_answers_hour_is_its_incidents_never_the_cameras_of_yesterday():
    read = [{"source": "DGT", "gives": "cameras", "at": NOW - 20 * 3600, "ok": True},
            {"source": "DGT", "gives": "incidents", "at": NOW - 60, "ok": True}]
    told = navigation._told({"items": [], "gaps": [], "read": read, "t": NOW})
    assert told["as_of"] == navigation._clock(NOW - 60), "the hour of its incidents, read a minute ago"


def test_his_position_goes_when_he_arrives_and_when_his_location_is_off(trip):
    db, act = trip
    beat = {"trip": "t1", "route": "r1", "dev": DEV, "at": {"lat": 40.0, "lon": -3.0}}
    act(beat)
    assert act({"trip": "t1", "dev": DEV, "ended": True})["ok"]
    assert not navigation._HERE, "arrived: his last position is not kept"
    act(beat)
    act(beat, on=False)
    assert not navigation._HERE, "his switch off: his position is not kept"


def _drive(pg, items, speed, start=0):
    """The card guiding the A-9 on its own screen; the engine's list given; fixes fed north every ~111 m."""
    route = {"ok": True, "route": "r1", "distance": 33000, "duration": 1300, "steps": STEPS}
    mount(pg, "map", {"places": []}, DEV)
    pg.evaluate("""([route, items]) => {
      window.said = []; window.beats = 0;
      window.__ctx.screen = async () => 'mobile:nav';
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => {}; } });
      window.__ctx.action = async (name, p) => name === 'directions' ? route
        : name === 'road_beat' ? (p.ended ? (window.ended = p) : window.beats++, {ok: true, items})
        : (name === 'announce' && p.kind === 'alert' && window.said.push(p), {ok: true});   // its turns apart
      window.__mod.render(document.getElementById('w'), {places: [], guidance: {name: 'North', lat: 40.3, lon: -3.0,
        trip: 't1', dev: 'mobile:nav', mode: 'driving'}}, window.__ctx);
    }""", [route, items])
    pg.wait_for_function("() => !!window.fix", timeout=3000)
    heard = []
    for i in range(start, 301):
        lat = round(40.0 + i * 0.001, 3)
        for _ in range(2 if i < start + 3 else 1):                  # the first fixes twice: the route and the list arrive
            pg.evaluate("f => window.fix(f)", {"lat": lat, "lon": -3.0, "accuracy": 5, "speed": speed, "heading": 0})
            pg.wait_for_timeout(15)
        for s in pg.evaluate("n => window.said.slice(n)", len(heard)):
            heard.append({**s, "at": lat})
    pg.wait_for_timeout(100)
    assert pg.evaluate("() => window.ended") == {"trip": "t1", "dev": DEV, "ended": True}, "arrived: the last beat"
    return heard, pg.evaluate("() => window.beats")


def test_a_simulated_trip_says_each_item_once_about_two_km_ahead(card_page):
    items = list(_ahead().values())
    heard, beats = _drive(card_page, items, speed=25)          # 90 km/h: a minute is 1.5 km, so 2 km rules
    assert beats == 1, "one list at the start; the next comes in 3 min"
    ids = [i for h in heard for i in h["step"].split(" ")]
    assert sorted(ids) == sorted(k for k, v in _ahead().items() if v["said"]), f"each said item once: {ids}"
    where = {x["id"]: x for x in items}
    for h in heard:
        first = where[h["step"].split(" ")[0]]
        gap = (first["lat"] - h["at"]) * 111320
        assert 1700 <= gap <= 2000, f"said about 2 km ahead: {h['text']} at {gap:.0f} m"
    group = next(h for h in heard if "dgt:a-fresh" in h["step"])
    assert "cam:GUID_CABINA_T1" in group["step"] and "accident" in group["text"] and "camera on this road" in group["text"]
    loose = next(h for h in heard if h["step"] == "dgt:c-loose")["text"]
    assert loose.startswith("Road closed in") and "direction not confirmed" in loose


def test_at_motorway_speed_a_minute_ahead_rules(card_page):
    items = list(_ahead().values())
    heard, _ = _drive(card_page, items, speed=40)              # 144 km/h: a minute is 2.4 km
    gaps = [(next(x for x in items if x["id"] == h["step"].split(" ")[0])["lat"] - h["at"]) * 111320 for h in heard]
    assert all(2100 <= g <= 2400 for g in gaps[1:]), gaps


def test_inside_a_stretch_it_is_said_as_inside_never_at_its_end(card_page):
    items = list(_ahead(at=(40.10, -3.0)).values())
    heard, _ = _drive(card_page, items, speed=25, start=100)      # the trip starts 5 km into the closed stretch
    inside = next(h for h in heard if h["step"] == "dgt:c-long")
    assert inside["text"] == "Road closed: you're in it now" and inside["at"] <= 40.102, inside
