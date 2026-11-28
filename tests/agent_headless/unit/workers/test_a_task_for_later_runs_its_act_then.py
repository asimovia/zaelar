"""A task for later runs its act then, approved now, whatever the act is (V2-953 #6, node 2.1894).

The class: «do X at 10:12» was a feature of ONE card — the messaging queue's `not_before` — so a mail, a file or an
agenda change for later had nowhere to wait, and a send for later had its own wake reader and its own list. Now a
scheduled task is the same task row as any other (`mode=scheduled`, `due_at`, its act held on its artefact) with ONE
keyed clock derived from it (`nucleo/circuit/later.py`):

  · the seam: an act cleared to run (no question, or his yes) that carries `run_at` is parked, not run — by both roads;
  · park → a restart → fire: the act runs ONCE, through the exit door, under a record built from the row (C1, C2, C4);
  · an act that would not run as approved is not run and asks nothing that expires: the row needs him (§b);
  · too late → needs him, saying how late; a crash mid-act → needs him at boot, never run again;
  · the row is the registry: a cancelled row takes its clock, a cancelled clock takes its row, boot re-derives (C3);
  · the clock is never a reminder: no mirror row, no notice of its own (C5).
Any act: the same path for a message and for an agenda change. Names are invented.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from nucleo.circuit import later, ledger
from nucleo.cli import worker_api
from nucleo.pulse import scheduler
from nucleo.workers import exit_gate

ACTS = {
    "message": {"widget_id": "mensajeria", "action": "send_to",
                "payload": {"contact": "Quinn Ferrer Soler", "text": "w_bring the keys"}},
    "agenda": {"widget_id": "agenda", "action": "add_meeting",
               "payload": {"title": "w_dentist", "date": "2026-12-03", "time": "10:00"}},
}


@pytest.fixture
def door(monkeypatch):
    """What runs (the act's executor) and what the exit door says, both set by the test."""
    state = {"ran": [], "exit": None, "recs": []}

    async def _exec(action, payload, rec):
        state["ran"].append((action, dict(payload or {})))
        state["recs"].append(rec)
        return {"ok": True}

    def _leave(rec, action, payload):
        state["recs"].append(rec)
        return state["exit"](rec, action, payload) if state["exit"] else None
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    monkeypatch.setattr(exit_gate, "leave", _leave)
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "recount", lambda *a, **k: None)
    monkeypatch.setattr(later, "_say", lambda: _Lines())
    from nucleo.request import send_receipt                 # a send is followed to its receipt, which ends its row

    def _follow(uid, *a, **k):
        state.setdefault("followed", []).append(uid)
        from nucleo import circuit
        circuit.settle(row=uid, state="done", outcome="receipt")
    monkeypatch.setattr(send_receipt, "follow_soon", _follow)
    return state


class _Lines:
    later_parked = "parked {what} {when}"
    later_needs_you = "needs you: {what} {when} {why}"
    later_why_late = "late {minutes}"
    later_why_interrupted = "interrupted"


class _Rec:
    def __init__(self, uid="parent-1"):
        self.uid, self.task_id, self.title, self.goal, self.kind = uid, uid, "w_errand", "w_errand", "generic"
        self.surface, self.trace_id, self.mandate = "", "", {}


def _park(act: str, minutes: int = 60) -> str:
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + minutes * 60))
    got, rest = later.parks(_Rec(), "widget_data", {**ACTS[act], later.RUN_AT: at})
    assert got and got.get("ok") and got.get("scheduled"), got
    assert later.RUN_AT not in rest
    return got["result"]["task"]


def _restart() -> None:
    """A new process: nothing of this one survives but the database."""
    import importlib
    importlib.reload(later)


@pytest.mark.parametrize("act", sorted(ACTS))
def test_a_parked_act_survives_a_restart_and_runs_once_through_the_door(door, act):
    uid = _park(act)
    row = ledger.store().task_get(uid)
    assert row["mode"] == "scheduled" and row["state"] == "waiting" and row["waiting_for"] == later.TIME
    assert door["ran"] == [], "a task for later must not run now"
    job = str(row["schedule"]["job"])
    assert scheduler.is_pending(job) and (scheduler.list_jobs()[-1].get("origin") == later.ORIGIN)
    _restart()
    assert later.claim({"key": job})["id"] == uid
    res = asyncio.run(later.fire(uid))
    assert res.get("ok") and door["ran"] == [("widget_data", ACTS[act])], door["ran"]
    assert all(r is not None for r in door["recs"]), "the exit door is crossed under a real record (C1)"
    assert asyncio.run(later.fire(uid)) == {"ok": False, "error": "taken"} and len(door["ran"]) == 1   # C4
    assert ledger.store().task_get(uid)["state"] == "done"
    assert (uid in door.get("followed", [])) == (act == "message"), "a send ends by its receipt, any other act at once"


def test_the_seam_is_where_his_yes_runs_too(door):
    """The yes road: a retained call with `run_at` is parked by `_run_retained`, not run."""
    from nucleo.cli.worker_api_retained import _run_retained
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3600))
    res = asyncio.run(_run_retained({"retained": {"action": "widget_data",
                                                  "payload": {**ACTS["message"], later.RUN_AT: at}}}, _Rec()))
    assert res.get("scheduled") and door["ran"] == []


def test_an_act_the_door_refuses_at_its_time_needs_him_and_asks_nothing_that_expires(door, monkeypatch):
    from dataclasses import dataclass
    uid = _park("message")
    asked = []
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (asked.append((a, k)), ("", "ask-1"))[1])

    @dataclass
    class _Ex:
        payload: dict
        refused: str = "the connector is not connected"
        question: str = ""
        on_yes: dict = None
    door["exit"] = lambda rec, action, payload: _Ex(payload)
    res = asyncio.run(later.fire(uid))
    assert res.get("needs_you") and door["ran"] == [] and asked, res
    assert "not connected" in asked[0][0][3] and asked[0][1].get("rec") is not None
    assert ledger.store().task_get(uid)["mode"] == "scheduled", "outside the ask window's sweep (modes=now)"


def test_too_late_needs_him_saying_how_late(door, monkeypatch):
    uid = _park("agenda")
    asked = []
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (asked.append(a), ("", "ask-1"))[1])
    res = asyncio.run(later.fire(uid, now=time.time() + 3600 + later.LATE_S + 600))
    assert res.get("needs_you") and door["ran"] == [] and "late" in asked[0][3]


def test_the_row_is_the_registry(door, monkeypatch):
    from nucleo import circuit
    a, b = _park("message"), _park("agenda")
    ja, jb = (str(ledger.store().task_get(u)["schedule"]["job"]) for u in (a, b))
    circuit.settle(row=a, state="cancelled", outcome="cancelled")
    later.on_ended({"task_id": a})
    assert scheduler.is_pending(ja) is False, "a cancelled row takes its clock"
    scheduler.cancel(jb)
    assert ledger.store().task_get(b)["state"] == "cancelled", "a cancelled clock takes its row"
    c = _park("agenda")
    jc = str(ledger.store().task_get(c)["schedule"]["job"])
    scheduler._journal.update(int(jc), status="done", detail=scheduler._journal.get(int(jc))["detail"])
    asked = []
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (asked.append(a), ("", "ask-1"))[1])
    d = _park("message")
    ledger.store().task_claim(d, "waiting", "running")             # a crash between the claim and the act
    out = later.reconcile()
    assert out["clock"] == 1 and scheduler.is_pending(str(ledger.store().task_get(c)["schedule"]["job"]))
    assert out["needs_you"] == 1 and door["ran"] == [], "a row a crash left running is never run again"


def test_its_clock_is_no_reminder(door):
    uid = _park("message")
    job = str(ledger.store().task_get(uid)["schedule"]["job"])
    assert ledger.store().task_get(ledger.scheduled_uid(job)) is None, "no mirror row: the row is the task's own"


def test_a_time_it_cannot_read_is_refused_and_now_runs_now(door):
    got, _ = later.parks(_Rec(), "widget_data", {**ACTS["message"], later.RUN_AT: "w_someday"})
    assert got and not got.get("ok") and later.RUN_AT in got["error"]
    got, rest = later.parks(_Rec(), "widget_data", dict(ACTS["message"]))
    assert got is None and rest == ACTS["message"]


def test_disarm_a_fire_without_the_claim_runs_twice(door, monkeypatch):
    uid = _park("agenda")
    monkeypatch.setattr(ledger.store(), "task_claim", lambda *a, **k: True)
    asyncio.run(later.fire(uid))
    ledger.store().task_patch(uid, state="waiting")
    asyncio.run(later.fire(uid))
    assert len(door["ran"]) == 2, "the test cannot see the claim it relies on"


def test_the_seam_is_where_an_act_with_no_question_runs(door, monkeypatch):
    """The no-question road: an act the bridge would run now, with `run_at`, is parked by `worker_act`."""
    from nucleo.cli import worker_policy
    monkeypatch.setattr(worker_api, "classify_act", lambda *a, **k: worker_policy.ALLOW)
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3600))
    res = asyncio.run(worker_api._one_act(_Rec(), "widget_data", {**ACTS["agenda"], later.RUN_AT: at}))
    assert res.get("scheduled") and door["ran"] == [], res
    res = asyncio.run(worker_api._one_act(_Rec(), "widget_data", dict(ACTS["agenda"])))
    assert door["ran"] == [("widget_data", ACTS["agenda"])], "with no time it runs now"
