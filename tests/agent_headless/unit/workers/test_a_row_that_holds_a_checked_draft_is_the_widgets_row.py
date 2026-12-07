"""An ended row that still HOLDS a checked draft of a widget is that widget's row: his next words about the widget
reopen it, never a new row that has lost the draft (INI-083 N12).

Measured: «instala esa versión» after a build row ended unfinished opened a NEW row — the checked draft and its check
stayed on the old one. Now `confirm.building(wid)` also answers with an ended row of that widget for which
`spec.holds_draft` holds. No time window of its own: the draft's life is set by the row's end — installed → none (the
install door retired it); his no to the act that writes its receipt → discarded (the answer door); unfinished → held
while that end is reopenable (`ended.UNFINISHED_KEPT_S`); any other end → none. Varied: two widgets; each end.
Disarm: `building` blind to ended rows → the held draft is not found (red).
"""
from __future__ import annotations

import time

import pytest

from memory import tasks_store as ts
from nucleo import circuit
from nucleo.circuit import ending, ledger, spec
from nucleo.dispatch import confirm
from nucleo.workers import ended
from widgets import acceptance


@pytest.fixture
def ended_row(tmp_path, monkeypatch):
    monkeypatch.setattr(spec, "of_task", lambda u: {"done_when": acceptance.done_when("x"), "born": 0.0})

    def make(uid: str, wid: str, *, verdict: str = "unmet", state: str = "failed", age: float = 60.0) -> str:
        folder = tmp_path / uid / wid
        folder.mkdir(parents=True)
        now = time.time()
        ts.task_put({"id": uid, "title": wid, "goal": wid, "kind": "code", "state": state,
                     "finished_at": int(now - age)})
        confirm.confirmed_on_row(uid, "", **{confirm.WIDGET: wid})
        ledger.store().artifact_put(uid, acceptance.CHECKED, {"folder": str(folder), "revision": "0e1f",
                                                              "report": {"ok": True}, "at": now - age - 5})
        ledger.store().artifact_put(uid, ending.ENDING, {"verdict": verdict, "state": state})
        return uid
    return make


@pytest.mark.parametrize("wid", ["w-expenses", "w-recipes"])
def test_an_unfinished_row_with_a_checked_draft_is_the_widgets_row(ended_row, wid):
    uid = ended_row(f"d-{wid}", wid)
    assert confirm.building(wid) == uid
    assert confirm.building("w-other") == ""


def test_installed_his_no_lapsed_or_another_end_holds_none(ended_row):
    installed = ended_row("d-inst", "w-a")
    ledger.store().artifact_put(installed, acceptance.RECEIPT, {"widget": "w-a", "at": time.time()})
    declined = ended_row("d-no", "w-b")
    ledger.store().artifact_put(declined, circuit.DECLINED_SLOT, {"action": "widget_build",
                                                                  "writes": acceptance.RECEIPT, "at": time.time()})
    ended_row("d-old", "w-c", age=ended.UNFINISHED_KEPT_S + 60)
    ended_row("d-stop", "w-d", verdict="", state="cancelled")
    assert [confirm.building(w) for w in ("w-a", "w-b", "w-c", "w-d")] == ["", "", "", ""]
