"""An act that names a CONTAINER (a list, a group, a playlist) asks like a sweep: what goes is everything inside.

The consent rule counts the radius of a call before it decides whether to ask (V2-720). A selector that names ONE
list was counted as one thing, so `clear_list {list: general}` emptied three tasks with no question, although the
manifest says `confirm: true`. The class is every confirm-gated act whose selector names a container: each declares
`fans_out: true`, and the agenda counts the rows of the list it would empty (`sweep.radius`), so the question can say
how many. The lists, groups and playlists here are invented; the store is a temp dir.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from widgets import store

ENGINE = Path(__file__).resolve().parents[4]

#: The container acts of the catalogue: one selector, everything inside it goes.
CONTAINERS = {("agenda", "clear_list"), ("agenda", "delete_list"), ("agenda", "dedupe_meetings"),
              ("contactos", "delete_group"), ("musica", "delete_playlist"), ("youtube", "delete_list")}


def _declared() -> list[tuple[str, str, dict]]:
    out = []
    for p in sorted((ENGINE / "widgets").glob("*/manifest.json")):
        acts = (json.loads(p.read_text()).get("actions") or {})
        out += [(p.parent.name, n, a) for n, a in acts.items() if isinstance(a, dict)]
    return out


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})


@pytest.mark.parametrize("wid,name", sorted(CONTAINERS))
def test_every_container_act_declares_that_it_fans_out(wid, name):
    spec = next(a for w, n, a in _declared() if (w, n) == (wid, name))
    assert spec.get("confirm") is True and spec.get("fans_out") is True, f"{wid}:{name}"


@pytest.mark.parametrize("wid,name", sorted(CONTAINERS | {(w, n) for w, n, a in _declared()
                                                         if a.get("fans_out") is True and a.get("confirm") is True}))
def test_a_container_named_by_its_selector_asks(wid, name):
    from nucleo.acts import frontend
    from widgets import actions as _wa, contract
    spec = dict(frontend.declared_actions(wid)[name])
    field = contract.selector_for(wid, name, spec) or next(iter(spec.get("payload") or {"x": 1}))
    assert frontend.action_mode_now(wid, name, {field: "Weekend errands"}) == _wa.CONFIRM, \
        f"{wid}:{name} named one container and ran without a question"


def _lists(rows_in_general: int) -> None:
    from widgets.agenda import data as ag
    db = ag.load_db()
    db["taskLists"] = [{"id": "general", "name": "General"}, {"id": "l2", "name": "Shopping"}]
    db["tasks"] = ([{"id": f"t{i}", "title": f"Task {i}", "listId": "general"} for i in range(rows_in_general)]
                   + [{"id": "s1", "title": "Bread", "listId": "l2"}])
    store.save(ag.WIDGET_ID, db)


def test_the_agenda_counts_the_rows_of_the_list_it_would_empty():
    from widgets.agenda import data as ag
    _lists(3)
    assert ag.radius("clear_list", {"list": "general"}) == 3
    assert ag.radius("delete_list", {"list": "Shopping"}) == 2, "the list goes too: its one row and itself"
    assert ag.radius("delete_list", {"list": "general"}) == 3, "General is only emptied: its rows, not itself"
    assert ag.radius("clear_list", {"list": ""}) is None, "no list named: nothing to count, the handler refuses"
    assert ag.radius("clear_list", {"list": "Nowhere"}) is None


def test_emptying_a_list_of_three_asks_and_names_how_many():
    from nucleo.acts import frontend
    from widgets import actions as _wa
    _lists(3)
    assert frontend.action_mode_now("agenda", "clear_list", {"list": "general"}) == _wa.CONFIRM
    assert frontend.action_verdict("agenda", "clear_list", {"list": "general"})["n"] == 3
