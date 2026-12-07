"""Where the row holds the receipt its end declares, that receipt rules what its ending SAYS — the facts and the tone,
with the end it rules — and the worker's report or the verdict it was handed do not (INI-083 N9).

Measured: a build row whose installed cut left a criterion unmet was told from the worker's report («all done»).
Now `spoken_delivery.line(..., row=)` reads the row's receipt (`receipt_of`): written after its end was born, it
gives the outcome sentence (its end: met, or unmet with what is left) and the facts to name; with no receipt, the
verdict and the report are said as before. Varied: unmet and met receipts; a receipt older than the end (owed);
no receipt. Disarm: `receipt_of` returning {} → the report and the handed verdict speak again.
"""
from __future__ import annotations

import pytest

from nucleo import circuit
from nucleo.circuit import ledger, spec
from nucleo.workers import spoken_delivery as sd
from widgets import acceptance

WID = "w-expenses"


@pytest.fixture
def row(monkeypatch):
    monkeypatch.setattr(circuit, "voice_rules_line", lambda: "")
    monkeypatch.setattr(spec, "of_task", lambda u: {"done_when": acceptance.done_when(WID), "born": 1000.0})

    def put(uid: str, criteria: dict | None, at: float = 2000.0) -> str:
        if criteria is not None:
            ledger.store().artifact_put(uid, acceptance.RECEIPT, {"widget": WID, "revision": "0e1f",
                                                                  "criteria": criteria, "at": at})
        return uid
    return put


@pytest.mark.parametrize("lang", ["es", "en"])
def test_an_unmet_receipt_is_said_unmet_whatever_the_report_and_the_verdict(row, monkeypatch, lang):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    uid = row("n9-1", {"counts": "met", "five": "unmet"})
    msgs = sd._messages("a widget", "All done, everything works.", True, "met", sd.receipt_of(uid))
    assert circuit.outcome_line("unmet", False) in msgs[0]["content"]
    assert "five" in msgs[1]["content"] and "All done" not in msgs[1]["content"]


def test_a_met_receipt_is_said_done_with_its_facts(row):
    uid = row("n9-2", {"counts": "met"})
    msgs = sd._messages("a widget", "It could not be finished.", False, "unmet", sd.receipt_of(uid))
    assert circuit.outcome_line("met", True) in msgs[0]["content"] and WID in msgs[1]["content"]


@pytest.mark.parametrize("criteria, at", [(None, 0.0), ({"counts": "met"}, 500.0)])   # none · older than its end
def test_without_a_receipt_of_this_end_the_verdict_and_the_report_speak(row, criteria, at):
    uid = row("n9-3", criteria, at)
    assert sd.receipt_of(uid) == {}
    msgs = sd._messages("a widget", "Installed it.", True, "unverifiable", sd.receipt_of(uid))
    assert "unverified" in msgs[0]["content"] and "Installed it." in msgs[1]["content"]
