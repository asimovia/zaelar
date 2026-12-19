"""A task's row keeps its record: his mid-task lines, the worker's transcript, ONE memory gate, ONE notice per close.

Measured gaps (Brain Worker plan step 6): what he said mid-task lived only in RAM (`rec.injects`) and was lost on a
restart; the worker's transcript was kept nowhere; two memory writers disagreed (the delivery wrote success only, the
row's close wrote failures too); a failure could be told twice (`notice:<row>` from the delivery and `death:<id>` from
the ending). Each is now one mechanism on the row.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from memory import db as memdb
from nucleo.workers import task_record
from nucleo.workers.session import SessionRecord


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    yield
    memdb.reset_db()


def _rec(**kw):
    rec = SessionRecord(task_id="5", goal="crea el grupo cena", uid="row-5")
    for k, v in kw.items():
        setattr(rec, k, v)                      # `verdict` is set on the record by the circuit's close
    return rec


# ── his mid-task lines ───────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("line", ["que sean también Luis y Marta", "also add Luis"])
def test_his_mid_task_line_is_on_the_row_and_outlives_a_restart(fresh_db, monkeypatch, line):
    from nucleo import dispatch
    from nucleo.dispatch import control
    rec = _rec()
    monkeypatch.setattr(dispatch, "_SESSIONS", {"5": rec}, raising=False)
    monkeypatch.setattr(control._d, "_SESSIONS", {"5": rec}, raising=False)
    monkeypatch.setattr(control._d, "resolve_sessions", lambda which: ["5"], raising=False)
    monkeypatch.setattr(control._d._sheets, "recheck_rows", lambda *a, **k: None, raising=False)
    asyncio.run(control.inject("5", line))
    from nucleo.circuit import ledger
    assert [r["text"] for r in ledger.store().artifact_get("row-5", task_record.SAID_SLOT)] == [line]
    fresh = _rec()                                    # a restart: a new record, nothing in RAM
    monkeypatch.setattr(control._d, "_SESSIONS", {"5": fresh}, raising=False)
    assert [s["text"] for s in control.take_pending_injects("5")] == [line], "served from the row"
    assert control.take_pending_injects("5") == [], "delivered once"


def _legacy_line(text):
    """Pre-sequence artifacts have no acknowledgement protocol."""
    import time
    from nucleo.circuit import ledger
    ledger.store().artifact_put("row-5", task_record.SAID_SLOT, [{"source": "operator", "text": text, "at": time.time()}])


def test_a_line_served_from_ram_is_not_served_again_from_the_row(fresh_db):
    _legacy_line("hola")
    assert task_record.take("row-5", [{"text": "hola"}]) == []
    assert task_record.take("row-5", []) == []


# ── the transcript ───────────────────────────────────────────────────────────────────────────────────────────
def test_the_worker_transcript_is_written_on_the_row_bounded(fresh_db):
    rec = _rec()
    for i in range(task_record.FLUSH_EVERY + 5):
        task_record.heard(rec, SimpleNamespace(type="step", data={"action": "search", "target": f"q{i}"}))
    from nucleo.circuit import ledger
    stored = ledger.store().artifact_get("row-5", task_record.TRANSCRIPT_SLOT)
    assert len(stored) == task_record.FLUSH_EVERY and len(rec.transcript) == 5
    task_record.flush(rec)
    stored = ledger.store().artifact_get("row-5", task_record.TRANSCRIPT_SLOT)
    assert [e["text"] for e in stored][-1] == f"search q{task_record.FLUSH_EVERY + 4}" and not rec.transcript


def test_the_real_event_door_records_and_skips_what_has_no_text(fresh_db):
    """Audit #12 + note 9: through `session_events._on_event` itself; a usage or progress event spends no row."""
    from nucleo.workers import session_events
    rec = _rec()
    door = SimpleNamespace(_rec=rec)
    session_events._on_event(door, SimpleNamespace(type="unseen", data={"text": "read the agenda"}))
    task_record.heard(rec, SimpleNamespace(type="usage", data={"input_tokens": 9}))
    task_record.heard(rec, SimpleNamespace(type="progress", data={}))
    assert [e["text"] for e in rec.transcript] == ["read the agenda"]


def test_a_write_that_did_not_land_keeps_the_buffer(fresh_db, monkeypatch):
    from nucleo.circuit import ledger
    rec = _rec()
    task_record.heard(rec, SimpleNamespace(type="step", data={"text": "x"}))
    monkeypatch.setattr(ledger.store(), "artifact_put", lambda *a, **k: None)   # the store swallows its failure
    task_record.flush(rec)
    assert len(rec.transcript) == 1, "nothing reached the row: nothing left the buffer"


def test_the_close_flushes_what_is_left(fresh_db):
    """Through the real `_closing`: what is buffered reaches the row when the session closes."""
    from nucleo.workers import session_finish
    rec = _rec()
    task_record.heard(rec, SimpleNamespace(type="step", data={"text": "last step"}))
    door = SimpleNamespace(_rec=rec, _usage={}, _usage_partial={})
    try:
        asyncio.run(session_finish._closing(door, rec))
    except Exception:  # noqa: BLE001 — the rest of the close is not this test's; the flush runs first
        pass
    from nucleo.circuit import ledger
    assert [e["text"] for e in ledger.store().artifact_get("row-5", task_record.TRANSCRIPT_SLOT)] == ["last step"]


def test_a_line_served_while_the_inject_yields_is_served_once(fresh_db, monkeypatch):
    """Audit #8: the RAM queue may be served by a bridge call while `inject` awaits the backend."""
    from nucleo.dispatch import control
    from nucleo.workers.session import Inject
    rec = _rec()
    seen = []

    class _Session:
        async def inject(self, text, source="operator"):
            rec.injects.append(Inject(text=text, ts=0.0, source=source))
            seen.extend(control.take_pending_injects("5"))     # a bridge call lands in the middle
    rec.session = _Session()
    monkeypatch.setattr(control._d, "_SESSIONS", {"5": rec}, raising=False)
    monkeypatch.setattr(control._d, "resolve_sessions", lambda which: ["5"], raising=False)
    monkeypatch.setattr(control._d._sheets, "recheck_rows", lambda *a, **k: None, raising=False)
    asyncio.run(control.inject("5", "y también Marta"))
    seen.extend(control.take_pending_injects("5"))
    assert [s["text"] for s in seen] == ["y también Marta"]


def test_an_old_undelivered_line_is_not_handed_to_a_later_worker(fresh_db):
    import time
    _legacy_line("lo de ayer")
    assert task_record.take("row-5", [], now=time.time() + task_record.SAID_MAX_AGE_S + 1) == []
    assert task_record.take("row-5", []) == [], "marked, never served later"


# ── one memory gate ──────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("verdict,state,written", [("met", "done", True), ("unmet", "failed", False),
                                                   ("cannot", "failed", False), ("", "cancelled", False)])
def test_the_close_remembers_only_through_the_one_gate(monkeypatch, verdict, state, written):
    from memory import api as _memory
    from nucleo.circuit import ledger
    wrote = []
    monkeypatch.setattr(_memory, "write", lambda line, **k: wrote.append((line, k)))
    monkeypatch.setattr(_memory, "task_trace_ids", lambda uid: [])
    ledger.remembered(_rec(verdict=verdict, title="Grupo cena"), state=state, outcome="hecho")
    assert bool(wrote) is written
    if written:
        assert wrote[0][1]["kind"] == "result" and wrote[0][1]["meta"]["verdict"] == "met"


def test_the_delivery_writes_no_memory_of_its_own(monkeypatch):
    from memory import api as _memory
    from nucleo.memory_agent import external
    from nucleo.workers import session_finish

    async def _boom(*a, **k):
        raise AssertionError("a second memory writer")
    monkeypatch.setattr(external, "remember", _boom)
    monkeypatch.setattr(_memory, "write", lambda *a, **k: (_ for _ in ()).throw(AssertionError("a second writer")))
    _deliver_quiet(monkeypatch)
    rec = _rec(verdict="met")
    rec.ok, rec.result_summary = True, "Grupo creado."
    asyncio.run(session_finish._deliver(rec))


class _Told(list):
    """The notice keys, with each close's instant read as `<close>` so a test names the key's SHAPE."""
    def append(self, key):
        super().append(__import__("re").sub(r"^(notice:[^:]+):\d+$", r"\1:<close>", str(key)))


# ── one notice per close ─────────────────────────────────────────────────────────────────────────────────────
def _deliver_quiet(monkeypatch):
    told = _Told()
    from nucleo.pulse import notices
    from nucleo.workers import spoken_delivery

    async def _notify(*a, **k):
        told.append(k.get("key"))

    async def _line(goal, summary, **k):
        return summary
    monkeypatch.setattr(notices, "notify", _notify)
    monkeypatch.setattr(spoken_delivery, "line", _line)
    return told


@pytest.mark.parametrize("ok,status,handoff,notices_expected", [
    (True, "done", "", ["notice:row-5:<close>"]),          # a success: the delivery line
    (False, "error", "", ["notice:row-5:<close>"]),       # a failure WITH a report: its delivery line, no death question
    (False, "relevada", "x", ["notice:row-5:<close>"]),    # a relay is not a death
])
def test_a_close_is_told_once(monkeypatch, ok, status, handoff, notices_expected):
    from nucleo.workers import session_finish
    told = _deliver_quiet(monkeypatch)
    rec = _rec()
    rec.ok, rec.status, rec.handoff, rec.result_summary = ok, status, handoff, "No encontré el contacto."
    asyncio.run(session_finish._deliver(rec))
    assert told == notices_expected
    assert task_record.owes_death_notice(rec) is False, "a close with something to say is told by its line"
    rec.result_summary = ""
    assert task_record.owes_death_notice(rec) is (not ok and not handoff), "with nothing to say: the death's question"


def test_disarmed_two_speakers_tell_a_failure_twice(monkeypatch):
    """RED proof: with the predicate disarmed (the pre-fix «any failure»), a failure with a report is told twice."""
    import time

    from nucleo.events import task_event
    from nucleo.workers import ended, session_finish
    monkeypatch.setattr(task_record, "owes_death_notice", lambda rec: not rec.ok)
    told = _deliver_quiet(monkeypatch)
    monkeypatch.setattr(task_event, "told", lambda matter, **k: told.append(k.get("key")))
    monkeypatch.setattr(ended, "_bound", lambda: None)
    rec = _rec()
    rec.ok, rec.status, rec.result_summary, rec.started = False, "error", "No encontré el contacto.", time.time()
    asyncio.run(session_finish._deliver(rec))
    ended._remember_ended(rec)
    assert len(told) == 2


# ── exactly one notice, across the conversation's rotation (audit B1) ────────────────────────────────────────
@pytest.mark.parametrize("ok,status,summary,expected", [
    (True, "done", "Grupo creado.", 1), (False, "error", "No encontré el contacto.", 1),
    (False, "error", "", 1), (False, "cancelled", "", 0)])          # his cancel: he already knows
@pytest.mark.parametrize("rotated", [False, True])
def test_a_close_emits_exactly_one_notice_in_total(monkeypatch, ok, status, summary, expected, rotated):
    """Every notice a close can emit, counted: the delivery line AND the death's question, through the real
    ending path — including an errand born before the observability conversation rotated (`_POOL.since`)."""
    import time

    from nucleo.events import task_event
    from nucleo.workers import ended, session_finish
    told = _deliver_quiet(monkeypatch)
    monkeypatch.setattr(task_event, "told", lambda matter, **k: told.append(k.get("key")))
    monkeypatch.setattr(ended, "_bound", lambda: None)
    monkeypatch.setitem(ended._POOL, "since", time.time() + (3600 if rotated else -3600))
    rec = _rec()
    rec.ok, rec.status, rec.result_summary, rec.started = ok, status, summary, time.time()
    if status != "cancelled" and summary:
        asyncio.run(session_finish._deliver(rec))         # `_ending` delivers only a summary that is not a cancel
    ended._remember_ended(rec)
    assert len(told) == expected, told


def test_an_ending_whose_judge_raised_is_still_remembered(monkeypatch):
    """Audit note 10: `circuit.close` that raises returns `undeclared` AND stamps it, so the gate reads a verdict."""
    from nucleo import circuit
    monkeypatch.setattr(circuit, "_close", lambda rec, cap: (_ for _ in ()).throw(RuntimeError("boom")))
    rec = _rec()
    assert circuit.close(rec, 1) == "undeclared" and rec.verdict == "undeclared"


# ── second audit, minors ─────────────────────────────────────────────────────────────────────────────────────────
def test_an_expired_line_is_marked_expired_not_delivered(fresh_db):
    import time
    from nucleo.circuit import ledger
    _legacy_line("lo de ayer")
    task_record.take("row-5", [], now=time.time() + task_record.SAID_MAX_AGE_S + 1)
    row = ledger.store().artifact_get("row-5", task_record.SAID_SLOT)[0]
    assert row["expired"] is True


def test_the_transcript_buffer_is_bounded_when_the_store_keeps_failing(monkeypatch):
    rec = _rec(uid="")                      # no row: nothing is ever written, the buffer only bounds itself
    for i in range(task_record.TRANSCRIPT_KEPT + 50):
        task_record.heard(rec, SimpleNamespace(type="step", data={"text": f"s{i}"}))
    assert len(rec.transcript) <= task_record.TRANSCRIPT_KEPT


def test_a_line_ending_in_a_space_is_served_once(fresh_db, monkeypatch):
    from nucleo.dispatch import control
    rec = _rec()
    monkeypatch.setattr(control._d, "_SESSIONS", {"5": rec}, raising=False)
    monkeypatch.setattr(control._d, "resolve_sessions", lambda which: ["5"], raising=False)
    monkeypatch.setattr(control._d._sheets, "recheck_rows", lambda *a, **k: None, raising=False)
    asyncio.run(control.inject("5", "y Marta  "))
    assert [s["text"] for s in control.take_pending_injects("5")] == ["y Marta"]
    assert control.take_pending_injects("5") == []


def test_a_failure_whose_judge_raised_is_not_called_done(monkeypatch):
    from nucleo import circuit
    monkeypatch.setattr(circuit, "_close", lambda rec, cap: (_ for _ in ()).throw(RuntimeError("boom")))
    rec = _rec()
    rec.ok = False
    assert circuit.close(rec, 1) == "unmet" and rec.verdict == "unmet"


def test_two_closes_of_one_row_are_two_notices(monkeypatch):
    """A row parked for a quota, then delivered by its next worker: the second notice is not a duplicate."""
    from nucleo.workers import session_finish
    told = _deliver_quiet(monkeypatch)
    keys = []
    from nucleo.pulse import notices

    async def _notify(*a, **k):
        keys.append(k.get("key"))
    monkeypatch.setattr(notices, "notify", _notify)
    for started in (1000.0, 2000.0):          # the same boot-local worker number after a restart: "5" twice
        rec = _rec()
        rec.task_id, rec.ok, rec.status, rec.result_summary, rec.started = "5", True, "done", "Hecho.", started
        asyncio.run(session_finish._deliver(rec))
    assert len(set(keys)) == 2, keys


def test_task_completion_notice_follows_the_active_voice_rule(fresh_db, monkeypatch):
    from unittest.mock import AsyncMock

    import rules
    from rules import shape
    from nucleo.memory_agent import writer
    from nucleo.workers import session_finish, spoken_delivery

    told = _deliver_quiet(monkeypatch)
    compose = AsyncMock(return_value="Finished")
    remember = AsyncMock()
    monkeypatch.setattr(spoken_delivery, "line", compose)
    monkeypatch.setattr(writer, "result_of_a_rowless_session", remember)
    rec = _rec(ok=True, verdict="met", result_summary="Finished")
    asyncio.run(session_finish._deliver(rec))
    assert len(told) == 1

    response = '{"op":"add","rows":[{"scope":"voice","key":"notify_on_task_success","value":false}]}'
    rule, = shape.write("Skip successful completion notices.", chat=lambda *_: response)["stored"]
    assert rule["key"] == "notify_on_task_success" and rule["value"] is False
    asyncio.run(session_finish._deliver(rec))
    asyncio.run(session_finish._deliver(_rec(uid="", ok=True, verdict="met", result_summary="Finished")))
    remember.assert_awaited_once()
    assert len(told) == compose.await_count == 1

    rules.set_active(rule["id"], False)
    asyncio.run(session_finish._deliver(rec))
    assert len(told) == compose.await_count == 2


@pytest.mark.parametrize("ok,verdict", [(False, "unmet"), (True, "unverifiable"), (True, "undeclared"), (False, "met")])
def test_task_completion_notice_keeps_failures_and_uncertain_results(fresh_db, monkeypatch, ok, verdict):
    import rules
    from nucleo.workers import session_finish

    rules.add("voice", "pref", "notify_on_task_success", False)
    told = _deliver_quiet(monkeypatch)
    asyncio.run(session_finish._deliver(_rec(ok=ok, verdict=verdict, result_summary="Report")))
    assert len(told) == 1


def _live_session(rec):
    from unittest.mock import AsyncMock
    from nucleo.workers.session import WorkerSession
    return WorkerSession(SimpleNamespace(send=AsyncMock()), SimpleNamespace(model=""), rec)


@pytest.mark.parametrize("live", [True, False])
@pytest.mark.parametrize("source", ["operator", "system"])
def test_a_mid_task_line_keeps_its_author_in_both_queues(fresh_db, monkeypatch, live, source):
    from nucleo.circuit import ledger
    from nucleo.dispatch import control

    rec = _rec()
    rec.session = _live_session(rec) if live else None
    monkeypatch.setattr(control._d, "_SESSIONS", {"5": rec})
    monkeypatch.setattr(control._d._sheets, "recheck_rows", lambda *a, **k: None)
    assert asyncio.run(control.to_row({"id": rec.uid}, "same line", his=source == "operator")) == ["5"]
    assert ledger.store().artifact_get(rec.uid, task_record.SAID_SLOT)[0]["source"] == source
    note, = control.take_pending_injects("5")
    assert note["text"] == "same line" and note["source"] == source
    if source == "operator":
        assert control.take_pending_injects("5") == [note]
        assert task_record.review(rec, {**note, "decision": "status"})["ok"]
    assert control.take_pending_injects("5") == []


@pytest.mark.parametrize("live", [True, False])
def test_the_goal_and_search_relay_are_system_notes(monkeypatch, live):
    from nucleo.circuit import spec
    from nucleo.workers import session_events

    rec = _rec()
    session = _live_session(rec)
    rec.session = session if live else None
    monkeypatch.setattr(spec, "worker_line", lambda dw: "check the goal")

    async def deliver():
        await spec._tell_worker(rec, {}, wait_s=0)
        if live:
            session_events._relay_search(session)
            await asyncio.sleep(0)

    asyncio.run(deliver())
    if not live:
        session_events._relay_search(session)
    assert [line.source for line in rec.injects] == ["system", "system"]


@pytest.mark.parametrize("served", ["system", "operator"])
def test_same_words_from_another_author_are_not_a_duplicate(fresh_db, served):
    line = "check the goal"
    _legacy_line(line)
    extra = task_record.take("row-5", [{"text": line, "source": served}])
    assert extra == ([{"text": line, "source": "operator"}] if served == "system" else [])
    assert not task_record.take("row-5", [])
