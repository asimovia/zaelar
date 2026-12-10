"""A search result is picked by its row number whatever obvious name the model gives it (node 4.642).

Measured: `play_result {"index": 1}` was refused with «which one?» and the model retried with the title six seconds
later. The declared field is `item` — the manifest says one name — and `index`, `position` and `number` are the same
reference through the same resolver. Disarmed (named) → red."""
from __future__ import annotations

import json
import pathlib
from types import SimpleNamespace

import pytest

from widgets.musica import browse

ROWS = [{"kind": "track", "name": "Song One", "owner": "First Artist", "uri": ""},
        {"kind": "track", "name": "Song Two", "owner": "Second Artist", "uri": "x:track:2"}]


@pytest.mark.parametrize("payload, position", [({"index": 1}, 1), ({"position": "2"}, 2), ({"number": 2}, 2),
                                               ({"item": 1}, 1)])
def test_a_row_number_by_any_obvious_name_picks_that_row(monkeypatch, payload, position):
    from connectors import music
    monkeypatch.setattr(music, "play_list", lambda items: SimpleNamespace(ok=True, message="w0", reason="", extra={}))
    monkeypatch.setattr(browse, "found_rows", lambda: list(ROWS))
    monkeypatch.setattr(browse, "after_play", lambda q, r: None)
    out = browse.a_play_result("play_result", payload)
    assert out["ok"] and out["position"] == position, out


def test_the_manifest_names_one_field_for_the_row():
    man = json.loads((pathlib.Path(browse.__file__).parent / "manifest.json").read_text(encoding="utf-8"))
    # `where` is the pick's condition (INI-090 S5), not a second name for the row.
    assert [k for k in man["actions"]["play_result"]["payload"] if k != "where"] == ["item"]
