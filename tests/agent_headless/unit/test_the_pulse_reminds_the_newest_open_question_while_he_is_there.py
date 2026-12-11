"""The pulse reminds him of the question a worker waits on — only the newest, only while an interface is open
(T-pulse-tells-him §5, operator 2026-12-11; node 4.848).

Measured on a cloud session: a worker asked, the line went out with no channel to take it, and the question sat
unanswered with nothing ever said again («the worker stopped»). Now `pulse/ask_remind` re-tells the SAME question
(`ask:<ask_id>:r<k>`, rounds doubling from his `remind_after_s`, 0 = never):
  · only the NEWEST open question he was already told — so the one he was told last never moves backwards (C13);
  · only while `voice/screens` lists an open interface — closed, nothing: no push, nothing owed;
  · a reminder painted is the same question told: his bare yes answers it (`mouth.ask_of` reads the round off);
  · it asks nothing new, and ends, resumes or judges nothing (T2f);
  · a typed line marks its surface present, whatever carried it.
Disarm: remind the oldest open question → the C13 case goes red; ignore presence → the closed case goes red.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.pulse import ask_remind

NOW = 100_000.0
OLD = {"ask_id": "a-old", "task_id": "t-1", "question": "w_send it to Quinn?", "since": NOW - 900, "said": True}
NEW = {"ask_id": "a-new", "task_id": "t-2", "question": "w_archive the three mails?", "since": NOW - 100, "said": True}


@pytest.mark.parametrize("waited,k", [(0, 0), (89, 0), (90, 1), (179, 1), (180, 2), (360, 3), (720, 4)])
def test_rounds_double_from_his_value(waited, k):
    assert ask_remind.round_of(waited, 90) == k


def test_never_when_his_value_is_zero():
    assert ask_remind.due([NEW], NOW, 0, True) is None


def test_only_the_newest_told_question_is_reminded():
    assert ask_remind.due([OLD, NEW], NOW, 90, True) == (NEW, 1), "the newest: C13's last told never goes back"
    untold = {**NEW, "said": False}
    assert ask_remind.due([OLD, untold], NOW, 90, True) == (OLD, 4), "one never told is the relay's, not a reminder"


def test_with_every_interface_closed_nothing():
    assert ask_remind.due([OLD, NEW], NOW, 90, False) is None


def test_a_reminder_is_the_same_question_told():
    from nucleo.conversation_host.mouth import ask_of
    assert ask_of("ask:a-new:r3") == "a-new" and ask_of("ask:a-new") == "a-new" and ask_of("task:t-1:x") == ""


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
    screens_open = [[{"dev": "d1"}]]
    monkeypatch.setattr(screens, "open_screens", lambda: screens_open[0])
    say = lambda key, **kw: f"{key}: {kw['question']}"           # noqa: E731
    asyncio.run(ask_remind.beat(NOW, say))
    (text, kw), = sent
    assert text == "worker_ask_reminder: w_archive the three mails?" and kw["key"] == "ask:a-new:r1"
    assert kw["detail"] == {"ask_id": "a-new"} and kw["asks_"] is False, "the same question: none new is opened"
    assert kw["push_"] is False and kw["ephemeral"] is True, "never pushed, never owed"
    screens_open[0] = []
    assert asyncio.run(ask_remind.beat(NOW + 500, say)) is None and len(sent) == 1, "closed: nothing"


def test_a_typed_line_marks_its_surface_present(monkeypatch):
    from nucleo.conversation_host import entry
    from voice import screens
    screens._reset_for_tests()
    monkeypatch.setattr(entry, "_conversation", lambda: None, raising=False)
    try:
        entry.typed("w_hello", "phone-1")
    except Exception:  # noqa: BLE001 — no conversation in a unit test: only its presence is read here
        pass
    assert any(s["dev"] == "phone-1" for s in screens.open_screens())
