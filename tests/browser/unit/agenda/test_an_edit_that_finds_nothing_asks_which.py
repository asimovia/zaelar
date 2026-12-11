"""An edit that finds no appointment is a QUESTION to him, never a retry with a looser selector (V2-950 T3).

Measured on a sandbox pass (EN): «move Thursday's meeting to four» was sent as «Dentist» at 16:00 on Thursday; the
card answered «I can't find that appointment», the model tried again without the hour, and moved the dentist. Every
edit of a row — move, update, cancel, remind — that matches nothing now carries the «ask him which» mark
(`widgets.contract.ASKS_WHICH`) with that day's appointments to name one by: the manager runs no other act in that
answer (`act._act`, `asked_which`), only reads, until his next words.
"""
from __future__ import annotations
from tests.browser.unit.agenda.door import mid, said  # noqa: E402

import pytest

from conversation.ports import Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from nucleo.conversation_host.acts_widget import receipt
from tests.conversation.unit.convkit import Harness
from widgets.agenda import data as agenda

DAY = "2031-01-16"
EDITS = {"move_meeting": {"newTime": "16:00"}, "update_meeting": {"newTitle": "x"},
         "cancel_meeting": {}, "set_reminder": {"at": "10:00"}}


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    from nucleo.pulse import scheduler
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scheduler, "create", lambda *a, **k: {"ok": True, "id": "job"})
    monkeypatch.setattr(scheduler, "cancel", lambda ref: None)


def _seed(lang: str) -> tuple[str, str]:
    meeting, dentist = ("Reunión del equipo", "Dentista") if lang == "es" else ("Team meeting", "Dentist")
    agenda.apply_action("add_meeting", {"title": meeting, "date": DAY, "startTime": "11:00"})
    agenda.apply_action("add_meeting", {"title": dentist, "date": "2031-01-20", "startTime": "16:00"})
    return meeting, dentist


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("action", sorted(EDITS))
def test_an_edit_that_matches_nothing_asks_which_with_that_days_rows(action, lang):
    meeting, dentist = _seed(lang)
    before = agenda.view_data()["meetings"]
    res = agenda.apply_action(action, {"meetingId": mid(dentist), "date": DAY, **EDITS[action]})   # not on that day
    assert res.get("ok") is False and res.get("asks") == "which", res
    assert res["candidates"] == [f"«{meeting}» {DAY} 11:00"], res["candidates"]
    assert agenda.view_data()["meetings"] == before, "a question changes nothing"
    assert receipt("agenda", res, False)["asks"] == "which", "the host's receipt keeps the mark"


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_second_act_of_that_answer_is_held(lang):
    from conversation.store import MemoryStore
    store = MemoryStore()
    _meeting, dentist = _seed(lang)
    asked = said("move_meeting", {"title": dentist, "date": DAY, "newTime": "16:00"})
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult("rejected", data=receipt("agenda", asked, False))
    h.model.default = lambda ids: ([ToolCall("c1", "agenda_add", {"n": "w1"}), ToolCall("c2", "delete_all", {}), Done()]
                                   if len(h.model.calls) == 1 else [reply("w_which one?"), Done()])
    h.typed("w_move it", 0)
    h.settle(3000)
    assert [c[0] for c in h.tools.calls] == ["agenda_add"], h.tools.calls
    assert [p["reason"] for _k, lab, p in h.tel.events if lab == "refused"] == ["asked_which"]


def _declared(collection: str) -> list[str]:
    """The actions the manifest declares as an edit or a removal of one row of `collection` (its protocol's class)."""
    import json
    import pathlib
    acts = json.loads((pathlib.Path(agenda.__file__).parent / "manifest.json").read_text("utf-8"))["protocol"]["acts"]
    out = []
    for spec in acts.values():
        if spec.get("collection") == collection and spec.get("class") in ("edit", "remove"):
            to = spec["to"]
            out += list(to.values()) if isinstance(to, dict) else [to]
    return sorted(set(out) - {"restore"})          # `restore` names what the bin holds, not a row by its selector


TASK_EDITS = _declared("tasks")


def test_the_task_edits_are_read_from_the_declared_class():
    assert {"done", "delete_task", "update_task"} <= set(TASK_EDITS), TASK_EDITS


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("action", TASK_EDITS)
def test_a_task_edit_that_matches_nothing_asks_which_with_the_lists_rows(action, lang):
    """V2-950 B1: the task actions refused «not found» as a bare error, and the model tried a looser name."""
    kept, missing = ("comprar pan", "llamar al fontanero") if lang == "es" else ("buy bread", "call the plumber")
    agenda.apply_action("add_task", {"title": kept})
    before = [t.get("title") for t in agenda.load_db().get("tasks", [])]
    res = said(action, {"task": missing, "newTitle": "x"})          # his words name no row: the id stays unknown
    assert res.get("ok") is False and res.get("asks") == "which", (action, res)
    assert kept in res["candidates"], res["candidates"]
    assert [t.get("title") for t in agenda.load_db().get("tasks", [])] == before, "a question changes nothing"
    assert receipt("agenda", res, False)["asks"] == "which"
