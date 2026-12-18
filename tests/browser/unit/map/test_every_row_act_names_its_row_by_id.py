"""V2-965 P2 — the map's row act (`select`) names its place by the collection's stable id (`placeId`).

Class: a row act addressed by its place on a screen (`item: "2"`) or by words the handler matched itself. A worker has
no screen, and a pin's number moves when the map is redrawn. The id is a digest of the place's name and address (a
place stored before ids existed gets the same one); the number on the map or the name is the alias `ref_index`
publishes, in pin order, and `refs.resolve` turns into that id.

Varied: by id through the brain's door; a spoken number; a name; an id no place has (a number, a name).
Disarm: `select` reading a 1-based number again → `test_an_id_no_place_has_is_refused` goes red.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from widgets import refs, store
from widgets.map import data as mp

MANIFEST = Path(__file__).resolve().parents[4] / "widgets" / "map" / "manifest.json"
PLACES = [{"name": "Casa Lumbre", "lat": 40.41, "lon": -3.70, "address": "Calle Inventada 1"},
          {"name": "Mesón del Arco", "lat": 40.42, "lon": -3.71, "address": "Plaza Inventada 2"}]


@pytest.fixture(autouse=True)
def pins(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    store.save("map", {**mp._load(), "places": PLACES, "selected": 0})


def test_the_row_act_declares_the_collections_id_as_its_ref():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert m["collections"]["places"]["id"] == "placeId"
    assert m["actions"]["select"]["ref"] == {"key": "placeId"} and set(m["actions"]["select"]["payload"]) == {"placeId"}


def test_an_act_by_id_works_through_the_brains_door():
    from widgets.server_api import brain_action
    asyncio.run(brain_action("map", "select", {"placeId": mp.place_id(PLACES[1])}))
    assert mp.view_data()["selected"] == 2


def test_a_spoken_place_or_name_resolves_to_the_places_id():
    assert refs.resolve("map", "select", "2", {}).payload == {"placeId": mp.place_id(PLACES[1])}
    assert refs.resolve("map", "select", "Casa Lumbre", {}).payload == {"placeId": mp.place_id(PLACES[0])}


def test_an_id_no_place_has_is_refused():
    for pid in ("pl-0000000000", "2", "Casa Lumbre"):
        got = mp.apply_action("select", {"placeId": pid})
        assert got["ok"] is False and "placeId" in got["error"], pid


def test_navigation_from_voice_keeps_the_pin_list_until_the_local_device_starts():
    from widgets.server_api import brain_action
    from widgets import effects
    assert effects.carries("map", "navigate", effects.PRESENT_MOUNT)
    pin = mp.view_data()["places"][1]
    result = asyncio.run(brain_action("map", "navigate", {"placeId": pin["id"]}))
    assert result["ok"] and mp.view_data()["guidance"]["name"] == pin["name"]
    assert mp.view_data()["places"][1] == pin
    assert asyncio.run(brain_action("map", "stop_navigation", {}))["ok"]
    assert not mp.view_data().get("guidance")


def test_a_clean_workspace_has_navigation_and_saved_places_without_a_fork(tmp_path, monkeypatch):
    from widgets import paths, registry, runtime, validator
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "clean"))
    assert not (Path(paths.generated_root()) / "map").exists()
    assert Path(paths.dir_for("map")).resolve() == MANIFEST.parent
    man = runtime.get("map")
    assert registry.origin_of(man) == "builtin"
    assert validator.static_problem(str(MANIFEST.parent)) is None
    assert {"map", "mapa", "navegación por carretera", "navigation"} <= set(man["aliases"])
    assert {"navigate", "stop_navigation", "learn", "forget", "resolve_place", "set_mode", "set_origin",
            "check_providers"} <= man["actions"].keys()


def test_a_saved_pin_survives_clear_and_stays_with_its_workspace(tmp_path, monkeypatch):
    from widgets import rows
    from widgets.server_api import brain_action
    monkeypatch.setattr(mp, "_geocode", lambda *_: pytest.fail("saved places never need geocoding"))
    pin = mp.view_data()["places"][0]["id"]
    payload = {"name": "Workshop", "aliases": ["The studio"], "placeId": pin}
    saved = asyncio.run(brain_action("map", "learn", payload))
    assert saved["ok"], saved
    pid = mp.view_data()["saved"][0]["placeId"]
    assert mp.apply_action("clear")["ok"]
    assert not mp.view_data()["places"]
    assert rows.plan("map", "list", {"collection": "saved"})["rows"][0]["placeId"] == pid
    assert refs.resolve("map", "navigate", "The studio", {}).payload["placeId"] == pid
    assert mp.apply_action("navigate", {"destination": "  THE   STUDIO "})["ok"]
    assert mp.view_data()["guidance"]["lat"] == PLACES[0]["lat"]
    with monkeypatch.context() as other:
        other.setattr(store, "DATA_DIR", str(tmp_path / "other"))
        assert not mp.view_data()["saved"] and not mp.view_data().get("guidance")
        assert not mp.apply_action("navigate", {"placeId": pid})["ok"]
    assert mp.apply_action("learn", {"placeId": pid, "aliases": "New alias, Second"})["ok"]
    assert mp.apply_action("resolve_place", {"name": "New alias"})["place"]["placeId"] == pid
    assert mp.apply_action("forget", {"placeId": pid})["ok"]
    assert not mp.apply_action("navigate", {"placeId": pid, "destination": "Workshop"})["ok"]
    assert not mp.view_data()["saved"]


def test_a_saved_address_is_resolved_once_and_aliases_do_not_overwrite(monkeypatch):
    calls = []
    def lookup(query, deadline):
        calls.append(query)
        return {"lat": 0, "lon": -2, "found": "River"}
    monkeypatch.setattr(mp, "_geocode", lookup)
    saved = mp.apply_action("learn", {"name": "Dock", "address": "River", "aliases": ["Pier"]})
    assert saved["ok"]
    assert not mp.apply_action("learn", {"name": "Pier", "point": {"lat": 20, "lon": 12}})["ok"]
    assert not mp.apply_action("learn", {"name": "Lake", "point": {"lat": 99, "lon": 0}})["ok"]
    assert mp.apply_action("navigate", {"destination": "pier"})["ok"]
    assert mp.view_data()["guidance"]["lat"] == 0
    assert calls == ["River"]


def test_a_route_changes_trip_on_origin_or_mode_and_never_drives_for_a_bicycle(monkeypatch):
    monkeypatch.setattr(mp, "_get", lambda *a, **k: pytest.fail("no driving lookup"))
    assert mp.apply_action("navigate", {"destination": "10,0"})["ok"]
    first = mp.view_data()["guidance"]
    assert mp.apply_action("set_origin", {"point": {"lat": 1, "lon": 0}})["ok"]
    second = mp.view_data()["guidance"]
    assert second["trip"] != first["trip"] and second["origin"]["lon"] == 0
    assert mp.apply_action("set_mode", {"mode": "bicycling"})["ok"]
    third = mp.view_data()["guidance"]
    assert third["trip"] != second["trip"] and "bicycling" in third["links"]["google"]
    assert not mp.apply_action("directions", {"trip": third["trip"], "origin": second["origin"]})["ok"]
    assert mp.apply_action("set_origin", {"clear": True})["ok"]
    assert not mp.view_data()["guidance"].get("origin")
    assert not mp.apply_action("navigate", {"destination": "1,2", "mode": "unknown"})["ok"]


def test_saved_names_can_be_pinned_or_set_as_origin_without_external_lookup(monkeypatch):
    monkeypatch.setattr(mp, "_geocode", lambda *_: pytest.fail("saved name left the widget"))
    payload = {"name": "Pier", "point": {"lat": 0, "lon": -2}, "aliases": ["Landing"]}
    entry = mp.apply_action("learn", payload)["place"]
    assert mp.apply_action("set_origin", {"address": "Landing"})["ok"]
    assert mp.view_data()["origin"]["lon"] == -2
    assert mp.apply_action("show", {"places": ["Landing"]})["ok"]
    assert mp.view_data()["places"][0]["lon"] == -2
    assert mp.apply_action("clear")["ok"]
    assert mp.apply_action("select", {"placeId": entry["placeId"]})["ok"]
    view = mp.view_data()
    assert view["places"][view["selected"] - 1]["name"] == "Pier"


def test_an_explicit_provider_check_survives_reload_without_mutating_the_pin_revision(monkeypatch):
    report = [{"provider": "photon", "status": "empty", "ms": 10}]
    monkeypatch.setattr(mp.travel, "check_providers", lambda get: report)
    before = mp.view_data()
    assert mp.apply_action("check_providers", {})["providers"] == report
    after = mp.view_data()
    assert after["providers"] == report and after["providers_checked_at"] > 0
    assert after["updated"] == before["updated"]


def test_a_saved_pin_moves_with_its_record_and_leaves_an_unrelated_namesake_alone():
    assert mp.apply_action("show", {"places": [{"name": "Office", "lat": 3, "lon": 4}]})["ok"]
    unrelated = mp.view_data()["places"][0]
    pid = mp.apply_action("learn", {"name": "Office", "point": {"lat": 5, "lon": 6}})["place"]["placeId"]
    assert mp.apply_action("select", {"placeId": pid})["ok"]
    view = mp.view_data()
    button = view["places"][view["selected"] - 1]
    assert button["lat"] == 5 and button["id"] != unrelated["id"]
    assert mp.apply_action("learn", {"placeId": pid, "point": {"lat": 9, "lon": 8}})["ok"]
    assert mp.view_data()["places"][1]["lat"] == 9
    assert mp.apply_action("select", {"placeId": pid})["ok"]
    assert mp.view_data()["places"][0] == unrelated and len(mp.view_data()["places"]) == 2
    for target in [button["id"], pid]:
        assert mp.apply_action("navigate", {"placeId": target})["ok"]
        assert mp.view_data()["guidance"]["lat"] == 9


def test_a_coordinate_pair_in_a_pin_name_is_not_geocoded_or_guessed(monkeypatch):
    monkeypatch.setattr(mp, "_geocode", lambda *_: pytest.fail("coordinates reached geocoding"))
    assert mp.apply_action("show", {"places": [{"name": "0, -3.2"}]})["ok"]
    assert mp.view_data()["places"][0]["lon"] == -3.2
    for row in ({"name": "92, 0"}, {"name": "Dock", "lat": 0, "lon": 183}, {"name": "Dock", "lon": 0}):
        assert not mp.apply_action("show", {"places": [row]})["ok"]


def test_device_points_are_nested_outside_the_action_digest_and_repeat_settings_keep_the_trip():
    from widgets.payload_digest import _payload_digest
    fix = {"point": {"lat": 3.125, "lon": -4.25}, "name": "Pier"}
    for action in ("learn", "set_origin"):
        keys = json.loads(MANIFEST.read_text())["actions"][action]["payload"]
        assert "point" in keys and "lat" not in keys and "lon" not in keys
        assert _payload_digest(fix) == {"name": "Pier"}
        assert mp.apply_action(action, fix)["ok"]
    assert mp.apply_action("navigate", {"destination": "7,8"})["ok"]
    start = mp.view_data()["guidance"]
    assert start["origin"]["lat"] == 3.125
    for action, payload in (("set_mode", {"mode": "driving"}), ("set_origin", fix)):
        assert mp.apply_action(action, payload)["ok"]
        assert mp.view_data()["guidance"] == start


def test_a_saved_place_is_minted_and_one_saved_before_the_standard_still_resolves():
    """A saved place is a stored object he can change or remove: `new_id("plc")`. One saved in the old form
    (`saved-<uuid hex>`) keeps its id byte for byte and every door still finds it by it."""
    from nucleo import runtime_ids
    old = "saved-3e4f5a6b7c8d49e0a1b2c3d4e5f60718"
    db = mp._load()
    db["saved"] = [{"placeId": old, "name": "Workshop", "aliases": ["The studio"], "address": "", "lat": 1.0, "lon": 2.0}]
    store.save("map", db)
    new = mp.apply_action("learn", {"name": "Pier", "point": {"lat": 3, "lon": 4}})["place"]["placeId"]
    assert runtime_ids.kind_of(new) == "plc"
    assert [r["placeId"] for r in mp.view_data()["saved"]] == [old, new]
    assert refs.resolve("map", "navigate", "The studio", {}).payload["placeId"] == old
    assert mp.apply_action("select", {"placeId": old})["ok"]
    assert mp.apply_action("navigate", {"placeId": old})["ok"] and mp.view_data()["guidance"]["lat"] == 1.0
    assert mp.apply_action("learn", {"placeId": old, "aliases": "Taller"})["place"]["placeId"] == old
    assert mp.apply_action("forget", {"placeId": old})["ok"]
    assert [r["placeId"] for r in mp.view_data()["saved"]] == [new]
