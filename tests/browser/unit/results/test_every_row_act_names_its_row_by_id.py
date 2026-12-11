"""V2-965 P2 — the results sheet's row acts (`detail`, `choose`) name their row by the collection's stable id.

Class: a row act addressed by its place on a screen (`index`) or by loose words the handler matched itself. A worker
has no screen, and a place read later names whatever sits there now. The id is `url` (a row with no page of its own:
its title, the same url-or-title the sheet dedupes by); «the second one», a title or a badge is the alias the sheet
publishes in `ref_index` and `refs.resolve` turns into that id.

Varied: by id through the brain's door; a spoken number with two sheets on disk; a badge; a row with no url; an id no
row has. Disarm: `by_id` matching the title when a url exists → `test_an_id_no_row_has_is_refused` goes red.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from widgets import refs, store
from widgets.results import data

MANIFEST = Path(__file__).resolve().parents[4] / "widgets" / "results" / "manifest.json"
ROWS = [{"title": "Casa Fuster", "url": "https://hotels.invalid/fuster", "badge": "Best value"},
        {"title": "Hotel Neri", "url": "https://hotels.invalid/neri"},
        {"title": "Plan Ibiza en familia"}]


@pytest.fixture(autouse=True)
def sheet(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    store._last_hash.pop("results", None)
    assert data.apply_action("present", {"title": "Hotels", "choosable": True, "items": ROWS})["ok"]


def test_the_row_acts_declare_the_collections_id_as_their_ref():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert m["collections"]["items"]["id"] == "url"
    for name in ("detail", "choose"):
        spec = m["actions"][name]
        assert spec["ref"] == {"key": "url"} and set(spec["payload"]) == {"url"}, name


def test_an_act_by_id_works_through_the_brains_door():
    from widgets.server_api import brain_action
    asyncio.run(brain_action("results", "choose", {"url": "https://hotels.invalid/neri"}))
    assert data.view_data()["chosen"] == "Hotel Neri"
    assert data.apply_action("detail", {"url": "Plan Ibiza en familia"})["detail"] == "Plan Ibiza en familia"


def test_a_spoken_place_or_badge_resolves_to_the_rows_id():
    assert refs.resolve("results", "detail", "2", {}).payload["url"] == "https://hotels.invalid/neri"
    assert refs.resolve("results", "detail", "best value", {}).payload["url"] == "https://hotels.invalid/fuster"
    assert refs.resolve("results", "choose", "Plan Ibiza en familia", {}).payload["url"] == "Plan Ibiza en familia"


def test_an_id_no_row_has_is_refused():
    for rid in ("https://hotels.invalid/ritz", "Hotel Neri", "2"):
        got = data.apply_action("detail", {"url": rid})
        assert got["ok"] is False and got["say"] == "widgets.results.refusal_no_row", rid
