"""V2-776 L3 · A worker's ending is JUDGED by the circuit, with one explicit bound and one honest report (node 3.105).

`workers/goal.py` retried «once» on a flag every relay rebuilt (the real cap was `relay_gen < 2`, shared with
the context and provider relays), ended on the worker's `ok` when the condition was unreadable, and spoke
nothing about it. Now the bound is `genesis.circuit.retries`, its count lives on the spec (persisted on the
task row), unreadable is a verdict of its own, a gave-up ending parks ONE retry on the operator's answer,
and the pulse re-verifies every open spec.
"""
from __future__ import annotations

import pytest

from memory import db as memdb
from nucleo import circuit
from nucleo.circuit import spec
from nucleo.circuit import ledger as T

GONE = {"all": [{"widget": "agenda", "collection": "meetings", "where": {"title~": "Cryptonite"}, "expect": "absent"}]}
THERE = {"all": [{"widget": "agenda", "collection": "meetings", "where": {"title~": "Cryptonite"}}]}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    memdb.reset_db()
    memdb.get_db()
    spec.reset()
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "w"))
    from widgets.agenda import data as agenda, gcal
    monkeypatch.setattr(gcal, "svc", lambda: None)
    db = agenda.load_db()
    db["meetings"] = [{"id": "m1", "title": "Cryptonite call", "date": "2026-10-02", "startTime": "10:00", "endTime": "10:30"}]
    store.save(agenda.WIDGET_ID, db)
    yield
    spec.reset()
    memdb.reset_db()


def _rec(**kw):
    from nucleo.workers.session import SessionRecord
    r = SessionRecord(task_id="t1", goal="cancela la cita con Cryptonite y avísale")
    r.ok = True
    r.result_summary = "Listo, cancelada y avisado."
    for k, v in kw.items():
        setattr(r, k, v)
    return r


def _stub(monkeypatch):
    escalations: list = []
    parked: list = []
    from nucleo.acts import errand as esc
    from nucleo.dispatch import confirm as dc
    monkeypatch.setattr(esc, "escalate_to_slowbrain", lambda req, context=None: escalations.append((req, context or {})) or 1)
    monkeypatch.setattr(dc, "require_consent", lambda request, *, context, question: parked.append((request, context, question)))
    return escalations, parked


def test_an_unmet_ending_is_relaunched_carrying_what_is_missing(world, monkeypatch):
    esc, parked = _stub(monkeypatch)
    rec = _rec(done_when=GONE)
    assert circuit.close(rec, relay_cap=2) == "started"
    req, ctx = esc[0]
    assert "[HARNESS]" in req and "Cryptonite" in req and ctx["done_when"] == GONE and ctx["relay_gen"] == 1
    assert rec.ok is False and rec.result_summary == "" and rec.handoff and rec.verdict == "started"
    assert parked == []


def test_the_bound_is_the_operators_and_the_count_lives_on_the_spec(world, monkeypatch):
    esc, parked = _stub(monkeypatch)
    monkeypatch.setattr(circuit, "settings", lambda: {"retries": 1, "ask_on_give_up": True})
    rec = _rec(done_when=GONE)
    T.opened(rec, {"src": "voice"})                       # the spec is born on the row, tries = 0
    assert circuit.close(rec, relay_cap=5) == "started"
    assert spec.of_task(rec.uid)["tries"] == 1
    rec2 = _rec(done_when=GONE, relay_gen=1, uid=rec.uid, goal_retried=False)
    assert circuit.close(rec2, relay_cap=5) == "unmet", "retries=1 means one relaunch, then the truth"
    assert len(esc) == 1
    assert rec2.ok is False and "Listo, cancelada" in rec2.unverified_report and "Listo" not in rec2.result_summary and "Cryptonite" not in rec2.result_summary
    rec2.status = "done"
    T.closed(rec2)                                          # the session's close settles the row, as in the product
    assert "Cryptonite" in str(circuit.ending_of(rec.uid).get("clauses")), "what is undone is read from the slot"


def test_an_exhausted_task_never_opens_a_retry_question(world, monkeypatch):
    esc, parked = _stub(monkeypatch)
    monkeypatch.setattr(circuit, "settings", lambda: {"retries": 0, "ask_on_give_up": True})
    rec = _rec(done_when=GONE)
    T.opened(rec, {"src": "voice"})
    assert circuit.close(rec, relay_cap=5) == "unmet"
    assert parked == [] and esc == []
    assert circuit._words("circuit.retry_question") not in rec.result_summary
    assert spec.of_task(rec.uid)["status"] == "unmet"


def test_a_met_ending_is_delivered_untouched(world, monkeypatch):
    esc, parked = _stub(monkeypatch)
    rec = _rec(done_when=THERE)
    assert circuit.close(rec, relay_cap=2) == "met"
    assert esc == [] and parked == [] and rec.ok is True and rec.result_summary == "Listo, cancelada y avisado."


def test_undeclared_changes_nothing_and_unreadable_is_its_own_verdict(world, monkeypatch):
    esc, parked = _stub(monkeypatch)
    rec = _rec()
    assert circuit.close(rec, relay_cap=2) == "undeclared" and rec.ok is True
    rec = _rec(done_when={"all": [{"widget": "agenda", "collection": "facturas"}]})
    assert circuit.close(rec, relay_cap=2) == "unverifiable"
    assert esc == [] and rec.ok is True, "None is «cannot be read», never «failed» — and never a retry"
    rec = _rec(spec_unverifiable=True)
    assert circuit.close(rec, relay_cap=2) == "undeclared", (
        "a spec that could not be WRITTEN is an errand whose result is its words (pass 62, T1), not an unread one")


def test_a_cancelled_or_relieved_ending_is_not_judged(world, monkeypatch):
    esc, parked = _stub(monkeypatch)
    assert circuit.close(_rec(done_when=GONE, status="cancelled"), relay_cap=2) == "skipped"
    assert circuit.close(_rec(done_when=GONE, handoff="context"), relay_cap=2) == "skipped"
    assert esc == [] and parked == []


def test_the_pulse_re_verifies_open_specs_and_closes_the_met_ones(world):
    e = spec.open(THERE, text="x", source="test")
    assert circuit.tick(now=1000.0) and e["status"] == "met"
    e2 = spec.open(GONE, text="y", source="test")
    assert circuit.tick(now=1001.0) == [] and e2["status"] == "started" and e2["last"] is False
    e2["last"] = None
    assert circuit.tick(now=1002.0) == [] and e2["last"] is None, "an open spec is read at most every 5 s"


def _relaunches_until_the_truth(monkeypatch, cap: int = 6) -> tuple[int, str]:
    """Close the same unmet errand, relay after relay, until the circuit stops relaunching it."""
    esc, _parked = _stub(monkeypatch)
    rec = _rec(done_when=GONE)
    T.opened(rec, {"src": "voice"})
    got = ""
    for gen in range(cap):
        got = circuit.close(_rec(done_when=GONE, relay_gen=gen, uid=rec.uid, goal_retried=False), relay_cap=cap + 1)
        if got != "started":
            break
    return len(esc), got


def test_the_same_shortfall_never_relaunches_twice(world, monkeypatch):
    """The install's default bound (genesis): three relaunches carrying what is missing, then the truth."""
    assert _relaunches_until_the_truth(monkeypatch) == (1, "unmet")


def _override(retries: int):
    import json
    import os
    import pathlib
    p = pathlib.Path(os.environ["ZAELAR_WORKSPACE"]) / "config" / "circuit.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"retries": retries}), encoding="utf-8")


def test_the_installs_own_bound_overrides_the_default(world, monkeypatch):
    _override(0)
    assert _relaunches_until_the_truth(monkeypatch) == (0, "unmet"), "retries=0: the first unmet ending is the truth"


def test_the_disarm_a_circuit_that_ignores_the_installs_bound_relaunches_anyway(world, monkeypatch):
    """Disarm: the per-install layer is not read → the same override changes nothing and the default relaunches."""
    _override(0)
    monkeypatch.setattr(circuit, "settings", lambda: {"ask_on_give_up": True})
    assert _relaunches_until_the_truth(monkeypatch) == (1, "unmet")


# ── demo pass 64: a guess never relaunches, and a sheet clause reads the errand's own sheet ────────────────────
def test_an_inferred_spec_unmet_is_unverified_never_a_relaunch(world, monkeypatch):
    esc, parked = _stub(monkeypatch)
    rec = _rec(done_when=GONE)
    T.opened(rec, {"src": "voice"})
    e = spec.of_task(rec.uid)
    e["source"] = "voice+inferred"
    spec.persist(rec.uid, e)
    for x in spec.open_specs():
        if x.get("task_id") == rec.uid:
            x["source"] = "voice+inferred"
    assert circuit.close(rec, relay_cap=5) == "unverifiable"
    assert esc == [] and parked == [] and rec.ok is True and rec.result_summary == "Listo, cancelada y avisado."


def test_a_sheet_clause_is_bound_to_the_errands_sheet():
    dw = {"all": [{"widget": "results", "field": "empty", "is": "false"}, {"canvas": "results", "expect": "visible"},
                  {"widget": "agenda", "collection": "meetings"}]}
    got = spec.bind_sheet(dw, "135b0e-ls1")
    assert [c.get("widget") or c.get("canvas") for c in got["all"]] == ["results::135b0e-ls1", "results::135b0e-ls1", "agenda"]
    assert dw["all"][0]["widget"] == "results", "pure: the caller's spec is not mutated"
    assert spec.bind_sheet(dw, "") is dw


def test_the_verdict_reads_the_errands_own_sheet(world, monkeypatch):
    from nucleo import truth
    monkeypatch.setattr(truth, "widget_view", lambda wid: {"empty": wid != "results::s1", "items": []})
    rec = _rec(done_when={"all": [{"widget": "results", "field": "empty", "is": "false"}]}, sheet="s1")
    assert circuit.verdict_of(rec) == ("met", "")


def test_an_errands_unmet_spec_is_left_to_its_ending(world, monkeypatch):
    e = spec.open(GONE, text="x", source="worker", task_id="u1", now=1000.0)
    circuit.tick(now=1100.0)
    assert e["status"] == "started", "a worker's spec is judged by `close`, not by the pulse"


def test_a_refused_op_is_settled_without_a_second_note(world, monkeypatch):
    e = spec.open(GONE, text="x", source="flash", widget="agenda", action="delete_meeting", now=1000.0)
    e["reported"] = True
    circuit.tick(now=1000.0 + circuit.INLINE_GRACE_S)
    assert e["status"] == "unmet", "report_failure already said it"


@pytest.mark.parametrize("mode", ["unreadable", "exception", "verified", "cancelled", "inferred"])
@pytest.mark.parametrize("language, silent", [("en", True), ("es", False)])
def test_the_close_keeps_an_unreadable_result_out_of_success_notices(world, monkeypatch, mode, language, silent):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    import rules
    from i18n import langs
    from nucleo.circuit import verify
    from nucleo.pulse import notices
    from nucleo.workers import session_finish, spoken_delivery

    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(language))
    monkeypatch.setattr(spoken_delivery, "LIVE", False)
    notify = AsyncMock()
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(T, "remembered", lambda *a, **k: None)
    esc, parked = _stub(monkeypatch)
    monkeypatch.setattr(spec, "_schedule", lambda coro: coro.close())
    rules.add("voice", "pref", "notify_on_task_success", not silent)
    rec = _rec(done_when=THERE, result_summary="Completed successfully.", result_seen=True)
    T.opened(rec, {"src": "voice"})
    if mode == "exception":
        def unavailable(*a):
            raise RuntimeError("check unavailable")
        monkeypatch.setattr(circuit, "verdict_of", unavailable)
    elif mode == "unreadable":
        monkeypatch.setattr(verify, "check", lambda *_: None)
    elif mode == "inferred":
        entry = circuit._entry_for(rec)
        entry["source"] = "voice+inferred"
        spec.persist(rec.uid, entry)
        monkeypatch.setattr(verify, "check", lambda *_: False)
    elif mode == "cancelled":
        rec.status = "cancelled"
    worker = SimpleNamespace(_RELAY_CAP=2, _bus=lambda *_: None)
    asyncio.run(session_finish._ending(worker, rec))
    T.closed(rec)
    row = T.store().task_get(rec.uid)
    assert not esc and not parked
    if mode == "cancelled":
        assert row["state"] == "cancelled" and not notify.await_count
    elif mode == "verified":
        assert rec.verdict == "met" and row["state"] == "done"
        assert notify.await_count == int(not silent)
    else:
        assert rec.verdict == circuit.ending_of(rec.uid)["verdict"] == "unverifiable"
        assert spec.of_task(rec.uid)["status"] == "unverifiable"
        assert rec.unverified_report == "Completed successfully."
        assert notify.await_count == 1
        line = notify.await_args.args[1]
        assert line and line != "Completed successfully."
        assert line == rec.result_summary == row["outcome"] == langs.words("circuit.unverifiable")


def test_recall_uses_the_persisted_ending_after_the_live_spec_was_evicted(world, monkeypatch):
    import time
    from nucleo.conversation_host import acts_reopen, open_block
    from nucleo.workers import spoken_delivery
    from widgets import acceptance, install

    monkeypatch.setattr(spec, "_schedule", lambda coro: coro.close())
    rec = _rec(done_when=acceptance.done_when("w-expenses"))
    T.opened(rec, {"src": "voice"})
    uid = rec.uid
    T.store().artifact_put(uid, acceptance.RECEIPT, {"criteria": {}, "at": time.time(), "tell": install.tellable([])})
    assert spoken_delivery.told(uid)
    spec.reset()
    assert not circuit._entry_for(rec)
    monkeypatch.setattr(circuit, "verdict_of", lambda _: ("unverifiable", ""))
    assert circuit.close(rec, 1) == "unverifiable"
    rec.status = "done"
    T.closed(rec)
    assert circuit.ending_of(uid)["verdict"] == "unverifiable"
    outcome = circuit._words("circuit.unverifiable")
    assert acts_reopen._ended(uid) == outcome
    assert outcome in open_block.did(T.store().task_get(uid))
    # A new goal on the same row must not inherit that old verdict.
    spec.open(rec.done_when, task_id=uid, now=circuit.ending_of(uid)["at"] + 1)
    T.store().artifact_put(uid, acceptance.RECEIPT, {"criteria": {}, "at": time.time() + 2, "tell": install.tellable([])})
    assert spoken_delivery.told(uid)


@pytest.mark.parametrize("mode", ["exhausted", "exception", "refused", "accepted"])
@pytest.mark.parametrize("lang", ["en", "es"])
def test_an_unmet_check_cannot_repeat_the_workers_success_claim(world, monkeypatch, mode, lang):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from i18n import langs
    from nucleo.conversation_host import acts_reopen, open_block
    from nucleo.pulse import notices
    from nucleo.acts import errand
    from nucleo.workers import session_finish, spoken_delivery

    attempts = []

    def dispatch(*args, **kwargs):
        attempts.append(args)
        if mode == "exception":
            raise RuntimeError("unavailable")
        return 0 if mode == "refused" else 7

    monkeypatch.setattr(errand, "escalate_to_slowbrain", dispatch)
    monkeypatch.setattr(spec, "_schedule", lambda coro: coro.close())
    monkeypatch.setattr(circuit, "settings", lambda: {"retries": int(mode != "exhausted")})
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang))
    monkeypatch.setattr(spoken_delivery, "LIVE", False)
    notify = AsyncMock()
    monkeypatch.setattr(notices, "notify", notify)
    report = "The change was applied."
    rec = _rec(done_when=GONE, result_seen=True, result_summary=report)
    T.opened(rec, {"src": "voice"})
    asyncio.run(session_finish._ending(SimpleNamespace(_RELAY_CAP=2, _bus=lambda *_: None), rec))
    T.closed(rec)
    assert len(attempts) == int(mode != "exhausted")
    if mode == "accepted":
        assert rec.handoff and rec.verdict == "started" and not notify.await_count
        return
    row = T.store().task_get(rec.uid)
    assert not rec.ok and not rec.handoff and rec.verdict == "unmet"
    assert row["state"] == "failed" and spec.of_task(rec.uid)["status"] == "unmet"
    assert notify.await_count == 1
    assert notify.await_args.args[1] == row["outcome"] == acts_reopen._ended(rec.uid) == langs.words("circuit.gave_up")
    assert report not in open_block.did(row)
    assert rec.unverified_report == report


@pytest.mark.parametrize("protected", [False, True])
def test_a_refused_retry_has_one_notice_owner(world, monkeypatch, protected):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock
    from nucleo import protected_core, runstate
    from nucleo.acts import errand
    from nucleo.pulse import notices, say_soon
    from nucleo.workers import session_finish

    wall, notify = Mock(), AsyncMock()
    monkeypatch.setattr(say_soon, "notify_soon", wall)
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(protected_core, "touches_the_engine", lambda _: protected)
    monkeypatch.setattr(runstate, "blocks_new_work", lambda **kw: True)
    monkeypatch.setattr(spec, "_schedule", lambda coro: coro.close())
    monkeypatch.setattr(circuit, "settings", lambda: {"retries": 1})
    rec = _rec(done_when=GONE, result_seen=True)
    T.opened(rec, {"src": "voice"})
    asyncio.run(session_finish._ending(SimpleNamespace(_RELAY_CAP=2, _bus=lambda *_: None), rec))
    assert not rec.handoff and rec.verdict == "unmet"
    notify.assert_awaited_once()
    wall.assert_not_called()
    assert errand.escalate_to_slowbrain(rec.goal) == 0
    wall.assert_called_once()


@pytest.mark.parametrize("reason", ["context", "provider", "stall"])
@pytest.mark.parametrize("failure", [0, RuntimeError("no dispatcher")])
def test_a_failed_relay_is_not_repeated_by_the_goal_check(world, monkeypatch, reason, failure):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock
    from nucleo.acts import errand
    from nucleo.pulse import notices
    from nucleo.workers import session_finish

    dispatch, notify = Mock(side_effect=[failure, 7]), AsyncMock()
    monkeypatch.setattr(errand, "escalate_to_slowbrain", dispatch)
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(spec, "_schedule", lambda coro: coro.close())
    monkeypatch.setattr(circuit, "settings", lambda: {"retries": 3})
    rec = _rec(done_when=GONE, ok=False, result_summary="Interrupted.")
    T.opened(rec, {"src": "voice"})
    if reason == "context":
        rec.context_full = {"tokens": 12000}
    elif reason == "provider":
        rec.provider_down = {"next": "reserve"}
    else:
        rec.error_class = "stalled"
    asyncio.run(session_finish._ending(SimpleNamespace(_RELAY_CAP=2, _bus=lambda *_: None), rec))
    dispatch.assert_called_once()
    assert not rec.handoff and rec.verdict == "unmet"
    notify.assert_awaited_once()
    assert int(T.get(rec.uid).get("attempts") or 0) == int(reason != "provider")


@pytest.mark.parametrize("reason", ["context", "provider", "stall", "goal", "cut", "declined", "verified",
                                    "uncertain", "interrupted", "exhausted", "handoff", "question", "no_provider", "cap"])
def test_web_cleanup_respects_the_workers_final_decision(world, monkeypatch, reason):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock
    from nucleo import dispatch, queue
    from nucleo.acts import errand
    from nucleo.dispatch import session_steps
    from nucleo.pulse import notices
    from nucleo.workers import session_finish

    publish, notify, timer = Mock(return_value=0), AsyncMock(), Mock()
    finish = AsyncMock(return_value=[])
    monkeypatch.setattr(errand, "escalate_to_slowbrain", publish)
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(spec, "_schedule", lambda coro: coro.close())
    monkeypatch.setattr(circuit, "settings", lambda: {"retries": 0 if reason == "exhausted" else 3})
    monkeypatch.setattr(queue, "_remember", Mock())
    monkeypatch.setattr(queue, "_next", Mock())
    monkeypatch.setattr(dispatch, "_SESSIONS", {})
    monkeypatch.setattr(dispatch, "_finalize_web", finish)
    monkeypatch.setattr(dispatch, "_schedule_auto_resume", timer)
    monkeypatch.setattr(dispatch, "_remember_ended", Mock())
    monkeypatch.setattr(dispatch, "sync_state", Mock())
    rec = _rec(kind="web", ok=False, status="error", result_summary="Interrupted.")
    T.opened(rec, {"src": "voice"})
    if reason in ("context", "provider", "stall", "goal", "no_provider", "cap"):
        from nucleo.workers import quota_wait
        monkeypatch.setattr(quota_wait, "parked_summary", lambda goal, ctx, fallback: fallback)
        monkeypatch.setattr(quota_wait, "is_parked", lambda uid: False)
        if reason == "context":
            rec.context_full = {"tokens": 12000}
        elif reason == "provider":
            rec.provider_down = {"next": "reserve"}
        elif reason in ("no_provider", "cap"):
            rec.provider_down = {"next": ""}
            rec.relay_gen = 2 if reason == "cap" else 0
        elif reason == "stall":
            rec.error_class = "stalled"
        else:
            rec.done_when = GONE
        asyncio.run(session_finish._ending(SimpleNamespace(_RELAY_CAP=2, _bus=lambda *_: None), rec))
        assert publish.call_count == int(reason not in ("no_provider", "cap"))
        notify.assert_awaited_once()
    else:
        rec.verdict = {"cut": "cannot", "declined": "skipped", "verified": "met",
                       "uncertain": "unverifiable"}.get(reason, "undeclared")
        rec.handoff = "next" if reason == "handoff" else ""
        rec.ask = "Which one?" if reason == "question" else ""
    asyncio.run(session_steps.run_it_to_its_delivery(
        _dev=False, _dev_settings_path="", _wd="", brief={}, escalate=Mock(), key=rec.task_id,
        kind="web", nav_tid="tab", prompt="", rec=rec, req=rec.goal, resume={}, session=AsyncMock(), trusted=True))
    assert timer.call_count == int(reason == "interrupted")
    finish.assert_awaited_once_with(rec, keep_open=reason in ("interrupted", "handoff", "question"))


@pytest.mark.parametrize("event", ["report", "cancelled", "died", "context", "provider", "stall", "late", "voice", "cut", "other", "renewed"])
def test_a_withdrawn_goal_never_reappears_at_session_close(world, monkeypatch, event):
    import asyncio
    import time
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock
    from nucleo import queue
    from nucleo.acts import errand
    from nucleo.workers import ended, session_finish
    from widgets import acceptance

    rec = _rec(done_when=acceptance.done_when("w-report"), result_seen=True, status="running",
               result_summary="Installed.", ok=True)
    monkeypatch.setattr(spec, "_schedule", lambda coro: coro.close())
    T.opened(rec, {"src": "voice"})
    monkeypatch.setattr(queue, "_remember", Mock())
    monkeypatch.setattr(queue, "_next", Mock())
    monkeypatch.setattr(ended, "_ENDED_SESSIONS", {})
    monkeypatch.setattr(circuit, "verdict_of", lambda *a, **k: ("met", ""))
    publish, deliver, close = Mock(return_value=7), AsyncMock(), AsyncMock()
    monkeypatch.setattr(errand, "escalate_to_slowbrain", publish)
    from nucleo.pulse import notices
    from nucleo.workers import spoken_delivery
    notify = AsyncMock()
    monkeypatch.setattr(notices, "notify", notify)
    if event != "voice":
        monkeypatch.setattr(session_finish._s, "_deliver", deliver)
    monkeypatch.setattr(session_finish, "_closing", close)
    refusal = {"at": time.time(), "action": "widget_build", "ask_id": "q1",
               "writes": "another" if event == "other" else acceptance.RECEIPT}

    async def decline(*args, **kwargs):
        T.store().artifact_put(rec.uid, circuit.DECLINED_SLOT, refusal)

        return "Installed."

    if event == "voice":
        import rules
        monkeypatch.setattr(rules, "value", lambda *a, **k: True)
        monkeypatch.setattr(spoken_delivery, "line", decline)
    elif event in ("late", "cut"):
        if event == "cut":
            from nucleo.circuit import ending
            rec.cut = ending.OUT_OF_ENERGY
        monkeypatch.setattr(session_finish._breadth, "judge", decline)
    else:
        asyncio.run(decline())
    if event == "renewed":
        T.card_written(rec.uid, renewed_ask=["q1"])
    if event == "cancelled":
        rec.status = "cancelled"
    elif event == "died":
        rec.result_seen, rec.native_sid = False, "native"
    elif event == "context":
        rec.context_full = {"tokens": 12000}
    elif event == "provider":
        rec.provider_down = {"next": "reserve"}
    elif event == "stall":
        rec.ok, rec.error_class = False, "stalled"
    session = SimpleNamespace(_rec=rec, _RELAY_CAP=2, _bus=Mock())
    asyncio.run(session_finish._finish(session))
    close.assert_awaited_once()
    publish.assert_not_called()
    if event in ("other", "renewed"):
        deliver.assert_awaited_once()
        assert rec.ok and rec.status == "done"
        return
    deliver.assert_not_called()
    notify.assert_not_called()
    assert not rec.ok and rec.status == "cancelled" and not rec.result_summary
    T.closed(rec)
    assert T.get(rec.uid)["state"] == "cancelled"
    ended._remember_ended(rec)
    assert rec.task_id not in ended._ENDED_SESSIONS
