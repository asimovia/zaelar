"""A disposition is read off the receipts, never the reply's words (T-conv-design-review §9.1, CRIT-CT6, CT18).

  · silence only on «not his»: a `no_reply` on a turn of his — voice or typed, ONE path — is asked once; asked and
    silent again it stands, counted apart (`silent_after_asked`); words judged not his are silence at once; half a
    thought waits for its rest;
  · a create is never said as a correction: in one run, a change that did not land, no change that did, and a create
    that landed after it (the receipts' `act_class`, stamped by the host from the act's owner) → he hears the host's
    line of what the receipts say, never the model's words. A receipt with no class changes nothing.
"""
from __future__ import annotations

import pytest

from conversation.manager import order
from conversation.ports import ACT_CLASS, ADD, EDIT, Command, Done, ToolCall, ToolResult, ToolSpec
from conversation.testing.scripted_model import reply
from conversation.types import EffectClass
from tests.conversation.unit.convkit import Harness


class _Words:
    def line(self, key, near=""):
        return ""

    def acted(self, acts, near="", rest="not_done"):
        return "ACTED " + " ".join(f"{a['act']}:{(a.get('data') or {}).get('done')}" for a in acts) + f" / {rest}"


def _h(store, rounds):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    for name in ("x_fix", "x_make", "y_update", "y_new", "z_plain"):
        h.tools.specs.append(ToolSpec(name, act=f"t.{name}", effect_class=EffectClass.WRITE))
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    return h


def _commands(h):
    return [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]


def _said(h):
    return [o.text for o in h.mouth.orders]


def _his(h, voice):
    if voice:
        h.utter([(["w1", "w2"], 0)])
    else:
        h.typed("w1 w2", 10)


NO = [Command("no_reply", {"reason": "w0"}), Done()]


@pytest.mark.parametrize("voice", [True, False], ids=["voice", "typed"])
def test_a_no_reply_on_his_turn_is_asked_once_by_one_path(store, voice):
    h = _h(store, [NO, [reply("w7"), Done()]])
    _his(h, voice)
    h.settle(3000)
    assert _said(h) == ["w7"] and len(h.model.calls) == 2
    assert [c["command"] for c in _commands(h)].count("no_reply_on_his_turn") == 1
    assert h.model.calls[1].prompt.steps[-1][1].data["reason"] == order.HIS_TURN


@pytest.mark.parametrize("voice", [True, False], ids=["voice", "typed"])
def test_asked_and_silent_again_it_stands_counted_apart(store, voice):
    h = _h(store, [NO])
    _his(h, voice)
    h.settle(3000)
    assert _said(h) == [] and len(h.model.calls) == 2 and [lab for lab, _ in h.closes()] == ["silent"]
    [again] = [c for c in _commands(h) if c["command"] == "silent_after_asked"]
    assert again["voice"] is voice


@pytest.mark.parametrize("voice", [True, False], ids=["voice", "typed"])
def test_words_judged_not_his_are_silence_at_once(store, voice):
    h = _h(store, [[Command("no_reply", {"reason": "w0", "not_his": True}), Done()], [reply("w7"), Done()]])
    _his(h, voice)
    h.settle(3000)
    assert _said(h) == [] and len(h.model.calls) == 1
    assert not [c for c in _commands(h) if c["command"] in ("no_reply_on_his_turn", "silent_after_asked")]


def test_half_a_thought_waits_for_its_rest_never_asked(store):
    h = _h(store, [[Command("no_reply", {"reason": "w0", "complete": False}), Done()], [reply("w7"), Done()]])
    h.utter([(["w1", "w2"], 0)], terminal=False)
    h.settle(300)
    assert "no_reply_on_his_turn" not in [c["command"] for c in _commands(h)]


def _change_then_make(h, change, make):
    h.tools.answers[change] = ToolResult("failed", {"error": "field_unknown", ACT_CLASS: EDIT})
    h.tools.answers[make] = ToolResult("ok", {"done": "met", ACT_CLASS: ADD}, receipt={"delivered": True})


@pytest.mark.parametrize("change,make", [("x_fix", "x_make"), ("y_update", "y_new")])
def test_a_create_after_a_change_that_did_not_land_is_said_by_its_receipt(store, change, make):
    h = _h(store, [[ToolCall("c1", change, {"w": "w1"}), Done()], [ToolCall("c2", make, {"w": "w1"}), Done()],
                   [reply("w_corrected"), Done()]])
    _change_then_make(h, change, make)
    h.typed("w1 w2", 10)
    h.settle(3000)
    assert _said(h) == [f"ACTED {make}:met / not_done"] and len(h.model.calls) == 3
    assert "said_by_receipt" in [c["command"] for c in _commands(h)]


_FAIL = ToolResult("failed", {"error": "field_unknown", ACT_CLASS: EDIT})
_EDIT = ToolResult("ok", {"done": "met", ACT_CLASS: EDIT}, receipt={"delivered": True})
_ADD = ToolResult("ok", {"done": "met", ACT_CLASS: ADD}, receipt={"delivered": True})


@pytest.mark.parametrize("order", [("x_fix", "y_update"), ("x_fix", "y_update", "x_make"), ("x_make", "x_fix")],
                         ids=["change_retried", "change_retried_then_create", "create_before_the_failed_change"])
def test_a_change_that_landed_or_a_create_made_before_it_keeps_the_models_words(store, order):
    """Everything he asked landed («change X and add Y», the change on its second try), or the create came before
    the change that failed: not a create made in place of a correction."""
    answers = {"x_fix": _FAIL, "y_update": _EDIT, "x_make": _ADD}
    h = _h(store, [[ToolCall(f"c{i}", name, {"w": "w1"}), Done()] for i, name in enumerate(order)]
                  + [[reply("w_corrected"), Done()]])
    h.tools.answers.update({name: answers[name] for name in order})
    h.typed("w1 w2", 10)
    h.settle(3000)
    assert _said(h) == ["w_corrected"] and "said_by_receipt" not in [c["command"] for c in _commands(h)]


@pytest.mark.parametrize("classed", [True, False], ids=["add_alone", "no_class"])
def test_a_create_alone_or_a_receipt_with_no_class_keeps_the_models_words(store, classed):
    h = _h(store, [[ToolCall("c1", "x_fix", {"w": "w1"}), Done()], [ToolCall("c2", "z_plain", {"w": "w1"}), Done()],
                   [reply("w_made"), Done()]])
    h.tools.answers["x_fix"] = ToolResult("failed", {"error": "field_unknown", **({} if classed else {})})
    h.tools.answers["z_plain"] = ToolResult("ok", {"done": "met", **({ACT_CLASS: ADD} if classed else {})},
                                            receipt={"delivered": True})
    h.typed("w1 w2", 10)
    h.settle(3000)
    assert _said(h) == ["w_made"] and "said_by_receipt" not in [c["command"] for c in _commands(h)]


@pytest.mark.parametrize("widget,action,cls", [("agenda", "add_reminder", ADD), ("agenda", "update_task", EDIT),
                                               ("contactos", "add_contact", ADD), ("contactos", "update_contact", EDIT),
                                               ("contactos", "remove_contact", "remove"), ("agenda", "find_free", "read")])
def test_the_host_stamps_the_class_its_owner_declares(widget, action, cls):
    from nucleo.conversation_host import acts
    args = {"widget": widget, "action": action}
    assert acts.act_class("widget_action", args) == cls
    got = acts._classed("widget_action", args, ToolResult("failed", {"error": "field_unknown"}))
    assert got.data.get(ACT_CLASS, "") == cls


def test_a_declared_change_is_an_edit_and_an_act_with_no_class_carries_none():
    from nucleo.conversation_host import acts
    assert acts.act_class("task_change", {}) == EDIT
    assert acts.act_class("start_task", {}) == ""
    same = ToolResult("ok", {"done": "met"})
    assert acts._classed("start_task", {}, same) is same
