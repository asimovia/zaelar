"""INI-103-T7: «take me to X» is the whole trip. In a real drive the voice said «on my way» while nothing guided: the
act read `report.navigation=ready` (a prepared destination) as done, and guidance needed a per-trip consent box and a
Start tap no voice path reached. Now the screen that asked opens the map full screen and guides by itself; the act is
done only when that screen reports `guiding` (or `links`, for the external modes); his location switch is checked in
the engine before a fix reaches a router; «which one?» comes from the geocoder's candidates, never from his words.
Invented places and coordinates. Disarms (named in the tests): a screen that did not ask turning its GPS on; a fix
routed with the switch off; homonyms far apart taken silently; one place's cluster asked about."""
from __future__ import annotations

import json
import pathlib

import pytest

from widgets import store
from widgets.map import data as mp, navigation, travel
from tests.browser.unit.widgets.state_card import card_page, mount  # noqa: F401

ENGINE = pathlib.Path(__file__).resolve().parents[4]


@pytest.fixture
def mapa(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(travel, "_LAST_CALL", {})
    monkeypatch.setattr(mp, "_location_on", lambda: True)
    return mp


def _nominatim(rows):
    def get(url, timeout=None):
        if "nominatim" in url:
            return rows
        if "photon" in url:
            return {"features": []}
        return {"results": []}
    return get


def test_the_act_is_done_only_when_the_asking_screen_guides():
    act = json.loads((ENGINE / "widgets/map/manifest.json").read_text())["actions"]["navigate"]
    wanted = {c["is"] for c in act["done_when"]["any"]}
    assert wanted == {"guiding", "links"}, "a prepared destination must never read as a trip under way"


def test_a_trip_belongs_to_the_screen_that_asked_and_a_repeat_keeps_it(mapa):
    first = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:a"})
    assert first["ok"] and mapa.view_data()["guidance"]["dev"] == "mobile:a"
    again = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:a"})
    assert again["trip"] == first["trip"], "repeating the order must not prepare the trip again"
    other = mapa.apply_action("navigate", {"destination": "2.5,1.5", "dev": "mobile:a"})
    assert other["trip"] != first["trip"]


def test_no_fix_reaches_a_router_while_his_location_switch_is_off(mapa, monkeypatch):
    trip = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:a"})["trip"]
    sent = []
    monkeypatch.setattr(mp, "_get", lambda url, timeout=None: sent.append(url) or {})
    monkeypatch.setattr(mp, "_location_on", lambda: False)
    got = mp.apply_action("directions", {"trip": trip, "origin": {"lat": 2, "lon": 1}})
    assert got == {"ok": False, "error": "location_off"} and not sent
    assert "location_off" in mp.apply_action("navigate", {"destination": "2.001,1.001"})["status"]


ROWS_FAR = [{"lat": "40.4155", "lon": "-3.7074", "importance": 0.52, "name": "Plaza Inventada",
             "address": {"city": "Villa Norte"}},
            {"lat": "40.9650", "lon": "-5.6640", "importance": 0.47, "name": "Plaza Inventada",
             "address": {"city": "Villa Sur"}}]


def test_homonyms_far_apart_and_as_prominent_ask_which_one(mapa, monkeypatch):
    monkeypatch.setattr(mp, "_get", _nominatim(ROWS_FAR))
    got = mp.apply_action("navigate", {"destination": "plaza inventada"})
    assert got["error"] == "ambiguous_destination"
    assert got["options"] == ["Plaza Inventada, Villa Norte", "Plaza Inventada, Villa Sur"]
    assert not mp.view_data().get("guidance"), "no trip starts on a guess"


@pytest.mark.parametrize("second", [
    {"lat": "40.9650", "lon": "-5.6640", "importance": 0.20},     # far, but clearly less prominent
    {"lat": "40.4170", "lon": "-3.7060", "importance": 0.51},     # as prominent, but the same place
])
def test_one_clear_place_starts_and_says_its_name_and_locality(mapa, monkeypatch, second):
    monkeypatch.setattr(mp, "_get", _nominatim([ROWS_FAR[0], {**second, "name": "Plaza Inventada"}]))
    got = mp.apply_action("navigate", {"destination": "plaza inventada"})
    assert got["ok"] and got["destination"] == "Plaza Inventada, Villa Norte", got


def test_the_installation_names_its_router_and_a_failing_one_falls_to_the_next(monkeypatch):
    monkeypatch.setattr(navigation, "ROUTERS", {"osrm": "https://a.example/", "other": "https://b.example/"})
    monkeypatch.setenv("ZAELAR_MAP_ROUTER", "other")
    assert navigation.routers() == ["other", "osrm"]
    monkeypatch.setenv("ZAELAR_MAP_ROUTER", "unknown")
    assert navigation.routers() == ["osrm", "other"]
    tried = []

    def directions(origin, target, get, provider):
        tried.append(provider)
        if provider == "osrm":
            raise OSError("down")
        return {"ok": True}
    monkeypatch.setattr(navigation, "directions", directions)
    assert navigation.route({}, {}, None) == {"ok": True, "provider": "other"} and tried == ["osrm", "other"]


_TRIP = {"name": "Garden", "lat": 2.001, "lon": 1.001, "trip": "t1"}


def _render(pg, dev, fix_error="", route_error=""):
    pg.evaluate("""([trip, fixError, routeError]) => {
      window.fix = null; window.full = 0; window.phases = [];
      window.__ctx.state = patch => { if(patch.navigation) window.phases.push(patch.navigation); };
      window.__ctx.fullscreen = () => { window.full++; };
      window.__ctx.device = async () => ({ watchLocation(cb) {
        window.fix = cb; if(fixError) setTimeout(() => cb({error: fixError}), 10); return () => {}; } });
      window.__ctx.action = async () => routeError ? {ok:false, error:routeError} : {ok:false};
      window.__mod.render(document.getElementById('w'), {places:[], guidance:trip}, window.__ctx);
    }""", [{**_TRIP, "dev": dev}, fix_error, route_error])
    pg.wait_for_timeout(250)


def test_a_screen_that_did_not_ask_guides_only_on_a_tap_there(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, "desktop:home")
    _render(pg, "mobile:car")
    assert not pg.evaluate("() => !!window.fix"), "a screen that did not ask must not turn its GPS on"
    assert pg.evaluate("() => window.full") == 0 and pg.evaluate("phases.at(-1)") == "elsewhere"
    pg.get_by_role("button", name="Guide here").click(timeout=1500)
    pg.wait_for_function("() => !!window.fix", timeout=2000)


@pytest.mark.parametrize("fix_error,route_error,phase", [
    ("denied", "", "no_permission"), ("unavailable", "", "no_position"), ("", "location_off", "location_off")])
def test_each_reason_it_cannot_guide_is_reported_as_it_is(card_page, fix_error, route_error, phase):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:car")
    _render(pg, "mobile:car", fix_error, route_error)
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    assert pg.evaluate("() => window.full") == 1, "the screen that asked takes its screen"
    if not fix_error:
        pg.evaluate("() => window.fix({lat:2, lon:1, accuracy:4})")
        pg.wait_for_timeout(200)
    assert pg.evaluate("phases.at(-1)") == phase
    assert "guiding" not in pg.evaluate("phases")
    assert pg.get_by_role("button", name="Resume").is_visible()
