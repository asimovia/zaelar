"""INI-103-T18 — a reply that asks for what an act lacks claims no act, whatever `work` it carries.

A door refused an act and asked which one (`asks: which`); the run's one repair round went to a reply with no `work`,
and its last try asked «which of the two?» labelled `work=action` with `needs_input=true` and nothing landed. Read as
«I acted», it ended `unverified_action`: the question was lost and he heard «I couldn't get that done». The order
declares the question itself (`needs_input`), so `order._a_question` reads it as conversation, before both the report
and the repair (`_no_act`): it never spends the round either. Never a promise (`later`): that stays unstarted.

Disarm (seen red): `_a_question` returns False → the trace's question is lost to «couldn't».
"""
from __future__ import annotations

import pytest

from conversation.ports import Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness
from tests.conversation.unit.test_a_promise_of_work_is_never_an_answer import _Words


def _run(store, rounds, tools=None):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.tools.answers.update(tools or {})
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1", 10)
    h.settle(2000)
    return h, [o.text for o in h.mouth.orders], [lab for lab, _ in h.closes()]


def test_the_trace_a_refused_act_then_a_question_labelled_action_is_said(store):
    refused = ToolResult("rejected", data={"done": "unmet", "asks": "which"})
    h, said, closes = _run(store, [[ToolCall("a", "contact_alias", {"alias": "w_alias"})],
                                   [reply("w_reply", work="none"), Done()],
                                   [reply("w_which?", work="action", needs_input=True), Done()]],
                           {"contact_alias": refused})
    assert said == ["w_which?"], said
    assert "answered" in closes and "w_lost" not in said
    assert any(p.get("command") == "question_not_act" for _k, lab, p in h.tel.events if lab == "command")


def test_a_question_labelled_action_does_not_spend_the_repair_round(store):
    h, said, closes = _run(store, [[reply("w_which?", work="action", needs_input=True), Done()]])
    assert said == ["w_which?"] and len(h.model.calls) == 1, (said, len(h.model.calls))
    assert not any(p.get("command") == "action_without_act" for _k, lab, p in h.tel.events if lab == "command")


def test_an_action_report_that_asks_nothing_and_landed_nothing_still_fails(store):
    h, said, closes = _run(store, [[reply("w_done", work="action"), Done()]])
    assert said == ["w_lost"] and "answered" not in closes, (said, closes)


@pytest.mark.parametrize("work", ["action", "conversation"])
def test_a_promise_for_later_that_asks_stays_unstarted(store, work):
    h, said, closes = _run(store, [[reply("w_later?", work=work, later=True, needs_input=True), Done()]])
    assert "w_later?" not in said and "answered" not in closes, (said, closes)


@pytest.mark.parametrize("asks", [True, False])
def test_with_an_act_landed_nothing_changes(store, asks):
    h, said, closes = _run(store, [[ToolCall("a", "agenda_add", {"what": "w1"})],
                                   [reply("w_sent", work="action", needs_input=asks), Done()]],
                           {"agenda_add": ToolResult("ok", data={"done": "met"})})
    assert said == ["agenda_add:met"], said
    assert not any(p.get("command") == "question_not_act" for _k, lab, p in h.tel.events if lab == "command")


def test_known_limit_a_done_claim_that_also_asks_and_landed_nothing_is_said(store):
    """The known limit, written down: «done, anything else?» labelled action + needs_input with nothing landed is said
    as conversation — the same exposure as that line labelled `conversation` today. Its words are not read."""
    h, said, closes = _run(store, [[reply("w_done_anything_else?", work="action", needs_input=True), Done()]])
    assert said == ["w_done_anything_else?"], said
