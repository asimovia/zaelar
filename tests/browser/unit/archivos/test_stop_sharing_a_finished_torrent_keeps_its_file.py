"""V2-980-T8 · «Stop sharing that torrent» keeps the file: on a FINISHED download it is `torrent_save` (filed into
the library, its handle retired, so it stops seeding), never `torrent_remove`, which cancels and deletes. The
conversation reads an action by its name and hint only, so the hint is what tells the two apart."""
from __future__ import annotations

from widgets import brief, runtime


def _offered(wid: str) -> list[str]:
    acts = (runtime.get(wid) or {}).get("actions") or {}
    return [n for names in brief.offered_by_screen(acts, hints=True).values() for n in names]


def test_the_save_door_says_it_stops_sharing():
    assert any(n.startswith("torrent_save") and "stops sharing" in n for n in _offered("archivos")), _offered("archivos")


def test_removing_still_asks_first():
    assert (runtime.get("archivos") or {})["actions"]["torrent_remove"].get("confirm") is True
