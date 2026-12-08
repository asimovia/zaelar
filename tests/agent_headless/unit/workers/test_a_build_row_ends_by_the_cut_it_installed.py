"""A widget build's row ends by what IT installed, and his no is his decision (INI-083 N11).

Measured: a change row's end was read off the widget as it stands — the copy it started from, all met, or another
row's cut — and a row whose model wrote its own end state carried no receipt and skipped the install check. Now:
- a build's end is the playbook's (`playbook.declared_end`, with its receipt), whatever end the model wrote;
- the install receipt carries what the door measured of the cut it installed (`criteria`), and that rules the end
  (`spec.by_receipt`), never the widget as it stands;
- a row that installed nothing owes its receipt and, closed done, ends unfinished (N2's one writer);
- his NO withdraws the goal: closed done after it, the row ends CANCELLED as his decision, the act he refused named
  (INI-083 N11-EN: it settled `done`) — never done, never told as unfinished (#603 not regressed);
  only a no to the act that writes THIS receipt (its declared `writes`), said after the end was last born: a no to
  another act of the row, or one a reopen left behind, withdraws nothing (R1);
- an end whose clauses all name the assistant keeps its receipt (R1);
- HIS stop over a met receipt of THIS run ends it done (`stopped_after`, by him), told by the receipt and then what
  was left (ES and EN); unmet, none, or a receipt of an earlier run leave it cancelled; another close of his (a no to
  confirm) is never ruled by the receipt (INI-083 N20: one rule with N21, `spec_receipt.end`).
Disarms (N20): no stop rule (3 red); any close of his (1); a receipt of any run (5); no tail (2).
Disarms: the model's end wins again; the end read off the widget as it stands; the writer blind to his no; any no
withdraws (identity and age unread); `_settle_row` without its withdrawn branch → done (red).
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


@pytest.mark.parametrize("closed", ["done", "failed", "cancelled"])           # INI-083 N21: ANY close the worker makes
@pytest.mark.parametrize("worker_said", ["he said no", "Listo: el widget está instalado."])   # whatever the close said
def test_his_no_ends_it_cancelled_as_his_decision_never_done_nor_unfinished(monkeypatch, worker_said, closed):
    _row("b-3", monkeypatch)
    ledger.store().artifact_put("b-3", circuit.DECLINED_SLOT, {"action": "widget_build", "writes": acceptance.RECEIPT,
                                                               "at": 1500.0})
    circuit.settle(row="b-3", state=closed, outcome=worker_said)
    row = ts.task_get("b-3")
    assert row["state"] == "cancelled" and row["verdict"] == "skipped", row
    assert "widget_build" in row["outcome"] and row["outcome"] != worker_said, row["outcome"]   # from the no, never the close
    end = ledger.store().artifact_get("b-3", "ending")
    assert (end["why"], end["by"]) == ("said_no", "him"), end   # HE ended it: `not_done` reads who


@pytest.mark.parametrize("no, born", [({"action": "send", "writes": "", "at": 1500.0}, 1000.0),      # another act
                                      ({"action": "widget_build", "writes": acceptance.RECEIPT, "at": 1500.0},
                                       1800.0)])                                                     # before a reopen
def test_a_no_to_another_act_or_before_a_reopen_withdraws_nothing(monkeypatch, no, born):
    _row("b-4", monkeypatch, born=born)
    ledger.store().artifact_put("b-4", circuit.DECLINED_SLOT, no)
    circuit.settle(row="b-4", state="done", outcome="all done")
    assert ts.task_get("b-4")["state"] == "failed"


def test_an_end_left_with_no_clause_keeps_its_receipt(monkeypatch):
    from nucleo.circuit import spec_names
    monkeypatch.setattr(spec_names, "_assistant_names", lambda: {"zaelar"})
    dw = {"all": [{"widget": WID, "where": {"title": "Zaelar"}}], spec.RECEIPT: acceptance.RECEIPT}
    assert spec_names._without_the_assistants_name(dw) == {spec.RECEIPT: acceptance.RECEIPT}


@pytest.mark.parametrize("criteria, at, state, verdict", [
    ({"counts": "met"}, 2000.0, "done", "met"),               # met in THIS run: what it did stands
    ({"counts": "met", "five": "unmet"}, 2000.0, "cancelled", None),   # unmet: his stop stands
    (None, 0.0, "cancelled", None),                            # no receipt: his stop stands
    ({"counts": "met"}, 500.0, "cancelled", None)])            # a receipt of an earlier run (S1): his stop stands
def test_his_stop_settles_by_the_receipt_of_this_run(monkeypatch, criteria, at, state, verdict):
    """INI-083 N20: his stop over a row whose receipt is already written ends as that receipt — one rule with N21."""
    _row("b-5", monkeypatch)
    if criteria is not None:
        _installed("b-5", criteria, at=at)
    circuit.settle(row="b-5", state="cancelled", why="stopped", by="him")
    row = ts.task_get("b-5")
    assert row["state"] == state and (verdict is None or row["verdict"] == verdict), row
    end = ledger.store().artifact_get("b-5", "ending")
    assert (end["why"], end["by"]) == (("stopped_after" if state == "done" else "stopped"), "him"), end


def test_only_his_stop_is_ruled_by_a_met_receipt_never_another_close_of_his(monkeypatch):
    _row("b-6", monkeypatch)
    _installed("b-6", {"counts": "met"})
    circuit.settle(row="b-6", state="cancelled", why="not_confirmed", by="him")
    assert ts.task_get("b-6")["state"] == "cancelled"


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_stop_after_the_receipt_is_told_by_it_then_what_was_left(monkeypatch, lang):
    from i18n import langs
    from nucleo.workers import spoken_delivery as sd
    from widgets import install
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    _row(f"b-7{lang}", monkeypatch)
    ledger.store().artifact_put(f"b-7{lang}", acceptance.RECEIPT, {
        "widget": WID, "revision": "0e1f", "criteria": {"counts": "met"}, "at": 2000.0,
        "tell": install.tellable([{"id": "counts", "status": "met", "criterion": "it counts"}])})
    alone = sd.told(f"b-7{lang}")
    circuit.settle(row=f"b-7{lang}", state="cancelled", why="stopped", by="him")
    tail = langs.words("circuit.stopped_after", lang)
    assert alone and tail and sd.told(f"b-7{lang}") == f"{alone} {tail}", sd.told(f"b-7{lang}")


@pytest.mark.parametrize("lang", ["es", "en"])
def test_his_stop_over_an_unmet_receipt_is_told_by_that_unmet_sentence_never_the_tail(monkeypatch, lang):
    """R1 (#639): under his stop an UNMET receipt of this run still says what it measured — its own sentence, with its
    numbers and the criterion left — and the row stays his stop; the «you stopped what was left» tail is only a met
    receipt's. Disarm: the tail on any stop → red."""
    from i18n import langs
    from nucleo.workers import spoken_delivery as sd
    from widgets import install
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    uid = f"b-8{lang}"
    _row(uid, monkeypatch)
    ledger.store().artifact_put(uid, acceptance.RECEIPT, {
        "widget": WID, "revision": "0e1f", "criteria": {"counts": "met", "five": "unmet"}, "at": 2000.0,
        "tell": install.tellable([{"id": "counts", "status": "met", "criterion": "it counts"},
                                  {"id": "five", "status": "unmet", "criterion": "the totals show five months"}])})
    alone = sd.told(uid)
    circuit.settle(row=uid, state="cancelled", why="stopped", by="him")
    assert ts.task_get(uid)["state"] == "cancelled"
    said = sd.told(uid)
    assert said == alone and "the totals show five months" in said, said
    assert langs.words("circuit.stopped_after", lang) not in said, said
