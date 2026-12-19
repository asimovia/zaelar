"""An entry of his is bound to the question PRESENTED to it, as of when it began — or to none (V2-979 step 2).

`circuit/asked_last` kept one process-global «last line»: no conversation, no device, and whether the question was
said whole was received and dropped. Now every line the mouth delivers is a presentation (its `ask_id`, conversation,
endpoint, whole or cut, when it started and ended), and when an entry of his is accepted the host binds it
(`began(at, iv=, endpoint=)` → `bound(iv)`) to the newest line addressed to that endpoint (or to every screen) that
ended whole before he began. Abstention is the normal answer: a cut line, a line still sounding at his onset, another
line in between, another conversation, a restart — no binding, never a guessed one.

Exact sequences: two endpoints asked two questions → each entry is bound to its own; he began before the question
ended → none; the process restarted → none; another line of ours after the question → none; the question cut → none;
another conversation → none; a question painted for every screen → bound from any endpoint; Q1 whole, then Q2 STARTS
sounding, he begins, then Q2 ends → none, before and after Q2's end (its active interval opens at its start, through
the mouth's own acks), while an entry on another endpoint still binds its own question; that interval closes at every
end (played, cut, cleared, unknown, the mouth stopped, the voice failing), so no stale line blocks a later binding;
an entry accepted WHILE the mouth writes Q2's end on the wall (or shows Q2 on his screen, or the out-of-turn door
paints it) is bound to nothing — Q2 is never neither sounding nor presented; a Q2 whose end is unknown (or cleared)
is no question presented whole: an entry after it is bound to nothing.

Disarm: drop the endpoint filter in `_bind` → the two-endpoint case is red; drop the overlap check → the «began
before it ended» case is red; drop `_BOUND.clear()` from `reset` → the restart case is red; bind a cut line → the
cut case is red; `asked_last.sounding` a no-op (no active interval) → the «Q2 started» case binds Q1, red; the interval closed before
the record → the «inside the wall» cases bind Q1, red; an unknown end counted whole → its case binds Q2, red.
"""
from __future__ import annotations

import pytest

from nucleo.circuit import asked_last


class _Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def time(self) -> float:
        return self.t

    def monotonic(self) -> float:
        return self.t - 900.0          # a monotonic clock with its own origin


@pytest.fixture
def clock(monkeypatch):
    c = _Clock()
    monkeypatch.setattr(asked_last, "time", c)
    monkeypatch.setattr(asked_last, "_conv", lambda: "acct-1")
    asked_last.reset()
    yield c
    asked_last.reset()


def _say(c: _Clock, ask_id: str, *, endpoint: str = "holder", lasts: float = 2.0, whole: bool = True) -> None:
    start = c.monotonic()
    c.t += lasts
    asked_last.ours(start, c.monotonic(), whole, ask_id, endpoint=endpoint)


def test_two_endpoints_asked_two_questions_and_neither_entry_crosses(clock):
    _say(clock, "q-phone", endpoint="phone")
    _say(clock, "q-laptop", endpoint="laptop")
    clock.t += 1
    asked_last.began(clock.t, iv="iv-phone", endpoint="phone")
    asked_last.began(clock.t, iv="iv-laptop", endpoint="laptop")
    assert asked_last.bound("iv-phone")["ask_id"] == "q-phone", "his entry on the phone answers the laptop's question"
    assert asked_last.bound("iv-laptop")["ask_id"] == "q-laptop"


def test_an_entry_that_began_before_the_question_ended_is_bound_to_nothing(clock):
    _say(clock, "q1")                                    # an earlier question, whole
    start = clock.monotonic()
    began = clock.t + 1.0                                # he began one second into the NEXT question
    clock.t += 3.0
    asked_last.ours(start, clock.monotonic(), True, "q2", endpoint="holder")
    asked_last.began(began, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, "a yes said over our next question was bound to the one before"


def test_after_a_restart_no_entry_is_bound(clock):
    _say(clock, "q1")
    asked_last.reset()                                   # what a new process knows: nothing
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None


def test_an_entry_bound_before_a_restart_is_not_bound_after_it(clock):
    _say(clock, "q1")
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1")["ask_id"] == "q1"
    asked_last.reset()
    assert asked_last.bound("iv1") is None, "a binding outlived the process that saw the question"


def test_another_line_in_between_leaves_the_entry_unbound(clock):
    _say(clock, "q1")
    _say(clock, "")                                      # any other line of ours after the question
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None


def test_a_question_cut_before_its_end_binds_nothing(clock):
    _say(clock, "q1", whole=False)
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None


def test_another_conversation_binds_nothing(clock, monkeypatch):
    _say(clock, "q1")
    monkeypatch.setattr(asked_last, "_conv", lambda: "acct-2")
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None


def test_a_question_shown_on_every_screen_is_bound_from_any_endpoint(clock):
    _say(clock, "q1", endpoint="", lasts=0.0)            # the out-of-turn door paints it on every screen
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="laptop")
    assert asked_last.bound("iv1")["ask_id"] == "q1"


def test_a_line_on_another_endpoint_neither_binds_nor_displaces(clock):
    _say(clock, "q1", endpoint="phone")
    _say(clock, "", endpoint="laptop")                   # said to the laptop, not to him on the phone
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="phone")
    assert asked_last.bound("iv1")["ask_id"] == "q1"


def _mouth(monkeypatch, clock, voice=None, on_wall=None):
    """The host's mouth, on the test's clock, with what it writes elsewhere stubbed: only `asked_last` is real.
    `on_wall(event)`: what happens WHILE the mouth writes its line on the wall (his entry, accepted right then)."""
    from nucleo.conversation_host import mouth, route, wall
    monkeypatch.setattr(mouth, "time", clock)
    monkeypatch.setattr(wall, "ours", lambda order, event, *a, **kw: on_wall and on_wall(event))
    monkeypatch.setattr(route, "ours", lambda *a, **kw: None)
    monkeypatch.setattr("voice.observer.emit", lambda *a, **kw: None)
    monkeypatch.setattr("voice.trace.adopt", lambda *a, **kw: None)

    class _C:
        @staticmethod
        def now_ms() -> int:
            return 1

    return mouth.WallMouth(_C(), voice=voice)


def _q(say_id: str, ask_id: str, endpoint: str = "holder"):
    from conversation.ports import SayOrder
    return SayOrder(say_id, "run1", "r_iv0", "Send both mails?", frozenset({"voice"}), endpoint, asks=ask_id)


def _ended(say_id: str, outcome: str = "played", heard=None, endpoint: str = "holder"):
    from conversation.mouth import SayEnded
    return SayEnded(say_id, outcome, heard, 1, endpoint)


def test_an_entry_begun_while_our_next_question_sounds_is_bound_to_nothing(clock, monkeypatch):
    from conversation.mouth import SayStarted
    m = _mouth(monkeypatch, clock)
    _say(clock, "q1")                                    # Q1, whole and ended
    clock.t += 1
    ack = m._sounded(_q("s2", "q2"))
    ack(SayStarted("s2", 1))                             # Q2 starts sounding
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")   # he begins over it
    assert asked_last.bound("iv1") is None, "a yes said over our next question was bound to the one before"
    clock.t += 2
    ack(_ended("s2"))                                    # Q2 ends whole
    assert asked_last.bound("iv1") is None, "the entry was bound once its overlapping line had ended"
    clock.t += 1
    asked_last.began(clock.t, iv="iv2", endpoint="holder")
    assert asked_last.bound("iv2")["ask_id"] == "q2", "after Q2 ended, the next entry answers Q2"


def test_a_line_sounding_on_another_endpoint_leaves_this_entry_bound(clock, monkeypatch):
    from conversation.mouth import SayStarted
    m = _mouth(monkeypatch, clock)
    _say(clock, "q-phone", endpoint="phone")
    clock.t += 1
    m._sounded(_q("s2", "q-laptop", "laptop"))(SayStarted("s2", 1))
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="phone")
    assert asked_last.bound("iv1")["ask_id"] == "q-phone", "a line on the laptop unbound his entry on the phone"


@pytest.mark.parametrize("end", ["played", "cut", "cleared", "unknown", "stop", "voice_fails"])
def test_its_active_interval_closes_at_every_end(clock, monkeypatch, end):
    from conversation.mouth import SayStarted
    import asyncio

    class _Voice:
        def speak(self, order, ack):
            ack(SayStarted(order.say_id, 1))
            if end == "voice_fails":
                raise RuntimeError("voice died")
            return True

        def stop(self):
            pass

    m = _mouth(monkeypatch, clock, voice=_Voice())
    order = _q("s1", "")                                 # a line that asks nothing
    if end == "voice_fails":
        with pytest.raises(RuntimeError):
            asyncio.run(m.say(order))
    else:
        ack = m._sounded(order)
        ack(SayStarted("s1", 1))
        clock.t += 1
        if end == "stop":
            m.stop("holder", reason="barge")
        else:
            ack(_ended("s1", end, None if end in ("played", "unknown") else 3))
    clock.t += 1
    _say(clock, "q3")                                    # a later question, whole
    clock.t += 1
    asked_last.began(clock.t, iv="iv3", endpoint="holder")
    assert asked_last.bound("iv3") and asked_last.bound("iv3")["ask_id"] == "q3", f"a line ended by {end} still blocks"


def _entry_now(clock, iv):
    return lambda event: asked_last.began(clock.t, iv=iv, endpoint="holder")


def test_an_entry_accepted_while_our_question_s_end_is_written_is_bound_to_nothing(clock, monkeypatch):
    from conversation.mouth import SayStarted
    m = _mouth(monkeypatch, clock, on_wall=lambda e: e == "ended" and _entry_now(clock, "iv1")(e))
    _say(clock, "q1")
    clock.t += 1
    ack = m._sounded(_q("s2", "q2"))
    ack(SayStarted("s2", 1))
    clock.t += 2
    ack(_ended("s2"))                                    # his entry is accepted inside the wall's write of Q2's end
    assert asked_last.bound("iv1") is None, "an entry in the gap between «sounding» and «presented» bound Q1"


def test_an_entry_accepted_while_our_question_is_shown_is_bound_to_nothing(clock, monkeypatch):
    import asyncio

    from conversation.ports import SayOrder
    from nucleo.conversation_host import mouth
    m = _mouth(monkeypatch, clock, on_wall=lambda e: e == "shown" and _entry_now(clock, "iv1")(e))
    monkeypatch.setattr(mouth, "withdrawn", lambda order: False)   # Q2 still stands
    _say(clock, "q1")
    clock.t += 1
    asyncio.run(m.say(SayOrder("s2", "run1", "r_iv0", "Send both mails?", frozenset({"text"}), "holder", asks="q2")))
    assert asked_last.bound("iv1") is None, "an entry while Q2 was being shown bound Q1"


def test_an_entry_accepted_while_the_out_of_turn_door_paints_a_question_is_bound_to_nothing(clock, monkeypatch):
    from voice import proactive
    monkeypatch.setattr("voice.observer.emit", lambda *a, **kw: asked_last.began(clock.t, iv="iv1", endpoint="laptop"))
    monkeypatch.setattr("nucleo.conversation_host.wall_notes.notice", lambda *a, **kw: None)
    _say(clock, "q1", endpoint="laptop")
    clock.t += 1
    proactive._paint("notify", "zaelar", "Send both mails?", key="ask:q2", task_id="")
    assert asked_last.bound("iv1") is None, "an entry while the door painted Q2 bound Q1"
    clock.t += 1
    asked_last.began(clock.t, iv="iv2", endpoint="laptop")
    assert asked_last.bound("iv2")["ask_id"] == "q2", "after it was painted, the next entry answers Q2"


@pytest.mark.parametrize("end", ["unknown", "cleared"])
def test_a_question_whose_end_is_unknown_is_not_presented_whole(clock, monkeypatch, end):
    from conversation.mouth import SayStarted
    m = _mouth(monkeypatch, clock)
    _say(clock, "q1")
    clock.t += 1
    ack = m._sounded(_q("s2", "q2"))
    ack(SayStarted("s2", 1))
    clock.t += 2
    ack(_ended("s2", end, None))                          # the voice failed: what sounded is not known
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, f"a question that ended {end} was taken as presented whole"


@pytest.mark.parametrize("door", ["mouth", "out_of_turn"])
def test_an_entry_accepted_while_the_question_is_recorded_is_bound_to_nothing(clock, monkeypatch, door):
    """Inside the record itself: Q2 leaves «sounding» and enters «presented» in ONE step (`ours` with its key)."""
    from conversation.mouth import SayStarted
    from voice import proactive
    m = _mouth(monkeypatch, clock)
    monkeypatch.setattr("nucleo.conversation_host.wall_notes.notice", lambda *a, **kw: None)
    _say(clock, "q1", endpoint="")
    clock.t += 1
    ack = m._sounded(_q("s2", "q2"))
    if door == "mouth":
        ack(SayStarted("s2", 1))
    clock.t += 2
    real, once = asked_last._wall, []

    def _wall(mono):                                     # his entry, accepted while Q2's record is being written
        if not once:
            once.append(1)
            asked_last.began(clock.t, iv="iv1", endpoint="holder")
        return real(mono)
    monkeypatch.setattr(asked_last, "_wall", _wall)
    if door == "mouth":
        ack(_ended("s2"))
    else:
        proactive._paint("notify", "zaelar", "Send both mails?", key="ask:q2", task_id="")
    assert once and asked_last.bound("iv1") is None, "an entry between «sounding» and «presented» bound Q1"


def test_an_entry_accepted_after_the_hand_off_and_before_its_start_reaches_us_is_bound_to_nothing(clock, monkeypatch):
    import asyncio

    from conversation.mouth import SayStarted
    from nucleo.conversation_host import mouth

    class _Voice:
        def speak(self, order, ack):
            clock.t += 1
            asked_last.began(clock.t, iv="iv1", endpoint="holder")   # he begins: its start is not yet acked
            ack(SayStarted(order.say_id, 1))
            clock.t += 1
            ack(_ended(order.say_id))
            return True

        def stop(self):
            pass

    m = _mouth(monkeypatch, clock, voice=_Voice())
    monkeypatch.setattr(mouth, "withdrawn", lambda order: False)
    _say(clock, "q1")
    clock.t += 1
    asyncio.run(m.say(_q("s2", "q2")))
    assert asked_last.bound("iv1") is None, "an entry between the hand-off and the voice's start bound Q1"
