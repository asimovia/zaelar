"""A voice answer that has work to do first is covered by ONE line, chosen for what he asked (2026-11-21).

## What was seen

Measured on the operator's engine (2026-11-21, 18:11–18:22): answers of 2–5 s with peaks of 9–23 s, and silence the
whole time — three web searches in a row inside one answer, nothing said until all of them ended.

## What is pinned here

The manager asks the host for the line as its run starts (`Words.cover`, in parallel with the model) and SAYS it, by
voice and once per request, only where there is work: when a step calls a tool with no word of the answer before it —
before the tool runs. A turn with no tool has none, however late its first token (2026-11-21: «Vaya.» heard «Vale…»
and then nothing). The host's choice waits at most `cover_pick_ms`: late, nothing is said. Never on a typed question. And the lines owed by voice that the
state showed (ARRIVED) are settled by the model's answer that carried them: never said again in the next free moment.
"""
from __future__ import annotations

import asyncio
import time

from conversation.mouth import SayEnded, SayStarted
from conversation.ports import ARRIVED, Block, Done, TextDelta, ToolCall, ToolResult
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


def test_a_turn_with_no_tool_has_no_cover_however_late_its_first_token(store):
    async def late():
        await asyncio.sleep(0.01)
        h.clock.advance(10_000)                         # far past any threshold: the model is slow, and does no work
        await asyncio.sleep(0.05)
    h = _harness(store, [[late(), reply("w_answer")]])
    h.utter([(["w1"], 0)])
    h.settle()
    asyncio.run(asyncio.sleep(0.1))
    assert _texts(h) == ["w_answer"]


class _Arrived:
    def __init__(self, keys):
        self.keys = keys

    async def him(self, account, *, budget_tokens):
        from conversation.ports import Block
        return Block("HIM", "")

    async def ended(self, account, *, since_ms):
        return []

    async def state_blocks(self, account, *, budget_tokens):
        return [Block(ARRIVED, "w_frame\n" + "\n".join(f"«{k}»" for k in self.keys), "\n".join(self.keys))]

    async def recall(self, account, query, *, k, budget_ms=None, lexical_only=False, line_chars=160, score_with=""):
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


# ── an answer that only handed his words on: the cover is all he hears ─────────────────────────────────────────────
HANDED = ToolResult("ok", data={"task": "#3", "delivered": True, "done": "started", "says": "cover"})


def _handed(store, steps, receipt=HANDED) -> Harness:
    h = _harness(store, steps)
    h.tools.answers["task.start"] = receipt
    return h


def test_by_voice_the_cover_said_at_the_seam_is_the_whole_answer(store):
    """His «yes» to a task's question: the act only hands his words to that task, which reads them. The model's words
    about it («sent!») are never said: the cover already sounded and the run closes `handed`, one of our own silences.
    Disarm: drop the `r.handed` branch of `run._steps` → the model's line is said → red."""
    h = _handed(store, [[ToolCall("t1", "task.start", {"task": "#3"})], [reply("w_sent it")]])
    h.utter([(["w1"], 0)])
    h.settle()
    assert _texts(h) == ["w_cover"]
    ended = [p for k, label, p in h.tel.events if label == "ended"][-1]
    assert (ended["outcome"], ended["reason"]) == ("no_reply", "handed"), ended


def test_typed_the_cover_line_is_the_reply(store):
    h = _handed(store, [[ToolCall("t1", "task.start", {"task": "#3"})], [reply("w_sent it")]])
    h.typed("w1", 100, ep="d1")
    h.settle()
    assert _texts(h) == ["w_cover"] and ("w1", "task.start") in h.conv.words.asked
    assert [r["origin"] for r in _says(h) if r["text"] == "w_cover"] != ["cover"], "a reply, not a cover: it closes the turn"


def test_with_other_work_in_the_same_answer_the_models_reply_stands(store):
    h = _handed(store, [[ToolCall("t1", "task.start", {"task": "#3"})], [ToolCall("t2", "search", {"q": "w"})],
                        [reply("w_answer")]])
    h.utter([(["w1"], 0)])
    h.settle()
    assert _texts(h) == ["w_cover", "w_answer"]


def test_words_the_task_did_not_take_are_the_models_to_say(store):
    h = _handed(store, [[ToolCall("t1", "task.start", {"task": "#3"})], [reply("w_shall I?")]],
                receipt=ToolResult("failed", data={"task": "#3", "delivered": False, "question": "w_shall I?"}))
    h.typed("w1", 100, ep="d1")
    h.settle()
    assert _texts(h) == ["w_shall I?"]


def test_a_handed_typed_turn_always_has_its_acknowledgement(store):
    """The choice of the line came late (the host's first answer waits for its chooser): a turn that only handed his
    words on is never left with no reply — the line is asked again and the host's second answer, its picker's, is
    said. Disarm: `cover.handed` asks once → an empty reply → red."""
    words = _Words()
    h = _handed(store, [[ToolCall("t1", "task.start", {"task": "#3"})], [reply("w_sent it")]])
    h.conv.words = words
    calls = []

    def cover(near, hint=""):
        calls.append(hint)
        if len(calls) == 1:
            time.sleep(h.conv.cfg.cover_pick_ms / 1000 + 0.2)     # the first choice: past its bound
        return "w_cover"
    words.cover = cover
    h.typed("w1", 100, ep="d1")
    h.settle()
    assert _texts(h) == ["w_cover"] and len(calls) == 2, (_texts(h), calls)


def test_a_tool_the_host_declares_never_covered_before_it_runs_has_no_cover(store):
    """V2-950 P4: an answer to our own question is never covered ahead of what it decides («Got it…» before a «no»):
    the host declares the tool (`cover_never_before`), the cover is not said, and the reply says what it did."""
    import dataclasses
    h = _harness(store, [[ToolCall("t1", "search", {"q": "w"})], [reply("w_answer")]])
    h.conv.cfg = dataclasses.replace(h.conv.cfg, cover_never_before=("search",))
    h.utter([(["w1", "w2"], 0)])
    h.settle()
    assert _texts(h) == ["w_answer"], _texts(h)


def test_an_act_that_starts_what_he_hears_has_no_cover(store):
    """INI-042 H5 (live 2026-11-30, «Vale…» said as the music went on): an act that STARTS what he hears
    (`Tools.sounds`, read from the producer's declaration) is never covered — the sound is the answer. Any other
    act is covered as before. Disarm: drop the check in `cover.say` → «w_cover» is said before the music."""
    play = ToolCall("t1", "widget_action", {"widget": "musica", "action": "play"})
    h = _harness(store, [[play], [reply("w_answer")]])
    h.tools.sounds = lambda name, args: (name, args.get("action")) == ("widget_action", "play")
    h.utter([(["w1"], 0)])
    h.settle()
    assert "w_cover" not in _texts(h)
    h2 = _harness(store, [[ToolCall("t1", "widget_action", {"widget": "agenda", "action": "add"})],
                          [reply("w_answer")]])
    h2.tools.sounds = lambda name, args: args.get("action") == "play"
    h2.utter([(["w1"], 0)])
    h2.settle()
    assert _texts(h2)[0] == "w_cover"


def test_the_host_knows_which_acts_start_what_he_hears():
    from nucleo.conversation_host.acts import HostTools
    t = HostTools.__new__(HostTools)
    assert t.sounds("widget_action", {"widget": "musica", "action": "play"})
    assert t.sounds("widget_action", {"widget": "documento", "action": "read"})
    assert not t.sounds("widget_action", {"widget": "musica", "action": "pause"})
    assert not t.sounds("search", {"q": "w"})
