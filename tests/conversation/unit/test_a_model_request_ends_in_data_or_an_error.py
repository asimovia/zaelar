"""INI-103-T2: a request to the model returns data or an error — sequential, almost deterministic.

- Each model request carries its transport timeout, ONE declared function of what it sends and what ITS channel may
  write, never past `model_timeout_max_ms` (`guard.model_timeout_ms`). Past it the request is an ERROR.
- On an error the stand-in (`ports.RELAY`) takes the SAME step once; if it errs too, he is told once that it could not
  be done (`op_failed`) and the turn ends. Nothing is pending, nothing is tried again later.
- The pulse acts only on a request technically hung — still in flight past its transport timeout and `liveness_ms`
  more (`Conversation.cut_hung`) — and resolves it as that request's error. A run in course inside its time is never
  touched.
- A run that acted and then erred says what went out, read from the book.
Disarm (seen red): no relay on the titular's error → the stand-in never answers; `guard.stream` ignoring its timeout →
the hung call never ends; the timeout taking the larger channel ceiling or no cap → the figures move; the turn left
open after both erred → it is never told; `cut_hung` never cutting → the hung request never ends; `cut_hung` cutting
inside its time → a run in course is cut; an acted run told as one that did nothing → what went out is not said.
"""
from __future__ import annotations

import asyncio
import dataclasses

import pytest

from conversation import guard
from conversation.ports import RELAY, Done, Failed, ToolCall
from conversation.testing.scripted_model import reply

from tests.conversation.unit.convkit import ACCT, Harness


class Model:
    """Each call takes the next behaviour of its model (`titular` or `relay`): `err`, `hang` or `ok`."""

    def __init__(self, titular: list[str], relay: list[str] | None = None) -> None:
        self.plan = {"titular": list(titular), "relay": list(relay or [])}
        self.calls: list[tuple[str, str]] = []

    async def stream(self, prompt, tools, *, run_id: str, model_id: str):
        who = "relay" if model_id == RELAY else "titular"
        self.calls.append((who, prompt.input))
        how = self.plan[who].pop(0) if self.plan[who] else "ok"
        if how == "err":
            yield Failed("boom", "provider")
            return
        if how == "hang":
            await asyncio.Event().wait()
        yield reply(f"w_answer_by_{who}")
        yield Done()


def _h(store, model: Model, **cfg) -> Harness:
    h = Harness(store, grace=False)
    h.conv.model = model
    if cfg:
        h.conv.cfg = dataclasses.replace(h.conv.cfg, **cfg)
    return h


def _requests(h: Harness) -> dict:
    return {k: r for k, r in h.store.snapshot(ACCT).scan("items") if r["kind"] == "request"}


def _said(h: Harness) -> list[str]:
    return [o.text for o in h.mouth.orders]


#: a transport timeout of a few tens of milliseconds, whatever the prompt: the hung call ends in real time
QUICK = {"model_base_ms": 20, "model_in_tokens_per_s": 10**9, "model_out_tokens_voice": 1, "model_out_tokens_text": 1, "model_out_tokens_per_s": 10**6}


def test_the_timeout_is_sized_by_what_is_sent_and_what_that_request_may_write_never_past_its_cap():
    from conversation.config import Config
    cfg = Config()
    voice, text = guard.model_timeout_ms(cfg, 20_000, "voice"), guard.model_timeout_ms(cfg, 20_000, "text")
    assert 20_000 <= voice <= 25_000 and text == cfg.model_timeout_max_ms == 30_000, (voice, text)   # its doc's figures
    assert guard.model_timeout_ms(cfg, 30_000, "voice") > voice, "what it sends sizes it"
    assert guard.model_timeout_ms(cfg, 1_000, "text") > guard.model_timeout_ms(cfg, 1_000, "voice"), "ITS channel"
    assert guard.model_timeout_ms(cfg, 10**6, "voice") == 30_000, "never past the cap"


def test_the_stand_in_answers_only_when_the_titular_errs(store):
    h = _h(store, Model(["err"]))
    h.typed("w_send it", 1000)
    h.settle(2000)
    assert [who for who, _ in h.conv.model.calls] == ["titular", "relay"]
    assert _said(h) == ["w_answer_by_relay"], _said(h)
    assert [r["state"] for r in _requests(h).values()] == ["answered"]


def _in_flight(h: Harness, scenario):
    h.live = False

    async def go():
        h.typed("w_send it", 1000)
        h.at(1000 + h.conv.cfg.collect_ms + 10)
        pumping = asyncio.ensure_future(h.conv.pump())
        for _ in range(20):
            await asyncio.sleep(0)
        await scenario(pumping)
    asyncio.run(go())


def test_a_request_past_its_transport_timeout_is_an_error_and_the_stand_in_answers(store):
    h = _h(store, Model(["hang"]), **QUICK)

    async def scenario(pumping):
        await asyncio.wait_for(pumping, 2)
        await h.conv.pump()
    _in_flight(h, scenario)
    assert [who for who, _ in h.conv.model.calls] == ["titular", "relay"], h.conv.model.calls
    assert _said(h) == ["w_answer_by_relay"], _said(h)
    assert [r["state"] for r in _requests(h).values()] == ["answered"]
    assert any(p.get("timed_out") for k, lab, p in h.tel.events if lab == "port_slow")


def test_the_pulse_cuts_only_a_request_hung_past_its_timeout_and_the_stand_in_takes_the_step(store):
    h = _h(store, Model(["hang"]))

    async def scenario(pumping):
        r = h.conv.current
        assert r is not None and r.model_until, "the titular's call is in flight, with its timeout"
        h.at(r.model_until + h.conv.cfg.liveness_ms - 1)
        h.conv.cut_hung()
        await asyncio.sleep(0)
        assert h.conv.current is r and r.interrupt is None and not pumping.done(), "inside its time: never touched"
        h.at(r.model_until + h.conv.cfg.liveness_ms)
        h.conv.cut_hung()
        await asyncio.wait_for(pumping, 2)
    _in_flight(h, scenario)
    assert [who for who, _ in h.conv.model.calls] == ["titular", "relay"], h.conv.model.calls
    assert _said(h) == ["w_answer_by_relay"] and [r["state"] for r in _requests(h).values()] == ["answered"]


def test_both_models_erring_tell_him_once_and_the_turn_ends_never_tried_again(store):
    from conversation.testing.fakes import FixedWords
    h = _h(store, Model(["err", "ok"], ["err"]))
    h.conv.words = FixedWords()
    h.typed("w_send it", 1000)
    h.settle(2000)
    (req,) = _requests(h)
    assert [r["state"] for r in _requests(h).values()] == ["recovered"], "the turn ends"
    assert [(k, r["text"]) for k, r in h.owed.rows.items()] == [(f"conv:failed:{req}", "failed:provider:boom")]
    assert len(_said(h)) == 1, "told once"
    h.at(h.clock.mono + 100 * h.conv.cfg.liveness_ms)
    h.conv.cut_hung()
    h.settle(2000)
    assert [who for who, _ in h.conv.model.calls] == ["titular", "relay"], "nothing is tried again later"


class Chatty:
    """A model that never gives an order: text instead, every time."""

    async def stream(self, prompt, tools, *, run_id: str, model_id: str):
        from conversation.ports import TextDelta
        yield TextDelta("w_text_instead")
        yield Done()


def test_a_failure_with_nothing_done_is_told_once_that_it_could_not_be_done(store):
    from conversation.testing.fakes import FixedWords
    h = _h(store, Model([]))
    h.conv.model, h.conv.words = Chatty(), FixedWords()
    h.typed("w_send it", 1000)
    h.settle(2000)
    assert [r["state"] for r in _requests(h).values()] == ["recovered"]
    (req,) = _requests(h)
    assert [(k, r["text"]) for k, r in h.owed.rows.items()] == [(f"conv:failed:{req}", "failed:no_order")], h.owed.rows
    assert _said(h) == ["failed:no_order"], "told once"
    from conversation.manager.failed import failed_line
    assert failed_line("no_order") == "op_failed" and failed_line("no_words") == "say_again"   # never «I lost that»


def test_a_run_that_acted_and_then_erred_says_what_went_out_never_a_close_by_time(store):
    h = Harness(store)
    h.model.default = lambda ids: [ToolCall("a1", "agenda_add", {"what": "w1"}),
                                   Failed("timeout: no whole answer", "provider")]
    h.typed("w_add it", 1000)
    h.settle(4000)
    assert [n for n, _a, eff in h.tools.calls if eff] == ["agenda_add"], "never redone"
    told = [o.text for o in h.mouth.orders] + [r["text"] for r in h.owed.rows.values()]
    assert any("agenda_add" in t for t in told), (told, h.owed.rows)
    assert "conv_close/stalled" not in h.tel.labels()


def test_the_pulse_beat_reaches_every_live_conversation_in_its_own_thread(monkeypatch):
    from nucleo.conversation_host import sessions
    from nucleo.pulse.flows import FlowsPulse

    seen = []

    class Conv:
        def cut_hung(self):
            seen.append("conv")

    class Runtime:
        conv = Conv()

        def alive(self):
            return True

        def submit(self, fn):
            seen.append("submitted")
            return fn(self.conv)

    monkeypatch.setattr(sessions, "runtimes", lambda: [Runtime()])
    FlowsPulse._cut_hung_requests()
    assert seen == ["submitted", "conv"], "the beat goes through the conversation's own thread"


@pytest.mark.parametrize("cfg", [{}, QUICK], ids=["pulse", "transport_timeout_shorter_than_the_tool"])
def test_a_slow_tool_the_model_already_asked_for_is_never_cut_by_the_pulse(store, cfg):
    """Review finding: a request's clocks run ONLY while the run waits on the provider. The model answers at once
    with a call; its tool is slow (longer than the transport timeout, too); the pulse beats far past the request's
    timeout meanwhile → nothing is cut, the tool runs once, the model tells it. Disarms (seen red): `run._armed`
    leaving `model_until` set while the event is handled → the pulse cancels the run mid-tool; `guard.stream` counting
    the tool's time → the request times out behind the tool."""
    h = _h(store, Model([]), **cfg)
    h.tools.delay_s = 0.2

    async def stream(prompt, tools, *, run_id, model_id):
        h.conv.model.calls.append(("titular", prompt.input))
        if len(h.conv.model.calls) == 1:
            yield ToolCall("c1", "agenda_add", {"widget": "w", "action": "a", "payload": {}})
            await asyncio.sleep(0.01)            # the provider's stream still comes after the call
        else:
            yield reply("w_done")
        yield Done()
    h.conv.model.stream = stream

    async def scenario(pumping):
        for _ in range(200):
            if h.tools.calls:
                break
            await asyncio.sleep(0.001)
        r = h.conv.current
        assert h.tools.calls and r is not None, "the tool is running"
        h.at(h.clock.now_ms() + 10 * h.conv.cfg.model_timeout_max_ms)
        h.conv.cut_hung()
        await asyncio.wait_for(pumping, 2)
    _in_flight(h, scenario)
    assert [c[0] for c in h.tools.calls] == ["agenda_add"], h.tools.calls
    assert not any(c == "relay" for c in [p.get("command") for k, lab, p in h.tel.events if lab == "command"])
    assert _said(h)[-1] == "w_done" and [r["state"] for r in _requests(h).values()] == ["answered"], _said(h)
