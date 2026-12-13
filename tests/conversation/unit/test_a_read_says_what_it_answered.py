"""A read says what it answered, as an act's receipt does (V2-967 C4).

The `read` event carried only a read's arguments: what `read_widget` returned — the text the model then reasoned from —
was nowhere, and a wrong answer built on it had to be inferred from the code. Every read now leaves `answered`, on its
run: the first characters of what came back, its length and its hash. Varied: two reads of different tools and
answers, and a read that ran out of time (its answer is the timeout).
"""
from __future__ import annotations

import asyncio
import hashlib
import json

from conversation.gateway import dispatch
from conversation.ports import ToolCall, ToolResult, ToolSpec
from conversation.types import EffectClass
from tests.conversation.unit.gatekit import Kit


class _Answers:
    def __init__(self, answers: dict, slow: str = "") -> None:
        self.answers, self.slow = answers, slow

    async def call(self, name, args, *, effect_id, idempotency_key, deadline_mono_ms):
        if name == self.slow:
            await asyncio.sleep(1)
        return ToolResult("ok", data=self.answers.get(name))


def test_every_read_leaves_what_it_answered_on_its_run(store, clock, telemetry):
    k = Kit(store, clock, telemetry)
    k.gw.specs = lambda: {n: ToolSpec(n, schema={"properties": {"q": {}}}, effect_class=EffectClass.READ)
                          for n in ("w_card", "w_mem", "w_slow")}
    long = "w7 " * 300
    tools = _Answers({"w_card": {"text": "10:00 w5"}, "w_mem": {"text": long}}, slow="w_slow")
    ctx = k.ctx(k.utterance("iv1"))
    for name in ("w_card", "w_mem"):
        asyncio.run(dispatch.read(k.gw, tools, ToolCall("c", name, {"q": "w1"}), 10 ** 12, ctx=ctx))
    asyncio.run(dispatch.read(k.gw, tools, ToolCall("c", "w_slow", {"q": "w1"}), clock.mono_ms() + 5, ctx=ctx))
    said = [p for kind, lab, p in telemetry.events if kind == "conv_effect" and lab == "answered"]
    assert [p["tool"] for p in said] == ["w_card", "w_mem", "w_slow"]
    assert all(p["refs"]["run"] == "run1" for p in said)
    whole = json.dumps({"text": long}, ensure_ascii=False)
    assert said[0]["result"] == json.dumps({"text": "10:00 w5"}, ensure_ascii=False)
    assert said[1]["chars"] == len(whole) and len(said[1]["result"]) == 400
    assert said[1]["sha"] == hashlib.sha256(whole.encode()).hexdigest()[:16]
    assert said[2]["status"] == "failed" and "timeout" in said[2]["result"]
