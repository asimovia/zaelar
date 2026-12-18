"""A refusal that asks him WHICH holds the answer's acts until his next words (node 13.194).

«Mark chat 99 as read» was refused rightly — there is no row 99 — and the model, in the same answer, marked row 22 of
his real WhatsApp by itself. A refused act whose result carries the question mark (`asks: which`: what he named is not
there, or is several) is a question to him: the rest of that answer only reads — every other act is refused with that
reason (`asked_which`), never reaching its door, and his voice ending does not lift it. His next words are another
answer, and there the act runs.
"""
from __future__ import annotations

from conversation.ports import Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness

ASKS = ToolResult("rejected", data={"asks": "which", "why": "w_no row 99: which one?"})


def test_an_act_refused_asking_which_holds_every_other_act_of_that_answer_and_his_next_words_act(store):
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ASKS
    phase = {"n": 0}

    def script(_ids):
        phase["n"] += 1
        if phase["n"] == 1:      # the refused act, then another row in the same step
            return [ToolCall("c1", "agenda_add", {"n": "w99"}), ToolCall("c2", "delete_all", {"n": "w22"}), Done()]
        if phase["n"] == 2:      # the next step tries again, after reading
            return [ToolCall("c3", "search", {"q": "w_list"}), ToolCall("c4", "delete_all", {"n": "w22"}), Done()]
        if phase["n"] == 3:
            return [reply("w_which one?"), Done()]
        if phase["n"] == 4:      # his next words: «the 3»
            return [ToolCall("c5", "delete_all", {"n": "w3"}), Done()]
        return [reply("w_done"), Done()]

    h.model.default = script
    h.typed("w_mark 99 as read", 0)
    h.settle(3000)
    assert [c[0] for c in h.tools.calls] == ["agenda_add", "search"]            # no act after the question, reads do
    refused = [p for _k, lab, p in h.tel.events if lab == "refused"]
    assert [(p["tool"], p["reason"]) for p in refused] == [("delete_all", "asked_which")] * 2
    h.typed("w_the 3", 4000)
    h.settle(3000)
    assert [c[0] for c in h.tools.calls] == ["agenda_add", "search", "delete_all"]   # his next words act


def test_his_voice_ending_lifts_only_its_own_hold():
    from types import SimpleNamespace as NS
    from conversation.gateway.outbox import ASKED_WHICH, PERSON_SPEAKING
    from conversation.manager.loop import Conversation
    for held, after in ((PERSON_SPEAKING, None), (ASKED_WHICH, ASKED_WHICH)):
        conv = NS(speaking_on={"d1"}, current=NS(actions_held=held))
        Conversation._voice_done(conv, "d1")
        assert conv.current.actions_held == after


def test_a_shortcut_refused_asking_which_holds_nothing_the_model_never_read_it(store):
    """The act tried before the model (`before_model._shortcut`) is dropped with its refusal when it misses: the model
    never reads that question, so it holds none of the model's acts."""
    from tests.conversation.unit.test_a_shortcut_is_a_declared_fast_call import _Route
    h = Harness(store, grace=False)
    h.conv.route = _Route(ToolCall("s1", "agenda_add", {"n": "w99"}))
    h.tools.answers["agenda_add"] = ASKS
    h.model.default = lambda ids: ([ToolCall("c1", "delete_all", {"n": "w3"}), Done()] if len(h.model.calls) == 1
                                   else [reply("w_done"), Done()])
    h.typed("w0", 100)
    h.settle(3000)
    assert [c[0] for c in h.tools.calls] == ["agenda_add", "delete_all"]
    assert not [p for _k, lab, p in h.tel.events if lab == "refused" and p.get("reason") == "asked_which"]


def test_a_new_voice_never_lifts_a_question_he_was_asked(monkeypatch):
    """His voice starting holds the acts as «person_speaking» — never over a question he was asked, which stays."""
    from types import SimpleNamespace as NS
    from conversation.gateway.outbox import ASKED_WHICH
    from conversation.manager import loop as L
    from conversation.types import Op
    monkeypatch.setattr(L.policy, "decide", lambda *a, **k: (Op.ACTIONS_WAIT,))
    monkeypatch.setattr(L.hold, "drop_parked", lambda conv: None)
    conv = NS(speaking_on=set(), state=None, _onsets={}, current=NS(actions_held=ASKED_WHICH, claimed=False))
    L.Conversation._onset(conv, NS(endpoint="d1", intervention_id="iv9", t_ms=0, successor=None))
    assert conv.current.actions_held == ASKED_WHICH


def test_a_declined_confirmation_holds_substitutes_only_until_the_next_order(store):
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult("ok", {"answered": "no", "done": "cancelled", "declined": True})
    steps = iter([
        [ToolCall("a", "agenda_add", {}), ToolCall("b", "delete_all", {"n": "w1"}), Done()],
        [ToolCall("c", "search", {}), ToolCall("d", "delete_all", {"n": "w2"}), Done()],
        [reply("w_cancelled"), Done()],
        [ToolCall("e", "delete_all", {"n": "w3"}), Done()],
    ])
    h.model.default = lambda ids: next(steps, [reply("w_done"), Done()])
    h.typed("w_reply", 0)
    h.settle(3000)
    assert [c[0] for c in h.tools.calls] == ["agenda_add", "search"]
    assert [p["reason"] for _, lab, p in h.tel.events if lab == "refused"] == ["declined"] * 2
    h.typed("w_new_order", 4000)
    h.settle(3000)
    assert [c[0] for c in h.tools.calls] == ["agenda_add", "search", "delete_all"]
