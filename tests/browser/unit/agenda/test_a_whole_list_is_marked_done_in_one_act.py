"""«Mark them all done except the police one» is ONE act of the agenda (INI-042, cloud session of 2026-12-03).

`done` marks one task, so the order became an act per task — and between two acts he spoke on, the rest was held and
nothing was marked. `done {all: true}` marks every pending task of a list in one act and keeps the ones he names
— a variant of the verb that exists, never a second verb beside it. The rule of
every «except» in this card holds (V2-720): a keeper that names nothing refuses the act and asks which — it never
becomes «all of them».
"""
from __future__ import annotations

import json
import pathlib

import pytest

from nucleo.conversation_host.acts_widget import receipt

MANIFEST = json.loads((pathlib.Path(__file__).resolve().parents[4] / "widgets" / "agenda" / "manifest.json").read_text("utf-8"))


@pytest.fixture
def ag(tmp_path, monkeypatch):
    """ISOLATED store — never the operator's real agenda."""
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.agenda import data as _d
    for title in ("w_bread", "w_milk", "w_go to the police"):
        _d.apply_action("add_task", {"title": title})
    return _d


def _status(res: dict) -> dict:
    return {i["title"]: i["status"] for i in res["list_items"]}


def test_all_but_the_one_he_keeps_are_marked_in_one_act_and_the_receipt_reads_them_back(ag):
    res = receipt("agenda", ag.apply_action("done", {"all": True, "keep": ["police"]}), True)
    assert res["marked"] == ["w_bread", "w_milk"] and res["kept"] == ["w_go to the police"]
    assert _status(res) == {"w_bread": "done", "w_milk": "done", "w_go to the police": "todo"}, res


def test_with_no_keeper_the_whole_list_is_marked_and_a_number_keeps_too(ag):
    assert _status(ag.apply_action("done", {"all": True, "keep": "2"})) == {"w_bread": "done", "w_milk": "todo", "w_go to the police": "done"}
    assert set(_status(ag.apply_action("done", {"all": True})).values()) == {"done"}


def test_a_keeper_that_names_nothing_refuses_the_act_and_marks_nothing(ag):
    """Disarm: skip a keeper that is not found → «all but the dentist» marks all three."""
    res = ag.apply_action("done", {"all": True, "keep": ["w_the dentist"]})
    assert res["ok"] is False and res.get("asks") == "which" and "w_bread" in res["candidates"], res
    assert set(_status(ag.apply_action("show_tasks", {})).values()) == {"todo"}, "nothing was marked"


def test_nothing_left_to_mark_is_said_never_an_ok(ag):
    ag.apply_action("done", {"all": True})
    again = ag.apply_action("done", {"all": True})
    assert again["ok"] is False and "no pending task" in again["error"]


def test_one_task_is_still_marked_as_before(ag):
    res = ag.apply_action("done", {"task": "w_milk"})
    assert _status(res) == {"w_bread": "todo", "w_milk": "done", "w_go to the police": "todo"}


def test_it_is_a_variant_of_the_same_verb_and_its_end_state_is_read_in_that_list(ag):
    from nucleo import circuit
    from nucleo.circuit import spec
    declared = MANIFEST["actions"]["done"]
    assert {"all", "keep"} <= set(declared["payload"]) and "done_all" not in MANIFEST["actions"], "no second verb beside it"
    call = {"all": True, "keep": ["police"]}
    dw = spec.render("agenda", "done", call)
    assert dw and dw["where"] == {"listId": "general", "status": "done"}, dw
    assert circuit.receipt_done({"done_when": dw}, True, wait_s=0.0).get("done") != "met", "nothing is marked yet"
    ag.apply_action("done", call)
    assert circuit.receipt_done({"done_when": dw}, True, wait_s=0.0).get("done") == "met"
    one = spec.render("agenda", "done", {"taskId": "t_w_milk"})
    assert one["where"] == {"id": "t_w_milk", "status": "done"}, "one task is still verified by its id"
