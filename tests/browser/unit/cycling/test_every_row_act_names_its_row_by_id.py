"""V2-965 P2 — the cycling card's row acts name their ride, segment or bike by the collection's stable id.

Class: a row act addressed by its place on a screen (`ghost_select {n}`: the pill's number, which moves as he rides in
and out of segments) or by a key no collection declares. The rides, segments and bikes are declared collections keyed
by the key every act takes (`ride`, `segment`, `bike`: the row's id); a name, a town or a date is the alias `ref_index`
publishes and `refs.resolve` turns into that id. The card's own naming rule (`names.pick`) still reads a name the
model sends straight (an alias, never a place).

Varied: a rename by id through the brain's door; a delete through the rows door (`rows` + `via`); a ride said by its
town and a segment by its name, resolved to the id; an id no row has. Disarm: give `ghost_select` its `n` back → the
manifest test goes red.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from widgets import refs

MANIFEST = Path(__file__).resolve().parents[4] / "widgets" / "cycling" / "manifest.json"


@pytest.fixture
def rows(cyc):
    db = cyc._load()
    db["sessions"] = [{"id": 7, "status": "done", "name": "Morning loop", "locality": "Sitges",
                       "started_at": "2026-11-02T08:00:00Z", "distance_km": 20},
                      {"id": 9, "status": "done", "name": "Evening", "locality": "Vic",
                       "started_at": "2026-11-03T08:00:00Z", "distance_km": 12}]
    db["segments"] = [{"id": 4, "name": "Lighthouse climb", "distance_m": 800}]
    db["bikes"] = [{"id": 3, "name": "Canyon", "kind": "pedal"}]
    cyc._save(db)
    return cyc


def test_every_row_act_declares_a_collections_id_and_no_place():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cols = {c: s["id"] for c, s in m["collections"].items()}
    assert cols == {"rides": "ride", "segments": "segment", "bikes": "bike"}
    for name, spec in m["actions"].items():
        assert not {"n", "index"} & set(spec.get("payload") or {}), f"`{name}` takes a place"
        ref = refs.spec_of(spec)["key"]
        assert not ref or ref in cols.values(), f"`{name}` names its row by `{ref}`"


def test_a_rename_by_id_works_through_the_brains_door(rows):
    from widgets.server_api import brain_action
    asyncio.run(brain_action("cycling", "rename_ride", {"ride": "9", "name": "Night spin"}))
    assert next(s for s in rows._load()["sessions"] if s["id"] == 9)["name"] == "Night spin"


def test_a_ride_or_segment_said_by_its_name_resolves_to_its_id(rows):
    assert refs.resolve("cycling", "delete_ride", "Sitges", {}).payload == {"ride": "7"}
    assert refs.resolve("cycling", "rename_segment", "Lighthouse climb", {"name": "x"}).payload["segment"] == "4"
    assert refs.resolve("cycling", "edit_bike", "Canyon", {}).payload["bike"] == "3"


def test_an_id_no_row_has_is_refused(rows):
    assert rows.apply_action("delete_ride", {"ride": "99"}) == {"ok": False, "error": "ride_not_found"}
    assert len(rows._load()["sessions"]) == 2


def test_the_declared_selector_reads_and_deletes_only_the_selected_ride(rows):
    from widgets.server_api import brain_action

    query = {"collection": "rides", "where": {"ride": ["7", "9"]}, "except": {"ride": 7}}
    result = asyncio.run(brain_action("cycling", "rows.list", query))
    assert result["ok"] and [r["ride"] for r in result["rows"]] == [9]
    assert all("ride" not in r for r in rows._load()["sessions"])
    deleted = asyncio.run(brain_action("cycling", "rows.delete", query))
    assert deleted["ok"] and deleted["done"] == 1
    assert [r["id"] for r in rows._load()["sessions"]] == [7]
