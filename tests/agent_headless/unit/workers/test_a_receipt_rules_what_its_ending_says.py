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
Pass 4: its sentence, with its numbers, is the ONE source of the row's result, its spoken ending and its OPEN line
(met and unmet, ES and EN).
Disarms: `receipt_of` returning {} → the report and the handed verdict speak again; `say` ignored → no line; the
circuit without the receipt's sentence → the row's result is the report again (4 red).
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
    got["tell"].pop("say")  # No named sentence. The measured outcome still rules.
    ledger.store().artifact_put(uid, acceptance.RECEIPT, got)
    from i18n.langs import words
    assert asyncio.run(sd.line("a widget", "It failed.", row=uid)) == words("circuit.verified")
    assert asyncio.run(sd.line("a report", "A useful answer.", verdict="undeclared", row="report")) == "A useful answer."


@pytest.mark.parametrize("lang", ["es", "en"])
def test_an_unmet_receipt_whose_door_names_no_sentence_is_said_unmet_never_the_report(row, monkeypatch, lang):
    """R5: a failed measurement always wins over a conflicting report."""
    from i18n.langs import words
    _lang(monkeypatch, lang)
    monkeypatch.setattr(sd, "LIVE", False)
    uid = row(f"n9-7{lang}", {"counts-ok": "met", "five-months": "unmet"})
    got = ledger.store().artifact_get(uid, acceptance.RECEIPT)
    got["tell"].pop("say")
    ledger.store().artifact_put(uid, acceptance.RECEIPT, got)
    said = asyncio.run(sd.line("a widget", "All done, everything works.", row=uid))
    assert "All done" not in said and said.startswith(words("circuit.gave_up")) and LEFT in said, said


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("criteria, verdict", [({"counts-ok": "met", "five-months": "unmet"}, "unmet"),
                                               ({"counts-ok": "met", "five-months": "met"}, "met")])
def test_its_sentence_is_the_one_source_of_the_rows_result_its_ending_and_its_line(row, monkeypatch, lang, criteria,
                                                                                    verdict):
    """Pass 4: the 11/14 row's ending was composed by a model that left the numbers out, and the row's result (written at
    give-up) and its line in OPEN carried none, so «¿cómo acabó?» had no numbers. Now the receipt's sentence, with its
    numbers, is the row's result (`circuit.gave_up` in front when no tries are left), its spoken ending as written, and
    its line in OPEN."""
    from i18n.langs import words
    from nucleo.conversation_host import open_block
    from nucleo.workers.session import SessionRecord
    _lang(monkeypatch, lang)
    uid = row(f"n9-8{lang}{verdict}", criteria)
    told = sd.told(uid)
    assert told and str(len(criteria)) in told, told
    monkeypatch.setattr(circuit, "verdict_of", lambda rec: (verdict, "five-months" if verdict == "unmet" else ""))
    monkeypatch.setattr(circuit, "settings", lambda: {"retries": 0, "ask_on_give_up": False})
    rec = SessionRecord(task_id=uid, goal="a widget")
    rec.uid, rec.ok, rec.done_when = uid, True, acceptance.done_when(WID)
    rec.result_summary = "All done, everything works."
    assert circuit.close(rec, relay_cap=1) == verdict
    assert told in rec.result_summary and ("All done" in rec.result_summary) is (verdict == "met"), rec.result_summary
    assert rec.result_summary.startswith(words("circuit.gave_up")) is (verdict == "unmet"), rec.result_summary
    if verdict == "met":                     # N9-met: the receipt whole and FIRST, the report after it as context
        assert rec.result_summary.startswith(told) and rec.result_summary.index(told) < rec.result_summary.index("All")

    async def no_model(*_a, **_k):
        raise AssertionError("the ending is the row's result as written, never recomposed")
    monkeypatch.setattr(sd, "LIVE", True)
    monkeypatch.setattr(sd, "_composed", no_model)
    spoken = asyncio.run(sd.line("a widget", rec.result_summary, row=uid))
    assert spoken == (told if verdict == "met" else rec.result_summary), spoken
    assert asyncio.run(sd.line("a widget", f"Conflicting report. {told}", row=uid)) == spoken
    assert sd.told(uid) == told, "the row's sentence stays alone: OPEN carries no report (M1)"
    assert told in open_block.did(ledger.store().task_get(uid) or {"id": uid}), "OPEN's ended line says it, whatever its state"


@pytest.mark.parametrize("verdict, with_report", [("met", True), ("unmet", False), ("unverifiable", False)])
def test_only_a_met_end_carries_the_report_after_its_receipt_and_the_receipt_is_never_changed(row, verdict,
                                                                                             with_report):
    """INI-083 N9-met (M1-M3): on a met end the worker's report travels after the receipt's sentence, whole and first;
    on any other end the sentence alone. Whether the report contradicts it is not read (no reader of words decides it):
    the order is the rule, and the receipt is never rewritten. Disarm: `result` ignoring the report → red."""
    uid = row(f"n9-9{verdict}", {"counts-ok": "met"})
    before = dict(ledger.store().artifact_get(uid, acceptance.RECEIPT))
    told, said = sd.result(uid, verdict, "Open it from the desktop.")
    assert told and said.startswith(told) and ("Open it from the desktop." in said) is with_report, said
    assert sd.result(uid, "met", f"{told} And more.") == (told, told), "a report that already says it is not doubled"
    assert ledger.store().artifact_get(uid, acceptance.RECEIPT) == before


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_receipt_without_measurements_cannot_promote_an_unverified_ending(row, monkeypatch, lang):
    from i18n.langs import words
    _lang(monkeypatch, lang)
    uid = row("no-measurement-" + lang, {})
    monkeypatch.setattr(sd, "LIVE", False)
    line = asyncio.run(sd.line("a widget", "All done.", row=uid, verdict="unverifiable"))
    assert line == words("circuit.unverifiable")


def test_a_later_read_of_an_unverified_task_never_promotes_its_empty_receipt(row, monkeypatch):
    from i18n.langs import words
    from nucleo.conversation_host import acts_reopen, open_block

    uid = row("unverified-recall", {})
    entry = dict(spec.of_task(uid), status="unverifiable")
    monkeypatch.setattr(spec, "of_task", lambda _: entry)
    outcome = words("circuit.unverifiable")
    task = {"id": uid, "state": "done", "outcome": outcome, "title": "Widget"}
    monkeypatch.setattr(ledger.store(), "task_get", lambda *_: task)
    assert acts_reopen._ended(uid) == outcome
    assert outcome in open_block.did(task)
    entry.update(status="met", born=1500.0)
    assert sd.told(uid) and sd.told(uid) != outcome


@pytest.mark.parametrize("lang", ["en", "es"])
def test_a_failed_goal_is_not_rewritten_by_a_receipt_without_measurements(row, monkeypatch, lang):
    from i18n.langs import words
    from nucleo.conversation_host import acts_reopen, open_block

    _lang(monkeypatch, lang)
    uid = row("missing-evidence-" + lang, {})
    entry = dict(spec.of_task(uid), status="unmet")
    monkeypatch.setattr(spec, "of_task", lambda _: entry)
    expected = words("circuit.gave_up")
    task = {"id": uid, "state": "failed", "title": "Widget", "outcome": expected}
    monkeypatch.setattr(ledger.store(), "task_get", lambda *_: task)
    assert asyncio.run(sd.line("a widget", "Success.", row=uid, verdict="unmet", ok=False)) == expected
    assert acts_reopen._ended(uid) == expected
    assert not sd.told(uid) or expected in open_block.did(task)


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_measured_widget_end_cannot_be_reversed_by_a_voice_rewrite(monkeypatch, lang):
    _lang(monkeypatch, lang)
    from i18n.langs import words

    async def invert(*args):
        return "It failed."

    monkeypatch.setattr(sd, "LIVE", True)
    monkeypatch.setattr(sd, "_composed", invert)
    monkeypatch.setattr(ledger.store(), "task_get", lambda uid: {"num": 42, "state": "running"} if uid == "row" else None)
    for condition in ({"widget": "inventory", "collection": "items"}, {"widget": "player", "field": "state", "is": "playing"}):
        monkeypatch.setattr(spec, "of_task", lambda uid: {"status": "met", "done_when": condition})
        said = asyncio.run(sd.line("a task", "Succeeded after retry.", row="row", verdict="met"))
        assert asyncio.run(sd.line("a task", "Succeeded.", row="unnumbered", verdict="met")) == words("circuit.verified")
        assert "42" in said and said == words("circuit.verified_task").format(number=42)
        assert asyncio.run(sd.line("a task", "Succeeded.", row="row", verdict="unverifiable")) == words("circuit.unverifiable")


def test_a_failed_unverifiable_task_stays_failed_and_a_rowless_check_is_still_checked(monkeypatch):
    from i18n.langs import words
    monkeypatch.setattr(sd, "LIVE", False)
    assert asyncio.run(sd.line("work", "Done.", ok=False, verdict="unverifiable")) == words("circuit.gave_up")
    assert asyncio.run(sd.line("work", "It failed.", verdict="met")) == words("circuit.verified")
