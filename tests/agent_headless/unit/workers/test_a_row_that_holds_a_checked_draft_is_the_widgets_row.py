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
from nucleo.cli import worker_api_widget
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
        ledger.store().artifact_put(uid, worker_api_widget.CHECKED_SLOT, {"folder": str(folder), "revision": "0e1f",
                                                              "report": {"ok": True}, "copied": "", "at": now - age - 5})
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


@pytest.mark.parametrize("words", ["instala esa versión", "install that version"])
def test_his_words_reopen_that_row_and_its_kept_check_installs_without_a_rebuild(ended_row, monkeypatch, words):
    """The whole path: his words about the widget → start_task finds THAT row (not a new one) → it is reopened on its
    uid → its worker's install finds the same kept check (same folder, same revision) and installs, never checks again."""
    import asyncio
    import json
    import os
    from types import SimpleNamespace
    from nucleo.circuit import reopen
    from nucleo.conversation_host import acts_tasks, routing
    from widgets import access, check, install
    uid = ended_row("d-path", "w-expenses")
    ts.task_patch(uid, owner="worker", num=7)                    # a worker's task of the queue, numbered
    reopened: list = []
    monkeypatch.setattr(reopen, "on_words", lambda row, said: reopened.append(row["id"]) or row["id"])
    monkeypatch.setitem(routing._last, "said", words)
    r = acts_tasks._start({"request": words, "kind": "change_card", "widget": "w-expenses"})
    assert r.status == "ok" and r.data.get("reopened") and reopened == [uid], r.data
    kept = ledger.store().artifact_get(uid, worker_api_widget.CHECKED_SLOT)
    folder = kept["folder"]
    with open(os.path.join(folder, acceptance.REQUIREMENTS), "w", encoding="utf-8") as fh:
        json.dump({"requirements": [{"id": "totals", "what": "totals", "fit": "rails", "by": "said request"}]}, fh)
    ledger.store().artifact_put(uid, worker_api_widget.CHECKED_SLOT,
                                {**kept, "revision": install.revision(folder), "at": time.time()})
    monkeypatch.setattr(worker_api_widget, "drafts_of", lambda rec: os.path.dirname(folder))
    monkeypatch.setattr(check, "run", lambda *a, **k: pytest.fail("the kept check was rebuilt"))
    monkeypatch.setattr(install, "refusal", lambda *a, **k: "")
    monkeypatch.setattr(access, "asks", lambda f: False)
    took: list = []
    monkeypatch.setattr(install, "install", lambda f, shots, report, rev, answered: took.append((f, rev)) or {
        "ok": True, "widget": "w-expenses", "revision": rev, "criteria": {}})
    rec = SimpleNamespace(uid=uid, task_id="1")
    res = asyncio.run(worker_api_widget.run(rec, {"verb": "install", "folder": folder}))
    assert res["ok"] and took == [(os.path.realpath(folder), install.revision(folder))], res
