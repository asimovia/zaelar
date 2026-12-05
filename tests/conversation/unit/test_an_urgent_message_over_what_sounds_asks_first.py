"""An urgent message from one of his people stops what sounds, is said, and asks whether he looks at it now (INI-042 H5
step 2, operator 2026-11-30).

Who may stop his music is never the incoming text alone — anyone can type «URGENT»: the triage's important AND urgent,
a ONE-TO-ONE chat, a person of his CONTACTS, and at most once in `interrupt_min` minutes per person (his card's
setting, 0 = nobody). Anything else waits behind what sounds like any line. When it is said over a pause it asks the
pack's yes/no («¿Lo miras ahora?», declared answers read by the one reader): yes — it stays stopped; no — it comes
back once the turn is over. Unanswered for `ASK_WAIT_S` after the line SOUNDED: back, the question closed unsaid. His
words after the question («who is it from?») stop that clock: what stopped comes back when the turn is over, never
over our reply. Nothing sounding: the line as always, no question.

Disarms (each turns this red): drop a fact from `may_interrupt` → a stranger, a group or a second urgent message stops
the music; resume on settle → the question has no time to be answered; drop `heard_him` → the clock resumes over our
reply; read «yes» as «no» → he looks and the music comes back; ask when nothing sounds → a question about nothing.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.conversation_host import look_now, owed

ALEX = {"platform": "whatsapp", "chatId": "w_alex@c", "importante": True, "urgencia": "alta"}


@pytest.fixture
def people(monkeypatch):
    from connectors.messaging import notify
    from widgets import chat_names
    monkeypatch.setattr(chat_names, "namer", lambda people=None: lambda p, c, f="": {
        "name": "w_alex", "contactId": "w_c1" if str(c).startswith("w_alex") else ""})
    return notify


def test_only_a_contact_in_a_one_to_one_chat_may_be_marked_to_stop_the_music(people):
    pol = {"interrupt_min": 30}
    assert people.may_interrupt(dict(ALEX), pol) == {"interrupts": "message", "from": "whatsapp:w_alex@c",
                                                     "every_s": 1800}
    assert people.may_interrupt({**ALEX, "chatId": "w_stranger@c"}, pol) is None      # not one of his people
    assert people.may_interrupt({**ALEX, "chatId": "w_alex_family@g", "isGroup": True}, pol) is None   # his group
    assert people.may_interrupt({**ALEX, "urgencia": "media"}, pol) is None           # the triage alone decides nothing
    assert people.may_interrupt(dict(ALEX), {"interrupt_min": 0}) is None             # he switched it off


def test_the_notice_of_such_a_message_is_marked_to_interrupt(people, monkeypatch):
    from nucleo.pulse import notices
    from widgets.messages import policy
    got = {}

    async def notify(title, text, **kw):
        got.update(kw)
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(policy, "policy_for", lambda db, p: {"notify": "all", "speak": True, "interrupt_min": 30})
    monkeypatch.setattr(people, "_last_announce", 0)
    asyncio.run(people.announce("WhatsApp", [dict(ALEX, id="w_m1", text="w_call me")]))
    assert got["detail"]["interrupts"] == "message" and got["detail"]["from"] == "whatsapp:w_alex@c"


# ── the question over the pause ──────────────────────────────────────────────────────────────────────────────────

class _Rows:
    def __init__(self):
        self.rows = []

    def claimed(self):
        return list(self.rows)


@pytest.fixture
def stage(monkeypatch):
    """A message line claimed for the voice, music playing, and the doors around the gate recorded."""
    from memory.api import notices as store
    from nucleo.pulse import notice_ask, notice_claim, notices
    rows = _Rows()
    rows.rows.append({"dedupe_key": "m1", "body": "w_alex writes, urgent.",
                      "detail": {"interrupts": "message", "from": "whatsapp:w_alex@c", "every_s": 1800}})
    monkeypatch.setattr(store, "claimed", rows.claimed)
    monkeypatch.setattr(notices, "_row", lambda r: r)
    monkeypatch.setattr(owed, "_answered", lambda r: False)
    monkeypatch.setattr(notice_claim, "spoken", lambda key: rows.rows.clear() or True)
    monkeypatch.setattr(notice_claim, "release", lambda key: rows.rows.clear() or True)
    playing = ["musica"]
    calls = []

    def engine(coro, wait):
        calls.append(coro.__name__)
        coro.close()
        if coro.__name__ == "suspend_all":
            got, playing[:] = list(playing), []
            return got
        return None
    monkeypatch.setattr(owed, "_on_engine", engine)
    monkeypatch.setattr(owed, "sounding", lambda: list(playing))
    closed = []
    monkeypatch.setattr(notice_ask, "open_resume_question", lambda q, key: ("w_ask1", "w_row1"))
    monkeypatch.setattr(notice_ask, "close_quietly", lambda a, u, **kw: closed.append(a))
    for d in (owed._handed, owed._held, owed._paused, look_now._asking, owed._carry, look_now._after_turn,
              owed._stopped_by):
        d.clear()
    yield calls, closed, playing, rows
    for d in (owed._handed, owed._held, owed._paused, look_now._asking, owed._carry, look_now._after_turn,
              owed._stopped_by):
        d.clear()


def test_it_pauses_says_the_line_and_asks_whether_he_looks_now(stage):
    calls, _closed, _playing, _r = stage
    line = owed.NoticesOwed().next("acct")
    assert calls == ["suspend_all"] and line.asks == "w_ask1"
    assert line.text.startswith("w_alex writes, urgent.") and line.text != "w_alex writes, urgent."   # + the question


def test_unanswered_after_it_sounded_what_stopped_comes_back(stage, monkeypatch):
    calls, closed, _p, _r = stage
    monkeypatch.setattr(look_now, "ASK_WAIT_S", 0.05)
    port = owed.NoticesOwed()
    port.next("acct")
    port.settle("m1")
    assert calls == ["suspend_all"]                       # not yet: its question waits for him
    look_now._asking["m1"]["timer"].join(1)
    assert calls == ["suspend_all", "resume"] and closed == ["w_ask1"]


def test_his_words_after_the_question_stop_the_clock_and_it_comes_back_after_the_turn(stage, monkeypatch):
    calls, _c, _p, _r = stage
    monkeypatch.setattr(look_now, "ASK_WAIT_S", 0.05)
    port = owed.NoticesOwed()
    port.next("acct")
    port.settle("m1")
    look_now.heard_him()                                      # «who is it from?» at second 15
    import time
    time.sleep(0.15)
    assert calls == ["suspend_all"]                       # nothing comes back over our reply
    port.next("acct")                                     # the turn is over: the manager is free again
    assert calls == ["suspend_all", "resume"]


@pytest.mark.parametrize("look,back", [(True, False), (False, True)])
def test_his_yes_keeps_it_stopped_and_his_no_brings_it_back_after_the_turn(stage, look, back):
    calls, _c, _p, _r = stage
    port = owed.NoticesOwed()
    port.next("acct")
    port.settle("m1")
    look_now.heard_him()
    look_now.look_answered("m1", look)
    port.next("acct")
    assert ("resume" in calls) is back


def test_with_nothing_sounding_the_message_is_said_as_always(stage):
    calls, _c, playing, _r = stage
    playing.clear()
    line = owed.NoticesOwed().next("acct")
    assert calls == [] and line.asks == "" and line.text == "w_alex writes, urgent."


def test_only_a_declared_answer_decides_the_look_now_question(monkeypatch):
    from nucleo.pulse import notice_ask
    seen = []
    monkeypatch.setattr(look_now, "look_answered", lambda key, look: seen.append((key, look)))
    monkeypatch.setattr(notice_ask, "close_quietly", lambda *a, **kw: None)
    entry = {"ask_id": "w_a", "question": "w_q", "options": ["w_yes", "w_no"], "retained": {"resumes": "m9"}}
    assert notice_ask.answered("w_r", entry, "w_who is it from")["unclear"] and seen == []
    notice_ask.answered("w_r", entry, "", choice=0)
    notice_ask.answered("w_r", entry, "", choice=1)
    assert seen == [("m9", True), ("m9", False)]


def test_a_person_stops_it_once_in_the_bound_and_only_when_it_really_paused(stage):
    calls, _c, playing, rows = stage
    port = owed.NoticesOwed()
    playing.clear()
    assert owed.NoticesOwed().next("acct").key == "m1"            # nothing sounding: said, the bound untouched
    assert owed._stopped_by == {}
    owed._handed.clear()
    playing.append("musica")
    assert port.next("acct").key == "m1" and calls == ["suspend_all"]   # music on: it stops it, the turn spent
    rows.rows[:] = [{"dedupe_key": "m2", "body": "w_alex again, urgent.",
                     "detail": {"interrupts": "message", "from": "whatsapp:w_alex@c", "every_s": 1800}}]
    playing.append("musica")
    assert port.next("acct") is None and calls == ["suspend_all"]       # a second one inside the bound: it waits
