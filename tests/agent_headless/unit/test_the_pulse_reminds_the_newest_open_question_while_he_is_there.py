"""The pulse reminds him of the question a worker waits on — only the newest, only on fresh input with an open interface
(T-pulse-tells-him §5, operator 2026-12-11; node 4.848).

Measured on a cloud session: a worker asked, the line went out with no channel to take it, and the question sat
unanswered with nothing ever said again («the worker stopped»). Now `pulse/ask_remind` re-tells the SAME question
(`ask:<ask_id>:r<k>`, rounds doubling from his `remind_after_s`, 0 = never):
  · only the open question told to him LAST — so the one he was told last never moves backwards (C13);
  · only while `voice/screens` lists an open interface — closed, nothing: no push, nothing owed;
  · a reminder painted is the same question told: his bare yes answers it (`mouth.ask_of` reads the round off);
  · it asks nothing new, and ends, resumes or judges nothing (T2f);
  · a typed line marks its surface present, whatever carried it.
Rounds count from when it was TOLD (`asked_last.told_at`), never from when it was asked: told on his return, it is not
reminded seconds later; told anew by anything else, they start over.
Disarm: remind the first told question → the C13 case goes red; ignore presence → the closed case goes red; count
from the ask → the told-on-return case goes red.
"""
from __future__ import annotations

import asyncio

import pytest

from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import door  # noqa: F401

from nucleo.pulse import ask_remind

NOW = 100_000.0
OLD = {"ask_id": "a-old", "task_id": "t-1", "question": "w_send it to Quinn?", "since": NOW - 900, "said": True}
NEW = {"ask_id": "a-new", "task_id": "t-2", "question": "w_archive the three mails?", "since": NOW - 100, "said": True}


TOLD = {"a-old": NOW - 900, "a-new": NOW - 100}


def _told(table):
    return lambda ask_id, *, since: table.get(ask_id, 0.0)


def test_never_when_his_value_is_zero():
    assert ask_remind.due([NEW], NOW, 0, True, _told(TOLD)) is None


def test_only_the_question_told_last_is_reminded():
    got = ask_remind.due([OLD, NEW], NOW, 90, True, _told(TOLD))
    assert got and got[0] is NEW and got[1] == 1, "the last told: C13's last told never goes back"
    assert ask_remind.due([OLD, NEW], NOW, 90, True, _told({"a-old": NOW - 900}))[0] is OLD, "one never told is not reminded"
    assert ask_remind.due([OLD, NEW], NOW, 90, True, _told({})) is None, "a restart knows nothing told: nothing"


def test_rounds_count_from_when_it_was_told_not_asked():
    """Asked fifteen minutes ago during his absence, told on his return a few seconds ago: no reminder yet."""
    told = {"a-old": NOW - 5}
    assert ask_remind.due([OLD], NOW, 90, True, _told(told)) is None
    assert ask_remind.due([OLD], NOW + 85, 90, True, _told(told))[1] == 1


def test_rounds_survive_restart_double_stop_at_three_and_can_be_muted():
    a = dict(NEW, told_at=NOW)
    for k, elapsed in enumerate((90, 270, 630), 1):
        assert ask_remind.due([a], NOW + elapsed - 1, 90, True, _told({})) is None
        assert ask_remind.due([a], NOW + elapsed, 90, True, _told({}))[1] == k
        a = dict(a, reminder={"round": k, "at": NOW + elapsed})
    assert ask_remind.due([a], NOW + 9000, 90, True, _told({})) is None
    assert ask_remind.due([dict(a, reminder={"enabled": False})], NOW + 9000, 90, True, _told({})) is None


def test_with_every_interface_closed_nothing():
    assert ask_remind.due([OLD, NEW], NOW, 90, False, _told(TOLD)) is None


def test_a_reminder_is_the_same_question_told():
    from nucleo.conversation_host.mouth import ask_of
    assert ask_of("ask:a-new:r3:99000") == "a-new" and ask_of("ask:a-new:back99000") == "a-new"
    assert ask_of("ask:a-new") == "a-new" and ask_of("task:t-1:x") == "" and ask_of("return:99000") == ""


def test_the_beat_retells_it_once_per_round_never_pushed_never_owed(monkeypatch):
    from nucleo import style_policy
    from nucleo.cli import worker_api_asks
    from nucleo.pulse import notices
    from voice import screens
    sent = []

    async def _notify(title, text, **kw):
        sent.append((text, kw))
        return {"state": "shown"}
    monkeypatch.setattr(notices, "notify", _notify)
    from nucleo.circuit import asker, ledger
    monkeypatch.setattr(ledger, "get", lambda uid: dict(state="waiting", waiting_for=ledger.USER_ANSWER, ask_id="a-new"))
    monkeypatch.setattr(asker, "artefact", lambda uid: dict(NEW, state="pending"))
    monkeypatch.setattr(asker, "keep", lambda *a, **k: True)
    monkeypatch.setattr(worker_api_asks, "open_asks", lambda: [OLD, NEW])
    monkeypatch.setattr(style_policy, "remind_after_s", lambda: 90.0)
    from nucleo.circuit import asked_last
    monkeypatch.setattr(asked_last, "told_at", _told(TOLD))
    screens_open = [[{"dev": "d1"}]]
    monkeypatch.setattr(screens, "open_screens", lambda: screens_open[0])
    say = lambda key, **kw: f"{key}: {kw['question']}"           # noqa: E731
    monkeypatch.setattr(screens, "last_input_ms", lambda: NOW * 1000)
    asyncio.run(ask_remind.beat(NOW, say, since=NOW - 1))
    (text, kw), = sent
    assert text == "worker_ask_reminder: w_archive the three mails?" and kw["key"] == f"ask:a-new:r1:{int(NOW - 100)}"
    assert kw["detail"] == dict(ask_id="a-new", task_id="t-2", reminder_gen=None, reminder_round=1) and kw["asks_"] is False, "the same question: none new is opened"
    assert kw["push_"] is False and kw["ephemeral"] is True, "never pushed, never owed"
    screens_open[0] = []
    assert asyncio.run(ask_remind.beat(NOW + 500, say, since=NOW - 1)) is None and len(sent) == 1, "closed: nothing"


def test_a_typed_line_marks_its_surface_present(monkeypatch):
    from nucleo.conversation_host import entry
    from voice import screens
    screens._reset_for_tests()
    monkeypatch.setattr(screens, "_back_listeners", [])   # no server digest thread outliving the test
    monkeypatch.setattr(entry, "_conversation", lambda: None, raising=False)
    try:
        entry.typed("w_hello", "phone-1")
    except Exception:  # noqa: BLE001 — no conversation in a unit test: only its presence is read here
        pass
    assert any(s["dev"] == "phone-1" for s in screens.open_screens())


@pytest.mark.parametrize("event", ["reading", "muted", "expired", "reserved", "replaced", "during", "dropped", "claimed", "shown"])
def test_a_reminder_belongs_to_the_live_wait_and_its_receipt(door, monkeypatch, event):
    from nucleo import style_policy
    from nucleo.circuit import answer_claim, asked_last, asker, ledger
    from nucleo.pulse import notices
    from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import _held
    from voice import screens
    uid = "b0-1"
    aid = _held(uid)
    monkeypatch.setattr(asked_last, "told_at", lambda ask_id, *, since: NOW - 100)
    monkeypatch.setattr(style_policy, "remind_after_s", lambda: 90)
    monkeypatch.setattr(screens, "open_screens", lambda: ["w_screen"])
    sent = []

    def replace():
        assert asker.ask(uid, {"ask_id": aid, "question": "Next?"}) == aid

    if event == "reading":
        from nucleo.cli import worker_api_asks
        def read(task_id):
            replace()
            return asker.artefact(task_id)
        monkeypatch.setattr(worker_api_asks, "_artefact", read)

    def say(key, **kw):
        if event == "muted":
            assert asker.keep(uid, {**asker.artefact(uid), "reminder": {"enabled": False}})
        elif event == "expired":
            ledger.store().task_patch(uid, deadline=1)
        elif event == "reserved":
            assert answer_claim.claim(uid, aid, channel="screen")[0]
        elif event == "replaced":
            replace()
        return kw["question"]

    async def notify(*a, **kw):
        if event == "reading":
            assert a[1] == "Next?"
        sent.append(kw)
        if event == "during":
            replace()
        return {"state": event if event in ("dropped", "claimed") else "shown"}
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(screens, "last_input_ms", lambda: NOW * 1000)
    asyncio.run(ask_remind.beat(NOW, say, since=NOW - 1))
    assert len(sent) == int(event in ("reading", "during", "dropped", "claimed", "shown"))
    assert asker.artefact(uid)["reminder"].get("round", 0) == int(event in ("reading", "shown"))


@pytest.mark.parametrize("muted", [True, False])
def test_a_deferred_reminder_counts_only_after_speech(door, monkeypatch, muted):
    from nucleo.circuit import asker
    from nucleo.pulse import notice_ask, notice_claim, notices
    from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import _held
    uid = "b0-1"
    aid = _held(uid)
    art = asker.artefact(uid)
    detail = dict(task_id=uid, ask_id=aid, reminder_gen=art["gen"], reminder_round=1)
    row = dict(id=1, state="claimed", detail=detail)
    monkeypatch.setattr(notices, "by_key", lambda key: row)
    monkeypatch.setattr(notices, "_set", lambda *a, **kw: None)
    monkeypatch.setattr(notices._store, "move", lambda *a, **k: True)
    if muted:
        assert asker.keep(uid, {**art, "reminder": {"enabled": False}})
    assert notice_ask.closed_answered(row) is muted
    if not muted:
        assert notice_claim.spoken("w_key")
        assert notice_claim.spoken("w_key")
    assert asker.artefact(uid)["reminder"].get("round", 0) == int(not muted)


@pytest.mark.parametrize("event", ["drop", "reuse", "release"])
def test_a_new_attempt_never_borrows_a_prior_notice(door, monkeypatch, event):
    from nucleo import runstate, style_policy
    from nucleo.circuit import asked_last, asker
    from nucleo.conversation_host.mouth import ask_of
    from nucleo.pulse import notice_claim, notices
    from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import _held
    from voice import proactive, screens
    uid = "b0-1"
    aid = _held(uid)
    monkeypatch.setattr(asked_last, "told_at", lambda ask_id, *, since: NOW - 100)
    monkeypatch.setattr(style_policy, "remind_after_s", lambda: 90)
    monkeypatch.setattr(screens, "open_screens", lambda: ["w_screen"])
    monkeypatch.setattr(runstate, "stopped", lambda: False)
    monkeypatch.setattr(notices, "someone_looking", lambda: True)
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: event == "release")
    sent = []

    async def speak(*a, **kw):
        sent.append(kw["key"])
        return len(sent) > 1 or event != "drop"
    monkeypatch.setattr(proactive, "notify", speak)
    def beat(at):
        monkeypatch.setattr(screens, "last_input_ms", lambda: at * 1000)
        return asyncio.run(ask_remind.beat(at, lambda key, **kw: kw["question"], since=at - 1))
    first = beat(NOW)
    if event == "reuse":
        assert first["state"] == "spoken"
        assert asker.ask(uid, {"ask_id": aid, "question": "Next?"}) == aid
    elif event == "release":
        assert first["state"] == "claimed"
        key = notices.get(first["id"])["dedupe_key"]
        notice_claim.release(key)
        monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: False)
        beat(NOW + 1)
        assert not sent
    else:
        assert first["state"] == "dropped"
        beat(NOW + 1)
        assert len(sent) == 1
    second = beat(NOW + 100)
    assert second["state"] == "spoken" and second["id"] != first["id"]
    assert ask_of(sent[-1]) == aid and asker.artefact(uid)["reminder"]["round"] == 1


@pytest.mark.parametrize("event", ["before", "overlap", "current", "restart"])
def test_a_reused_id_needs_its_own_presentation_clock(door, monkeypatch, event):
    import time
    from nucleo.circuit import asked_last, asker
    from nucleo.cli import worker_api_asks
    from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import _held

    monkeypatch.setattr(asked_last, "_ROWS", [])
    uid = "b0-1"
    aid = _held(uid)
    key = asked_last.deliver(aid)
    if event == "before":
        asked_last.close(key, asked_last.WHOLE, end=time.time())
    assert asker.ask(uid, {"ask_id": aid, "question": "Next?"}) == aid
    if event == "overlap":
        asked_last.close(key, asked_last.WHOLE, end=time.time())
    if event == "current":
        asked_last.close(asked_last.deliver(aid), asked_last.WHOLE, end=time.time())
    if event == "restart":
        asker.said(uid, aid)
        asked_last._ROWS.clear()
    a = worker_api_asks.open_ask(uid)
    got = ask_remind.due([a], time.time() + 100, 90, True, asked_last.told_at)
    assert bool(got) == (event in ("current", "restart"))


def test_a_stale_durable_clock_does_not_count_as_delivery():
    a = dict(NEW, created=NOW - 120, told_at=NOW - 150)
    assert ask_remind.due([a], NOW, 90, True, _told({})) is None


@pytest.mark.parametrize("enabled", [True, False])
def test_reasking_after_a_cut_preserves_mute_but_not_delivery(door, enabled):
    from nucleo.circuit import asker, waits
    from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import _held

    uid = "b0-1"
    old = _held(uid)
    art = dict(asker.artefact(uid), state=waits.APPROVED, answered_at=NOW - 10, told_at=NOW - 100,
               reminder=dict(enabled=enabled, round=3, at=NOW - 20))
    waits.again_if_cut(dict(task_id=uid, ask_id=old), art, NOW)
    new = asker.artefact(uid)
    assert new["ask_id"] != old and not new.get("told_at")
    assert new["reminder"] == dict(enabled=enabled, round=0)


@pytest.mark.parametrize("offset", [None, -200, -15, -1, 5])
def test_an_open_screen_cannot_trigger_a_reminder_without_eligible_input(monkeypatch, offset):
    from nucleo import style_policy
    from nucleo.circuit import asked_last
    from nucleo.cli import worker_api_asks
    from voice import screens
    monkeypatch.setattr(asked_last, "told_at", _told(TOLD))
    monkeypatch.setattr(worker_api_asks, "open_asks", lambda: [NEW])
    monkeypatch.setattr(style_policy, "remind_after_s", lambda: 90)
    monkeypatch.setattr(screens, "open_screens", lambda: ["visible"])
    monkeypatch.setattr(screens, "last_input_ms", lambda: None if offset is None else (NOW + offset) * 1000)
    asyncio.run(ask_remind.beat(NOW, lambda *a, **k: pytest.fail("idle pulse tried to compose a reminder"),
                                since=NOW - (20 if offset == -15 else 1)))


def test_resume_discards_pre_sleep_input(monkeypatch):
    from nucleo import idle_stop
    from nucleo.pulse.loop import OrchestratorLoop
    from voice import screens
    loop = OrchestratorLoop()
    loop._reminder_tick = NOW - 500
    monkeypatch.setattr(idle_stop, "note_tick", lambda *args: True)
    monkeypatch.setattr(screens, "last_input_ms", lambda: (NOW - 100) * 1000)
    monkeypatch.setattr(screens, "open_screens", lambda: pytest.fail("stale input reached a surface"))
    loop._note_resume(NOW, 123)
    assert asyncio.run(ask_remind.beat(NOW, None, since=loop._reminder_tick)) is None


def test_a_long_gap_discards_activity_even_without_automatic_sleep(monkeypatch):
    from nucleo import suspend
    from nucleo.pulse.loop import OrchestratorLoop
    monkeypatch.setenv("ZAELAR_IDLE_STOP_MIN", "0")
    monkeypatch.setitem(suspend._state, "clock", (NOW - 500, 122))
    loop = OrchestratorLoop(tick_s=1)
    loop._reminder_tick = NOW - 500
    loop._note_resume(NOW, 123)
    assert loop._reminder_tick == NOW
    loop._note_resume(NOW + 1, 124)
    assert loop._reminder_tick == NOW
