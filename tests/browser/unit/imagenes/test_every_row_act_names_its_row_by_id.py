"""V2-965 P2 — the picture viewer's row acts (`select`, `wallpaper`) name their picture by the collection's stable id.

Class: a row act addressed by its place on a screen (`item: "3"`) or by words the handler matched itself. A worker has
no screen, and a place read later names whatever sits there now. The id is the picture's `url` (unique per set: the
viewer drops a repeated url); «the third one» or a title is the alias `ref_index` publishes, in the strip's order, and
`refs.resolve` turns into that id.

Varied: by id through the brain's door; a spoken number; an exact title; `wallpaper` with no id (the one in view); an
id no picture has. Disarm: `_by_url` reading a 1-based number again → `test_an_id_no_picture_has_is_refused` goes red.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from widgets import refs, store

MANIFEST = Path(__file__).resolve().parents[4] / "widgets" / "imagenes" / "manifest.json"
PICS = [{"url": f"https://img.invalid/{c}.jpg", "title": t, "site": "img.invalid"}
        for c, t in (("a", "Lighthouse at dawn"), ("b", "Harbour by night"), ("c", "Empty beach"))]


@pytest.fixture
def viewer(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.imagenes import data
    assert data.apply_action("show", {"items": PICS})["ok"]
    return data


def test_the_row_acts_declare_the_collections_id_as_their_ref():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert m["collections"]["items"]["id"] == "url"
    assert m["actions"]["select"]["ref"] == {"key": "url"} and set(m["actions"]["select"]["payload"]) == {"url"}
    assert m["actions"]["wallpaper"]["ref"] == {"key": "url", "optional": True}


def test_an_act_by_id_works_through_the_brains_door(viewer):
    from widgets.server_api import brain_action
    asyncio.run(brain_action("imagenes", "select", {"url": PICS[1]["url"]}))
    assert viewer.view_data()["i"] == 1


def test_a_spoken_place_or_title_resolves_to_the_pictures_id(viewer):
    assert refs.resolve("imagenes", "select", "3", {}).payload == {"url": PICS[2]["url"]}
    assert not refs.resolve("imagenes", "select", "", {"url": "2"}).ok
    assert refs.resolve_ids("imagenes", "select", {}, pos=2).payload["url"] == PICS[1]["url"]
    assert refs.resolve("imagenes", "wallpaper", "Lighthouse at dawn", {}).payload == {"url": PICS[0]["url"]}


def test_an_id_no_picture_has_is_refused(viewer):
    for rid in ("https://img.invalid/z.jpg", "2", "Empty beach"):
        got = viewer.apply_action("select", {"url": rid})
        assert got["ok"] is False and got["error"] == "not_on_screen" and got["on_screen"][0]["no"] == 1, rid


def test_replacing_a_slideshow_with_local_files_starts_still(viewer, monkeypatch):
    assert viewer.apply_action("slideshow")["ok"]
    monkeypatch.setattr(viewer, "_local_files", lambda: PICS[:1])
    assert viewer.apply_action("local")["ok"]
    assert viewer.view_data()["auto"] is False


def test_a_clear_never_reuses_the_previous_set_identity(viewer):
    first = viewer.view_data()["set_seq"]
    viewer.apply_action("clear")
    viewer.apply_action("show", {"items": PICS[::-1]})
    assert viewer.view_data()["set_seq"] > first


@pytest.mark.parametrize("incoming", [PICS, 3, [{"url": "invalid"}]])
def test_an_append_without_a_new_picture_is_not_a_success(viewer, incoming):
    before = viewer.view_data()
    assert not viewer.apply_action("add", {"items": incoming})["ok"]
    assert viewer.view_data() == before


def test_a_direct_append_needs_its_items(viewer):
    assert not viewer.apply_action("add", {})["ok"]


@pytest.mark.parametrize("lang, message", [
    ("en", "No new picture fits in this set."),
    ("es", "No se pudo añadir ninguna imagen nueva a este conjunto."),
])
def test_an_empty_append_speaks_its_own_refusal(viewer, monkeypatch, lang, message):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    reply = viewer.apply_action("add", {"items": PICS})
    assert reply["say"] == "widgets.imagenes.refusal_no_new"
    assert reply["error"] == "no_new" and reply["detail"] == message


def test_a_printed_position_binds_to_one_picture_even_when_the_sites_match(viewer):
    assert refs.resolve_ids("imagenes", "wallpaper", {}, pos=2).payload["url"] == PICS[1]["url"]
    hit = refs.resolve_ids("imagenes", "select", {}, pos=2)
    assert hit.ok and hit.payload["url"] == PICS[1]["url"]
    assert not refs.resolve_ids("imagenes", "select", {"url": PICS[2]["url"]}, pos=2).ok


def test_the_brief_keeps_the_published_numbers_next_to_the_pictures(viewer):
    line = refs.items_line("imagenes")
    assert "2 «Harbour by night»" in line and "3 «Empty beach»" in line
