"""V2-980-T8 · «Stop sharing that torrent» keeps the file: on a FINISHED download it is `torrent_unshare` (filed into
the library, its handle retired, so it stops seeding), never `torrent_delete`, which cancels and deletes. The
conversation reads an action by its name and hint only, so the hint is what tells the two apart."""
from __future__ import annotations

from widgets import brief, runtime


def _offered(wid: str) -> list[str]:
    acts = (runtime.get(wid) or {}).get("actions") or {}
    return [n for names in brief.offered_by_screen(acts, hints=True).values() for n in names]


def test_the_save_door_says_it_stops_sharing():
    assert any(n.startswith("torrent_unshare") and "library" in n for n in _offered("archivos")), _offered("archivos")


def test_removing_still_asks_first():
    assert (runtime.get("archivos") or {})["actions"]["torrent_delete"].get("confirm") is True


# ── an act on ONE download names a live one, or it is refused before anything runs ──
import pytest  # noqa: E402

from widgets import contract, store  # noqa: E402
from widgets.archivos import data as arch, torrents as tor  # noqa: E402


class _Svc:
    def __init__(self, live):
        self.live, self.removed, self.filed = {r["id"]: r for r in live}, [], []

    def available(self):
        return True

    def active(self):
        return [{"ok": True, **r} for r in self.live.values()]

    def remove(self, rid):
        self.removed.append(rid)
        return {"ok": True, "removed": self.live.pop(rid, None) is not None}

    def file_it(self, rid):
        self.filed.append(rid)
        return {"ok": True}


_FILM = {"id": "t1", "name": "Big Buck Bunny", "state": "seeding", "progress": 1.0, "kind": "video"}
_SONG = {"id": "t2", "name": "Sintel soundtrack", "state": "seeding", "progress": 1.0, "kind": "audio"}


@pytest.fixture
def svc(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    box = {}

    def use(*live):
        box["s"] = _Svc([dict(r) for r in live])
        monkeypatch.setattr(tor, "_svc", lambda: box["s"])
        return box["s"]
    return use


@pytest.mark.parametrize("act", ["torrent_delete", "torrent_unshare", "torrent_open"])
def test_an_id_that_is_no_download_is_refused_with_the_rows_there_are(svc, act):
    s = svc(_FILM, _SONG)
    got = arch.apply_action(act, {"id": "all"})
    assert got["ok"] is False and got["needs"] == "which_one", got
    assert [r["item"] for r in got["rows"]] == ["t1", "t2"], got
    assert not s.removed and not s.filed, "nothing ran for an id that names nothing"


def test_with_no_download_the_refusal_says_there_is_none(svc):
    s = svc()
    got = arch.apply_action("torrent_delete", {"id": "t1"})
    assert got["ok"] is False and "rows" not in got and got["error"], got
    assert not s.removed


def test_the_gate_reads_the_same_refusal_before_he_is_asked(svc):
    svc(_FILM)
    assert contract.would_refuse("archivos", "torrent_delete", {"id": "all"})["ok"] is False
    assert contract.would_refuse("archivos", "torrent_delete", {"id": "t1"}) is None


def test_a_live_one_is_removed_and_a_remove_that_took_nothing_is_no_yes(svc, monkeypatch):
    s = svc(_FILM)
    assert arch.apply_action("torrent_delete", {"id": "t1"})["ok"] is True and s.removed == ["t1"]
    s.live["t1"] = dict(_FILM)                            # the card still lists it, the client no longer holds it
    monkeypatch.setattr(s, "remove", lambda rid: {"ok": True, "removed": False})
    assert arch.apply_action("torrent_delete", {"id": "t1"})["ok"] is False
