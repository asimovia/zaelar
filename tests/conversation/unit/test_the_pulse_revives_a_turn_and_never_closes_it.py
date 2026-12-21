"""INI-103-T2 (design v3): no clock decides without reading the state — the pulse revives, it never closes.

- The model's call has no deadline: the stand-in (`ports.RELAY`) takes the same step only when the titular ERRS.
- Both err: the turn is PENDING — its request open with why and since when on its row (`run.STALL`), ONE honest
  line owed (`pending`), his words left «not started» to the next run (`hold.UNSTARTED`); the pulse
  (`Conversation.revive`) gives it back once its silence is over, and it is answered then. Never «I lost that».
- A call that hangs is abandoned by the pulse after `liveness_ms` of SILENCE: its batch runs again on the other model,
  and the abandoned call is never read.
- The pulse's beat reaches every live conversation in its own thread (`flows._revive_turns`).
Disarm (seen red): no relay on the titular's error → the stand-in never answers; the pulse not giving a pending turn
back → it never runs again; the revival measuring the run's age instead of its silence → a run whose model keeps
talking past `liveness_ms` is cut.
"""
from __future__ import annotations

import asyncio

from conversation.manager import hold, run as R
from conversation.ports import RELAY, Done, Failed, TextDelta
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


def _h(store, model: Model) -> Harness:
    h = Harness(store, grace=False)
    h.conv.model = model
    return h


def _requests(h: Harness) -> dict:
    return {k: r for k, r in h.store.snapshot(ACCT).scan("items") if r["kind"] == "request"}


def _said(h: Harness) -> list[str]:
    return [o.text for o in h.mouth.orders]


def test_the_stand_in_answers_only_when_the_titular_errs(store):
    h = _h(store, Model(["err"]))
    h.typed("w_send it", 1000)
    h.settle(2000)
    assert [who for who, _ in h.conv.model.calls] == ["titular", "relay"]
    assert _said(h) == ["w_answer_by_relay"], _said(h)
    assert [r["state"] for r in _requests(h).values()] == ["answered"]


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
    assert h.conv.pending, "before its silence is over the pulse leaves it"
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


def test_a_call_that_hangs_is_revived_after_its_silence_and_the_stand_in_answers(store):
    h = _h(store, Model(["hang"]))
    h.live = False

    async def scenario():
        h.typed("w_send it", 1000)
        h.at(1000 + h.conv.cfg.collect_ms + 10)
        pumping = asyncio.ensure_future(h.conv.pump())
        for _ in range(20):
            await asyncio.sleep(0)
        assert h.conv.current is not None, "the titular's call is in flight"
        h.at(h.clock.mono + h.conv.cfg.liveness_ms // 2)
        h.conv.revive()
        assert h.conv.current.interrupt is None, "silence shorter than its threshold: left alone"
        h.at(h.clock.mono + h.conv.cfg.liveness_ms)
        h.conv.revive()
        await asyncio.wait_for(pumping, 2)
        await h.conv.pump()

    asyncio.run(scenario())
    assert [who for who, _ in h.conv.model.calls] == ["titular", "relay"], h.conv.model.calls
    assert _said(h) == ["w_answer_by_relay"], _said(h)
    assert [r["state"] for r in _requests(h).values()] == ["answered"]


class Talking:
    """A titular that keeps giving events, each a little under `liveness_ms` apart, for twice `liveness_ms` in all;
    between two events the pulse beats."""

    def __init__(self, h: Harness) -> None:
        self.h, self.calls = h, []

    async def stream(self, prompt, tools, *, run_id: str, model_id: str):
        self.calls.append(model_id)
        step = self.h.conv.cfg.liveness_ms * 4 // 5
        for _ in range(3):
            yield TextDelta("w_")
            self.h.at(self.h.clock.mono + step)
            self.h.conv.revive()                 # the pulse's beat, inside the call: silence < threshold, age > it
        yield reply("w_answer_by_titular")
        yield Done()


def test_a_call_that_keeps_giving_events_is_never_revived_whatever_its_age(store):
    h = _h(store, Model([]))
    h.conv.model = Talking(h)
    h.typed("w_send it", 1000)
    h.settle(2000)
    assert h.conv.model.calls and all(m != RELAY for m in h.conv.model.calls) and len(h.conv.model.calls) == 1
    assert _said(h) == ["w_answer_by_titular"], _said(h)
    assert not any(p.get("command") == "revive" for k, lab, p in h.tel.events if k == "conv_run")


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
