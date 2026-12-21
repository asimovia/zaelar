"""Every automatic end of an order says what landed and what did not; a stop names what it let go (V2-941 Q3).

An end nobody ordered — the pulse closing a run that acted and whose model then went silent (`run.revive`), a reply
whose facts moved and has no words — used to say «I lost that» or nothing, over acts that had landed. Now each owes ONE
line, worded by the host from what the BOOK says went out (`Words.acted`), with what those acts do not cover said as
not done. An order that waits for him is never ended by the pulse (INI-103-T2). A
stop is silence, but what it let go is named on the screen, never by voice: what landed and that the rest was let go,
or — nothing landed — the order he dropped. A plain stop with nothing landed and no order stays silence.
"""
from __future__ import annotations

from conversation.ports import Done, ToolCall
from conversation.testing.fakes import FakeTasks
from conversation.types import ControlOp
from tests.conversation.unit.convkit import Harness
from tests.conversation.unit.inboxkit import control
from tests.conversation.unit.test_our_voice_never_starts_over_his import _open, _words


def _owed(h, prefix: str):
    return {k: r for k, r in h.owed.rows.items() if k.startswith(prefix)}


def test_a_run_the_pulse_closes_after_an_act_landed_owes_what_landed_and_the_rest(store):
    h = Harness(store)

    def stalls():                                  # its model goes silent past `liveness_ms`: the pulse beats
        h.at(h.clock.mono + h.conv.cfg.liveness_ms + 1000)
        h.conv.revive()
    h.model.default = lambda ids: [ToolCall("a1", "agenda_add", {"what": "w1"}), stalls,
                                   ToolCall("a2", "delete_all", {"what": "w2"}), Done()]
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(4000)
    owed = _owed(h, "conv:failed:")
    assert owed and all("agenda_add" in r["text"] and "rest:not_done" in r["text"] for r in owed.values()), owed
    assert [n for n, _a, eff in h.tools.calls if eff] == ["agenda_add"]
    assert [(lab, p["reason"]) for lab, p in h.closes()] == [("stalled", "stalled")]


def _held_order(h):
    spoke = {}

    def starts_speaking():
        spoke["t"] = t = h.clock.mono + 50
        _open(h, t)
        _words(h, ["w5"], t, t + 300)
    h.model.default = lambda ids: [ToolCall("a1", "agenda_add", {"what": "w1"}), starts_speaking,
                                   ToolCall("a2", "delete_all", {"what": "w2"}), Done()]
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(600)
    return spoke


def test_an_order_that_waits_for_him_is_never_ended_by_the_pulse(store):
    """The liveness close of a waiting order is gone (INI-103-T2): the pulse never touches what waits for him — its
    requests stay open and nothing is owed for them."""
    from conversation.manager import hold
    h = Harness(store, tasks=FakeTasks())
    _held_order(h)
    marked = hold._orders(h.conv, None)
    assert marked
    for t in (h.conv.cfg.liveness_ms, 4 * h.conv.cfg.liveness_ms):
        h.at(h.clock.mono + t)
        h.conv.sweep()
        h.conv.revive()
    view = h.conv.store.view(h.conv.account)
    assert all(view.get("items", req)["state"] == "open" for req in marked)
    assert not _owed(h, "conv:failed:") and "conv_close/stalled" not in h.tel.labels()


def test_his_stop_before_the_order_runs_again_names_it_on_the_screen_only(store):
    tasks = FakeTasks()
    h = Harness(store, tasks=tasks)
    _held_order(h)
    h.conv.give(control(ControlOp.STOP, h.clock.mono, "k-stop", endpoint="d1"))
    h.pump()
    named = _owed(h, "conv:stopped:")
    assert len(named) == 1, h.owed.rows
    (r,) = named.values()
    assert r["voice"] is False and r["state"] == "shown" and "agenda_add" in r["text"] and "rest:let_go" in r["text"]
    assert tasks.orders[-1][1] == "cancelled", tasks.orders


def test_a_plain_stop_with_nothing_landed_and_no_order_is_silence(store):
    h = Harness(store)
    h.live = False
    h.utter([(["w1"], 0)], terminal=True)
    h.conv.give(control(ControlOp.STOP, h.clock.mono, "k-stop", endpoint="d1"))
    h.pump()
    assert not _owed(h, "conv:stopped:")


def test_a_run_cancelled_after_an_act_landed_names_it_and_lets_the_rest_go(store, monkeypatch):
    from conversation.manager import cover
    h = Harness(store)
    seen = {"n": 0}

    async def cancel_on_second(conv, r, name, args):
        seen["n"] += 1
        if seen["n"] == 2:
            r.interrupt = "cancelled"
    monkeypatch.setattr(cover, "say", cancel_on_second)
    h.model.default = lambda ids: [ToolCall("a1", "agenda_add", {"what": "w1"}),
                                   ToolCall("a2", "delete_all", {"what": "w2"}), Done()]
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(4000)
    named = _owed(h, "conv:stopped:")
    assert [(r["voice"], "agenda_add" in r["text"], "rest:let_go" in r["text"]) for r in named.values()] == [
        (False, True, True)], h.owed.rows


def test_an_end_of_a_batch_of_two_requests_owes_one_line_not_two(store):
    """One end, one line: a batch of two of his entries (two requests) the pulse closes after an act landed owes
    ONE line of what landed — never the same receipts told twice, in two wordings."""
    h = Harness(store)

    def stalls():                                  # its model goes silent past `liveness_ms`: the pulse beats
        h.at(h.clock.mono + h.conv.cfg.liveness_ms + 1000)
        h.conv.revive()
    h.model.default = lambda ids: [ToolCall("a1", "agenda_add", {"what": "w1"}), stalls,
                                   ToolCall("a2", "delete_all", {"what": "w2"}), Done()]
    h.live = False
    h.typed("w1 w2", 10, ep="d2")
    h.typed("w3 w4", 20, ep="d2")
    h.live = True
    h.settle(4000)
    assert len(h.model.calls[0].key.split("+")) == 2, h.model.calls[0].key      # ONE batch, two requests
    owed = _owed(h, "conv:failed:")
    assert len(owed) == 1 and "agenda_add" in next(iter(owed.values()))["text"], owed
