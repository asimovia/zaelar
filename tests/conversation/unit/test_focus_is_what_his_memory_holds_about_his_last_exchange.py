"""FOCUS is what his memory holds about his last exchange (prompt composer F5, node 13.192).

The engine reads his own memory through its one door with the last exchange — his entry before, what he heard of our
line, his words now — and puts what passes the relevance floor last in the tail. It keeps no topic: what he left weighs
one turn and goes. Nothing over the floor is no block; nothing HIM or TIMELINE carries is said twice. While he speaks
only the lexical channel is read, one read per device; at his close the whole read is waited `focus_ms`, and past it the
early read stands in only when it was over the same words.
"""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

from conversation.config import Config
from conversation.manager import focus
from conversation.ports import Block, Done
from conversation.testing.fakes import NoMemory
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness


def _line(i, text, rel, lane="memory", who="", ts=1.0):
    return {"id": i, "text": text, "relevance": rel, "lane": lane, "who": who, "ts": ts,
            "line": f"- [w · {lane} · id {i}] {text}"}


class _Memory(NoMemory):
    """His memory: each line answers the queries that hold its word."""
    def __init__(self, lines, him=Block("HIM", "")):
        self.lines, self._him, self.asked = lines, him, []

    async def him(self, account, *, budget_tokens):
        return self._him

    async def recall(self, account, query, *, k, budget_ms=None, lexical_only=False, line_chars=160, score_with=""):
        self.asked.append((query, lexical_only))
        return [x for word, x in self.lines if word in query]


def _focus_of(h) -> list[str]:
    states = [p["state"] for k, lab, p in h.tel.events if k == "conv_run" and lab == "prompt"]
    tail = states[-1].split("FOCUS\n")
    return tail[1].splitlines() if len(tail) > 1 else []


def _on(h):
    """FOCUS travels off from the factory (`focus`): these tests turn it on."""
    was = h.conv.prefs
    h.conv.prefs = lambda key, default: True if key == "focus" else was(key, default)
    return h


def _run(h, said, t):
    h.typed(said, t)
    h.at(t + 1000).pump()


def test_it_keeps_no_topic_what_he_left_weighs_one_turn_and_goes(store):
    h = _on(Harness(store, grace=False))
    h.conv.memory = _Memory([("w_perros", _line(1, "w_tiene dos perros", .8)),
                             ("w_paris", _line(2, "w_estuvo en paris en mayo", .7))])
    h.model.default = lambda ids: [Done(), reply("w_ok")]
    _run(h, "w_perros", 1000)
    assert [x for x in _focus_of(h) if "perros" in x]
    _run(h, "w_paris", 60_000)
    assert [x for x in _focus_of(h) if "paris" in x]
    _run(h, "w_coches", 120_000)
    got = _focus_of(h)
    assert [x for x in got if "paris" in x] and not [x for x in got if "perros" in x]   # one turn back weighs; two: gone
    _run(h, "w_perros otra vez", 180_000)
    got = _focus_of(h)
    assert [x for x in got if "perros" in x] and not [x for x in got if "paris" in x]


def test_nothing_over_the_floor_is_no_block_and_what_the_prompt_carries_is_not_said_twice(store):
    h = _on(Harness(store, grace=False))
    today = time.time()
    h.conv.memory = _Memory([("w_q", _line(1, "w_loosely related", .2)),
                             ("w_q", _line(7, "w_pill HIM carries", .9)),
                             ("w_q", _line(8, "w_su perro se llama w_rufo", .9)),
                             ("w_q", _line(9, "w_said today", .9, lane="conversation", who="operator", ts=today)),
                             ("w_q", _line(10, "w_the one to bring", .9))],
                            him=Block("HIM", "known: w_su perro se llama w_rufo\nknown: w_pill HIM car", "7"))
    h.model.default = lambda ids: [Done(), reply("w_ok")]
    _run(h, "w_nothing", 1000)
    assert _focus_of(h) == []                                            # nothing of his: no block at all
    nothing = [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "composed"][-1]["focus"]
    assert nothing["lines"] == 0 and nothing["top"] == 0.0               # said even with no block
    _run(h, "w_q", 60_000)
    assert [x.split("] ")[1] for x in _focus_of(h)] == ["w_the one to bring"]
    composed = [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "composed"][-1]
    assert composed["focus"]["ids"] == [10] and composed["focus"]["top"] == .9 and composed["focus"]["under"] == 1


def _conv(memory, tentative=None, ms=250):
    return SimpleNamespace(memory=memory, account="a", focus={}, focus_late=None, cfg=Config(focus_ms=ms),
                           prefs=lambda key, default: True if key == "focus" else default,
                           clock=SimpleNamespace(mono_ms=lambda: int(time.monotonic() * 1000), now_ms=lambda: 0),
                           ear=SimpleNamespace(tentative=lambda ep: tentative))


def _entry(text, iv="iv1"):
    return SimpleNamespace(is_user=True, body=SimpleNamespace(text=text), refs=SimpleNamespace(intervention_id=iv),
                           endpoint="d1")


class _Slow(_Memory):
    """The whole read is slow; the lexical one is not."""
    async def recall(self, account, query, *, k, budget_ms=None, lexical_only=False, line_chars=160, score_with=""):
        if not lexical_only:
            await asyncio.sleep(2)
        return await super().recall(account, query, k=k, lexical_only=lexical_only)


def test_while_he_speaks_only_the_lexical_read_runs_and_stands_in_only_for_the_same_words(monkeypatch):
    monkeypatch.setattr(focus, "exchange", lambda conv, now: [])

    async def body(sealed):
        conv = _conv(_Slow([("perro", _line(1, "w_tiene un perro", .8))]), tentative=("iv1", "w_mi perro"))
        focus.early(conv, "d1")
        focus.early(conv, "d1")                                          # one read in flight per device
        await asyncio.sleep(0)
        return conv, await focus.take(conv, focus.ask(conv, (_entry(sealed),), []))
    conv, (lines, meta) = asyncio.run(body("w_mi perro"))
    assert conv.memory.asked[0] == ("w_mi perro", True) and len([a for a in conv.memory.asked if a[1]]) == 1
    assert [x["id"] for x in lines] == [1] and meta["early"] and meta["reused"] and conv.focus == {}
    conv, (lines, meta) = asyncio.run(body("w_mi perro se llama w_rufo"))     # other words at the close
    assert [x["id"] for x in lines] == [1] and not meta["early"] and not meta["reused"] and conv.focus == {}
    assert [a for a in conv.memory.asked if a[1]][-1][0] == "w_mi perro se llama w_rufo"   # the close's own read


class _Late(_Memory):
    """Nothing lexical; the whole read takes 0.3 s."""
    async def recall(self, account, query, *, k, budget_ms=None, lexical_only=False, line_chars=160, score_with=""):
        if lexical_only:
            return []
        await asyncio.sleep(.3)
        return await super().recall(account, query, k=k)


def test_a_slow_read_never_delays_the_turn_and_comes_in_the_next_one(monkeypatch):
    monkeypatch.setattr(focus, "exchange", lambda conv, now: [])

    async def two_turns():
        conv = _conv(_Late([("perro", _line(1, "w_tiene un perro", .8))]), ms=0)
        asked = focus.ask(conv, (_entry("w_mi perro"),), [])
        await asyncio.sleep(.01)                                        # the run's other reads, quick
        t = time.monotonic()
        first = await focus.take(conv, asked)
        added = time.monotonic() - t
        await asyncio.sleep(.35)                                        # he answers; the late read lands meanwhile
        asked = focus.ask(conv, (_entry("w_y otra cosa", "iv2"),), [])
        await asyncio.sleep(.01)
        return first, added, await focus.take(conv, asked)
    (lines, meta), added, (later, meta2) = asyncio.run(two_turns())
    assert lines == [] and meta["late"] and added < .02                   # not a millisecond past the other reads
    assert [x["id"] for x in later] == [1] and meta2["carried"]           # …and it comes in the next turn


def test_it_has_the_other_reads_time_for_free_and_adds_nothing_past_them(monkeypatch):
    monkeypatch.setattr(focus, "exchange", lambda conv, now: [])

    async def close(others_s):
        conv = _conv(_Late([("perro", _line(1, "w_tiene un perro", .8))]), ms=0)
        asked = focus.ask(conv, (_entry("w_perro"),), [])
        await asyncio.sleep(others_s)                                   # the run's other reads
        t = time.monotonic()
        lines, meta = await focus.take(conv, asked)
        return lines, time.monotonic() - t
    lines, added = asyncio.run(close(.4))                               # slow reads: FOCUS arrived in their time
    assert [x["id"] for x in lines] == [1] and added < .02
    lines, added = asyncio.run(close(0))                                # quick reads: nothing waits for it
    assert lines == [] and added < .02


def test_off_from_the_factory_it_reads_nothing_and_leaves_no_trace(store):
    h = Harness(store, grace=False)
    h.conv.memory = _Memory([("w_perros", _line(1, "w_tiene dos perros", .8))])
    h.model.default = lambda ids: [Done(), reply("w_ok")]
    _run(h, "w_perros", 1000)
    composed = [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "composed"][-1]
    assert h.conv.memory.asked == [] and _focus_of(h) == [] and "focus" not in composed
    focus.early(h.conv, "d1")
    assert h.conv.focus == {}


def test_whatever_fails_in_the_early_read_never_reaches_the_ear(store):
    h = _on(Harness(store, grace=False))
    h.conv.memory = _Memory([])

    def broken(endpoint):
        raise RuntimeError("w_broken")
    h.conv.ear.tentative = broken
    h.model.default = lambda ids: [Done(), reply("w_ok")]
    h.utter([(["w1"], 400), (["w2"], 0)])                               # an eager end between the two parts
    assert [lab for lab, _ in h.closes()] == ["answered"]
