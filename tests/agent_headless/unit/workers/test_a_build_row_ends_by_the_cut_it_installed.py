"""A widget build's row ends by what IT installed, and his no is his decision (INI-083 N11).

Measured: a change row's end was read off the widget as it stands — the copy it started from, all met, or another
row's cut — and a row whose model wrote its own end state carried no receipt and skipped the install check. Now:
- a build's end is the playbook's (`playbook.declared_end`, with its receipt), whatever end the model wrote;
- the install receipt carries what the door measured of the cut it installed (`criteria`), and that rules the end
  (`spec.by_receipt`), never the widget as it stands;
- a row that installed nothing owes its receipt and, closed done, ends unfinished (N2's one writer);
- his NO withdraws the goal: closed done after it, the row stays done — never told as unfinished (#603 not regressed).
Disarms: the model's end wins again; the end read off the widget as it stands; the writer blind to his no.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from memory import tasks_store as ts
from nucleo import circuit
from nucleo.circuit import ledger, spec, verify
from nucleo.cli import worker_api_widget
from widgets import acceptance

WID = "w-expenses"


def _row(uid: str, monkeypatch, born: float = 1000.0) -> SimpleNamespace:
    ts.task_put({"id": uid, "title": WID, "goal": WID, "kind": "code", "state": "running"})
    monkeypatch.setattr(spec, "of_task", lambda u: {"done_when": acceptance.done_when(WID), "born": born,
                                                    "replaceable": False})
    monkeypatch.setattr(spec, "bind_sheet", lambda dw, sheet: dw)
    return SimpleNamespace(uid=uid, task_id=uid, sheet="", done_when=acceptance.done_when(WID))


def _installed(uid: str, criteria: dict, at: float = 2000.0) -> None:
    ledger.store().artifact_put(uid, worker_api_widget.RECEIPT_SLOT,
                                {"widget": WID, "revision": "0e1f", "criteria": criteria, "at": at})


@pytest.mark.parametrize("model_end", [{"all": [{"widget": WID, "field": "count", "expect": "present"}]},
                                       {"any": [{"widget": WID, "collection": "notes", "count": {"min": 1}}]}])
def test_a_builds_end_is_its_playbooks_whatever_end_the_model_wrote(monkeypatch, model_end):
    opened = []
    monkeypatch.setattr(spec, "open", lambda dw, **k: opened.append(dw) or {})
    monkeypatch.setattr(spec, "_schedule", lambda coro: coro.close())
    rec = SimpleNamespace(uid="b-0", task_id="b-0", kind="code", goal="a widget", trace_id="", sheet="",
                          done_when=dict(model_end))
    spec.born(rec, {"widget": WID})
    assert rec.done_when.get(spec.RECEIPT) == acceptance.RECEIPT, rec.done_when
    assert opened and opened[0].get(spec.RECEIPT) == acceptance.RECEIPT


def test_the_receipt_rules_the_end_never_the_widget_as_it_stands(monkeypatch):
    rec = _row("b-1", monkeypatch)
    _installed("b-1", {"counts": "met", "five": "unmet"})
    monkeypatch.setattr(verify, "check", lambda dw, now=None: True)              # the widget he has: all met
    verdict, why = circuit.verdict_of(rec)
    assert verdict == "unmet" and "five" in why, (verdict, why)
    _installed("b-1", {"counts": "met", "five": "met"})
    monkeypatch.setattr(verify, "check", lambda dw, now=None: False)             # another row's cut since
    assert circuit.verdict_of(rec) == ("met", "")


def test_a_row_that_installed_nothing_closed_done_ends_unfinished(monkeypatch):
    _row("b-2", monkeypatch)
    circuit.settle(row="b-2", state="done", outcome="all done")
    assert ts.task_get("b-2")["state"] == "failed"


def test_his_no_ends_it_done_and_is_never_told_unfinished(monkeypatch):
    _row("b-3", monkeypatch)
    ledger.store().artifact_put("b-3", circuit.DECLINED_SLOT, {"action": "widget_build", "at": 1500.0})
    circuit.settle(row="b-3", state="done", outcome="he said no")
    assert ts.task_get("b-3")["state"] == "done"
