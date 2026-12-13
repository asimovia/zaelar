"""INI-083 finding 4 — what a task left undone is DATA kept beside its row, never the tail of a sentence.

A row that ends in anything but `met` keeps its ending (`circuit.ENDING`): its verdict, who ended it, why as a code,
and each clause of its end state that does not hold with what was OBSERVED, or that could not be read. Its `outcome`
is the result as its writer said it, whole: no write cuts it, and an old one never stands under a new ending. The
reader (`open_block.did`) says NOT DONE from the slot, failed rows too, and cuts only there, saying how much.

Varied: the request's language (ES/EN), the task (a widget's field, a message sent through a connector's rows) and
the ending (unmet on a failed row, unverifiable)."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from memory import db as memdb
from memory import tasks_store as ts
from nucleo import circuit
from nucleo.circuit import verdict as verdict_, verify
from nucleo.conversation_host import open_block

SAID = {"es": "He apuntado dos de las tres notas; la tercera no ha entrado. " + "detalle " * 120,
        "en": "I wrote two of the three notes; the third did not go in. " + "detail " * 120}
#: a widget task (a field it declares) and a message task (a row in a connector's outbox)
TASKS = {"widget": {"widget": "notas", "field": "count", "is": "3"},
         "message": {"widget": "mensajeria", "collection": "outbox", "where": {"to~": "Tony"}}}


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    yield
    memdb.reset_db()


def _world(monkeypatch, readable: bool):
    """The product's truth: the field reads 1 (or nothing), the outbox holds no row for Tony (or is not declared)."""
    from nucleo import truth
    from nucleo.circuit import baseline as _baseline, reported
    from widgets import rows
    monkeypatch.setattr(reported, "field_of", lambda c: False)
    monkeypatch.setattr(truth, "widget_field", lambda wid, path: 1 if readable else None)
    monkeypatch.setattr(rows, "declared", lambda wid: {"outbox": {}} if readable else {})
    monkeypatch.setattr(_baseline, "hits", lambda c, wid, coll: [])


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("task", ["widget", "message"])
@pytest.mark.parametrize("verdict,readable,state", [("unmet", True, verify.UNMET),
                                                    ("unverifiable", False, verify.UNREAD)])
def test_a_task_that_did_not_end_met_keeps_what_it_left_undone(fresh_db, monkeypatch, lang, task, verdict, readable,
                                                                state):
    _world(monkeypatch, readable)
    uid = f"h4-{lang}-{task}-{verdict}"
    now = int(time.time())
    ts.task_put({"id": uid, "goal": "x", "title": "x", "state": "running", "created_at": now, "started_at": now,
                 "outcome": "an old result that must not survive"})
    circuit.settle({"done_when": TASKS[task], "row": uid}, verdict=verdict, outcome=SAID[lang], why="no_ack", by="pulse")

    row = ts.task_get(uid)
    assert row["outcome"] == SAID[lang], "the result as said, whole: no write cuts it and no old one stands"
    end = circuit.ending_of(uid)
    assert (end["verdict"], end["by"], end["why"]) == (verdict, "pulse", "no_ack")
    assert [(c["clause"], c["state"]) for c in end["clauses"]] == [(TASKS[task], state)]
    assert end["clauses"][0]["observed"] == ((1 if task == "widget" else 0) if readable else None)

    told = open_block.did(row)
    assert f"NOT DONE (verdict {verdict}, by pulse; {verdict_.REASONS['no_ack']})" in told
    assert ("could not be read" if not readable else "observed") in told
    if row["state"] != "failed":                     # a failed row's raw reason is never read out; its slot speaks
        assert "…+" in told, "a long result is cut where it is read, saying how much"
    else:
        assert SAID[lang][:20] not in told


def test_a_failed_row_says_what_it_did_not_do(fresh_db, monkeypatch):
    _world(monkeypatch, True)
    ts.task_put({"id": "h4-failed", "goal": "x", "title": "x", "state": "running", "created_at": 1, "started_at": 1})
    circuit.settle({"done_when": TASKS["widget"], "row": "h4-failed"}, state="failed", outcome="provider down")
    row = ts.task_get("h4-failed")
    assert row["state"] == "failed" and "NOT DONE" in open_block.did(row) and "observed 1" in open_block.did(row)


def test_a_met_row_keeps_no_ending_and_a_code_outside_the_vocabulary_is_not_kept(fresh_db, monkeypatch):
    _world(monkeypatch, True)
    for uid in ("h4-met", "h4-free"):
        ts.task_put({"id": uid, "goal": "x", "state": "running", "created_at": 1, "started_at": 1})
    circuit.settle(row="h4-met", verdict="met", outcome="done")
    circuit.settle(row="h4-free", verdict="unmet", outcome="x", why="se quedó corto", by="someone")
    assert circuit.ending_of("h4-met") == {}
    assert (circuit.ending_of("h4-free")["why"], circuit.ending_of("h4-free")["by"]) == ("", "owner")


@pytest.mark.parametrize("lang", ["es", "en"])
def test_what_he_hears_on_giving_up_is_in_his_language(lang):
    from i18n import langs
    gave, ask = langs.words("circuit.gave_up", code=lang), langs.words("circuit.retry_question", code=lang)
    assert gave and ask and gave != langs.words("circuit.gave_up", code="es" if lang == "en" else "en")
    assert "[HARNESS]" in circuit.relaunch_brief("g", "x") and "NOT done" in circuit.relaunch_brief("g", "x")


@pytest.mark.parametrize("state, held, why", [("pending", "", "withdrawn"), ("running", "waiting_voice", "withdrawn"),
                                              ("running", "", "stopped")],
                         ids=["never-admitted", "held-by-the-gate", "in-course"])
def test_a_stop_of_an_errand_that_never_started_is_said_withdrawn(fresh_db, monkeypatch, state, held, why):
    """V2-968 C8: a stop that finds the errand never started ends it «withdrawn before it ran», so what reads the row
    says it NOT done and never ran — not a stop of work in course, whose part done stands."""
    from types import SimpleNamespace
    from nucleo import dispatch as _d
    from nucleo.circuit import verdict
    from nucleo.dispatch import control
    ts.task_put({"id": "c8", "goal": "x", "title": "x", "state": state, "created_at": 1})
    rec = SimpleNamespace(uid="c8", held=held, status="queued" if held else "running")
    monkeypatch.setattr(_d, "_SESSIONS", {"k8": rec} if state == "running" else {})
    monkeypatch.setattr(_d, "cancel_session", lambda k, reason="": True)
    assert control.cancel_row("c8") == "cancelled"
    assert circuit.ending_of("c8")["why"] == why
    assert f"NOT DONE (by him; {verdict.REASONS[why]})" in open_block.did(ts.task_get("c8"))


def test_his_stop_and_a_done_row_with_a_reason_say_why_by_its_code(fresh_db, monkeypatch):
    from nucleo.circuit import verdict
    from nucleo.dispatch import control
    for uid in ("h4-stop", "h4-already"):
        ts.task_put({"id": uid, "goal": "x", "title": "x", "state": "running", "created_at": 1, "started_at": 1})
    assert control.cancel_row("h4-stop") == "cancelled"
    circuit.settle(row="h4-already", state="done", why="already_so")
    stop, already = ts.task_get("h4-stop"), ts.task_get("h4-already")
    assert (stop["outcome"], already["outcome"]) == ("", ""), "no sentence of the core in a row's outcome"
    assert f"NOT DONE (by him; {verdict.REASONS['stopped']})" in open_block.did(stop)
    assert open_block.did(already).endswith(f"why: {verdict.REASONS['already_so']}")


@pytest.mark.parametrize("state", ["pending", "running"])
def test_an_errand_the_gate_holds_is_said_not_started_to_the_next_reply(state):
    """V2-968 C8: the told line sounds only on a free floor; under continuous talk the next reply still reads, in the
    open-task block, that the errand has NOT started and why — from its live session, never a guess."""
    row = {"num": 4, "owner": "worker", "state": state, "title": "Read the housing forecasts"}
    live = {"held": "waiting_voice", "held_s": 75, "phase": "the voice goes first — it starts once it settles"}
    said = open_block.line(row, 0.0, place=1, live=live)
    assert "NOT started, held 75 s: the voice goes first" in said, said
    assert "NOT started" not in open_block.line(row, 0.0, place=1), "not held: no such claim"
