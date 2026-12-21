"""I9 + N1: every request ends exactly once, and replacing a run never replaces the request (node 13.9).

The provider closes the sentence at a pause and the person goes on while the model is already running: the run is
superseded at its checkpoint, the request stays OPEN, and the next run receives it — with the whole sentence, in one
entry — and answers it: one `conv_close/answered`, not two. Every way a request can end says so once (answered, a
deliberate silence, a stop); a provider that fails twice leaves its turn pending, never closed (INI-103-T2). Neither
the sweep nor the pulse ever closes a request nobody ran; a hung model is revived by the pulse after `liveness_ms` of
silence and its batch runs again on the stand-in.
"""
from __future__ import annotations

import asyncio

from conversation.config import Config
from conversation.ear import signals as S
from conversation.ports import Command, Done, Failed
from conversation.testing.scripted_model import reply
from conversation.types import ControlOp, ItemKind
from tests.conversation.unit.convkit import Harness
from tests.conversation.unit.inboxkit import control


def _continue(h: Harness, done: list) -> None:
    """While the model runs, the person goes on with the sentence the provider closed (once)."""
    if done:
        return
    done.append(True)
    t = h.clock.mono + 50
    ws = h.words(["w5", "w6"], t)
    h.hear(S.VadEdge("d1", "rise", t), S.WordSpan("d1", 99, 1, True, ws, (t, ws[-1][2])),
           S.VadEdge("d1", "fall", ws[-1][2] + 10), h.beats(ws[-1][2], ws[-1][2] + 300),
           S.EotHint("d1", "flux", "end", .9, ws[-1][2] + 300))


def test_a_superseded_run_leaves_the_requests_open_and_the_next_run_answers_both_once(store):
    h = Harness(store)
    done: list = []
    h.model.script["iv_000001"] = [[lambda: _continue(h, done), reply("w90"), Done()]]
    h.utter([(["w1", "w2", "w3"], 0)])
    h.settle()
    assert h.tel.labels("conv_run").count("conv_run/started") == 2
    gave_back = [lab for k, lab, p in h.tel.events if k == "conv_run" and (lab == "superseded" or
                                                                           lab == "held" and p.get("waits_for") != "grace")]
    assert len(gave_back) == 1                       # held at his voice's onset, or substituted at its close
    inputs = [c.prompt.input for c in h.model.calls]
    assert "«w1 w2 w3»" in inputs[0] and "«w5 w6»" not in inputs[0]
    assert inputs[1].count("[iv_000001") == 1 and "«w1 w2 w3»" in inputs[1] and "amends iv_000001] «w5 w6»" in inputs[1]
    assert [lab for lab, _ in h.closes()] == ["answered", "answered"]               # one close per request
    req = h.conv.book.snapshot().get("items", "r_iv_000001")
    assert req["state"] == "answered" and len(h.mouth.orders) == 1


def test_every_way_a_request_ends_says_so_once(store):
    h = Harness(store)
    stop = control(ControlOp.STOP, 0, "k1", endpoint="d1")
    quiet = [Command("no_reply", {"reason": "nothing_to_add"}), Done()]       # a typed line is asked once (13.103)
    failed = [Failed("timeout", "provider")]                                   # the titular, then its stand-in
    plan = [[reply("w1"), Done()], quiet, quiet,
            [lambda: h.conv.give(stop), reply("w3"), Done()], failed, failed]
    # a run on a recovery entry (no intervention of the person) just tells it; the plan is for his entries
    h.model.default = lambda ids: plan.pop(0) if ids and ids[0].startswith("iv") else [reply("w-told"), Done()]
    for n in range(1, 5):
        h.typed(f"w{n}", h.clock.mono + 1000, cid=f"c{n}")
        h.at(h.clock.mono + 1000)
        h.pump()
    assert [(lab, p.get("reason")) for lab, p in h.closes()] == [
        ("answered", None), ("silent", "nothing_to_add"), ("silent", "stopped")]
    assert len({p["refs"]["req"] for _lab, p in h.closes()}) == 3
    (req,) = h.conv.pending                                 # the provider failed twice: pending, never closed
    row = h.conv.store.view("acct-test").get("items", req)
    assert row["state"] == "open" and row["data"]["stall"]["why"] == "provider:timeout"
    assert list(h.owed.rows) == [f"conv:pending:{req}"]     # one line owed, and only one


def test_neither_the_sweep_nor_the_pulse_closes_a_request_nobody_ran(store):
    """The liveness close is gone (INI-103-T2): the clocks measure silence and revive, they never close."""
    h = Harness(store, config=Config(liveness_ms=5000))
    with h.conv.book.tx() as b:
        b.open(ItemKind.REQUEST, "r_orphan", data={"req": "r_orphan"})
    for t in (4999, 5000, 6000, 60_000):
        h.at(t)
        h.conv.sweep()
        h.conv.revive()
        h.pump()
    assert h.closes() == []
    assert h.conv.store.view("acct-test").get("items", "r_orphan")["state"] == "open"


def test_m7_a_request_is_opened_when_its_entry_is_accepted(store):
    """A sentence that never got a run is still a request: the clocks leave it open, and its run answers it once."""
    h = Harness(store, config=Config(liveness_ms=5000))
    h.live = False
    h.utter([(["w1"], 0)])
    req = h.conv.book.snapshot().get("items", "r_iv_000001")
    assert req is not None and req["state"] == "open" and h.model.calls == []
    h.at(h.clock.mono + 5000)
    h.conv.sweep()
    h.conv.revive()
    assert h.closes() == []
    h.live = True
    h.pump()
    assert [lab for lab, _ in h.closes()] == ["answered"]


def test_b3_a_hung_model_request_ends_at_its_transport_timeout_and_the_stand_in_answers(store):
    """A model request returns data or an error (INI-103-T2): one that hangs ends at its transport timeout
    (`guard.model_timeout_ms`) as an error, the stand-in takes the same step, and the request closes once."""
    class Hung:
        def __init__(self):
            self.calls: list = []

        async def stream(self, prompt, tools, *, run_id, model_id):
            self.calls.append(model_id)
            if len(self.calls) == 1:                            # the titular holds the stream and sends nothing
                await asyncio.Event().wait()
            yield reply("w-recovery")
            yield Done()

    h = Harness(store, config=Config(model_base_ms=50, model_in_tokens_per_s=10**9, model_out_tokens=1,
                                     model_out_tokens_per_s=10**6))
    h.conv.model = Hung()
    h.live = False
    h.utter([(["w1"], 0)])

    async def scenario():
        pumping = asyncio.ensure_future(h.conv.pump())
        for _ in range(20):
            await asyncio.sleep(0)
        assert h.conv.model.calls == [""]
        await asyncio.wait_for(pumping, 2)

    h.at(h.clock.mono + 6000)
    asyncio.run(scenario())
    assert h.conv.model.calls == ["", "relay"]                      # the stand-in once
    assert [lab for lab, _ in h.closes()] == ["answered"]
    assert [o.text for o in h.mouth.orders] == ["w-recovery"]


def test_b3_the_sweep_leaves_the_request_of_a_run_in_course_open(store):
    """The sweep no longer touches requests: a run in course past `liveness_ms` with its model talking answers."""
    h = Harness(store, config=Config(liveness_ms=5000))

    def late():
        h.at(h.clock.mono + 6000)
        h.conv.sweep()                                          # the sweep runs on its own timer, not inside pump

    h.model.script["iv_000001"] = [[late, reply("w9"), Done()]]
    h.utter([(["w1"], 0)])
    assert [lab for lab, _ in h.closes()] == ["answered"]
    assert [o.text for o in h.mouth.orders] == ["w9"]


def test_b6_a_tool_that_raises_leaves_its_turn_pending_with_one_line(store):
    """Nothing of the run went out (INI-103-T2): its batch is kept, unaccounted, for the next try; one line owed."""
    from conversation.inbox.accounting import audit
    from conversation.ports import ToolCall
    h = Harness(store)
    h.tools.raises["search"] = ValueError("adapter broke")
    h.model.default = lambda ids: ([ToolCall("c", "search", {"q": "w1"}), Done()] if ids[0].startswith("iv")
                                   else [reply("w-told"), Done()])
    h.utter([(["w1"], 0)])
    assert h.closes() == [] and list(h.conv.pending) == ["r_iv_000001"]
    rows = [r for _k, r in store.snapshot("acct-test").scan("inbox") if r["kind"] == "user.utterance"]
    assert [r["outcome"] for r in rows] == [None]                         # unaccounted: it runs again
    assert [o.notice_key for o in h.mouth.orders] == ["conv:pending:r_iv_000001"]
    h.tools.raises.clear()
    h.model.default = lambda ids: [reply("w-done"), Done()]
    h.at(h.clock.mono + h.conv.cfg.liveness_ms)
    h.conv.revive()                                                      # the pulse gives it back
    h.settle(2000)
    assert [lab for lab, _ in h.closes()] == ["answered"]
    assert audit(store.snapshot("acct-test"), h.clock.now_ms(), h.conv.cfg, drained=True) == []


def test_a_model_that_stays_down_still_tells_the_person_and_the_line_is_owed_not_retried(store):
    """The run fails with nothing out: its turn is pending (INI-103-T2) and the person is owed ONE line in the ledger of
    what is owed — worded by the host, said as it is by voice when the manager is free, never by the model that failed;
    nothing retries it before the pulse. A line that does not sound goes back to that ledger, for its other ways."""
    from tests.conversation.unit.convkit import Harness

    def boom():
        raise RuntimeError("model down")

    h = Harness(store)
    h.model.default = lambda ids: [boom]
    h.utter([(["w1"], 0)])
    for t in range(h.clock.mono + 500, h.clock.mono + 5_000, 500):
        h.at(t).pump()
    assert h.closes() == [] and len(h.model.calls) == 1 and list(h.conv.pending) == ["r_iv_000001"]
    assert [o.notice_key for o in h.mouth.orders] == ["conv:pending:r_iv_000001"]
    h2 = Harness(store.__class__()) if hasattr(store, "acquire") and store.__class__.__name__ == "MemoryStore" else None
    if h2 is not None:                                          # no device can speak: back to its ledger
        h2.conv.devices.clear()
        h2.model.default = lambda ids: [boom]
        h2.utter([(["w1"], 0)])
        assert not h2.mouth.orders and h2.owed.rows["conv:pending:r_iv_000001"]["state"] == "owed"


def test_minor1_keep_time_sweeps_on_its_own_timer_and_a_hung_run_cannot_stop_it(store):
    """`keep_time` is the sweep beside the loop: a run it started that hangs does not stop it, and the sweep never closes
    its request — reviving it is the pulse's (INI-103-T2). The fake clock's sleep yields, so it never starves the loop."""
    import asyncio as aio
    from tests.conversation.unit.convkit import Harness
    h = Harness(store)
    h.live = False
    h.model.script["iv_000001"] = [[aio.sleep(10 ** 6), reply("w9"), Done()]]     # a provider that never answers
    h.utter([(["w1"], 0)])                                    # accepted, never pumped: keep_time starts its run

    async def tick_for_a_while():
        task = aio.ensure_future(h.conv.keep_time(every_ms=1000))
        for _ in range(200):
            await aio.sleep(0)
        task.cancel()
        try:
            await task
        except aio.CancelledError:
            return h.clock.mono
        return h.clock.mono

    assert aio.run(tick_for_a_while()) >= 40_000
    assert h.closes() == [] and h.model.calls


def test_keep_time_pumps_what_became_ready_with_nobody_speaking(store):
    """A line owed that arrives with the manager free is said on the timer, not at the next entry (review TA-4)."""
    import asyncio as aio
    from tests.conversation.unit.convkit import Harness
    h = Harness(store)
    h.owed.add("n1", "w5")

    async def a_few_ticks():
        task = aio.ensure_future(h.conv.keep_time(every_ms=250))
        for _ in range(20):
            await aio.sleep(0)
        task.cancel()
        try:
            await task
        except aio.CancelledError:
            pass

    aio.run(a_few_ticks())
    assert [o.notice_key for o in h.mouth.orders] == ["n1"]
