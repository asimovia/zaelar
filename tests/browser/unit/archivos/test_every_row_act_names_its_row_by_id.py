"""V2-965 P2 — the file manager's row acts name their row by a declared collection's stable id.

Class: a row act addressed by its place on a screen — `torrent_download {item: 2}`, the catalogue's number, which
renumbers on every search — or a file opened by «the third» read inside the handler. A worker has no screen. The
catalogue row is named by its `releaseId` (the torrent's info-hash), a file by its `fileId` (the `entries`
collection's id), a live download by its `id` (`transfers`); the number the card prints or a title is the alias
`ref_index` publishes, in screen order, and `refs.resolve` turns into that id. A folder takes its id or a shelf's
name the card resolves itself (an open `ref`).

Varied: a download by id through the brain's door; a spoken number and a title, each resolved to the id; a number
or a title sent as the id, refused. Disarm: `by_id` reading a 1-based number again → the refusal test goes red.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from widgets import refs, store
from widgets.archivos import data as arx
from widgets.archivos import torrents as tor

MANIFEST = Path(__file__).resolve().parents[4] / "widgets" / "archivos" / "manifest.json"
_RELEASES = [{"title": "A Film 1080p", "magnet": "magnet:?xt=urn:btih:AAA1"},
             {"title": "A Film 720p", "magnet": "magnet:?xt=urn:btih:BBB2"}]


class _Svc:
    def __init__(self):
        self.added = []

    def catalog(self, query):
        return {"ok": True, "releases": [dict(r) for r in _RELEASES]}

    def add_magnet(self, magnet, *, keep=False):
        self.added.append(magnet)
        return {"ok": True, "id": "rid1"}

    def available(self):
        return True

    def active(self):
        return []


@pytest.fixture
def svc(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    s = _Svc()
    monkeypatch.setattr(tor, "_svc", lambda: s)
    assert arx.apply_action("torrent_search", {"query": "a film"})["ok"]
    return s


def test_every_row_act_names_a_declared_collections_id():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ids = {c["id"] for c in m["collections"].values()}
    assert ids == {"fileId", "releaseId", "id"}
    for name, spec in m["actions"].items():
        assert not {"n", "index", "item"} & set(spec.get("payload") or {}), f"`{name}` takes a place"
        r = refs.spec_of(spec)
        assert not r["key"] or r["open"] or r["key"] in ids, f"`{name}` names its row by `{r['key']}`"


def test_a_download_by_id_works_through_the_brains_door(svc):
    from widgets.server_api import brain_action
    asyncio.run(brain_action("archivos", "torrent_download", {"releaseId": "bbb2"}))
    assert svc.added == ["magnet:?xt=urn:btih:BBB2"]


def test_a_spoken_number_or_title_resolves_to_the_rows_id(svc):
    assert refs.resolve("archivos", "torrent_download", "2", {}).payload == {"releaseId": "bbb2"}
    assert refs.resolve("archivos", "torrent_download", "A Film 1080p", {}).payload == {"releaseId": "aaa1"}


def test_an_id_no_row_has_is_refused(svc):
    for rid in ("2", "A Film 720p", "zzz"):
        res = arx.apply_action("torrent_download", {"releaseId": rid})
        assert res["ok"] is False and "releaseId" in res["error"], rid
    assert svc.added == []
