"""Where the row holds the receipt its end declares, that receipt rules what its ending SAYS — the facts and the tone,
with the end it rules — and the worker's report stays only as context under it (INI-083 N9).

Measured: a build row whose installed cut left a criterion unmet was told from the worker's report («all done»).
Now the door that writes the receipt also writes what is TELLABLE (`tell`: met N of M and the declared text of each
criterion left, never an id or a hash), and `spoken_delivery.line(..., row=)` builds on it (`receipt_of`): its end
gives the outcome sentence, its `tell` the facts; the report follows as context and loses on a contradiction. Without
the model (off, or late) a receipt is still said by its end, in the sentence its DOOR named for that end (`tell.say`,
a key of the door's own; R4), never the clipped report; with no criterion measured it says it is installed, never
«0 of 0». No receipt of this end: the verdict and the report as before. Varied: ES and EN; unmet and met receipts;
no criterion; a door that names no sentence, met (the report) and unmet (said unmet, never the report; R5); a receipt
older than its end; none.
Disarms: `receipt_of` returning {} → the report and the handed verdict speak again; `say` ignored → no line.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo import circuit
from nucleo.circuit import ledger, spec
from nucleo.workers import spoken_delivery as sd
from widgets import acceptance, install

WID = "w-expenses"
LEFT = "the totals show five months"


@pytest.fixture
def row(monkeypatch):
    monkeypatch.setattr(circuit, "voice_rules_line", lambda: "")
    monkeypatch.setattr(spec, "of_task", lambda u: {"done_when": acceptance.done_when(WID), "born": 1000.0})

    def put(uid: str, criteria: dict | None, at: float = 2000.0) -> str:
        if criteria is not None:
            measured = [{"id": k, "status": v, "criterion": LEFT if v != "met" else "it counts"}
                        for k, v in criteria.items()]
            ledger.store().artifact_put(uid, acceptance.RECEIPT, {        # what the install door tells, as it writes it
                "widget": WID, "revision": "0e1f9a", "criteria": criteria, "at": at,
                "tell": install.tellable(measured)})
        return uid
    return put


def _lang(monkeypatch, code: str) -> None:
    from i18n import langs
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(code))


@pytest.mark.parametrize("lang", ["es", "en"])
def test_an_unmet_receipt_is_said_unmet_with_its_text_and_the_report_under_it(row, monkeypatch, lang):
    _lang(monkeypatch, lang)
    uid = row("n9-1", {"counts-ok": "met", "five-months": "unmet"})
    msgs = sd._messages("a widget", "All done, everything works.", True, "met", sd.receipt_of(uid))
    assert circuit.outcome_line("unmet", False) in msgs[0]["content"]
    told = msgs[1]["content"]
    assert LEFT in told and "All done" in told and told.index(LEFT) < told.index("All done")
    assert "five-months" not in told and "0e1f9a" not in told            # no ids, no hash reach the voice


@pytest.mark.parametrize("lang", ["es", "en"])
def test_without_the_model_a_receipt_is_said_by_its_end_never_the_clipped_report(row, monkeypatch, lang):
    _lang(monkeypatch, lang)
    monkeypatch.setattr(sd, "LIVE", False)
    uid = row(f"n9-2{lang}", {"counts-ok": "met", "five-months": "unmet"})
    said = asyncio.run(sd.line("a widget", "All done, everything works.", row=uid))
    assert "All done" not in said and LEFT in said and "1" in said and "2" in said, said
    uid = row(f"n9-3{lang}", {"counts-ok": "met"})
    said = asyncio.run(sd.line("a widget", "It could not be finished.", row=uid))
    assert "could not" not in said and said == sd._told(sd.receipt_of(uid)), said


@pytest.mark.parametrize("criteria, at", [(None, 0.0), ({"counts-ok": "met"}, 500.0)])   # none · older than its end
def test_without_a_receipt_of_this_end_the_verdict_and_the_report_speak(row, criteria, at):
    uid = row("n9-4", criteria, at)
    assert sd.receipt_of(uid) == {}
    msgs = sd._messages("a widget", "Installed it.", True, "unverifiable", sd.receipt_of(uid))
    assert "unverified" in msgs[0]["content"] and "Installed it." in msgs[1]["content"]


@pytest.mark.parametrize("lang", ["es", "en"])
def test_its_door_names_its_sentence_and_no_criterion_is_never_0_of_0(row, monkeypatch, lang):
    _lang(monkeypatch, lang)
    monkeypatch.setattr(sd, "LIVE", False)
    said = asyncio.run(sd.line("a widget", "Done.", row=row(f"n9-5{lang}", {})))
    assert said and "0" not in said and said == sd._told(sd.receipt_of(f"n9-5{lang}")), said
    uid = row(f"n9-6{lang}", {"counts-ok": "met"})
    got = ledger.store().artifact_get(uid, acceptance.RECEIPT)
    got["tell"].pop("say")                                       # a door that named no sentence: the report is said
    ledger.store().artifact_put(uid, acceptance.RECEIPT, got)
    assert asyncio.run(sd.line("a widget", "Done, it works.", row=uid)) == sd.clipped("Done, it works.")


@pytest.mark.parametrize("lang", ["es", "en"])
def test_an_unmet_receipt_whose_door_names_no_sentence_is_said_unmet_never_the_report(row, monkeypatch, lang):
    """R5: the clipped report is said only with no receipt, or a met one with no sentence."""
    from i18n.langs import words
    _lang(monkeypatch, lang)
    monkeypatch.setattr(sd, "LIVE", False)
    uid = row(f"n9-7{lang}", {"counts-ok": "met", "five-months": "unmet"})
    got = ledger.store().artifact_get(uid, acceptance.RECEIPT)
    got["tell"].pop("say")
    ledger.store().artifact_put(uid, acceptance.RECEIPT, got)
    said = asyncio.run(sd.line("a widget", "All done, everything works.", row=uid))
    assert "All done" not in said and said.startswith(words("circuit.gave_up")) and LEFT in said, said
