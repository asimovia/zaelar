"""A list emptied or deleted by its name or number has an end state that is READ, not «unverifiable» (node 4.705).

`clear_list` and `delete_list` declared `done_when_unreadable` («the list is named by its name or number, which only the
card maps to its rows»), so their receipt was never `met` and the act stayed «to be finished» in the next turn
(diagnosis §3, «apaga las luces»: the model went back to the list instead of answering). The card's own seam
(`agenda.spec_call`) now resolves the list by the same `pick_list` the act uses, and the manifest declares the end state
over its id: no task left in it, and for `delete_list` the list gone too. General is only emptied, so its delete owes
the clear. A list it cannot pick stays unverifiable — never a guess. ES and EN names, by name and by number, each
turned into the list's id by the door first (V2-965: the act and its end state read only the id).
"""
from __future__ import annotations

import pytest

from nucleo.circuit import spec, verify


@pytest.fixture
def ag(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as _d
    return _d


def _list(ag, name: str, rows: list[str]) -> dict:
    assert ag.apply_action("add_list", {"name": name, "items": rows})["ok"]
    from widgets.agenda import task_read
    return task_read.pick_list(ag.load_db(), name)[0]


@pytest.mark.parametrize("name, rows", [("compras", ["pan", "leche"]), ("Groceries", ["bread", "milk"])])
@pytest.mark.parametrize("by", ["name", "number"])
@pytest.mark.parametrize("action", ["clear_list", "delete_list"])
def test_the_act_is_met_when_it_landed(ag, name, rows, by, action):
    lst = _list(ag, name, rows)
    _list(ag, "otra" if name == "compras" else "other", ["x"])           # a neighbour that must stay
    from widgets import refs
    got = refs.resolve_ids("agenda", action, {"list": name} if by == "name" else {}, None if by == "name" else lst["no"])
    assert got.ok and got.payload["list"] == lst["id"], (got.needs, got.payload)
    want = spec.render("agenda", action, got.payload)
    assert want is not None, "the end state renders over the list's id"
    assert verify.check(want) is False, "before the act its rows are there"
    assert ag.apply_action(action, got.payload)["ok"]
    assert verify.check(want) is True, (action, ag.load_db().get("taskLists"))


def test_deleting_general_owes_only_its_emptying(ag):
    from widgets.agenda import task_read
    assert ag.apply_action("add_task", {"title": "llamar al fontanero"})["ok"]
    general = next(l for l in task_read.lists(ag.load_db()) if l["id"] == task_read.GENERAL)
    want = spec.render("agenda", "delete_list", {"list": general["id"]})
    assert ag.apply_action("delete_list", {"list": general["id"]})["ok"]
    assert verify.check(want) is True, "General stays, emptied: that is what its delete does"


def test_a_list_it_cannot_pick_stays_unverifiable(ag):
    _list(ag, "compras", ["pan"])
    assert spec.render("agenda", "clear_list", {"list": "una lista que no existe"}) is None
    assert spec.render("agenda", "clear_list", {"list": "9"}) is None
