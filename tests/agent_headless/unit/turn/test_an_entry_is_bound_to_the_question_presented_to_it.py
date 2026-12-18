"""An entry of his is bound to the question PRESENTED to it, as of when it began — or to none (V2-979 step 2).

`circuit/asked_last` kept one process-global «last line»: no conversation, no device, and whether the question was
said whole was received and dropped. Now every line the mouth delivers is a presentation (its `ask_id`, conversation,
endpoint, whole or cut, when it started and ended), and when an entry of his is accepted the host binds it
(`began(at, iv=, endpoint=)` → `bound(iv)`) to the newest line addressed to that endpoint (or to every screen) that
ended whole before he began. Abstention is the normal answer: a cut line, a line still sounding at his onset, another
line in between, another conversation, a restart — no binding, never a guessed one.

Exact sequences: two endpoints asked two questions → each entry is bound to its own; he began before the question
ended → none; the process restarted → none; another line of ours after the question → none; the question cut → none;
another conversation → none; a question painted for every screen → bound from any endpoint.

Disarm: drop the endpoint filter in `_bind` → the two-endpoint case is red; drop the overlap check → the «began
before it ended» case is red; drop `_BOUND.clear()` from `reset` → the restart case is red; bind a cut line → the
cut case is red.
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
