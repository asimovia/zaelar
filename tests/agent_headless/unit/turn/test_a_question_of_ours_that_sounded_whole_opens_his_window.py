"""A question of ours that SOUNDED whole on his voice opens his window at its end (V2-979 step 6): if it talks to him,
it listens to him — the rule a delivery of the pulse already had (`attention.note_addressed_speech`, V2-655), now
also for a question the mouth says.

Measured on a real session: Q1 (an irreversible send) sounded whole and ended; Q2, another errand's question, began
0.23 s later; his voice rose 0.80 s after Q1's end, over Q2 — and «Venga, dale.» was thrown away as `not_addressed`.
Replayed through the host's mouth and the ear's guard: it now goes to the conversation. Nothing else moves: outside
the window it is still discarded; in `wakeword` mode a turn without his name is still ambient; a question cut,
unknown or only shown, a line on another screen and a line that asks nothing open nothing. Which question his yes
answers is not decided here (`asked_last.bound` abstains while Q2 sounds; step 7).
"""
from __future__ import annotations

import asyncio
import time

import pytest

from conversation.mouth import SayEnded, SayStarted
from conversation.ports import SayOrder
from nucleo.circuit import asked_last
from nucleo.conversation_host import guards, mouth
from voice import attention


@pytest.fixture
def room(monkeypatch):
    from nucleo.conversation_host import route, wall
    from voice import mic_input, voice_lock
    monkeypatch.setenv("ZAELAR_ATTENTION", "smart")
    monkeypatch.delenv("ZAELAR_ATTENTION_WINDOW", raising=False)
    monkeypatch.setattr(mouth, "withdrawn", lambda order: False)
    monkeypatch.setattr(wall, "ours", lambda *a, **kw: None)
    monkeypatch.setattr(route, "ours", lambda *a, **kw: None)
    monkeypatch.setattr("voice.observer.emit", lambda *a, **kw: None)
    monkeypatch.setattr("voice.trace.adopt", lambda *a, **kw: None)
    monkeypatch.setattr(mic_input, "blocks_turn", lambda text: False)
    monkeypatch.setattr(voice_lock, "admit_now", lambda **kw: (True, "none"))
    monkeypatch.setattr(guards, "_lines", [])
    attention.reset()
    asked_last.reset()
    yield
    attention.reset()
    asked_last.reset()


class _Voice:
    def __init__(self) -> None:
        self.acks = {}

    def speak(self, order, ack):
        self.acks[order.say_id] = ack
        return True

    def stop(self):
        pass


class _C:
    @staticmethod
    def now_ms() -> int:
        return 1


def _sound(m, v, say_id: str, ask_id: str, *, outcome: str = "played", endpoint: str = "holder",
           started: bool = True, late: float = 0.0, before_close=None) -> float:
    """One line of ours through the host's mouth and its voice, begun 10 s ago; its receipt says it ended `late` seconds
    before the callback runs. Returns that end (wall seconds): what the window is measured from."""
    asyncio.run(m.say(SayOrder(say_id, "run1", "r_iv0", "¿Se lo mando?", frozenset({"voice"}), endpoint, asks=ask_id)))
    for r in asked_last._ROWS:
        r["start"] -= 10.0
    if started:
        v.acks[say_id](SayStarted(say_id, 1))
    end = time.time() - late
    if before_close:
        before_close()
    v.acks[say_id](SayEnded(say_id, outcome, None, int(end * 1000), endpoint))
    return end


def _mouth():
    v = _Voice()
    return mouth.WallMouth(_C(), voice=v), v


def test_his_yes_over_the_next_question_08_s_after_ours_ended_goes_in(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1")                       # Q1, the send: sounded whole
    attention.note_bot_speech(True, now=end + 0.23)      # Q2 begins over it
    assert guards.judge("Venga, dale.", now=end + 0.80, rose=end + 0.80) is None, (
        "he answered our question 0.8 s after it ended and was thrown away as not addressed")


def test_outside_the_window_it_is_still_discarded(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1")
    assert guards.judge("Venga, dale.", now=end + 6.0, rose=end + 6.0) == "not_addressed"


def test_in_wakeword_mode_a_turn_without_his_name_is_still_ambient(room, monkeypatch):
    monkeypatch.setenv("ZAELAR_ATTENTION", "wakeword")
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1")
    assert guards.judge("Venga, dale.", now=end + 0.8, rose=end + 0.8) == "not_addressed"


@pytest.mark.parametrize("outcome", ["cut", "unknown"])
def test_a_question_that_did_not_sound_whole_opens_nothing(room, outcome):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1", outcome=outcome)
    assert guards.judge("Venga, dale.", now=end + 0.8, rose=end + 0.8) == "not_addressed"


def test_a_question_only_shown_on_his_screen_opens_nothing(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1", outcome="unknown", started=False)   # never sounded: shown whole on the wall
    assert asked_last.told_at("q1")                                    # … read, so told —
    assert guards.judge("Venga, dale.", now=end + 0.8, rose=end + 0.8) == "not_addressed"   # … but not on his voice


def test_a_question_on_another_screen_opens_nothing(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1", endpoint="laptop")
    assert guards.judge("Venga, dale.", now=end + 0.8, rose=end + 0.8) == "not_addressed"


def test_a_line_that_asks_nothing_opens_nothing(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "")
    assert guards.judge("Venga, dale.", now=end + 0.8, rose=end + 0.8) == "not_addressed"


def test_which_question_it_answers_is_not_decided_here(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1")
    asyncio.run(m.say(SayOrder("s2", "run1", "r_iv0", "¿Y a quién?", frozenset({"voice"}), "holder", asks="q2")))
    v.acks["s2"](SayStarted("s2", 1))                    # Q2 sounding when he began
    asked_last.began(end + 0.8, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, "a yes over Q2 was bound to a question: that is step 7's to decide"


def test_a_receipt_handed_on_late_measures_the_window_from_its_end_never_the_callback(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1", late=4.0)             # `t_ms` = t; the callback runs at t + 4
    assert attention.mode() == "smart"
    assert guards.judge("Venga, dale.", now=end + 6.0, rose=end + 6.0) == "not_addressed", (
        "the window was measured from the callback: 6 s after the question ended went in, past the 5 s ceiling")


def test_a_receipt_handed_on_late_still_opens_the_window_from_its_end(room):
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1", late=4.0)
    assert guards.judge("Venga, dale.", now=end + 4.0, rose=end + 4.0) is None


def test_a_row_expired_between_its_check_and_its_close_opens_nothing(room, monkeypatch):
    import types
    from nucleo.conversation_host import wall

    def writing_the_wall(order, event, *a, **kw):
        if event == "ended":                             # after its `pending` check, before its `close`: the
            mono = asked_last.time.monotonic             # monotonic clock runs past the row's 180 s backstop
            monkeypatch.setattr(asked_last, "time", types.SimpleNamespace(
                time=time.time, monotonic=lambda: mono() + asked_last._MAX_OPEN_S + 1))
    monkeypatch.setattr(wall, "ours", writing_the_wall)
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1")
    assert [r["outcome"] for r in asked_last._ROWS] == [asked_last.UNKNOWN], "an expired row was closed whole"
    assert not attention.window_open(now=end + 0.8), "an expired row opened the window"
    assert guards.judge("Venga, dale.", now=end + 0.8, rose=end + 0.8) == "not_addressed"


def test_a_close_that_fails_opens_nothing(room, monkeypatch):
    def broken(*a, **kw):
        raise OSError("the register could not be written")
    m, v = _mouth()
    end = _sound(m, v, "s1", "q1", before_close=lambda: monkeypatch.setattr(asked_last, "close", broken))
    assert guards.judge("Venga, dale.", now=end + 0.8, rose=end + 0.8) == "not_addressed"
