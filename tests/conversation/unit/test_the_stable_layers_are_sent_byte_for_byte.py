"""The prompt's stable layers are sent byte for byte, and a rewrite says why (prompt composer F2, node 13.188).

The provider's cache is a prefix match: what matches the call before from the first byte is served from it. The prompt
is read in layers, from what never changes to what changes every turn (`PromptParts.layers`): PREFIX · HIM ·
CONVERSATION · TAIL · INPUT, and every client builds from that one order. HIM — who he is — is kept in the manager's
store as it was sent (`composer/snapshot.py`) and rewritten only when what memory reads of him changed: `first` with no
row, `changed` when the read differs, nothing when it is the same; a read that failed — or raised — sends what was
kept, and never takes the run or the tail's blocks with it. What a stable layer says of time is a clock time: an
earlier session's turns read the same at any later moment. Each run says what its prompt held, once
(`conv_run/composed`): tokens per layer, estimated, and what the provider counted.
"""
from __future__ import annotations

import asyncio

from conversation.composer import blocks
from conversation.ports import Done
from conversation.testing.fakes import NoMemory
from conversation.testing.scripted_model import reply
from nucleo.conversation_host.model import messages
from tests.conversation.unit.convkit import Harness

HOUR = 3_600_000


class _Him(NoMemory):
    def __init__(self, text):
        self.text = text

    async def him(self, account, *, budget_tokens):
        return self.text


def _composed(h) -> list[dict]:
    return [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "composed"]


def test_two_runs_share_their_stable_layers_and_him_is_rewritten_only_when_it_changes(store):
    h = Harness(store, grace=False)
    h.conv.memory = _Him("location: w_city")
    # as the adapter does: what it measured comes before the orders
    h.model.default = lambda ids: [Done({"prompt_tokens": 100, "prompt_cache_hit_tokens": 90}), reply("w_ok")]
    h.typed("w1", 1000)
    h.at(2000).pump()
    h.typed("w2", 60_000)
    h.at(61_000).pump()
    first, second = (messages(c.prompt) for c in h.model.calls)
    assert [layer.name for layer in h.model.calls[1].prompt.layers()][:2] == ["PREFIX", "HIM"]
    assert first[:2] == second[:2] and first[1] == {"role": "system", "content": "HIM\nlocation: w_city"}
    assert first[-1] != second[-1]                                       # the input moved; the stable layers did not
    got = _composed(h)
    assert [g["rebuilt"] for g in got] == ["first", None]
    assert got[0]["calls"] == 1 and (got[0]["prompt_tokens"], got[0]["prompt_cache_hit_tokens"]) == (100, 90)
    assert got[0]["layers_est"]["HIM"] == len("HIM\nlocation: w_city") // 4

    h.conv.memory = _Him("location: w_other")                           # what he said moved: rewritten, once
    h.typed("w3", 120_000)
    h.at(121_000).pump()
    assert _composed(h)[-1]["rebuilt"] == "changed"
    assert messages(h.model.calls[-1].prompt)[1]["content"] == "HIM\nlocation: w_other"


def test_a_read_that_failed_sends_what_was_kept(store):
    h = Harness(store, grace=False)
    h.conv.memory = _Him("location: w_city")
    h.typed("w1", 1000)
    h.at(2000).pump()
    h.conv.memory = _Him(None)
    h.typed("w2", 60_000)
    h.at(61_000).pump()
    assert messages(h.model.calls[-1].prompt)[1]["content"] == "HIM\nlocation: w_city"
    assert _composed(h)[-1]["rebuilt"] is None


class _Broken(_Him):
    async def state_blocks(self, account, *, budget_tokens):
        from conversation.ports import Block
        return [Block("w_tail", "w_block")]

    async def him(self, account, *, budget_tokens):
        raise RuntimeError("w_locked")


def test_a_read_of_him_that_raises_takes_neither_the_run_nor_the_tail(store, monkeypatch):
    h = Harness(store, grace=False)
    h.conv.memory = _Him("location: w_city")
    h.typed("w1", 1000)
    h.at(2000).pump()
    h.conv.memory = _Broken(None)
    h.typed("w2", 60_000)
    h.at(61_000).pump()
    assert [o.text for o in h.mouth.orders][-1].startswith("ok ")        # answered, never «I lost that»
    sent = messages(h.model.calls[-1].prompt)
    assert sent[1]["content"] == "HIM\nlocation: w_city" and any("w_block" in m["content"] for m in sent)
    from nucleo.conversation_host import memory_read                      # the host's reader: None, never a raise
    monkeypatch.setattr(memory_read, "_him", lambda budget: (_ for _ in ()).throw(RuntimeError("w_locked")))
    assert asyncio.run(memory_read.MemoryRead().him("a", budget_tokens=500)) is None


def test_an_earlier_sessions_turns_read_the_same_at_any_later_moment():
    turns = [{"role": "user", "text": "w1", "at": 1000}, {"role": "user", "text": "w2", "at": 2 * HOUR}]
    one = blocks.cut_to_heard(turns, 12, 2 * HOUR + 1000, 30 * 60_000, 60)
    later = blocks.cut_to_heard(turns, 12, 9 * HOUR, 30 * 60_000, 60)
    assert one[0] == later[0] and one[0].text.startswith("[earlier session · Thu 1970-01-01 01:00] ")
