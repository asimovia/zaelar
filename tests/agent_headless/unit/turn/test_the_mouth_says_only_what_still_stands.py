"""The mouth says only what still stands: a line born of a question or of an entry is withdrawn once that question is
resolved or that entry answered, re-checked right before it sounds (V2-979 step 2).

Before, the line ledger's check (`notice_ask.moot`) ran when a line was claimed or drained, never again: a reminder
handed to the voice, then answered by his button, still sounded; a door line relaying a question its row had already
replaced sounded the old question; a reminder answered while it waited for quiet on the old voice path was said; «I lost that,
say it again» could sound after that entry was answered; «answer already given» was owed and painted hours later.

Now the host's mouth reads the line's identity — its `asks`, its notice's `ask:<ask_id>`, its ledger row — right
before it sounds or is shown (`mouth.withdrawn`), the same one check (`notice_ask.moot`) also withdraws a line about
an entry answered since (`entry_settled`), the old voice path re-reads its question after waiting for quiet
(`proactive._still_asks`) and its ledger closes it with that check, and «answer already given» is ephemeral.
Identity only, never words. A line with no identity is said as before.

Disarm: `withdrawn` always False → the replaced-question and button cases are red; drop `entry_settled` from `moot` →
the entry case is red; `_still_asks` always True → the old-path case is red; drop the ledger's check after the old
path's voice → its closing case is red; drop `ephemeral` → its case is red.
"""
from __future__ import annotations

import asyncio
import uuid

import pytest

from conversation.mouth import SayEnded
from conversation.ports import SayOrder
from nucleo.conversation_host import mouth


@pytest.fixture
def asks(monkeypatch):
    """The open questions, as the rows say: `open` holds their ids."""
    from nucleo.cli import worker_api_asks
    open_ = set()
    monkeypatch.setattr(worker_api_asks, "pending_asks", lambda: [{"ask_id": a, "corr_id": a} for a in sorted(open_)])
    return open_


@pytest.fixture
def wall(monkeypatch):
    """What reached him: lines on the wall (shown) and the acks of each line."""
    from nucleo.conversation_host import route, wall as wall_mod
    shown = []
    monkeypatch.setattr(wall_mod, "ours", lambda order, event, heard=None: shown.append(order.text))
    monkeypatch.setattr(route, "ours", lambda text, run="": None)
    monkeypatch.setattr("voice.observer.emit", lambda *a, **kw: None)

    class _C:
        @staticmethod
        def now_ms() -> int:
            return 1

    m = mouth.WallMouth(_C())
    acks = []
    m.ack = acks.append
    return m, shown, acks


def _order(text: str, *, asks: str = "", key: str | None = None) -> SayOrder:
    return SayOrder("s1", "run1", "r_iv1", text, frozenset({"text"}), "holder", notice_key=key, asks=asks)


def test_a_door_line_of_a_replaced_question_never_sounds(asks, wall):
    m, shown, acks = wall
    asks.add("q-new")                                    # the row asked again: a new question, a new id
    asyncio.run(m.say(_order("Send both mails?", asks="q-old")))
    assert shown == [], "the old question was said after its row replaced it"
    assert isinstance(acks[-1], SayEnded) and acks[-1].outcome == "cleared"


def test_a_door_line_of_a_question_still_open_is_said(asks, wall):
    m, shown, _acks = wall
    asks.add("q1")
    asyncio.run(m.say(_order("Send both mails?", asks="q1")))
    assert shown == ["Send both mails?"]


def test_a_line_with_no_identity_is_said_as_before(asks, wall):
    m, shown, _acks = wall
    asyncio.run(m.say(_order("Done.")))
    assert shown == ["Done."]


@pytest.fixture
def ledger(monkeypatch):
    from nucleo import runstate
    from nucleo.pulse import notice_claim, notices
    from voice import proactive
    monkeypatch.setattr(runstate, "stopped", lambda: False)
    monkeypatch.setattr(notices, "push", lambda row: 0)
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: True)
    spoken = []

    async def voice(title, text, **kw):
        spoken.append(text)
        return True
    monkeypatch.setattr(proactive, "notify", voice)
    return notices, spoken


def test_a_reminder_handed_to_the_voice_and_answered_by_his_button_never_sounds(asks, wall, ledger):
    notices, _spoken = ledger
    m, shown, acks = wall
    q = f"q-{uuid.uuid4().hex[:6]}"
    asks.add(q)
    key = f"ask:{q}:r1:100"
    r = asyncio.run(notices.notify("zaelar", "Still want me to send it?", key=key, detail={"ask_id": q},
                                   asks_=False, push_=False, ephemeral=True))
    assert r["state"] == "claimed", r                    # handed to the manager's voice
    asks.discard(q)                                      # …and he answered it by its button meanwhile
    asyncio.run(m.say(_order("Still want me to send it?", key=key)))
    assert shown == [], "the reminder sounded after its question was answered"
    assert acks[-1].outcome == "cleared" and notices.by_key(key)["state"] == "answered"


def test_a_reminder_withdrawn_on_the_old_voice_path_is_closed_answered_not_owed(asks, ledger, monkeypatch):
    notices, _spoken = ledger
    from nucleo.pulse import notice_claim
    from voice import proactive
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: False)   # the old voice path
    q = f"q-{uuid.uuid4().hex[:6]}"
    asks.add(q)

    async def answered_while_it_waited(title, text, **kw):
        asks.discard(q)                                  # his button, while the line waited for quiet…
        return False                                     # …so `_still_asks` kept it unsaid
    monkeypatch.setattr(proactive, "notify", answered_while_it_waited)
    r = asyncio.run(notices.notify("zaelar", "Still want me to send it?", key=f"ask:{q}:r1:100",
                                   detail={"ask_id": q}, asks_=False, push_=False))
    assert r["state"] == "answered", r                   # never owed, never painted on the next screen


def test_the_old_voice_path_rereads_its_question_after_waiting_for_quiet(asks, monkeypatch):
    from voice import proactive
    said = []

    async def quiet_comes_after_his_button(timeout=None):
        asks.discard("q1")                               # he answered by its button while the line waited
        return True

    async def say(spoken):
        said.append(spoken)
        return True
    monkeypatch.setattr(proactive, "_speaker", lambda text: None)
    monkeypatch.setattr(proactive, "_wait_for_quiet", quiet_comes_after_his_button)
    monkeypatch.setattr(proactive, "_say_bounded", say)
    monkeypatch.setattr(proactive, "_paint", lambda *a, **kw: None)
    monkeypatch.setattr(proactive, "_BOT_GRACE_SECS", 0.0)
    asks.add("q1")
    assert asyncio.run(proactive.notify("zaelar", "Still want me to send it?", key="ask:q1:r2:100")) is False
    assert said == [], "a question answered while the line waited for quiet was still said"
    assert asyncio.run(proactive.notify("zaelar", "Done.", key="task:t1:abc")) is True and said == ["Done."]


def test_i_lost_that_never_sounds_after_that_entry_was_answered(asks, wall, ledger):
    notices, _spoken = ledger
    m, shown, acks = wall
    from nucleo.conversation_host import turns
    iv = f"iv_{uuid.uuid4().hex[:6]}"
    key = f"{turns.FAILED_LINE}r_{iv}"
    assert asyncio.run(notices.notify("zaelar", "Sorry, I lost that.", key=key))["state"] == "claimed"
    turns._closed("answered", iv, "")                    # the entry was answered after all (a replayed run)
    asyncio.run(m.say(_order("Sorry, I lost that.", key=key)))
    assert shown == [] and notices.by_key(key)["state"] == "answered"
    turns._reset_for_tests()


def test_answer_already_given_is_worth_nothing_later(monkeypatch):
    from nucleo import dispatch
    from nucleo.cli import worker_api_answer
    from nucleo.pulse import notices
    got = {}

    async def notify(title, text, **kw):
        got.update(kw)
        return {}
    monkeypatch.setattr(notices, "notify", notify)
    monkeypatch.setattr(dispatch, "_LOOP", None)
    monkeypatch.setattr("i18n.langs.current_language", lambda: type("L", (), {"answer_already_given": "Done."})())

    async def run():
        worker_api_answer._refused("q1", worker_api_answer.ANSWERED)
        await asyncio.sleep(0)
    asyncio.run(run())
    assert got.get("ephemeral") is True, "«answer already given» is owed and painted long after his answer"
