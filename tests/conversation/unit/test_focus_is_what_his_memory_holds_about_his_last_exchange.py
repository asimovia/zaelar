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


def _run(h, said, t):
    h.typed(said, t)
    h.at(t + 1000).pump()


def test_it_keeps_no_topic_what_he_left_weighs_one_turn_and_goes(store):
    h = Harness(store, grace=False)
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
    h = Harness(store, grace=False)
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
    return SimpleNamespace(memory=memory, account="a", focus={}, cfg=Config(focus_ms=ms),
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
    assert lines == [] and not meta["early"] and meta["late"] and conv.focus == {}


def test_a_slow_read_is_cut_at_its_wait_and_the_turn_goes_without_it(monkeypatch):
    monkeypatch.setattr(focus, "exchange", lambda conv, now: [])
    conv = _conv(_Slow([("w_perro", _line(1, "w_tiene un perro", .8))]), ms=250)
    t0 = time.monotonic()

    async def close():
        return await focus.take(conv, focus.ask(conv, (_entry("w_perro"),), []))
    lines, meta = asyncio.run(close())
    assert time.monotonic() - t0 < 1.0 and lines == [] and meta["late"]


class _Takes(_Memory):
    """A whole read that takes 0.4 s."""
    async def recall(self, account, query, *, k, budget_ms=None, lexical_only=False, line_chars=160, score_with=""):
        await asyncio.sleep(.4)
        return await super().recall(account, query, k=k, lexical_only=lexical_only)


def test_it_has_the_other_reads_time_for_free_and_adds_at_most_its_own_wait(monkeypatch):
    monkeypatch.setattr(focus, "exchange", lambda conv, now: [])

    async def close(others_s):
        conv = _conv(_Takes([("perro", _line(1, "w_tiene un perro", .8))]), ms=250)
        asked = focus.ask(conv, (_entry("w_perro"),), [])
        await asyncio.sleep(others_s)                                   # the run's other reads
        t = time.monotonic()
        lines, meta = await focus.take(conv, asked)
        return lines, time.monotonic() - t
    lines, added = asyncio.run(close(.5))                               # slow reads: FOCUS done, nothing added
    assert [x["id"] for x in lines] == [1] and added < .05
    lines, added = asyncio.run(close(0))                                # fast reads: it adds at most `focus_ms`
    assert lines == [] and added < .35
