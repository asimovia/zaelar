"""V2-952 T4 · A saved list is a COLLECTION with its own page, never the queue.

  · each list is {id, name, origin, items, updated}; an old store's snapshots {name, items, saved_at} are migrated on
    read, names and videos kept;
  · create / add (by a videoId the card already holds, never a search) / remove / move / rename work on the list;
  · `open_list` opens the list's page and does not touch the queue; only `play_list` hands the list to the queue;
  · the card reads `lists_index` (id, name, origin, count, first thumbnail) and `list_open`.
"""
import pytest

from widgets import store
from widgets.youtube import data as yt

_A, _B, _C = "AAAAAAAAAAA", "BBBBBBBBBBB", "CCCCCCCCCCC"


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    db = yt._load()
    db["search_results"] = [{"videoId": v, "title": "T" + v[0], "channel": "C"} for v in (_A, _B, _C)]
    db["list"] = [{"videoId": _C, "title": "queued", "url": "https://youtu.be/" + _C}]
    store.save(yt.WID, db)


def test_an_old_store_of_snapshots_becomes_collections_without_losing_anything():
    db = yt._load()
    db["lists"] = [{"name": "tarde", "items": [{"videoId": _A, "title": "Uno"}], "saved_at": 7}]
    store.save(yt.WID, db)
    first, again = yt._load()["lists"][0], yt._load()["lists"][0]
    assert first["name"] == "tarde" and [it["title"] for it in first["items"]] == ["Uno"]
    assert first["origin"] == "mine" and first["updated"] == 7 and first["id"] and first["id"] == again["id"]


def test_create_add_move_remove_and_rename_work_on_the_list():
    lid = yt.apply_action("create_list", {"name": "Cocina"})["id"]
    assert yt.apply_action("add_to_list", {"list": lid, "videoId": _A})["count"] == 1
    assert yt.apply_action("add_to_list", {"list": "cocina", "videoId": _B})["count"] == 2
    assert yt.apply_action("add_to_list", {"list": lid, "videoId": "ZZZZZZZZZZZ"})["error"] == "unknown_video"
    assert yt.apply_action("move_in_list", {"list": lid, "videoId": _B, "to": 1})["order"] == ["TB", "TA"]
    assert yt.apply_action("remove_from_list", {"list": lid, "videoId": _A})["count"] == 1
    r = yt.apply_action("rename_list", {"list": lid, "name": "Recetas"})
    assert r["ok"] and r["name"] == "Recetas"
    idx = yt.view_data()["lists_index"]
    assert idx == [{"id": lid, "name": "Recetas", "origin": "mine", "count": 1, "updated": idx[0]["updated"],
                    "thumb": "https://i.ytimg.com/vi/%s/mqdefault.jpg" % _B}]


def test_opening_a_list_shows_its_page_and_never_touches_the_queue():
    lid = yt.apply_action("create_list", {"name": "Cocina"})["id"]
    yt.apply_action("add_to_list", {"list": lid, "videoId": _A})
    r = yt.apply_action("open_list", {"list": "cocina"})
    d = yt.view_data()
    assert r["ok"] and d["list_page"] == lid and d["list_open"]["name"] == "Cocina"
    assert [it["videoId"] for it in d["list"]] == [_C], "opening a list overwrote the queue"
    assert (d.get("goto_tab") or {}).get("tab") == "listas"


def test_playing_a_list_replaces_the_queue_and_starts_it():
    lid = yt.apply_action("create_list", {"name": "Cocina"})["id"]
    yt.apply_action("add_to_list", {"list": lid, "videoId": _A})
    yt.apply_action("add_to_list", {"list": lid, "videoId": _B})
    r = yt.apply_action("play_list", {"list": lid})
    d = yt.view_data()
    assert r["ok"] and d["videoId"] == _A and [it["videoId"] for it in d["list"]] == [_A, _B]


def test_saving_the_queue_makes_a_new_list_and_keeps_the_queue():
    r = yt.apply_action("save_list", {"name": "Ahora"})
    d = yt.view_data()
    assert r["ok"] and r["count"] == 1 and [it["videoId"] for it in d["list"]] == [_C]
    assert [L["name"] for L in d["lists_index"]] == ["Ahora"]
