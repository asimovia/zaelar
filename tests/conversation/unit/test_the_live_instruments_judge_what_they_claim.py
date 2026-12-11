"""The manager's live instruments judge what they claim (node 13.53, v3.1 B7) — deterministic, with a scripted model.

The live passes (13.51 the `complete` bench, 13.52 the sandbox) run by request on a disposable engine and real models.
What they COMPUTE is checked here: the bench reads the order's `complete`, counts a missing field against, and its gate
goes red on a model that always says «finished»; the sandbox boots with the switch on, every write held, the language,
and Rowan.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from conversation.ports import Command, Done, ToolCall
from tests.conversation.benchmarks import complete_bench as cb
from tests.conversation.e2e import sandbox


class _Reads:
    """A model whose order carries `complete` as scripted per item; `first_read` makes it ask a read first."""

    def __init__(self, answer, first_read=False):
        self.answer, self.first_read = answer, first_read

    async def stream(self, prompt, tools, *, run_id, model_id):
        if self.first_read and not prompt.steps:
            yield ToolCall("c1", "web_search", {"query": "w"})
            yield Done()
            return
        args = {"text": "w"}
        v = self.answer(prompt.input)
        if v is not None:
            args["complete"] = v
        yield Command("reply", args)
        yield Done()


def test_the_bench_reads_the_orders_field_and_a_missing_one_counts_against():
    assert asyncio.run(cb.read(_Reads(lambda i: False), "w", "es")) is False
    assert asyncio.run(cb.read(_Reads(lambda i: True), "w", "es")) is True
    assert asyncio.run(cb.read(_Reads(lambda i: None), "w", "es")) is None
    assert "LANGUAGE: the entry you answer decides" in cb.prompt("w", "es").prefix and "«w»" in cb.prompt("w", "es").input


def test_a_provider_that_never_answers_is_infra_never_a_silent_fail():
    from conversation.ports import Failed

    class _Down:
        async def stream(self, prompt, tools, *, run_id, model_id):
            assert tools == []                                           # no read offered: it measures the field
            yield Failed("HTTP 401", "provider")

    got = asyncio.run(cb.read(_Down(), "w", "es"))
    assert got.startswith("failed:")
    s = cb.score([{"lang": "es", "label": "incomplete", "complete": got}] * 10
                 + [{"lang": "es", "label": "complete", "complete": got}] * 100)
    assert s["infra"] and not s["pass"]


def _results(complete_for_incomplete, complete_for_complete) -> list[dict]:
    return ([{"lang": "es", "label": "incomplete", "complete": complete_for_incomplete} for _ in range(10)]
            + [{"lang": "es", "label": "complete", "complete": complete_for_complete} for _ in range(100)])


def test_the_benchs_gate_is_the_designs():
    assert cb.score(_results(False, True))["pass"]
    assert not cb.score(_results(True, True))["pass"]                   # always «finished»: the incomplete gate fails
    assert not cb.score(_results(False, None))["pass"]                   # no field: counts against
    mixed = _results(False, True)
    for r in mixed[:5]:
        r["complete"] = True                                             # 5 of 10 incomplete read right: under 6
    assert not cb.score(mixed)["pass"]


def test_the_bench_takes_its_items_from_the_frozen_corpus():
    it = cb.items("es", 10, 100)
    inc = [i for i in it if i["label"] == "incomplete"]
    assert len(inc) == 10 and len(it) == 110 and all(i["cut"] in ("marked", "unmarked") for i in inc)
    assert any(i["cut"] == "marked" for i in inc)


def test_the_sandbox_boots_with_the_switch_on_every_write_held_the_language_and_rowan(tmp_path):
    seen = {}

    class _Eng:
        base_url = "http://127.0.0.1:43999"

    def spawn(*, workspace, port, extra_env, boot_timeout):
        seen["env"] = extra_env
        return _Eng()

    class _Client:
        def __init__(self, port):
            seen["port"] = port

        def seed(self, lang):
            seen["lang"] = lang
            return ["Rowan"]

    eng, seeded = sandbox.boot("es", workspace=Path(tmp_path), port=43999, spawn=spawn, client=_Client)
    assert seen["env"] == {"ZAELAR_CONVERSATION": "1", "ZAELAR_LANGUAGE": "es",
                           "ZAELAR_CONVERSATION_SANDBOX": "1"}
    assert json.loads((Path(tmp_path) / "config" / "v2.json").read_text()) == {"privacy": {"obfuscate": False}}
    assert seen["port"] == 43999 and seen["lang"] == "es" and seeded == ["Rowan"]


def test_the_bench_takes_a_frozen_labelled_set_when_named():
    got = cb.from_set("es", "v2", 10, 100)
    assert len(got) == 110 and [x["label"] for x in got].count("incomplete") == 10
    v3 = cb.from_set("es", "v3", 10, 100)
    assert len(v3) == 110 and not any("{AGENT" in x["text"] for x in v3)        # the engine's own name filled in


def test_an_item_read_several_times_is_one_reading_by_majority(monkeypatch):
    answers = []

    async def read(model, text, lang):
        return answers.pop(0)
    monkeypatch.setattr(cb, "read", read)

    def one(*got):
        answers[:] = list(got)
        return asyncio.run(cb.read_n(None, "w1", "es", len(got)))
    assert one(True, False, True) is True and one(False, None, False) is False
    assert one(True, False, None) is None                                      # no majority: no reading
    assert one("failed:w9", "failed:w9", True) == "failed:w9"                  # most samples failed: INFRA
    assert one(False, "failed:w9", False) is False
