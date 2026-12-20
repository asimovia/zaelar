"""An event goes through the ONE router (V2-851 F4, §7): what arrives without a turn is a request with its origin,
routed by `flow_events.route` — a task WAITING for it resumes, a CLAIMANT (an errand bound to the conversation)
takes it, a rule SUBSCRIBED to it hands it to the stream worker, else nothing. A subscription is a rules row matched
in code on the event's declared fields; his note is read into one once; a pre-condition is a declared verdict. The
stream is ONE recurring row per stream that rests between items, obeys ⏻, carries the rules' mandate, and recycles
its session after `RECYCLE_EVENTS`. Disarm: with no subscription read (`rows` → []), the mail that the rule names
routes to nothing (`test_disarmed_no_subscription_routes_nothing`).
"""
from __future__ import annotations

import asyncio
import time

import pytest

from memory import db as memdb
from memory import embeddings as mememb
from nucleo import events
from nucleo.circuit import ledger
from nucleo.events import pump, stream
from nucleo.events import route as flow_events

ADDR = "billing@acme.example"
RULE_TEXT = f"When an email from {ADDR} arrives, add a task to my agenda to pay the invoice."
SHAPED = ('{"topic": "mail.in", "match": {"sender": "%s"}, "do": "add a task to pay the invoice", '
          '"may": ["agenda"], "if": ""}' % ADDR)


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setattr("nucleo.conversation_host.boot.account", lambda: "acct-test")
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    mememb.reset()
    memdb.reset_db()
    memdb.get_db()
    import rules
    rules._reset_for_tests()
    monkeypatch.setattr(flow_events, "_CLAIMANTS", {})
    from nucleo import runstate
    monkeypatch.setattr(runstate, "stopped", lambda: False)
    from nucleo.conversation_host import events_in
    monkeypatch.setattr(events_in, "_on", lambda: False)    # the pump obeys the route itself: that is what is measured
    yield
    rules._reset_for_tests()
    memdb.reset_db()
    mememb.reset()


def _mail(sender: str = ADDR, mid: str = "m1") -> dict:
    """One arriving mail. Two different items carry two message ids: the same id twice is a RE-DELIVERY, which the
    pump routes once (`nucleo/events/once.py`)."""
    return events.of_message({"platform": "email", "senderId": sender, "chatId": sender, "senderName": "ACME",
                              "subject": "Invoice", "body": "Your November invoice: $91.10", "messageId": mid})


def _subscribe(chat=lambda s, u: SHAPED) -> str:
    import rules
    from rules import subscriptions
    note = rules.add("widget:mensajeria", "pref", "note", RULE_TEXT, text=RULE_TEXT)
    subscriptions.shape_notes(chat=chat)
    return note["id"]


def test_his_note_is_read_once_into_a_subscription_row():
    import rules
    from rules import subscriptions
    calls = []
    nid = _subscribe(chat=lambda s, u: calls.append(u) or SHAPED)
    rows = subscriptions.rows(events.MAIL_IN)
    assert [r["id"] for r in rows] == [f"{nid}~ev"] and rows[0]["value"]["match"] == {"sender": ADDR}
    assert subscriptions.shape_notes(chat=lambda s, u: calls.append(u) or SHAPED) == 0 and len(calls) == 1
    rules.remove(nid)
    assert subscriptions.rows(events.MAIL_IN) == [], "removing the rule he said removes what it subscribed"


def test_a_note_that_is_no_subscription_is_read_once_and_left():
    from rules import subscriptions
    _subscribe(chat=lambda s, u: '{"topic": ""}')
    assert subscriptions.rows(events.MAIL_IN) == [] and subscriptions.unread_notes() == []


def test_a_subscribed_mail_goes_to_the_stream_and_another_sender_to_nothing():
    _subscribe()
    assert flow_events.route(_mail())["as"] == flow_events.STREAM
    assert flow_events.route(_mail("someone@else.example"))["as"] == flow_events.NOTHING


def test_disarmed_no_subscription_routes_nothing(monkeypatch):
    from rules import subscriptions
    _subscribe()
    monkeypatch.setattr(subscriptions, "rows", lambda topic: [])
    assert flow_events.route(_mail())["as"] == flow_events.NOTHING


def test_a_precondition_is_a_declared_verdict(monkeypatch):
    from rules import subscriptions
    _subscribe(chat=lambda s, u: SHAPED.replace('"if": ""', '"if": "it is not advertising"'))
    asked = []

    def _jev(state, q, question_id=""):
        asked.append(question_id)
        return {subscriptions.PRECONDITION: {"choice": "no", "confidence": 0.9}, "_ready_at": time.time()}

    import nucleo.jev as jev
    monkeypatch.setattr(jev, "choose_many_sync", _jev)
    monkeypatch.setattr(jev, "read", lambda h, k, fb, min_confidence=0.5: ((h or {}).get(k) or {}).get("choice", fb)
                        and (h[k]["choice"], h[k]))
    assert flow_events.route(_mail())["as"] == flow_events.NOTHING and asked == [subscriptions.PRECONDITION]


def test_a_task_waiting_for_the_event_resumes_before_any_rule():
    _subscribe()
    ts = ledger.store()
    now = int(time.time())
    ts.task_put({"id": "b0-1", "goal": "wait for the invoice", "state": "running", "created_at": now})
    ledger.waiting("b0-1", events.waits_for(events.MAIL_IN, f"email:{ADDR}"))
    r = flow_events.route(_mail())
    assert r["as"] == flow_events.RESUME and r["by"] == "row" and r["task"] == "b0-1"


def test_a_claimant_takes_what_is_its_own():
    flow_events.claimant(events.MAIL_IN, "errand", lambda ev: {"row": {"id": "e1"}} if ev["key"].endswith(ADDR) else None)
    r = flow_events.route(_mail())
    assert r["as"] == flow_events.RESUME and r["by"] == "errand" and r["claim"]["row"]["id"] == "e1"


def test_the_router_is_flow_events_route():
    _subscribe()
    assert flow_events.route(_mail())["as"] == flow_events.STREAM


def test_the_stream_is_one_recurring_row_that_rests_and_carries_the_mandate(monkeypatch):
    launched = []
    from nucleo.acts import errand
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda text, context=None: launched.append(context) or 7)
    _subscribe()
    r = asyncio.run(pump.publish(_mail()))
    assert r["as"] == flow_events.STREAM and len(launched) == 1
    row = ledger.store().task_get("stream-mail")
    assert row["mode"] == "recurring" and row["kind"] == "stream" and row["origin"] == "event"
    ctx = launched[0]
    assert ctx["task_uid"] == "stream-mail" and ctx["mandate"]["may"] == ["schedule"] and "resume" not in ctx   # the one grant vocabulary (V2-857)
    asyncio.run(pump.publish(_mail(mid="m2")))
    assert len(launched) == 1, "one item at a time: the second waits for the stream to rest"
    ledger.store().task_patch("stream-mail", session_id="sess-1")
    from nucleo import circuit
    circuit.settle(row="stream-mail", state="done", outcome="task added")
    row = ledger.store().task_get("stream-mail")
    assert row["state"] == "waiting" and row["waiting_for"] == events.waits_for(events.MAIL_IN)
    assert stream.drain() == 1 and launched[1]["resume"]["native_sid"] == "sess-1", "the SAME session resumes"


def test_the_stream_recycles_its_session_and_obeys_the_switch(monkeypatch):
    launched = []
    from nucleo import runstate
    from nucleo.acts import errand
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda text, context=None: launched.append(context) or 7)
    _subscribe()
    row = stream.ensure_row("mail", events.MAIL_IN)
    ledger.store().task_patch(row["id"], session_id="sess-1", progress={"events": stream.RECYCLE_EVENTS})
    monkeypatch.setattr(runstate, "stopped", lambda: True)
    asyncio.run(pump.publish(_mail()))
    assert launched == [], "⏻ off: the item is held, like a cron"
    monkeypatch.setattr(runstate, "stopped", lambda: False)
    assert stream.drain() == 1 and "resume" not in launched[0], "past RECYCLE_EVENTS a fresh session starts"


def _wait(uid, key="", at=10):
    ledger.store().task_put({"id": uid, "goal": "await", "state": "running", "created_at": at})
    ledger.waiting(uid, events.waits_for(events.MAIL_IN, key), now=at)


def test_the_unique_exact_wait_wins_even_beyond_the_first_page_then_a_tie_waits(monkeypatch):
    _wait("generic")
    for i in range(201):
        _wait(f"other-{i}", "other", i + 20)
    _wait("specific", _mail()["key"], 300)
    assert flow_events.route(_mail())["task"] == "specific"
    _wait("other-specific", _mail()["key"], 301)
    resumed = []
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", lambda uid, *a, **k: resumed.append(uid) or 1)
    monkeypatch.setattr(pump, "start", lambda: False)
    assert asyncio.run(pump.publish(_mail()))["reason"] == "ambiguous"
    assert not resumed
    ledger.store().task_patch("other-specific", state="done")
    asyncio.run(pump.tick())
    assert resumed == ["specific"]


def test_a_busy_stream_survives_a_restart_and_an_unlaunched_drain(monkeypatch):
    from nucleo import runstate
    _subscribe()
    launched = []
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain", lambda text, context: launched.append(context) or 4)
    monkeypatch.setattr(runstate, "stopped", lambda: True)
    asyncio.run(pump.publish(_mail()))
    memdb.reset_db()
    memdb.get_db()
    monkeypatch.setattr(runstate, "stopped", lambda: False)
    real = stream._launch
    monkeypatch.setattr(stream, "_launch", lambda *a: 0)
    assert stream.drain() == 0
    monkeypatch.setattr(stream, "_launch", real)
    assert stream.drain() == 1
    stream.rests("stream-mail", "done", "")
    asyncio.run(pump.publish(_mail()))
    assert not stream.drain() and len(launched) == 1


@pytest.mark.parametrize("cut", ["accepted", "dequeued", "dispatched"])
def test_a_stored_route_survives_the_manager_and_is_spent_once(tmp_path, monkeypatch, cut):
    from nucleo.conversation_host import entry, events_in
    from tests.conversation.unit.test_a_crash_at_any_transition_recovers import Process, FakeClock, RecordingTools, ACCT
    path, clock, tools = tmp_path / "conversation.db", FakeClock(t0_ms=0), RecordingTools()
    first = Process(path, clock, tools)
    _wait("specific", _mail()["key"])
    resumed = []
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", lambda uid, e, **kw: resumed.append((uid, e)) or 1)
    monkeypatch.setattr(events_in, "_on", lambda: True)
    monkeypatch.setattr(entry, "_hand", lambda fn: fn(first.conv))
    monkeypatch.setattr(events_in, "_GIVEN", {})
    asyncio.run(pump.publish(_mail()))
    if cut != "accepted":
        env, = first.conv.inbox.next_batch(clock.now_ms()).envelopes
        if cut == "dispatched":
            asyncio.run(events_in.HostEvents().run(ACCT, env))
    events_in._GIVEN.clear()
    second = Process(path, clock, tools)
    second.conv.events = events_in.HostEvents()
    monkeypatch.setattr(entry, "_hand", lambda fn: fn(second.conv))
    second.pump()
    asyncio.run(pump.publish(_mail()))
    second.pump()
    assert len(resumed) == 1 and resumed[0][0] == "specific"
    assert resumed[0][1]["event"]["origin"] == events.MAIL_IN and not resumed[0][1].get("answer")
    assert len(second.store.snapshot(ACCT).scan("inbox")) == 1
    second.store.close()
    first.store.close()


def test_bad_producers_and_a_broken_observer_do_not_hide_an_independent_event(monkeypatch):
    from nucleo.conversation_host import boot
    resumed = []
    _wait("row")
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", lambda uid, e, **kw: resumed.append(e) or 1)
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("private")))
    for malformed in (None, {"fields": 4}, {**_mail(), "origin": "user.text"}, {**_mail(), "at": "bad"}):
        assert asyncio.run(pump.publish(malformed))["reason"] == "invalid"
    asyncio.run(pump.publish(_mail()))
    assert asyncio.run(pump.publish(_mail()))["again"]
    monkeypatch.setattr(boot, "account", lambda: "acct-other")
    asyncio.run(pump.publish(_mail()))
    assert len({e["event"]["_id"] for e in resumed}) == len(resumed) == 2


def test_a_failed_handoff_and_an_uncertain_dispatch_have_different_recovery(monkeypatch):
    from nucleo.conversation_host import events_in
    from unittest.mock import Mock
    _wait("row")
    resume = Mock(side_effect=RuntimeError("private"))
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", resume)
    monkeypatch.setattr(pump, "start", lambda: False)
    monkeypatch.setattr(events_in, "give", Mock(side_effect=[RuntimeError("private"), False]))
    asyncio.run(pump.publish(_mail()))
    resume.assert_not_called()
    asyncio.run(pump.tick())
    asyncio.run(pump.tick())
    asyncio.run(pump.publish(_mail()))
    resume.assert_called_once()


def test_the_connector_owns_the_key_not_the_message():
    from nucleo.events import once
    actual = _mail()
    forged = {**actual, "key": "email:other"}
    assert once.key_of(actual) == once.key_of(forged)
    assert asyncio.run(pump.publish(forged))["reason"] == "invalid"
    assert not asyncio.run(pump.publish(actual)).get("again")


@pytest.mark.parametrize("after", ["recover", "revoke", "uncertain"])
def test_a_stream_retries_a_failed_rule_read_only_before_dispatch(monkeypatch, after):
    import sqlite3
    from types import SimpleNamespace
    from unittest.mock import Mock
    import rules
    from rules import subscriptions
    from nucleo.conversation_host import entry, events_in
    from nucleo.events import once

    note = _subscribe()
    envs = []
    launch = Mock(return_value=4)
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain", launch)
    monkeypatch.setattr(events_in, "_on", lambda: True)
    monkeypatch.setattr(entry, "_hand", lambda fn: fn(SimpleNamespace(give=envs.append)))
    monkeypatch.setattr(events_in, "_GIVEN", {})
    asyncio.run(pump.publish(_mail()))
    with monkeypatch.context() as fault:
        fault.setattr(subscriptions, "rows", Mock(side_effect=sqlite3.OperationalError("busy")))
        assert asyncio.run(events_in.HostEvents().run("acct-test", envs[0])) == "held"
    launch.assert_not_called()
    assert len(once.pending("held")) == 1
    assert stream.ready(_mail())
    if after == "revoke":
        rules.remove(note)
    if after == "uncertain":
        launch.side_effect = RuntimeError("dispatch receipt lost")
    assert stream.drain() == int(after == "recover")
    assert stream.rests("stream-mail", "done", "")
    asyncio.run(pump.publish(_mail()))
    assert len(envs) == 1 and stream.drain() == 0
    if after == "revoke":
        launch.assert_not_called()
        assert not once.pending()
    else:
        launch.assert_called_once()
        assert launch.call_args.kwargs["context"]["event_id"] == envs[0].body.event_id


def test_a_revoked_rule_cannot_travel_on_the_managers_cached_route(monkeypatch):
    from nucleo.conversation_host import entry, events_in
    from types import SimpleNamespace
    from unittest.mock import Mock
    import rules
    note = _subscribe()
    envs = []
    launch = Mock(return_value=4)
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain", launch)
    monkeypatch.setattr(events_in, "_on", lambda: True)
    monkeypatch.setattr(entry, "_hand", lambda fn: fn(SimpleNamespace(give=envs.append)))
    monkeypatch.setattr(events_in, "_GIVEN", {})
    asyncio.run(pump.publish(_mail()))
    rules.remove(note)
    asyncio.run(events_in.HostEvents().run("acct-test", envs[0]))
    launch.assert_not_called()


def test_a_late_admission_failure_releases_the_hand_for_retry(monkeypatch):
    from nucleo.conversation_host import entry, events_in
    from types import SimpleNamespace
    from unittest.mock import Mock
    hands = []
    monkeypatch.setattr(events_in, "_on", lambda: True)
    monkeypatch.setattr(entry, "_hand", hands.append)
    monkeypatch.setattr(events_in, "_GIVEN", {})
    monkeypatch.setattr(pump, "start", lambda: False)
    asyncio.run(pump.publish(_mail()))
    with pytest.raises(RuntimeError):
        hands[0](SimpleNamespace(give=Mock(side_effect=RuntimeError("private"))))
    asyncio.run(pump.tick())
    assert len(hands) == 2


def test_a_claim_can_be_the_row_itself(monkeypatch):
    from nucleo.events import once
    from nucleo.conversation_host import events_in
    ev = events.event(events.CRON_DUE, key="job", occurrence="due")
    r = {"as": "resume", "by": "later", "claim": {"id": "row-a", "waiting_for": "time"}}
    traces = []
    monkeypatch.setattr("voice.observer.emit", lambda *a, **k: traces.append(k["extra"]))
    once.trace({**ev, "_id": once.key_of(ev)}, "route", "selected", r)
    assert once.destination(r)["task"] == traces[0]["task_id"] == "row-a"
    assert events_in.envelope(ev, r, once.key_of(ev), 5).refs.task_id == "row-a"


def test_an_unstored_bus_message_is_kept_until_admission(monkeypatch):
    from types import SimpleNamespace
    from nucleo.events import once
    from unittest.mock import Mock
    q = asyncio.Queue()
    q.put_nowait(_mail()["fields"]["_raw"])
    monkeypatch.setattr(pump, "_subs", {"msg": SimpleNamespace(queue=q)})
    _wait("row")
    resume = Mock(return_value=1)
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", resume)
    real = once.first
    monkeypatch.setattr(once, "first", Mock(side_effect=OSError("private")))
    asyncio.run(pump.tick())
    resume.assert_not_called()
    monkeypatch.setattr(once, "first", real)
    asyncio.run(pump.tick())
    asyncio.run(pump.tick())
    resume.assert_called_once()


from tests.infrastructure.unit.core.test_observability_flows import wired, _settle  # noqa: E402,F401


def test_the_event_trace_joins_the_task_without_copying_the_message(wired, monkeypatch):
    import json
    from observability import flows
    from nucleo.events import once
    _wait("row-a", _mail()["key"])
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", lambda *a, **k: 1)
    ev = _mail(mid="private-mid")
    asyncio.run(pump.publish(ev))
    asyncio.run(pump.publish(ev))
    _settle()
    payloads = [json.loads(e["payload"]) for e in flows.events(limit=50) if e["kind"] == "flow"]
    traced = [p for p in payloads if p.get("event_id") == once.key_of(ev)]
    assert {p["piece_src"] for p in traced} == {"nucleo/events/once.py"}
    assert all(p["cat"] == "events" and p["role"] == "system" for p in traced)
    assert sum(p["stage"] == "result" for p in traced) == 1
    assert {p["stage"] for p in traced} >= {"accept", "route", "delivery", "result"}
    assert any(p["task_id"] == "row-a" and p["intervention_id"] == once.key_of(ev) for p in traced)
    assert any(p["result"] == "duplicate" for p in traced)
    assert all(p["duration_ms"] >= 0 and p["age_ms"] >= 0 for p in traced)
    assert not any(word in json.dumps(traced) for word in (ADDR, "private-mid", "Invoice", "ACME", "91.10"))


@pytest.mark.parametrize("restart", [False, True])
def test_a_failed_ready_write_keeps_the_same_event_behind_his_voice(tmp_path, monkeypatch, restart):
    from nucleo.conversation_host import entry, events_in
    from nucleo.events import once
    from tests.conversation.unit.test_a_crash_at_any_transition_recovers import Process, FakeClock, RecordingTools, ACCT
    path, clock, tools = tmp_path / "conversation.db", FakeClock(t0_ms=0), RecordingTools()
    process = Process(path, clock, tools)
    process.conv.events = events_in.HostEvents()
    _wait("specific", _mail()["key"])
    resumed = []
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", lambda uid, e, **kw: resumed.append(uid) or 1)
    monkeypatch.setattr(events_in, "_on", lambda: True)
    monkeypatch.setattr(entry, "_hand", lambda fn: fn(process.conv))
    monkeypatch.setattr(events_in, "_GIVEN", {})
    monkeypatch.setattr(pump, "start", lambda: False)
    real = once.move

    def fail(ev, before, state, route=None):
        if state == "ready":
            raise OSError("write failed")
        return real(ev, before, state, route)

    monkeypatch.setattr(once, "move", fail)
    asyncio.run(pump.publish(_mail()))
    process.pump()
    assert not resumed and once.pending("routed")
    if restart:
        process.store.close()
        events_in._GIVEN.clear()
        memdb.reset_db()
        process = Process(path, clock, tools)
        process.conv.events = events_in.HostEvents()
    monkeypatch.setattr(once, "move", real)
    process.conv.inbox.voice_open("iv", 0, "d1")
    asyncio.run(pump.tick())
    process.pump()
    assert not resumed
    process.conv.inbox.voice_done("iv", clock.now_ms())
    process.pump()
    asyncio.run(pump.tick())
    process.pump()
    assert resumed == ["specific"] and not events_in._GIVEN and not once.pending()
    row, = process.conv.inbox.rows()
    assert row["outcome"] == "told"
    process.store.close()


@pytest.mark.parametrize("race", [False, True])
def test_a_stream_keeps_its_current_question_until_the_topic_wait_returns(monkeypatch, race):
    from nucleo.events import once
    _subscribe()
    launched = []
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain", lambda text, context: launched.append(context) or 4)
    uid = stream.ensure_row("mail", events.MAIL_IN)["id"]
    ts = ledger.store()

    def ask():
        ledger.waiting(uid, "user_answer", "question", "Approve?", quiet=True)

    if race:
        real = ts.task_claim

        def claim(*args, **kwargs):
            ask()
            return real(*args, **kwargs)
        monkeypatch.setattr(ts, "task_claim", claim)
    else:
        ask()
    asyncio.run(pump.publish(_mail()))
    if race:
        monkeypatch.setattr(ts, "task_claim", real)
    row = ts.task_get(uid)
    assert not launched and row["waiting_for"] == "user_answer" and row["ask_id"] == "question"
    assert not stream.ready(_mail()) and not stream.drain() and len(once.pending("held")) == 1
    ts.task_patch(uid, state="running", waiting_for="", ask_id="", ask="")
    stream.rests(uid, "done", "")
    assert stream.drain() == 1 and not stream.drain() and len(launched) == 1


@pytest.mark.parametrize("cut", ["ledger", "destination", "restore", "start"])
def test_a_restarted_inbox_retries_a_transient_pre_start_failure(tmp_path, monkeypatch, cut):
    import sqlite3
    from nucleo.conversation_host import entry, events_in
    from nucleo.events import once
    from tests.conversation.unit.test_a_crash_at_any_transition_recovers import Process, FakeClock, RecordingTools
    path, clock, tools = tmp_path / "conversation.db", FakeClock(t0_ms=0), RecordingTools()
    process = Process(path, clock, tools)
    _wait("specific", _mail()["key"])
    resumed = []
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", lambda uid, e, **kw: resumed.append(uid) or 1)
    monkeypatch.setattr(events_in, "_on", lambda: True)
    monkeypatch.setattr(entry, "_hand", lambda fn: fn(process.conv))
    monkeypatch.setattr(events_in, "_GIVEN", {})
    monkeypatch.setattr(pump, "start", lambda: False)
    asyncio.run(pump.publish(_mail()))
    process.store.close()
    events_in._GIVEN.clear()
    memdb.reset_db()
    process = Process(path, clock, tools)
    process.conv.events = events_in.HostEvents()
    db = memdb.get_db()
    obj, name = {"ledger": (db, "query_one"), "destination": (db, "query"),
                 "restore": (pump, "restore"), "start": (once, "move")}[cut]
    real, failures = getattr(obj, name), []

    def interrupted(*args, **kw):
        if (cut == "ledger" and "sys_kv" in args[0] and args[1] == (once._pending(),)
                or cut == "destination" and "FROM tasks WHERE state IN" in args[0]
                or cut == "restore" or cut == "start" and args[2] == "started"):
            failures.append(cut)
            raise sqlite3.OperationalError("locked")
        return real(*args, **kw)

    with monkeypatch.context() as fault:
        fault.setattr(obj, name, interrupted)
        process.pump()
    assert failures == [cut] and not resumed
    row, = process.conv.inbox.rows()
    assert row["state"] == "queued" and not row["outcome"]
    process.conv.inbox.voice_open("iv", 0, "d1")
    asyncio.run(pump.tick())
    process.pump()
    assert not resumed
    process.conv.inbox.voice_done("iv", clock.now_ms())
    process.pump()
    asyncio.run(pump.tick())
    process.pump()
    assert resumed == ["specific"] and not events_in._GIVEN and not once.pending()
    row, = process.conv.inbox.rows()
    assert row["outcome"] == "told"
    process.store.close()


def test_two_mailboxes_keep_separate_receipts_and_join_the_connector_trace(wired):
    import json
    from connectors.messaging import calls
    from nucleo.events import once
    from observability import flows
    expected = set()
    for account in ("private-first", "private-second"):
        msg = dict(platform="email", accountId=account, senderId=ADDR, chatId=ADDR, messageId="private-uid",
                   senderName="private-sender", body="private-content")
        calls.inbound("email", msg)
        ev = events.of_message(msg)
        assert not asyncio.run(pump.publish(ev)).get("again")
        assert asyncio.run(pump.publish(events.of_message(msg))).get("again")
        expected.add(once.key_of(ev))
    assert len(expected) == 2
    _settle()
    rows = [json.loads(e["payload"]) for e in flows.events(limit=50) if e["kind"] in ("connector", "flow")]
    arrivals = {r["message_id"] for r in rows if r.get("op") == "inbound"}
    accepted = {r["message_id"]: r["event_id"] for r in rows if r.get("stage") == "accept"}
    assert arrivals == set(accepted) and set(accepted.values()) == expected
    assert not any(term in json.dumps(rows) for term in (ADDR, "private-"))


def test_review_scope_exact_wait_and_recovery_only_match_the_registered_account():
    from nucleo.events import once
    def mail(account):
        return events.of_message(dict(platform="email", chatId=ADDR, accountId=account, messageId="same"))
    a, b = mail("first"), mail("second")
    _wait("first", a["key"])
    owner = flow_events.owner(a)
    assert owner["task"] == "first"
    assert flow_events.owner(b) is None
    target = once.destination(owner)
    assert pump.restore({"event": a, "target": target})["task"] == "first"
    assert pump.restore({"event": b, "target": target}) is None
    _wait("legacy", _mail()["key"])
    assert flow_events.owner(dict(b, key=_mail()["key"])) is None
    _wait("general")
    assert flow_events.owner(b)["task"] == "general"
    assert flow_events.owner(a)["task"] == "first"


@pytest.mark.parametrize("count", [0, 10, 100])
def test_nothing_spends_only_the_receipt_and_pending_map(monkeypatch, count):
    from contextlib import contextmanager
    from nucleo.events import once
    exclusive = memdb.exclusive
    transactions, writes, times = [], [], []

    @contextmanager
    def measured(db):
        with exclusive(db) as conn:
            transactions.append(1)

            class Meter:
                def execute(self, sql, args):
                    if sql.startswith("INSERT INTO sys_kv"):
                        writes.append(len(args[1].encode()))
                    return conn.execute(sql, args)

            yield Meter()

    def event(mid):
        ev = dict(once.normalized(_mail(mid=mid)), at=123.0, text="x" * 1024)
        assert once.first(ev)
        return ev

    for i in range(count):
        event(f"pending-{i:03}")
    pending = once.pending(strict=True)
    route = {"as": flow_events.NOTHING}
    samples = 50
    for i in range(samples):
        ev = event(f"current-{i:03}")
        assert once.move(ev, ("new",), "routed", route)
        with monkeypatch.context() as m:
            m.setattr(memdb, "exclusive", measured)
            start = time.perf_counter_ns()
            assert pump.obey(ev, route, 123) == "done"
            times.append((time.perf_counter_ns() - start) / 1000)
        assert once.pending(strict=True) == pending
        assert not once.first(ev)
    times.sort()
    print(f"pending={count} transactions={len(transactions) / samples} writes={len(writes) / samples} "
          f"json_bytes={sum(writes) / samples} p50_us={times[24]} p95_us={times[47]}")
    assert len(transactions) == samples and len(writes) == 2 * samples


@pytest.mark.parametrize("state", ["routed", "ready"])
def test_nothing_retries_a_cut_before_commit_without_starting_an_effect(monkeypatch, state):
    from contextlib import contextmanager
    from memory import api
    from nucleo.events import once
    ev, route = once.normalized(_mail()), {"as": flow_events.NOTHING}
    assert once.first(ev)
    assert once.move(ev, ("new",), state, route)
    traced = []
    monkeypatch.setattr("voice.observer.emit", lambda *args, extra, **kw: traced.append((extra["stage"], extra["result"])))
    receipt = "events:spent:" + ev["_id"]
    exclusive = memdb.exclusive

    @contextmanager
    def cut(db):
        with exclusive(db) as conn:
            yield conn
            if conn.execute("SELECT value FROM sys_kv WHERE key=?", (receipt,)).fetchone():
                raise OSError("cut before commit")

    with monkeypatch.context() as m:
        m.setattr(memdb, "exclusive", cut)
        assert pump.obey(ev, route, 123) == "retry"
    memdb.reset_db()
    item, = once.pending(state, strict=True)
    assert item["attempt"] == 0 and not api.kv_get(receipt, strict=True)
    assert asyncio.run(pump._route(item["event"], 124, item)) == route
    assert api.kv_get(receipt, strict=True) == "done"
    assert pump.obey(ev, route, 125) == "nothing"
    assert not once.pending(strict=True)
    assert traced == [("delivery", "store_error"), ("retry", "matched"), ("delivery", "done"),
                      ("result", "done"), ("delivery", "duplicate")]


@pytest.mark.parametrize("cut", ["routed", "ready", "handoff", "ambiguous", "unreadable"])
def test_a_bound_event_is_retired_only_after_a_definite_change(monkeypatch, cut):
    from memory import api
    from nucleo.events import once
    from unittest.mock import Mock

    _wait("original")
    ev = once.normalized(_mail())
    route = flow_events.owner(ev)
    assert once.first(ev) and once.move(ev, ("new",), "routed", route)
    if cut == "ready":
        assert once.move(ev, ("routed",), "ready", route)
    resume = Mock(return_value=1)
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", resume)
    monkeypatch.setattr(pump, "start", lambda: False)
    _wait("replacement")
    transient = cut in ("ambiguous", "unreadable")
    if transient:
        with monkeypatch.context() as fault:
            if cut == "unreadable":
                fault.setattr(flow_events, "owner", Mock(side_effect=OSError("busy")))
            asyncio.run(pump.tick())
        assert len(once.pending()) == 1
        ledger.store().task_patch("replacement", state="done")
    else:
        ledger.store().task_patch("original", state="done")
        if cut == "handoff":
            assert pump.obey(ev, route, time.time()) == "nothing"
            assert not once.pending()
    memdb.reset_db()
    for _ in range(2):
        asyncio.run(pump.tick())
    assert not once.pending()
    assert asyncio.run(pump.publish(_mail()))["again"]
    if transient:
        resume.assert_called_once()
        assert resume.call_args.args[0] == "original"
    else:
        resume.assert_not_called()
        assert api.kv_get("events:spent:" + ev["_id"], strict=True) == "superseded"


@pytest.mark.parametrize("reason", ["ambiguous", "unavailable"])
@pytest.mark.parametrize("task", [False, True])
def test_a_recovered_clock_returns_only_a_reminder_to_its_source(monkeypatch, reason, task):
    from nucleo.events import once
    from nucleo.pulse.loop import OrchestratorLoop
    from unittest.mock import AsyncMock, Mock

    deliver = AsyncMock()
    pulse = OrchestratorLoop(deliver=deliver)
    job = {"id": "clock", "detail": {"origin": "task" if task else "agenda"}}
    monkeypatch.setattr(pump, "start", lambda: False)
    monkeypatch.setattr(flow_events, "route", Mock(side_effect=[
        {"as": "nothing", "reason": reason}, {"as": "nothing"}]))
    asyncio.run(pulse._dispatch(job, "Wake", "Time", 123, task))
    deliver.assert_not_called()
    memdb.reset_db()
    for _ in range(2):
        asyncio.run(pulse._supervise_events(124))
    asyncio.run(pulse._dispatch(job, "Wake", "Time", 123, task))
    assert not once.pending()
    if task:
        deliver.assert_not_called()
    else:
        deliver.assert_awaited_once_with("Wake", "Time")


def test_a_later_exact_wait_cannot_steal_an_admitted_general_wait(monkeypatch):
    from nucleo.events import once
    from unittest.mock import Mock
    _wait("original")
    ev = once.normalized(_mail())
    assert once.first(ev) and once.move(ev, ("new",), "routed", flow_events.owner(ev))
    _wait("later", ev["key"])
    assert flow_events.owner(ev)["task"] == "later"
    resume = Mock(return_value=1)
    monkeypatch.setattr("nucleo.cli.worker_api_resume.resume_soon", resume)
    monkeypatch.setattr(pump, "start", lambda: False)
    asyncio.run(pump.tick())
    resume.assert_called_once()
    assert resume.call_args.args[0] == "original" and not once.pending()


def test_a_reminder_retries_until_its_own_ledger_accepts_the_firing(monkeypatch):
    from nucleo.events import once
    from nucleo.pulse import notices
    from nucleo.pulse.loop import OrchestratorLoop
    from unittest.mock import AsyncMock
    pulse = OrchestratorLoop()
    notify = AsyncMock(side_effect=[{"state": ""}, {"state": "owed"}])
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(pump, "start", lambda: False)
    job = {"id": "clock", "detail": {"origin": "cron"}}
    asyncio.run(pulse._dispatch(job, "Wake", "Time", 123, False))
    assert once.pending("notice")
    memdb.reset_db()
    for _ in range(2):
        asyncio.run(pulse._supervise_events(124))
    assert not once.pending()
    assert [c.kwargs["key"] for c in notify.await_args_list] == ["job:clock:123"] * 2


def test_a_crash_after_the_notice_claim_never_repeats_the_voice(monkeypatch):
    from nucleo.events import once
    from nucleo.pulse import notices, notice_claim
    from nucleo.pulse.loop import OrchestratorLoop
    from unittest.mock import AsyncMock

    pulse = OrchestratorLoop()
    voice = AsyncMock(return_value=True)
    monkeypatch.setattr(pump, "start", lambda: False)
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: False)
    monkeypatch.setattr(notices, "someone_looking", lambda: True)
    monkeypatch.setattr("voice.proactive.notify", voice)
    move = once.move

    def cut(ev, before, state, route=None):
        if before == ("notice",):
            raise OSError("lost receipt")
        return move(ev, before, state, route)

    with monkeypatch.context() as fault:
        fault.setattr(once, "move", cut)
        asyncio.run(pulse._dispatch({"id": "wake"}, "Wake", "Time", 123, False))
    assert once.pending("notice") and notices.by_key("job:wake:123")
    memdb.reset_db()
    asyncio.run(pulse._supervise_events(124))
    assert not once.pending()
    voice.assert_awaited_once()


def test_an_unadmitted_clock_can_still_use_local_voice(monkeypatch):
    from nucleo.events import once
    from nucleo.pulse import notices
    from nucleo.pulse.loop import OrchestratorLoop
    from unittest.mock import AsyncMock, Mock

    voice = AsyncMock(return_value=True)
    monkeypatch.setattr(once, "first", Mock(side_effect=OSError("offline")))
    monkeypatch.setattr(notices, "_claim", Mock(side_effect=OSError("offline")))
    monkeypatch.setattr("voice.proactive.notify", voice)
    pulse = OrchestratorLoop()
    assert asyncio.run(pulse._dispatch({"id": "wake"}, "Wake", "Time", 123, False)) == "notice"
    voice.assert_awaited_once()
    assert not once.pending()


@pytest.mark.parametrize("cut", ["notice_store", "closed_wait"])
def test_a_standalone_reminder_can_outlive_its_initial_route(monkeypatch, cut):
    from nucleo.events import once
    from nucleo.pulse import notices, notice_claim
    from nucleo.pulse.loop import OrchestratorLoop
    from nucleo.conversation_host import events_in
    from unittest.mock import AsyncMock, Mock

    pulse = OrchestratorLoop()
    voice = AsyncMock(return_value=True)
    monkeypatch.setattr(pump, "start", lambda: False)
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: False)
    monkeypatch.setattr(notices, "someone_looking", lambda: True)
    monkeypatch.setattr("voice.proactive.notify", voice)
    with monkeypatch.context() as fault:
        if cut == "notice_store":
            fault.setattr(notices, "_claim", Mock(side_effect=OSError("busy")))
        else:
            _wait("original")
            ledger.store().task_patch("original", waiting_for=events.waits_for(events.CRON_DUE, "wake"))
            fault.setattr(events_in, "give", lambda *a: True)
        asyncio.run(pulse._dispatch({"id": "wake"}, "Wake", "Time", 123, False))
    voice.assert_not_called()
    if cut == "closed_wait":
        ledger.store().task_patch("original", state="done")
    assert once.pending()
    memdb.reset_db()
    for _ in range(3):
        asyncio.run(pulse._supervise_events(124))
    assert not once.pending()
    voice.assert_awaited_once()


def test_a_returned_notice_does_not_open_a_second_manager_request(tmp_path, monkeypatch):
    from nucleo.conversation_host import entry, events_in
    from nucleo.events import once
    from nucleo.pulse.loop import OrchestratorLoop
    from tests.conversation.unit.test_a_crash_at_any_transition_recovers import Process, FakeClock, RecordingTools
    from unittest.mock import AsyncMock

    process = Process(tmp_path / "conversation.db", FakeClock(t0_ms=0), RecordingTools())
    process.conv.events = events_in.HostEvents()
    monkeypatch.setattr(pump, "start", lambda: False)
    monkeypatch.setattr(events_in, "_on", lambda: True)
    monkeypatch.setattr(events_in, "_GIVEN", {})
    monkeypatch.setattr(entry, "_hand", lambda fn: fn(process.conv))
    _wait("original")
    ledger.store().task_patch("original", waiting_for=events.waits_for(events.CRON_DUE, "wake"))
    deliver = AsyncMock()
    pulse = OrchestratorLoop(deliver=deliver)
    asyncio.run(pulse._dispatch({"id": "wake"}, "Wake", "Time", 123, False))
    ledger.store().task_patch("original", state="done")
    process.pump()
    for _ in range(2):
        asyncio.run(pulse._supervise_events(124))
        process.pump()
    deliver.assert_awaited_once()
    assert not once.pending() and not events_in._GIVEN
    assert len(process.conv.inbox.rows()) == 1
    process.store.close()
