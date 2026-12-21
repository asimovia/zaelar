"""INI-103-T2: a request to the model returns data or an error; the pulse takes up only what was left pending.

- Each model request carries its transport timeout, ONE declared function of what it sends and what it may write
  (`guard.model_timeout_ms`). Past it the request is an ERROR like any other: the stand-in (`ports.RELAY`) takes the
  same step. Taking long is never a wait the pulse acts on: a run in course is never cut nor revived.
- Titular and stand-in both err: the turn is PENDING — its request open with why and since when on its row
  (`run.STALL`), ONE honest line owed (`pending`), his words left «not started» to the next run (`hold.UNSTARTED`);
  the pulse (`Conversation.revive`) tries it again once `liveness_ms` passed, and it goes on where it was.
- A run that acted and then erred is never closed by time: what went out is read from the book and said.
- The pulse's beat reaches every live conversation in its own thread (`flows._revive_turns`).
Disarm (seen red): no relay on the titular's error → the stand-in never answers; `guard.stream` ignoring its timeout →
the hung call never ends; the pulse not giving a pending turn back → it never runs again; the pulse cutting a run in
course → its call is abandoned; a timeout that does not grow with what is sent → the sized request is cut; an
acted run left pending like one that did nothing → what went out is not said.
"""
from __future__ import annotations

import asyncio
import dataclasses

from conversation import guard
from conversation.manager import hold, run as R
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
QUICK = {"model_base_ms": 20, "model_in_tokens_per_s": 10**9, "model_out_tokens": 1, "model_out_tokens_per_s": 10**6}


def test_the_timeout_is_sized_by_what_is_sent_and_what_may_be_written():
    from conversation.config import Config
    cfg = Config()
    small, big = guard.model_timeout_ms(cfg, 1_000), guard.model_timeout_ms(cfg, 50_000)
    assert big > small > guard.HEADROOM * cfg.model_base_ms
    longer = dataclasses.replace(cfg, model_out_tokens=4 * cfg.model_out_tokens)
    assert guard.model_timeout_ms(longer, 1_000) > small, "what it may write sizes it too"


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


def test_the_pulse_never_touches_a_run_in_course_however_long_it_takes(store):
    h = _h(store, Model(["hang"]))

    async def scenario(pumping):
        r = h.conv.current
        assert r is not None, "the titular's call is in flight"
        for _ in range(3):
            h.at(h.clock.mono + 10 * h.conv.cfg.liveness_ms)
            h.conv.revive()
            await asyncio.sleep(0)
        assert h.conv.current is r and r.interrupt is None and not pumping.done(), "the pulse waits for its answer"
        pumping.cancel()
        await asyncio.gather(pumping, return_exceptions=True)
    _in_flight(h, scenario)
    assert [who for who, _ in h.conv.model.calls] == ["titular"]


def test_both_models_erring_leave_the_turn_pending_and_the_pulse_runs_it_again(store):
    h = _h(store, Model(["err", "ok"], ["err"]))
    h.typed("w_send it", 1000)
    h.settle(2000)
    (req,) = _requests(h).values()
    assert req["state"] == "open", "a turn with nothing done is never closed"
    mark = req["data"][R.STALL]
    assert mark["tries"] == 1 and mark["since"] >= 1000 and mark["why"], mark
    assert [(k, r["text"]) for k, r in h.owed.rows.items()] == [(f"conv:pending:{req['id']}", "pending")], h.owed.rows
    assert _said(h) == [], "no «I lost that», no «say it again»"
    assert h.conv.pending and h.conv.unstarted, "its batch is kept, his words left not started"
    h.conv.revive(mark["since"] + h.conv.cfg.liveness_ms - 100)
    h.pump()
    assert h.conv.pending, "before its time the pulse leaves it"
    h.at(mark["since"] + h.conv.cfg.liveness_ms)
    h.conv.revive()
    h.settle(2000)
    assert _said(h) == ["w_answer_by_titular"], _said(h)
    assert [r["state"] for r in _requests(h).values()] == ["answered"]
    assert hold.UNSTARTED.split("{")[0] in h.conv.model.calls[-1][1], "the try reads his words as not started"
    assert any(lab == "revived" for k, lab, _p in h.tel.events if k == "conv_run")


def test_his_next_entry_runs_a_pending_turn_with_it(store):
    h = _h(store, Model(["err", "ok"], ["err"]))
    h.typed("w_send it", 1000)
    h.settle(2000)
    assert h.conv.pending
    h.typed("w_to Ana", h.clock.mono + 100)
    h.settle(2000)
    assert not h.conv.pending and _said(h) == ["w_answer_by_titular"]
    assert all(r["state"] == "answered" for r in _requests(h).values())


def test_a_run_that_acted_and_then_erred_says_what_went_out_never_a_close_by_time(store):
    h = Harness(store)
    h.model.default = lambda ids: [ToolCall("a1", "agenda_add", {"what": "w1"}),
                                   Failed("timeout: no whole answer", "provider")]
    h.typed("w_add it", 1000)
    h.settle(4000)
    assert [n for n, _a, eff in h.tools.calls if eff] == ["agenda_add"], "never redone"
    told = [o.text for o in h.mouth.orders] + [r["text"] for r in h.owed.rows.values()]
    assert any("agenda_add" in t for t in told), (told, h.owed.rows)
    assert not h.conv.pending and "conv_close/stalled" not in h.tel.labels()


def test_the_pulse_beat_revives_every_live_conversation_in_its_own_thread(monkeypatch):
    from nucleo.conversation_host import sessions
    from nucleo.pulse.flows import FlowsPulse

    revived = []

    class Conv:
        def revive(self):
            revived.append("conv")

    class Runtime:
        conv = Conv()

        def alive(self):
            return True

        def submit(self, fn):
            revived.append("submitted")
            return fn(self.conv)

    monkeypatch.setattr(sessions, "runtimes", lambda: [Runtime()])
    FlowsPulse._revive_turns()
    assert revived == ["submitted", "conv"], "the beat goes through the conversation's own thread"
