"""What he asks while driving reaches one declared act or one named field, never a guess (V2-980-T3).

- «repite el giro»: `repeat_turn`, a read of the turn the panel reports, answered even with the route's voice off
  (he asked); no trip says there is none; a trip not yet routed says it has no turn yet.
- «cuánto falta / a qué hora llegamos / qué carretera»: the report's fields, named by the usage.
- «quita la navegación»: `stop_navigation` alone ends the trip; `clear` empties the pins and keeps it.
- A place named with its town is that place: a geocoder's label carries the place's own name, never the town alone
  (Photon, the fallback when Nominatim's interval has not passed, labelled a park «in Madrid» as «Madrid»); a town
  asked as a town is still the town.
Disarms: Photon's label without the place's name; `clear` ending the trip.
"""
from __future__ import annotations

import pytest

from widgets import runtime, store
from tests.browser.unit.widgets.state_card import card_page, mount, push, settle  # noqa: F401

DEV = "mobile:nav"


@pytest.fixture
def mapa(tmp_path, monkeypatch):
    from widgets.map import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(data, "_location_on", lambda: True)
    store.save("map", {**data._load(), "places": []})
    return data


def _panel(monkeypatch, fields):
    from widgets import state_render
    monkeypatch.setattr(state_render, "read", lambda app, instance=None, dev=None: {
        "declared": True, "surfaces": [{"dev": dev, "fields": fields}] if fields is not None else []})


def test_repeat_turn_reads_the_panels_turn_even_with_the_voice_off(mapa, monkeypatch):
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    mapa.apply_action("mute_guidance", {})
    _panel(monkeypatch, {"maneuver": "w_turn right · Park", "turn_in": "w_200 m", "navigation": "guiding"})
    got = mapa.apply_action("repeat_turn", {})
    assert got["ok"] and got["turn"] == "w_200 m, w_turn right · Park", got
    assert "even with the route's voice off" in got["status"]


@pytest.mark.parametrize("trip, fields, error, say", [
    (False, None, "no_route_guided", "widgets.map.say_no_route"),
    (True, {"navigation": "routing"}, "turn_not_known_yet", "widgets.map.say_turn_not_known"),
])
def test_repeat_turn_with_no_turn_says_why(mapa, monkeypatch, trip, fields, error, say):
    if trip:
        assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    _panel(monkeypatch, fields)
    got = mapa.apply_action("repeat_turn", {})
    assert (got["ok"], got["error"], got["say"]) == (False, error, say), got
    assert got.get("navigation", "") == ("routing" if trip else ""), "a turn not known says the state it is in"


@pytest.mark.parametrize("lang", ["es", "en"])
def test_its_refusals_are_said_in_his_language(lang):
    import json
    from pathlib import Path
    ui = json.loads((Path(__file__).resolve().parents[4] / "i18n" / "genesis" / lang / "ui.json").read_text())
    assert ui.get("widgets.map.say_no_route") and ui.get("widgets.map.say_turn_not_known")


def test_clear_empties_the_pins_and_keeps_the_trip_stop_ends_it(mapa):
    assert mapa.apply_action("add", {"places": [{"name": "w_pin", "lat": 2.5, "lon": 1.5}]})["ok"]
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    trip = store.load("map")["guidance"]["trip"]
    assert mapa.apply_action("clear", {})["ok"]
    db = store.load("map")
    assert db["places"] == [] and (db.get("guidance") or {}).get("trip") == trip, "THE BUG: clear ended the trip"
    assert mapa.apply_action("stop_navigation", {})["ok"] and not store.load("map").get("guidance")


def test_each_order_has_one_owner_in_the_manifest():
    m = runtime.get("map")
    acts, usage = m["actions"], m["usage"]
    stop = m["state"]["report"]["navigation"]["stop"]
    assert stop["act"] == "stop_navigation" and "stop_navigation" in acts["clear"]["desc"], "clear points to the stop"
    assert acts["repeat_turn"]["on"] == acts["mute_guidance"]["on"] == ["route"], "a bare «repite» with no route is his"
    assert m["protocol"]["acts"]["lookup"]["to"]["turn"] == "repeat_turn" and acts["repeat_turn"]["direct"]
    for field in ("maneuver", "turn_in", "remaining_distance", "remaining_time", "arrival", "road"):
        assert field in usage and field in m["state"]["report"], field


def _photon(props):
    return lambda url, timeout: {"features": [{"geometry": {"coordinates": [-3.683, 40.415]}, "properties": props}]}


@pytest.mark.parametrize("props, found", [
    ({"name": "w_Parque del Retiro", "city": "w_Madrid", "state": "w_Comunidad"}, "w_Parque del Retiro, w_Madrid, w_Comunidad"),
    ({"name": "w_Madrid", "state": "w_Comunidad"}, "w_Madrid, w_Comunidad"),                # a town asked as a town
    ({"name": "w_Madrid", "city": "w_Madrid", "state": "w_Comunidad"}, "w_Madrid, w_Comunidad"),
])
def test_a_place_named_with_its_town_keeps_its_own_name(props, found):
    from widgets.map import travel
    assert travel.photon("w_q", 2, _photon(props))["found"] == found


def test_the_panel_counts_his_pins_and_clear_is_met_with_the_trip_kept(tmp_path, monkeypatch, card_page):
    """`report.places` follows his pins (`follows: places`), never the destination a trip paints: `clear` over a
    trip under way reads 0, its end state, and the trip goes on."""
    from voice import screens
    from widgets import state, state_render
    from widgets.map import data
    from tests.on_screen import show
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(data, "_location_on", lambda: True)
    state._reset_for_tests(); screens._reset_for_tests()
    store.save("map", {**data._load(), "places": []})
    screens.attach(DEV); show({DEV: ["map"]})
    try:
        assert data.apply_action("add", {"places": [{"name": "w_pin", "lat": 2.5, "lon": 1.5}]})["ok"]
        assert data.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
        pg = card_page
        mount(pg, "map", {"places": []}, DEV)
        pg.evaluate("() => { window.__ctx.device = async () => ({ watchLocation() { return () => {}; } }); }")
        push(pg, {**data.view_data(), "_rev": state.stamp("map")})
        settle(pg, "map")
        assert state_render.read("map", dev=DEV)["surfaces"][0]["fields"]["places"] == 1, "his pin, not the destination"
        assert data.apply_action("clear", {})["ok"]
        push(pg, {**data.view_data(), "_rev": state.stamp("map")})
        settle(pg, "map")
        fields = state_render.read("map", dev=DEV)["surfaces"][0]["fields"]
        assert fields["places"] == 0 and fields["navigation"] != "idle", f"THE BUG: clear over a trip unmet: {fields}"
    finally:
        state._reset_for_tests(); screens._reset_for_tests()
