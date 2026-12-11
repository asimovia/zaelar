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
