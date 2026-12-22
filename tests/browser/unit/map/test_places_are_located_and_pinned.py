"""The map widget (demo run, 2026-09-26): «Show them on a map» got «I don't have a map widget». What is measured:
places said by name + city are geocoded here (with a stand-in when the first service fails), a place nobody can
find is REPORTED instead of pinned at an invented spot, «add» keeps what is there, «select» takes a number or a
name, `view_data` never touches the network, and the card declares that its output only exists on screen."""
import json

import pytest

from widgets.map import data as mp

_mem: dict = {}
_COORDS = {"griffith": (34.118, -118.300), "arena": (34.043, -118.267), "runyon": (34.112, -118.350)}


@pytest.fixture
def fake(monkeypatch):
    _mem.clear()
    calls = []

    def geocode(q, deadline=None):
        calls.append(q)
        for k, (lat, lon) in _COORDS.items():
            if k in q.lower():
                return {"lat": lat, "lon": lon, "found": "Los Angeles"}
        return None
    monkeypatch.setattr(mp, "_geocode", geocode)
    monkeypatch.setattr(mp.store, "load", lambda wid, seed, **k: json.loads(json.dumps(_mem.get(wid, seed))))
    monkeypatch.setattr(mp.store, "save", lambda wid, db: _mem.__setitem__(wid, json.loads(json.dumps(db))))
    return calls


def test_places_by_name_are_located_and_numbered(fake):
    got = mp.apply_action("show", {"places": [{"name": "Griffith Observatory", "address": "Los Angeles"},
                                              {"name": "Crypto.com Arena"}], "near": "Los Angeles"})
    assert got["ok"] and [x.split(" (placeId ")[0] for x in got["places"]] == ["1. Griffith Observatory", "2. Crypto.com Arena"], got
    assert any("Los Angeles" in q for q in fake), "a place without an address is searched near the city"
    assert all(isinstance(p["lat"], float) for p in mp.view_data()["places"])


def test_a_place_nobody_finds_is_reported_not_invented(fake):
    got = mp.apply_action("show", {"places": ["Griffith Observatory", "Nowhere Café Zzz"]})
    assert got["ok"] and got["not_found"] == ["Nowhere Café Zzz"]
    assert [p["name"] for p in mp.view_data()["places"]] == ["Griffith Observatory"]
    assert not mp.apply_action("show", {"places": ["Nowhere Café Zzz"]})["ok"]


def test_add_keeps_and_select_takes_the_places_id(fake):
    """V2-965: `select` names a place by its id; its number or its name is the alias `ref_index` resolves to it."""
    from widgets import refs
    mp.apply_action("show", {"places": ["Griffith Observatory"]})
    mp.apply_action("add", {"places": ["Runyon Canyon"]})
    places = mp.view_data()["places"]
    assert [p["name"] for p in places] == ["Griffith Observatory", "Runyon Canyon"]
    assert mp.apply_action("select", {"placeId": places[1]["id"]})["name"] == "Runyon Canyon"
    assert mp.apply_action("select", refs.resolve("map", "select", "Griffith Observatory", {}).payload)["selected"] == 1
    assert not mp.apply_action("select", {"placeId": "2"})["ok"], "a number is no id: refs resolves it"


@pytest.fixture(autouse=True)
def _no_recent_calls(monkeypatch):
    """Every case starts with no geocoder inside its declared interval."""
    monkeypatch.setattr(mp.travel, "_LAST_CALL", {})


def test_the_stand_in_geocoder_answers_when_the_first_fails(monkeypatch):
    seen = []

    def get(url, timeout=None):
        seen.append(url)
        if "nominatim" in url:
            raise OSError("down")
        return {"features": [{"geometry": {"coordinates": [-118.3, 34.1]}, "properties": {"city": "LA"}}]}
    monkeypatch.setattr(mp, "_get", get)
    hit = mp._geocode("Griffith Observatory, Los Angeles")
    assert hit and hit["lat"] == 34.1 and [("nominatim" in u) for u in seen] == [True, False]


def test_view_data_never_touches_the_network(monkeypatch, tmp_path):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))

    def boom(*a, **k):
        raise AssertionError("view_data reached the network")
    monkeypatch.setattr(mp._access.Access, "fetch", boom)
    assert mp.view_data()["places"] == []


def test_the_card_is_shipped_and_brings_itself_on_screen():
    from widgets import effects as fx, registry
    assert registry.origin_of({"id": "map"}) == "builtin"
    for a in ("show", "add", "select"):
        assert fx.carries("map", a, fx.PRESENT_MOUNT), a


def test_a_slow_geocoder_gets_only_the_time_that_is_left(monkeypatch):
    """V2-773 audit: the deadline was read only BETWEEN places, so one place started with a second to spare
    could still run two services × 2.5 s, and three slow places blew past the widget pool's 8 s. Every call
    is now capped at what is left, and a call that cannot land in time is not made."""
    seen = []
    now = [1000.0]
    monkeypatch.setattr(mp.time, "time", lambda: now[0])

    def get(url, timeout=mp._TIMEOUT_S):
        seen.append(round(timeout, 2))
        now[0] += timeout                                  # the service uses every second it is given
        raise TimeoutError("slow")
    monkeypatch.setattr(mp, "_get", get)
    with pytest.raises(mp.navigation.Unreachable):             # asked and none answered: never «no such place»
        mp._geocode("Griffith Observatory", deadline=1007.5)
    assert seen == [7.0, 0.5], "the first got the full cap, the stand-in only the half second that was left"
    seen.clear()
    assert mp._geocode("Somewhere", deadline=1000.2) is None
    assert seen == [], "no time left: no call is made"
    seen.clear()
    now[0] = 1000.0
    mp.travel._LAST_CALL.clear()
    with pytest.raises(mp.navigation.Unreachable):
        mp._geocode("Anywhere")                            # no deadline: one cap per provider
    assert seen == [7.0, 7.0, 7.0]


def test_a_select_declares_which_key_names_the_row():
    """V2-773 (demo, I3): «Open the second one» → `imagenes:select` with no item, refused with the menu, while
    the resolver answered «nothing to resolve» — the action never said which payload key names the row."""
    from widgets import refs
    assert refs.id_field_for_action("imagenes", "select") == "url"
    assert refs.id_field_for_action("map", "select") == "placeId"


def test_the_map_publishes_an_index_so_the_second_one_resolves(fake):
    """V2-773 (demo v3, W2): «Highlight the second one» asked «which one?» — the card published no index."""
    from widgets import refs
    mp.apply_action("show", {"places": ["Griffith Observatory", "Crypto.com Arena", "Runyon Canyon"], "near": "Los Angeles"})
    idx = mp.ref_index()
    assert [i["no"] for i in idx] == [1, 2, 3] and idx[1]["label"].startswith("Crypto") and idx[0]["field"] == "placeId"
    got = refs.resolve("map", "select", "2", {}, order="Highlight the second one.")   # «the second one» → its printed 2
    assert got.ok and got.payload.get("placeId") == idx[1]["id"], got


def test_places_sent_as_the_TEXT_of_a_json_list_are_still_three_places():
    """Demo pass 76 (2026-10-03), W1: the model sent `places` as the string '[{"name": …}, …]'; the map pinned ONE
    place and «highlight the second one» failed («(1-1)»). The payload door decodes a declared list sent as JSON."""
    from widgets import contract
    text = '[{"name": "Griffith Observatory"}, {"name": "Mount Baldy"}, {"name": "The Getty"}]'
    got = contract.fold_aliases("map", "show", {"places": text, "near": "Los Angeles"})
    assert [p["name"] for p in got["places"]] == ["Griffith Observatory", "Mount Baldy", "The Getty"]
    assert got["near"] == "Los Angeles", "a plain text field is never touched"


def test_a_text_field_that_merely_looks_like_a_list_is_left_alone():
    from widgets import contract
    got = contract.fold_aliases("map", "show", {"places": [{"name": "x"}], "title": "[draft] my places"})
    assert got["title"] == "[draft] my places"
    assert contract.fold_aliases("map", "show", {"places": "[not json"})["places"] == "[not json"


def test_one_text_that_may_be_several_places_is_sent_back_for_a_list():
    """Demo pass 79 (2026-10-03), W1: `places` = «Griffith Observatory, Mount Baldy, The Getty» was pinned as ONE
    place. A comma can also be a place's own city, so the call is refused with what to send instead."""
    from widgets.map import data as M
    for txt in ("Griffith Observatory, Mount Baldy, The Getty", "the Getty and Mount Baldy"):
        r = M.apply_action("show", {"places": txt, "near": "Los Angeles"})
        assert r["ok"] is False and "LIST" in r["error"], txt


def test_navigation_accepts_the_shared_pin_and_rejects_a_viewport(fake, monkeypatch):
    fetched = []

    def fetch(self, url, **kwargs):
        fetched.append(url)
        return {"status": 200, "url": url, "text": '<meta property="og:url" content="https://www.google.com/maps/place/Point/@3,4,11z/data=!3d11.1!4d22.2">'}

    monkeypatch.setattr(mp._access.Access, "fetch", fetch)
    result = mp.apply_action("navigate", {"destination": "https://maps.app.goo.gl/example"})
    assert result["ok"] and not fake
    guidance = mp.view_data()["guidance"]
    assert guidance["lat"] == 11.1 and guidance["lon"] == 22.2
    for bad in ["https://maps.app.goo.gl.example.org/path", "https://www.google.com/maps/@3,4,13z",
                "https://maps.google.com/?q=99,181", "nan,12"]:
        assert not mp.apply_action("navigate", {"destination": bad})["ok"]
        assert mp.view_data()["guidance"] == guidance
    assert len(fetched) == 1 and not fake
    assert mp.apply_action("stop_navigation")["ok"]
    assert not mp.view_data().get("guidance")


def test_navigation_routes_only_the_current_target_without_saving_gps(fake, monkeypatch):
    mp.apply_action("show", {"places": ["Runyon Canyon"]})
    pin = mp.view_data()["places"][0]
    assert mp.apply_action("navigate", {"placeId": pin["id"]})["ok"]
    before = mp.view_data()
    payload = {"origin": {"lat": 34.11, "lon": -118.32}, "trip": before["guidance"]["trip"]}
    calls = []

    def route(url, timeout=None):
        calls.append(url)
        return {"routes": [{"distance": 400, "duration": 120, "legs": [{"steps": [
            {"name": "First", "maneuver": {"type": "depart"},
             "geometry": {"coordinates": [[-118.32, 34.11], [-118.35, 34.112]]}},
            {"name": "", "maneuver": {"type": "arrive"},
             "geometry": {"coordinates": [[-118.35, 34.112]]}}]}]}]}

    monkeypatch.setattr(mp, "_get", route)
    monkeypatch.setattr(mp, "_location_on", lambda: False)      # his switch off: no fix leaves for a router
    assert mp.apply_action("directions", payload) == {"ok": False, "error": "location_off"} and not calls
    monkeypatch.setattr(mp, "_location_on", lambda: True)
    result = mp.apply_action("directions", payload)
    assert result["ok"] and result["steps"][1]["type"] == "arrive" and result["provider"] == "osrm"
    assert "-118.32,34.11;-118.35,34.112" in calls[0]
    assert mp.view_data() == before
    assert mp.apply_action("navigate", {"destination": "Griffith Observatory"})["ok"]
    assert not mp.apply_action("directions", payload)["ok"] and len(calls) == 1
    assert mp.apply_action("stop_navigation")["ok"]
    assert mp.view_data()["places"] == [pin]


def test_short_link_uses_the_declared_redirect_destination_and_never_geocodes_a_link(fake, monkeypatch):
    landed = {"status": 200, "url": "https://www.google.com/maps/dir/?destination=15%2C17", "text": ""}
    monkeypatch.setattr(mp._access.Access, "fetch", lambda *a, **k: landed)
    request = {"destination": "https://maps.app.goo.gl/example"}
    assert mp.apply_action("navigate", request)["ok"]
    assert mp.view_data()["guidance"]["lat"] == 15
    for target in ["https://maps.app.goo.gl/incomplete", "https://example.org/maps?q=1,2",
                   "https://www.google.com/maps?q=https://example.org/"]:
        landed["url"] = target
        assert not mp.apply_action("navigate", request)["ok"]
    assert not fake


def test_saved_id_survives_numeric_conversion(fake):
    result = mp.apply_action("learn", {"name": "Lake", "point": {"lat": 23, "lon": -2}})
    pid = result["place"]["placeId"]
    _mem["map"]["saved"][0]["lat"] = "23"
    assert mp.apply_action("learn", {"placeId": pid, "aliases": ["Water"]})["ok"]
    row, = mp.view_data()["saved"]
    assert row["placeId"] == pid and row["aliases"] == ["Water"] and row["lat"] == 23


def test_pin_changes_do_not_end_a_trip(fake):
    assert mp.apply_action("navigate", {"destination": "2,3"})["ok"]
    trip = mp.view_data()["guidance"]
    for action, name in (("show", "Arena"), ("add", "Griffith Observatory")):
        assert mp.apply_action(action, {"places": [name]})["ok"]
        assert mp.view_data()["guidance"] == trip
    assert mp.apply_action("select", {"placeId": mp.view_data()["places"][1]["placeId"]})["ok"]
    assert mp.view_data()["guidance"] == trip
