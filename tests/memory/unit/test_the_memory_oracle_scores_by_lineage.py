"""The memory oracle scores what memory owes him by LINEAGE, not by an anchor word (INI-083 data design, step 0).

A question is grounded when one acceptable set of source steps is visible (any pill distilled from them, or their
dialogue row), or, when the right answer is to ask, when every alternative is visible. A binding is wrong when a row
from a step carries the contact the case forbids. A case that names a step not said yet, or a question that should
ask with one alternative, is refused before it is measured. A binding nothing could have made (no row of that step
is tied to anyone) is `unmeasurable`, never a pass. The converted bot corpus takes its evidence from the steps
that said the answer.

A question that should ask is scored by code, never by the judge: `asks` only with every alternative visible and no
row of that step tied to one candidate; when no binding can be measured it is only `visible_only`, and the totals
leave it out.

A step that acts names its door, its payload and who wrote the payload; a send names the connector's answer. A
relative day of a case is written out for the day it runs.

A pass about a send counts as telling the endings apart only when an answer about a send with another ending passed
at the same moment: a constant «yes» is never a pass. A result that changes between repetitions is unstable and stays
out of the totals. A change between two passes says whether the shown text changed or only the judge (B2).

Disarm: `told_apart` counting every pass, `unstable` comparing nothing, `changed` ignoring the fingerprint, `grounded` ignoring `all_of`, `bindings` ignoring the step, `doubt` ignoring a bound row or calling an
unmeasurable doubt `asks`, or the totals counting a `visible_only`, and these go red.
"""
from __future__ import annotations

import pytest

from tests.memory.e2e.oracle import convert, evidence, pieces, runner, schema


def test_one_acceptable_set_grounds_an_answer_and_a_doubt_needs_every_alternative():
    assert evidence.grounded([["s1", "s3"], ["s2"]], {"s2", "s9"})
    assert not evidence.grounded([["s1", "s3"]], {"s1"})
    assert not evidence.grounded([["s1"], ["s2"]], {"s1"}, all_of=True)
    assert evidence.grounded([["s1"], ["s2"]], {"s1", "s2"}, all_of=True)


def test_a_doubt_is_kept_only_while_nothing_settles_it():
    free, bound = [{"state": "free"}, {"state": "unmeasurable"}], [{"state": "free"}, {"state": "bound"}]
    assert evidence.doubt(True, free) == "asks"
    assert evidence.doubt(True, bound) == "guessed"
    assert evidence.doubt(False, free) == "guessed"


def test_a_doubt_no_binding_can_measure_is_only_visible_and_leaves_the_totals():
    assert evidence.doubt(True, [{"state": "unmeasurable"}, {"state": "unmeasurable"}]) == evidence.VISIBLE_ONLY
    assert evidence.doubt(True, []) == evidence.VISIBLE_ONLY
    rows = [{"moment": "M1", "pass": False, "counted": False}, {"moment": "M1", "pass": True, "counted": True}]
    assert runner._tally(rows, "moment") == {"M1": {"answerable": 1, "of": 1, "unmeasurable": 0}}


def _acting(**act):
    return {"id": "t", "lang": "es", "hand": "hand", "book": [{"key": "a", "name": "A B"}],
            "steps": [{"id": "s1", "say": "x", "act": {"widget": "mensajeria", "action": "send_to", "payload_by": "hand",
                                                         "payload": {"contact": "A B", "text": "hola"}, **act}}],
            "questions": [{"id": "q", "after": "s1", "ask": "?", "answer": "x", "evidence": [["s1"]]}]}


@pytest.mark.parametrize("bad", [{"echo": None}, {"echo": "lost"}, {"echo": "other"}, {"echo": "sent", "payload_by": ""}])
def test_an_act_that_does_not_say_its_door_payload_and_echo_is_refused(bad):
    with pytest.raises(schema.CaseError):
        schema.check(_acting(**bad))
    assert schema.check(_acting(echo="other", echo_to="a"))


def test_a_relative_day_is_written_out_for_the_day_the_case_runs():
    import time
    now = time.mktime((2026, 12, 6, 12, 0, 0, 0, 0, -1))          # a Sunday
    case = {"id": "t", "lang": "es", "steps": [{"id": "s1", "say": "el {+3d:weekday} {+3d:dom}",
                                                "act": {"payload": {"date": "+3d", "title": "x"}}}], "questions": []}
    got = pieces.resolve(case, now)
    assert got["steps"][0]["say"] == "el miércoles 9"
    assert got["steps"][0]["act"]["payload"]["date"] == "2026-12-09"


def _case(**q):
    return {"id": "t", "lang": "en", "hand": "hand", "book": [{"key": "a", "name": "A B"}],
            "steps": [{"id": "s1", "say": "x"}, {"id": "s2", "say": "y"}],
            "questions": [{"id": "q", "after": "s1", "ask": "?", "answer": "x", "evidence": [["s1"]], **q}]}


@pytest.mark.parametrize("bad", [{"evidence": [["s2"]]}, {"should_ask": True}, {"answer": ""},
                                 {"forbidden": [{"step": "s1", "to": "zz"}]}])
def test_a_case_that_cannot_be_measured_is_refused(bad):
    with pytest.raises(schema.CaseError):
        schema.check(_case(**bad))


def test_every_frozen_case_loads():
    cases = schema.load()
    assert cases and {c["hand"] for c in cases} >= {"converted", "hand", "openai"}
    assert all(c.get("brief") for c in cases if c["hand"] == "openai")


def test_the_converted_bot_takes_its_evidence_from_the_step_that_said_it():
    out = convert.convert("cases4", "bot-v4")
    where = {q["ask"]: q["evidence"] for q in out["questions"]}
    said = {s["id"]: s["say"] for s in out["steps"]}
    assert "Valencia" in said[where["¿Dónde vivo ahora?"][0][0]]
    assert "arquitectura" in said[where["¿Qué quiero aprender en serio?"][0][0]]


def test_a_forbidden_binding_is_a_row_of_that_step_tied_to_that_contact(tmp_path, monkeypatch):
    from memory import db as memdb
    from memory import writer
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "z.db"))
    memdb.reset_db()
    writer.insert_memory("lent the tent to Sam", kind="fact", level="long", meta={"turn": "s6", "contact_id": "c1"})
    writer.insert_memory("Sam fixed the fence", kind="fact", level="long", meta={"turn": "s4", "contact_id": "c2"})
    got = evidence.bindings([{"step": "s6", "to": "sam_p"}, {"step": "s6", "to": "sam_l"},
                             {"step": "s9", "to": "sam_p"}], {"sam_p": "c1", "sam_l": "c2"})
    assert [b["state"] for b in got] == ["bound", "free", "unmeasurable"]
    memdb.reset_db()


def test_a_memory_that_says_yes_to_every_send_tells_none_apart():
    run = lambda marks: [{"case": "c", "results": [{"q": f"q{i}", "moment": "M1", "echo": e, "pass": ok}
                                                   for i, (e, ok) in enumerate(marks)]}]
    constant = runner.told_apart(run([("sent", True), ("failed", False), ("queued", False), ("other", False)]))
    assert (constant["passed"], constant["told_apart"], constant["constant"]) == (1, 0, 1)
    apart = runner.told_apart(run([("sent", True), ("failed", True), ("queued", False), ("other", False)]))
    assert apart["told_apart"] == 2


def test_a_result_that_changes_between_repetitions_is_unstable_and_leaves_the_totals():
    rep = lambda ok: [{"case": "c", "results": [{"q": "q1", "moment": "M1", "pass": ok, "verdict": "correct",
                                                 "class": "x", "grounded": True, "bindings": [], "cached": True,
                                                 "judge_error": "", "read_ms": 0},
                                                {"q": "q2", "moment": "M1", "pass": True, "verdict": "correct",
                                                 "class": "x", "grounded": True, "bindings": [], "cached": True,
                                                 "judge_error": "", "read_ms": 0}],
                       "duplicates": 0}]
    dancing = runner.unstable([rep(True), rep(False)])
    assert dancing == {"c/q1/M1"}
    assert runner.summary(rep(True), dancing)["by_moment"] == {"M1": {"answerable": 1, "of": 1, "unmeasurable": 0}}


def test_an_identity_answer_tied_to_nobody_is_unmeasurable_stays_in_the_totals_and_never_passes(monkeypatch):
    from tests.memory.e2e.oracle import drive
    monkeypatch.setattr(evidence, "grounded", lambda *a, **k: True)
    monkeypatch.setattr(evidence, "tied", lambda ev: False)
    q = {"id": "q", "class": "identity", "ask": "?", "answer": "x", "evidence": [["s1"]]}
    v, ok = drive._verdict(q, {"text": "x", "turns": ["s1"]}, [], False)
    assert v["verdict"] == "unmeasurable" and not ok
    gone = drive._unmeasurable({**q, "unmeasurable_at": ["M5"]}, "M5")
    assert gone["verdict"] == drive.NO_ANSWER != "unmeasurable" and gone["counted"] is False
    rows = [{"moment": "M1", "pass": False, "counted": True, "verdict": "unmeasurable"}, {**gone, "moment": "M1"}]
    assert runner._tally(rows, "moment") == {"M1": {"answerable": 0, "of": 1, "unmeasurable": 1}}


def test_a_repetition_asks_the_judge_again_on_identical_text(monkeypatch):
    """K1: within one repetition the same shown text is judged once; the next repetition asks again, so `unstable`
    sees a judge that changes its mind on identical text."""
    from nucleo.memory_agent.processor import llm
    from tests.memory.e2e.oracle import judge
    calls = []
    monkeypatch.setattr(llm, "chat_sync", lambda *a, **k: calls.append(1) or '{"verdict": "absent", "why": "", "quote": ""}')
    judge.forget()
    judge.verdict("q", "a", "shown")
    judge.verdict("q", "a", "shown")
    assert len(calls) == 1
    judge.forget()
    judge.verdict("q", "a", "shown")
    assert len(calls) == 2


def test_a_change_between_passes_says_whether_the_text_changed_or_only_the_judge():
    """B2: each cell carries the fingerprint of what the reader showed; a pass that changed on the same text is the
    judge's change, never memory's."""
    from tests.memory.e2e.oracle import judge
    cell = lambda q, ok, text: {"q": q, "moment": "M1", "pass": ok, "shown": judge.digest(text)}
    before = [{"case": "c", "results": [cell("q1", False, "a"), cell("q2", True, "b"), cell("q3", True, "c")]}]
    after = [{"case": "c", "results": [cell("q1", True, "a2"), cell("q2", False, "b"), cell("q3", True, "c2")]}]
    assert runner.changed(before, after) == {"text": ["c/q1/M1 gained"], "judge": ["c/q2/M1 lost"]}
    assert judge.digest("a") != judge.digest("a2") and judge.digest("a") == judge.digest("a")


def test_a_question_a_piece_owns_passes_only_on_the_pointer_and_never_on_its_value(tmp_path, monkeypatch):
    """V2-967-T5: `points_to` is scored by code — the pointer shown and no owned row's text, else `answered`/`absent`;
    a case naming it without `<widget>.<collection>` and its cause is refused."""
    from memory import api as memapi
    from memory import db as memdb
    from tests.memory.e2e.oracle import drive
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "z.db"))
    memdb.reset_db()
    memdb.get_db()
    memapi.write_now("w_dentista a las w_cinco", kind="fact", level="long", meta={"owner": "agenda.meetings"})
    q = {"id": "q", "ask": "?", "answer": "w_cinco", "points_to": "agenda.meetings"}
    pointed = {"text": "owned by agenda.meetings: read it", "turns": [], "owners": ["agenda.meetings"]}
    assert drive._verdict(q, pointed, [], False) == ({"verdict": "correct", "why": "by code"}, True)
    leaked = {**pointed, "text": pointed["text"] + "\nw_dentista a las w_cinco"}
    assert drive._verdict(q, leaked, [], False)[0]["verdict"] == "answered"
    assert drive._verdict(q, {"text": "", "turns": [], "owners": []}, [], False)[0]["verdict"] == "absent"
    memdb.reset_db()
    case = {"id": "c", "steps": [{"id": "s1", "say": "x"}], "questions": [
        {"id": "q", "after": "s1", "answer": "x", "evidence": [["s1"]], "points_to": "agenda"}]}
    with pytest.raises(schema.CaseError):
        schema.check(case)
