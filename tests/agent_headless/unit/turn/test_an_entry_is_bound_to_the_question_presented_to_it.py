"""An entry of his is bound to the question PRESENTED to it, by its ONSET — or to none (V2-979 step 2).

`circuit/asked_last` kept one process-global «last line». Now it keeps ONE append-only register of presentations:
each a row with its question, conversation, endpoint, `start` (its hand-off, the earliest it could reach him), `end`
(None while open) and `outcome` (whole · cut · unknown), written once some channel delivered it, closed once, never
deleted, never dropped while open. `bound(iv)` is a pure reading of that register at the entry's onset, with ONE
interval rule `[start, end)`: an onset inside any row → none; else the row that ended last at or before the onset must
be a question delivered whole.

Exact sequences, by an injected clock: two endpoints, two questions; he began before the question ended; a restart;
another line in between; a cut question; another conversation; a question for every screen; a line on another
endpoint. Q1 whole · Q2 handed over at t1 · onset t2 · its start acked t3 · its end t4 · the entry ACCEPTED at t5
with its onset t2 → none — by voice, on his screen, with no start (shown), and on the out-of-turn path; an onset
exactly at a row's start (none) and exactly at its end (bound); Q2 sounding · stop · entry · a late «cut» ack → none;
a stop that raises; a failure while its end is written; both out-of-turn channels fail → no row, one → a row; two
simultaneous paints of the same question; more than 64 rows with an old one open; an end of unknown outcome is not
whole. Each with its disarm (`tests` run by the PR's disarm script; recorded in the PR).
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




# ── the mouth and the out-of-turn door write the register ─────────────────────────────────────────────────────────
def _mouth(monkeypatch, clock, voice=None, on_wall=None):
    """The host's mouth on the test's clock, with what it writes elsewhere stubbed: only `asked_last` is real.
    `on_wall(event)`: what happens WHILE the mouth writes its line on the wall."""
    from nucleo.conversation_host import mouth, route, wall
    monkeypatch.setattr(mouth, "withdrawn", lambda order: False)
    monkeypatch.setattr(wall, "ours", lambda order, event, *a, **kw: on_wall and on_wall(event))
    monkeypatch.setattr(route, "ours", lambda *a, **kw: None)
    monkeypatch.setattr("voice.observer.emit", lambda *a, **kw: None)
    monkeypatch.setattr("voice.trace.adopt", lambda *a, **kw: None)

    class _C:
        @staticmethod
        def now_ms() -> int:
            return 1

    return mouth.WallMouth(_C(), voice=voice)


class _Voice:
    """A voice that takes the line and acks later, when the test says (`acks[say_id]`)."""

    def __init__(self, stop_raises: bool = False) -> None:
        self.acks, self.stop_raises = {}, stop_raises

    def speak(self, order, ack):
        self.acks[order.say_id] = ack
        return True

    def stop(self):
        if self.stop_raises:
            raise RuntimeError("the voice would not stop")


def _q(say_id: str, ask_id: str, endpoint: str = "holder", channels=("voice",)):
    from conversation.ports import SayOrder
    return SayOrder(say_id, "run1", "r_iv0", "Send both mails?", frozenset(channels), endpoint, asks=ask_id)


def _start(say_id: str):
    from conversation.mouth import SayStarted
    return SayStarted(say_id, 1)


def _end(say_id: str, outcome: str = "played", heard=None):
    from conversation.mouth import SayEnded
    return SayEnded(say_id, outcome, heard, 1, "holder")


def _hand_off(clock, monkeypatch, voice=None, on_wall=None, channels=("voice",)):
    """Q1 whole, then Q2 handed over at t1 = 1003."""
    import asyncio
    m = _mouth(monkeypatch, clock, voice=voice, on_wall=on_wall)
    _say(clock, "q1")                                     # Q1: 1000 → 1002, whole
    clock.t = 1003.0
    asyncio.run(m.say(_q("s2", "q2", channels=channels)))
    return m


def _accept_at_t5(clock, onset: float = 1004.0):
    clock.t = 1007.0                                      # t5: the entry is accepted late, with its onset t2
    asked_last.began(onset, iv="iv1", endpoint="holder")
    return asked_last.bound("iv1")


def test_an_entry_whose_onset_fell_after_the_hand_off_is_bound_to_nothing_by_voice(clock, monkeypatch):
    v = _Voice()
    _hand_off(clock, monkeypatch, voice=v)                # t1 = 1003; his onset t2 = 1004
    clock.t = 1005.0
    v.acks["s2"](_start("s2"))                            # t3
    clock.t = 1006.0
    v.acks["s2"](_end("s2"))                              # t4: whole
    assert _accept_at_t5(clock) is None, "an onset after Q2's hand-off bound Q1"
    asked_last.began(1006.5, iv="iv2", endpoint="holder")
    assert asked_last.bound("iv2")["ask_id"] == "q2", "after Q2 ended whole, the next entry answers Q2"


def test_an_entry_whose_onset_fell_while_our_question_was_shown_is_bound_to_nothing(clock, monkeypatch):
    def _wall(event):
        clock.t += 2.0                                    # showing it takes 1003 → 1005
    _hand_off(clock, monkeypatch, on_wall=_wall, channels=("text",))
    assert _accept_at_t5(clock) is None, "an onset while Q2 was being shown bound Q1"


def test_an_entry_whose_onset_fell_before_a_never_started_line_was_shown_is_bound_to_nothing(clock, monkeypatch):
    v = _Voice()
    _hand_off(clock, monkeypatch, voice=v)
    clock.t = 1006.0
    v.acks["s2"](_end("s2", "unknown", None))             # it never started: shown whole on his screen at t4
    assert _accept_at_t5(clock) is None, "an onset before Q2 was shown bound Q1"


def test_an_entry_whose_onset_fell_while_the_out_of_turn_door_painted_is_bound_to_nothing(clock, monkeypatch):
    from voice import proactive
    monkeypatch.setattr(proactive, "time", clock)
    _say(clock, "q1")
    clock.t = 1003.0

    def _emit(*a, **kw):
        clock.t = 1006.0                                  # painting it takes 1003 → 1006
    monkeypatch.setattr("voice.observer.emit", _emit)
    monkeypatch.setattr("nucleo.conversation_host.wall_notes.notice", lambda *a, **kw: None)
    proactive._paint("notify", "zaelar", "Send both mails?", key="ask:q2", task_id="")
    assert _accept_at_t5(clock) is None, "an onset while the door painted Q2 bound Q1"


def test_an_onset_exactly_at_a_start_binds_nothing_and_exactly_at_an_end_binds_it(clock):
    _say(clock, "q1")                                     # 1000 → 1002
    key = asked_last.deliver("q2", endpoint="holder", start=1003.0)
    asked_last.close(key, asked_last.WHOLE, end=1005.0)
    asked_last.began(1003.0, iv="at_start", endpoint="holder")
    asked_last.began(1005.0, iv="at_end", endpoint="holder")
    assert asked_last.bound("at_start") is None
    assert asked_last.bound("at_end")["ask_id"] == "q2"


def test_a_stop_then_an_entry_then_a_late_cut_binds_nothing(clock, monkeypatch):
    v = _Voice()
    m = _hand_off(clock, monkeypatch, voice=v)
    v.acks["s2"](_start("s2"))
    clock.t = 1004.0
    m.stop("holder", reason="barge")                      # Q2 stopped: its row ends cut
    clock.t = 1005.0
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    clock.t = 1006.0
    v.acks["s2"](_end("s2", "cut", 3))                    # the voice's own cut, late
    assert asked_last.bound("iv1") is None, "a stopped question let the entry after it bind Q1"


def test_a_stop_that_raises_still_ends_its_lines(clock, monkeypatch):
    v = _Voice(stop_raises=True)
    m = _hand_off(clock, monkeypatch, voice=v)
    v.acks["s2"](_start("s2"))
    with pytest.raises(RuntimeError):
        m.stop("holder", reason="barge")
    clock.t = 1005.0
    _say(clock, "q3")
    clock.t += 1
    asked_last.began(clock.t, iv="iv3", endpoint="holder")
    assert asked_last.bound("iv3") and asked_last.bound("iv3")["ask_id"] == "q3", "a line a failed stop left open"


def test_a_stop_never_ends_a_line_of_another_endpoint(clock, monkeypatch):
    import asyncio
    v = _Voice()
    m = _mouth(monkeypatch, clock, voice=v)
    asyncio.run(m.say(_q("s2", "q2", endpoint="laptop")))
    v.acks["s2"](_start("s2"))
    m.stop("phone", reason="barge")
    clock.t += 1
    v.acks["s2"](_end("s2"))                              # the laptop's line plays to its end
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="laptop")
    assert (asked_last.bound("iv1") or {}).get("ask_id") == "q2", "the phone's stop ended the laptop's line"


def test_a_failure_while_its_end_is_written_still_closes_it_never_whole(clock, monkeypatch):
    def _wall(event):
        if event == "ended":
            raise RuntimeError("the wall could not be written")
    v = _Voice()
    _hand_off(clock, monkeypatch, voice=v, on_wall=_wall)
    v.acks["s2"](_start("s2"))
    clock.t = 1005.0
    with pytest.raises(RuntimeError):
        v.acks["s2"](_end("s2"))
    clock.t = 1006.0
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, "a failed end left Q2 whole, or open for ever, or bound Q1"
    _say(clock, "q3")
    clock.t += 1
    asked_last.began(clock.t, iv="iv3", endpoint="holder")
    assert asked_last.bound("iv3")["ask_id"] == "q3", "a failed end left its row open"


@pytest.mark.parametrize("fails", ["both", "screen_only", "wall_only"])
def test_the_out_of_turn_door_writes_a_row_only_for_what_a_channel_took(clock, monkeypatch, fails):
    from voice import proactive
    monkeypatch.setattr(proactive, "time", clock)

    def _boom(*a, **kw):
        raise RuntimeError("down")
    monkeypatch.setattr("voice.observer.emit", _boom if fails in ("both", "screen_only") else lambda *a, **kw: None)
    monkeypatch.setattr("nucleo.conversation_host.wall_notes.notice",
                        _boom if fails in ("both", "wall_only") else lambda *a, **kw: None)
    _say(clock, "q1", endpoint="")
    clock.t += 1
    proactive._paint("notify", "zaelar", "Send both mails?", key="ask:q2", task_id="")
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="laptop")
    want = "q1" if fails == "both" else "q2"
    assert (asked_last.bound("iv1") or {}).get("ask_id") == want, f"{fails}: the register does not say what he saw"


def test_two_presentations_of_one_question_are_two_rows(clock):
    a = asked_last.deliver("q2", endpoint="", start=1000.0)
    b = asked_last.deliver("q2", endpoint="", start=1000.0)    # painted twice at once
    asked_last.close(a, asked_last.WHOLE, end=1001.0)
    asked_last.began(1002.0, iv="iv1", endpoint="laptop")
    assert a != b and asked_last.bound("iv1") is None, "closing one presentation closed the other"


def test_the_cap_never_drops_an_open_row(clock):
    asked_last.deliver("q-open", endpoint="holder", start=1000.0)   # still being delivered
    for n in range(70):
        _say(clock, f"q{n}")
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, "the size cap dropped a row still open"


@pytest.mark.parametrize("end", ["unknown", "cleared"])
def test_a_question_whose_end_is_unknown_is_not_presented_whole(clock, monkeypatch, end):
    v = _Voice()
    _hand_off(clock, monkeypatch, voice=v)
    v.acks["s2"](_start("s2"))
    clock.t = 1006.0
    v.acks["s2"](_end("s2", end, None))
    clock.t = 1007.0
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, f"a question that ended {end} was taken as presented whole"


def test_a_cover_is_never_a_presentation(clock, monkeypatch):
    import asyncio

    from conversation.ports import SayOrder
    v = _Voice()
    m = _mouth(monkeypatch, clock, voice=v)
    _say(clock, "q1")
    clock.t += 1
    asyncio.run(m.say(SayOrder("c1", "run1", "r_iv0", "One moment.", frozenset({"voice"}), "holder", origin="cover")))
    v.acks["c1"](_start("c1"))
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1")["ask_id"] == "q1", "a cover answered nothing yet displaced his question"


def test_a_voice_that_started_then_fell_back_to_the_screen_closes_the_same_row_never_whole(clock, monkeypatch):
    class _Fallback(_Voice):
        def speak(self, order, ack):
            ack(_start(order.say_id))                     # it began to sound, then the voice gave it up
            return False
    _hand_off(clock, monkeypatch, voice=_Fallback())
    rows = [r for r in asked_last._ROWS if r["ask_id"] == "q2"]
    assert len(rows) == 1 and rows[0]["outcome"] == asked_last.UNKNOWN, rows
    clock.t = 1007.0
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, "a line that may have sounded half was taken as shown whole"


@pytest.mark.parametrize("closes", ["whole", "cut", "unknown", "none"])
def test_the_same_onset_reads_the_same_before_and_after_its_attempt_closes(clock, closes):
    _say(clock, "q1")                                     # Q1 whole, 1000 → 1002
    key = asked_last.deliver("q2", endpoint="holder", start=1003.0)
    asked_last.began(1004.0, iv="iv1", endpoint="holder")
    before = asked_last.bound("iv1")
    asked_last.close(key, closes, end=1006.0)
    assert before is None and asked_last.bound("iv1") is None, f"an onset inside an attempt changed once it closed {closes}"


def test_a_safe_failure_presents_nothing_and_costs_only_a_yes_inside_it(clock, monkeypatch):
    """The accepted cost: Q2 failed before anything was shown — an onset DURING its attempt binds nothing (he is asked
    again), one AFTER it still answers Q1, as nothing displaced it."""
    def _wall(event):
        clock.t = 1005.0
        raise RuntimeError("the wall could not be written")
    with pytest.raises(RuntimeError):
        _hand_off(clock, monkeypatch, on_wall=_wall, channels=("text",))
    assert [r["outcome"] for r in asked_last._ROWS if r["ask_id"] == "q2"] == [asked_last.NONE]
    assert _accept_at_t5(clock) is None, "an onset during a failed attempt bound Q1"
    asked_last.began(1006.0, iv="iv2", endpoint="holder")
    assert (asked_last.bound("iv2") or {}).get("ask_id") == "q1", "an attempt that presented nothing displaced Q1"
    assert asked_last.last("q1"), "the old reader took an attempt that presented nothing for a line of ours"


@pytest.mark.parametrize("late", ["played", "cut"])
def test_a_late_or_repeated_ack_never_changes_the_first_end(clock, monkeypatch, late):
    v = _Voice()
    m = _hand_off(clock, monkeypatch, voice=v)
    v.acks["s2"](_start("s2"))
    clock.t = 1004.0
    m.stop("holder", reason="barge")                      # a stop asked for is no confirmed end: cut
    clock.t = 1005.0
    v.acks["s2"](_end("s2", late, 99))                    # the voice's end, late
    v.acks["s2"](_end("s2", late, 99))                    # and again
    assert [r["outcome"] for r in asked_last._ROWS if r["ask_id"] == "q2"] == [asked_last.CUT]
    asked_last.began(1006.0, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, f"a late «{late}» ack turned a stopped question into a whole one"


def test_a_restart_binds_no_entry_of_before_it(clock):
    _say(clock, "q1")
    clock.t += 1
    asked_last.began(clock.t, iv="iv1", endpoint="holder")
    asked_last.reset()                                    # what a restart knows: nothing
    _say(clock, "q2")
    assert asked_last.bound("iv1") is None, "an entry from before the restart was bound to a question after it"


def test_a_row_closes_once(clock):
    key = asked_last.deliver("q2", endpoint="holder", start=1000.0)
    asked_last.close(key, asked_last.UNKNOWN, end=1001.0)
    asked_last.close(key, asked_last.WHOLE, end=1002.0)   # a second end, whole: never
    asked_last.began(1003.0, iv="iv1", endpoint="holder")
    assert asked_last.bound("iv1") is None, "a second end turned an uncertain one into a whole one"
