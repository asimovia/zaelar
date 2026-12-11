"""The pulse reminds him of the question a worker waits on — only the newest, only while an interface is open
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

from nucleo.pulse import ask_remind

NOW = 100_000.0
OLD = {"ask_id": "a-old", "task_id": "t-1", "question": "w_send it to Quinn?", "since": NOW - 900, "said": True}
NEW = {"ask_id": "a-new", "task_id": "t-2", "question": "w_archive the three mails?", "since": NOW - 100, "said": True}


TOLD = {"a-old": NOW - 900, "a-new": NOW - 100}


@pytest.fixture(autouse=True)
def fresh():
    ask_remind._rounds.clear()
    yield
    ask_remind._rounds.clear()


def _told(table):
    return lambda ask_id: table.get(ask_id, 0.0)


def test_never_when_his_value_is_zero():
    assert ask_remind.due([NEW], NOW, 0, True, _told(TOLD)) is None


def test_only_the_question_told_last_is_reminded():
    got = ask_remind.due([OLD, NEW], NOW, 90, True, _told(TOLD))
    assert got and got[0] is NEW and got[1] == 1, "the last told: C13's last told never goes back"
    ask_remind._rounds.clear()
    assert ask_remind.due([OLD, NEW], NOW, 90, True, _told({"a-old": NOW - 900}))[0] is OLD, "one never told is not reminded"
    assert ask_remind.due([OLD, NEW], NOW, 90, True, _told({})) is None, "a restart knows nothing told: nothing"


def test_rounds_count_from_when_it_was_told_not_asked():
    """Asked fifteen minutes ago during his absence, told on his return a few seconds ago: no reminder yet."""
    told = {"a-old": NOW - 5}
    assert ask_remind.due([OLD], NOW, 90, True, _told(told)) is None
    assert ask_remind.due([OLD], NOW + 85, 90, True, _told(told))[1] == 1


def test_rounds_double_and_a_new_tell_starts_them_over():
    told = {"a-new": NOW}
    seq = []
    for t in range(0, 800, 5):
        got = ask_remind.due([NEW], NOW + t, 90, True, _told(told))
        if got:
            seq.append(t)
            ask_remind._rounds["a-new"].update(k=got[1], at=NOW + t)     # what `beat` writes after its own tell
    assert seq == [90, 180, 360, 720], "90 s, then twice, then four times"
    told["a-new"] = NOW + 1000                                         # told anew (the relay, the digest, his screen)
    assert ask_remind.due([NEW], NOW + 1050, 90, True, _told(told)) is None
    assert ask_remind.due([NEW], NOW + 1090, 90, True, _told(told))[1] == 1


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
    monkeypatch.setattr(worker_api_asks, "open_asks", lambda: [OLD, NEW])
    monkeypatch.setattr(style_policy, "remind_after_s", lambda: 90.0)
    from nucleo.circuit import asked_last
    monkeypatch.setattr(asked_last, "told_at", _told(TOLD))
    screens_open = [[{"dev": "d1"}]]
    monkeypatch.setattr(screens, "open_screens", lambda: screens_open[0])
    say = lambda key, **kw: f"{key}: {kw['question']}"           # noqa: E731
    asyncio.run(ask_remind.beat(NOW, say))
    (text, kw), = sent
    assert text == "worker_ask_reminder: w_archive the three mails?" and kw["key"] == f"ask:a-new:r1:{int(NOW - 100)}"
    assert kw["detail"] == {"ask_id": "a-new"} and kw["asks_"] is False, "the same question: none new is opened"
    assert kw["push_"] is False and kw["ephemeral"] is True, "never pushed, never owed"
    screens_open[0] = []
    assert asyncio.run(ask_remind.beat(NOW + 500, say)) is None and len(sent) == 1, "closed: nothing"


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
