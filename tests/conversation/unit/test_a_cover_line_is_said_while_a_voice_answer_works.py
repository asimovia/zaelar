"""A voice answer that has work to do first is covered by ONE line, chosen for what he asked (2026-11-21).

## What was seen

Measured on the operator's engine (2026-11-21, 18:11–18:22): answers of 2–5 s with peaks of 9–23 s, and silence the
whole time — three web searches in a row inside one answer, nothing said until all of them ended.

## What is pinned here

The manager asks the host for the line as its run starts (`Words.cover`, in parallel with the model) and SAYS it, by
voice and once per run: when the model's first step calls a tool with no word of the answer before it — before the tool
runs —, or when the model's first event is late (`cover_after_ms`). The host's choice waits at most `cover_pick_ms`:
late, nothing is said. Never on a typed question, never after the answer went out. And the lines owed by voice that the
state showed (ARRIVED) are settled by the model's answer that carried them: never said again in the next free moment.
"""
from __future__ import annotations

import asyncio
import time

from conversation.mouth import SayEnded, SayStarted
from conversation.ports import ARRIVED, Block, Done, TextDelta, ToolCall
from conversation.types import MgrState
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness


class _Words:
    def __init__(self, line: str = "w_cover", delay_s: float = 0.0) -> None:
        self.asked: list[tuple[str, str]] = []
        self.line_, self.delay_s = line, delay_s

    def line(self, key, near=""):
        return {"mute_lines": "w_lost"}.get(key, "")

    def cover(self, near, hint=""):
        self.asked.append((near, hint))
        if self.delay_s and hint == "" and len(self.asked) > 1:
            time.sleep(self.delay_s)                # the choice at the moment of saying it is slow
        return self.line_


class _Any(dict):
    """Every input gets the same steps (the run's ids are the ear's)."""
    def __init__(self, steps):
        super().__init__()
        self.steps = steps

    def get(self, key, default=None):
        return self.steps


def _harness(store, steps, words=None, memory=None) -> Harness:
    h = Harness(store, grace=False)
    _patient(h)
    h.model.script = _Any(steps)
    h.conv.words = words or _Words()
    if memory is not None:
        h.conv.memory = memory
    return h


def _patient(h: Harness) -> None:
    """A clock whose sleep really waits for its time: the late first token is crossed only when time passes."""
    async def sleep_until(t):
        while h.clock.mono < t:
            await asyncio.sleep(0.001)
    h.clock.sleep_until = sleep_until


def _texts(h: Harness) -> list[str]:
    return [o.text for o in h.mouth.orders]


def _says(h: Harness) -> list[dict]:
    return [r for _k, r in h.conv.store.view(h.conv.account).recent("says", 20)]


def test_the_first_tool_of_a_voice_answer_is_covered_before_it_runs(store):
    h = _harness(store, [[ToolCall("t1", "search", {"q": "w"})], [reply("w_answer")]])
    seen = []
    h.tools.before = lambda name: seen.append(_texts(h))
    h.utter([(["w1", "w2"], 0)])
    h.settle()
    assert _texts(h) == ["w_cover", "w_answer"]
    assert seen == [["w_cover"]]                                 # said before the tool ran
    assert ("w1 w2", "search") in h.conv.words.asked              # his words, and the tool it covers
    assert [r["origin"] for r in _says(h) if r["text"] == "w_cover"] == ["cover"]
    assert [o.channels for o in h.mouth.orders][0] == frozenset({"voice"})


def test_one_cover_per_run_however_many_tools(store):
    h = _harness(store, [[ToolCall("t1", "search", {})], [ToolCall("t2", "market_data", {})], [reply("w_answer")]])
    h.utter([(["w1"], 0)])
    h.settle()
    assert _texts(h) == ["w_cover", "w_answer"]


def test_a_typed_question_has_no_cover(store):
    h = _harness(store, [[ToolCall("t1", "search", {})], [reply("w_answer")]])
    h.typed("w1", 100, ep="d1")
    h.settle()
    assert "w_cover" not in _texts(h) and not h.conv.words.asked


def test_a_late_first_token_is_covered(store):
    async def late():
        await asyncio.sleep(0.01)                       # the run's timer is armed…
        h.clock.advance(h.conv.cfg.cover_after_ms + 1)  # …and the model says nothing past it
        await asyncio.sleep(0.05)
    h = _harness(store, [[late(), reply("w_answer")]])
    _patient(h)
    h.utter([(["w1"], 0)])
    h.settle()
    assert _texts(h) == ["w_cover", "w_answer"] and h.conv.words.asked[-1] == ("w1", "")


def test_a_first_token_in_time_is_not_covered_however_long_the_rest_takes(store):
    async def slow():
        await asyncio.sleep(0.01)
        h.clock.advance(h.conv.cfg.cover_after_ms + 1)
        await asyncio.sleep(0.05)
    h = _harness(store, [[TextDelta("w"), slow(), reply("w_answer")]])
    h.utter([(["w1"], 0)])
    h.settle()
    assert _texts(h) == ["w_answer"]


def test_a_cover_chosen_late_is_never_said(store):
    words = _Words(delay_s=0.0)
    h = _harness(store, [[ToolCall("t1", "search", {})], [reply("w_answer")]], words=words)
    slow = words.cover

    def cover(near, hint=""):
        if hint:
            time.sleep(h.conv.cfg.cover_pick_ms / 1000 + 0.2)    # past its bound: nothing is said
        return slow(near, hint)
    words.cover = cover
    h.utter([(["w1"], 0)])
    h.settle()
    assert _texts(h) == ["w_answer"] and "cover_skipped" in str(h.tel.events)


def test_a_cover_never_goes_after_its_answer(store):
    async def late():
        await asyncio.sleep(0.01)
        h.clock.advance(h.conv.cfg.cover_after_ms + 1)
        await asyncio.sleep(0.02)                       # the timer fired: its choice is on its way…
    words = _Words(delay_s=0.15)                        # …and lands after the answer went out
    h = _harness(store, [[late(), reply("w_answer")]], words=words)
    h.live = False

    async def live_loop():                              # the body's loop goes on after the run: the choice lands
        await h.conv.pump()
        await asyncio.sleep(0.3)
    h.utter([(["w1"], 0)])
    asyncio.run(live_loop())
    assert _texts(h) == ["w_answer"] and len(words.asked) == 2


class _Arrived:
    def __init__(self, keys):
        self.keys = keys

    async def state_blocks(self, account, *, budget_tokens):
        return [Block(ARRIVED, "w_frame\n" + "\n".join(f"«{k}»" for k in self.keys), "\n".join(self.keys))]

    async def screen(self, account, endpoint):
        return Block("", "")

    async def recall(self, account, query, *, k):
        return []


def test_a_line_owed_in_the_state_is_said_by_the_answer_and_never_again(store):
    h = _harness(store, [[reply("w_answer with n1")]], memory=_Arrived(["n1"]))
    h.owed.add("n1", "w_done")
    h.live = False                                      # the run first, the free moment after
    h.utter([(["w1"], 0)])
    h.settle()
    for _ in range(3):
        h.pump()
    assert "ARRIVED\nw_frame" in h.model.calls[0].prompt.state
    assert h.owed.rows["n1"]["state"] == "spoken" and "w_done" not in _texts(h)


def test_the_hosts_own_line_carried_nothing(store):
    h = _harness(store, [[Done()]], memory=_Arrived(["n1"]))    # no order, twice: «I lost that», the host's line
    h.owed.add("n1", "w_done")
    h.utter([(["w1"], 0)])
    h.settle()
    for _ in range(3):
        h.pump()
    assert "w_done" in _texts(h)                       # still owed: the free moment says it, as it is


def test_the_end_of_a_cover_is_not_the_end_of_the_answer(store):
    h = _harness(store, [[ToolCall("t1", "search", {})], [reply("w_answer")]])
    h.mouth.ack = None                                  # the voice acknowledges by hand
    h.utter([(["w1"], 0)])
    h.settle()
    cover_id, answer_id = [o.say_id for o in h.mouth.orders]
    assert h.conv.state is MgrState.SPEAKING            # the answer is out, and sounding
    h.conv.ack(SayStarted(cover_id, h.clock.now_ms()))
    h.conv.ack(SayEnded(cover_id, "played", 7, h.clock.now_ms(), "d1"))
    assert h.conv.state is MgrState.SPEAKING            # the cover ended: the answer still is
    h.conv.ack(SayEnded(answer_id, "played", 8, h.clock.now_ms(), "d1"))
    assert h.conv.state is MgrState.IDLE
