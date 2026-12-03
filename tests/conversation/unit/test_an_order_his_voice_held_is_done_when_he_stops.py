"""An order his voice held is never lost: it goes back to the inbox, keeps a row, and is done when he stops.

The session of 2026-12-03: «mark them all done except the police one», the list was read, he spoke on, and the acts
that followed were held because he was speaking. The refusal was handed to the model as a step result, it wrote a
reply around it, and the order was in no state any more. Now an ACT held by his voice ends its run at the checkpoint:

  · its batch goes back to the inbox with its requests open, each marked with the order's key — his first whole
    entry — and the host keeps ONE row of it (`Tasks.order`: held → start → its end);
  · the next run reads the old order and his new words as one batch, and what it already did comes back as steps
    read from the BOOK (the effects of its trigger), so an act it repeats is the same effect row, never sent twice;
  · the row ends in one place, when the last request it marks closes; without the port the order is still done;
  · a batch made only of an order's requests that is held again (the monologue's ceiling ran it while he still
    speaks) is told the hold as it was (`outbox.WHY`), never a loop.
"""
from __future__ import annotations

from conversation import envelopes as E
from conversation.gateway import authority as A
from conversation.gateway.outbox import Claimed
from conversation.ports import Done, ToolCall
from conversation.testing.fakes import FakeTasks
from conversation.testing.scripted_model import reply
from conversation.types import Coverage, EnvelopeKind
from tests.conversation.unit.convkit import Harness
from tests.conversation.unit.gatekit import ACCT, Kit
from tests.conversation.unit.test_our_voice_never_starts_over_his import _close, _open, _words


def _acts(h):
    return [name for name, _args, effect in h.tools.calls if effect]


def _held_steps(h):
    return [res for call in h.model.calls for c, res in call.prompt.steps if res.data.get("reason") == "person_speaking"]


def _says_a_sentence(h):
    def go():
        t = h.clock.mono + 50
        _open(h, t)
        _words(h, ["w5"], t, t + 300)
        h.at(_close(h, ["w5", "w6"], t))
    return go


def test_a_held_act_sends_the_order_back_and_the_next_run_does_the_rest_once(store):
    tasks = FakeTasks()
    h = Harness(store, tasks=tasks)
    calls = iter([[ToolCall("a1", "agenda_add", {"what": "w1"}), _says_a_sentence(h),
                   ToolCall("a2", "delete_all", {"what": "w2"}), reply("w8", complete=True), Done()],
                  [ToolCall("b1", "agenda_add", {"what": "w1"}), ToolCall("b2", "delete_all", {"what": "w2"}),
                   reply("w9", complete=True), Done()]])
    h.model.default = lambda ids: next(calls)
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(8000)
    assert _acts(h) == ["agenda_add", "delete_all"], "each act of the order went out once"
    assert len(h.model.calls) == 2
    first, second = h.model.calls[0].key, h.model.calls[1].key
    assert first in second.split("+"), "the held order ran again, with his new words"
    inherited = [(c.name, res.status) for c, res in h.model.calls[1].prompt.steps][:1]
    assert inherited == [("agenda_add", "ok")], "what the order already did is read from the book"
    assert "said" in h.model.calls[1].prompt.steps[0][1].data, "…with what its door answered, as the model read it"
    assert not _held_steps(h), "the model never read the hold as a result"
    key = tasks.orders[0][0]
    assert tasks.orders == [(key, "held"), (key, "start"), (key, "done")], "one row: held, run again, done"


def test_without_the_port_the_order_still_waits_and_is_done(store):
    h = Harness(store)
    calls = iter([[ToolCall("a1", "agenda_add", {"what": "w1"}), _says_a_sentence(h),
                   ToolCall("a2", "delete_all", {"what": "w2"}), Done()],
                  [ToolCall("b2", "delete_all", {"what": "w2"}), reply("w9", complete=True), Done()]])
    h.model.default = lambda ids: next(calls)
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(8000)
    assert _acts(h) == ["agenda_add", "delete_all"]


def test_his_cancel_of_the_row_drops_the_waiting_order_and_ends_it(store):
    """He speaks over the act and his voice is still open: the order waits in the inbox, its row `held`. His cancel of
    the row drops ITS entries and ends it; the sentence he then finishes runs alone, and the held act never goes."""
    tasks = FakeTasks()
    h = Harness(store, tasks=tasks)
    spoke = {}

    def starts_speaking():
        spoke["t"] = t = h.clock.mono + 50
        _open(h, t)
        _words(h, ["w5"], t, t + 300)
    calls = iter([[ToolCall("a1", "agenda_add", {"what": "w1"}), starts_speaking,
                   ToolCall("a2", "delete_all", {"what": "w2"}), Done()],
                  [reply("w9", complete=True), Done()]])
    h.model.default = lambda ids: next(calls)
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(600)
    from conversation.manager import hold
    key = tasks.orders[0][0]
    waiting = [r["id"] for r in h.conv.inbox.rows() if r["state"] in ("queued", "held")]
    from conversation.manager.loop import Running
    marked = tuple(hold._orders(h.conv, None))       # the ceiling case: a batch only of the order, held again, is
    assert marked and not hold.holds_order(h.conv, Running("x", (), marked, None))    # told the hold, never looped
    assert hold.holds_order(h.conv, Running("y", (), marked + ("r_new",), None)), "new words: it goes back again"
    assert waiting and hold.cancel_order(h.conv, key, tuple(waiting)) == len(waiting)
    assert tasks.orders[-1] == (key, "cancelled")
    h.at(_close(h, ["w5", "w6"], spoke["t"])).pump()
    h.settle(4000)
    assert _acts(h) == ["agenda_add"] and len(h.model.calls) == 2
    assert h.model.calls[0].key not in h.model.calls[1].key.split("+"), "the cancelled order ran again"


def test_a_requeued_order_keeps_its_trigger_with_an_unfinished_entry_in_front(store, clock, telemetry):
    """The same trigger is the same row: an entry he cut and went on from sits in front; the order is given back and
    his newer words join it — the act already done is the same effect, a repeat, never a second row."""
    k = Kit(store, clock, telemetry)
    cut = E.make(EnvelopeKind.USER_UTTERANCE, E.UtteranceBody("iv0", "w0", coverage=Coverage.INCOMPLETE),
                 producer="ear:d1", producer_id="iv0:closed", account=ACCT, onset_ms=0, sealed_ms=200, endpoint="d1",
                 refs=E.Refs(intervention_id="iv0"))
    cut = k.inbox.accept(cut, clock.mono_ms()).envelope
    order, newer = k.utterance("iv1", t=1000), k.utterance("iv2", t=5000)
    call = ToolCall("c", "agenda_add", {"what": "w1"})
    before = k.gw.request(k.ctx(cut, order), call)
    after = k.gw.request(k.ctx(cut, order, newer, run="run2"), call)
    assert A.trigger(k.ctx(cut, order, newer)).id == order.id
    assert isinstance(before, Claimed) and after == Claimed(before.effect_id, repeat=True)
    assert [e["id"] for e in k.gw.done_for(order.id)] == [before.effect_id]
    assert len(k.items("effect")) == 1


def test_a_hold_that_cannot_go_back_is_told_as_held_never_as_the_widgets_refusal(store, monkeypatch):
    """The fallback, for a hold the inbox could not take (nothing new to run with): the model reads what the hold is —
    held, by words of his not read yet; not to be called again; never a widget's refusal (the 2026-12-03 model blamed
    the agenda). Disarm: drop `person_speaking` from `outbox.WHY` → the step carries the bare reason."""
    from conversation.manager import hold
    monkeypatch.setattr(hold, "holds_order", lambda conv, r: False)
    h = Harness(store)
    calls = iter([[ToolCall("a1", "agenda_add", {"what": "w1"}), _says_a_sentence(h),
                   ToolCall("a2", "delete_all", {"what": "w2"}), Done()],
                  [reply("w8", complete=True), Done()], [reply("w9", complete=True), Done()]])
    h.model.default = lambda ids: next(calls)
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(8000)
    told = _held_steps(h)
    assert told and told[0].status == "refused"
    why = told[0].data.get("why", "")
    assert "HELD, not refused by the widget" in why and "Do not call this act again" in why, told[0].data


def test_a_stop_that_lands_while_the_act_waits_wins_over_the_hold(store, monkeypatch):
    """His stop (or the liveness) lands in the await before the act (the cover line): the act is then held by his voice
    too, but the stop wins — the order is never sent back, nothing of it runs again, its requests close stopped."""
    from conversation.manager import cover
    tasks = FakeTasks()
    h = Harness(store, tasks=tasks)
    seen = {"n": 0}

    async def stop_on_second(conv, r, name, args):
        seen["n"] += 1
        if seen["n"] == 2:
            r.interrupt = "cancelled"
    monkeypatch.setattr(cover, "say", stop_on_second)
    calls = iter([[ToolCall("a1", "agenda_add", {"what": "w1"}), _says_a_sentence(h),
                   ToolCall("a2", "delete_all", {"what": "w2"}), Done()],
                  [reply("w9", complete=True), Done()]])
    h.model.default = lambda ids: next(calls)
    h.utter([(["w1", "w2"], 0)], terminal=True)
    h.settle(8000)
    assert _acts(h) == ["agenda_add"] and tasks.orders == [], "the stopped order went back and ran"
    assert all(h.model.calls[0].key not in c.key.split("+") for c in h.model.calls[1:])
