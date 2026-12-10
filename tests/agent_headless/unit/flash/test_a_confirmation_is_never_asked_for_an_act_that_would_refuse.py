"""A confirmation is never asked for an act that would refuse the call (V2-852, his engine 2026-11-05).

«mandale un mensaje a raquel…» became `mensajeria:reply` with no `n`; the gate asked «Shall I send it?», he pressed
Yes, and only then the act refused for its empty selector («I couldn't tell which one to remove») — the send never
happened. Then «I don't see the message sent» became `send_draft` and the gate asked about «the draft in the box»
with the box empty. The gate now reads the act first (`widgets.contract.would_refuse`): nothing is registered and the
act's own reason is said. And an act that LEAVES never reaches the gate from Flash at all: it is a task the turn
routes (`tool_executor_widget_calls._leaving_is_a_task`, V2-852 M2) — the worker sends, Flash never does.
"""
from __future__ import annotations

from widgets import confirm_gate
from widgets import contract
from widgets.mensajeria import data as mens


def test_a_reply_that_names_no_conversation_is_refused_before_the_question():
    d = confirm_gate.decide("mensajeria", "reply", {"text": "Hola Raquel, te esperamos en casa."})
    assert d["kind"] == "refused" and d["refusal"]["error"].split(":")[0] in ("selector_missing", "no_target")
    assert "question" not in d and "op" not in d          # nothing to register: a yes has nothing to run


def test_a_send_of_a_draft_that_is_not_there_is_refused_before_the_question():
    d = confirm_gate.decide("mensajeria", "send_draft", {"messageId": "I don't see the message sent"})
    assert d["kind"] == "refused" and d["refusal"]["error"] == "no_draft"


def test_an_act_that_can_run_is_still_asked(monkeypatch):
    from nucleo.workers import exit_risk                    # the chat it answers, as the card reads it (P5b, V2-965)
    monkeypatch.setattr(exit_risk, "_card_values", lambda *a: {"who": "w_Quinn", "item": "w_Quinn", "channel": "WhatsApp"})
    monkeypatch.setattr(mens, "would_refuse", lambda *_a: None)
    d = confirm_gate.decide("mensajeria", "reply", {"messageId": "whatsapp|c1|m1", "text": "hola"})   # by id (V2-965)
    assert d["kind"] == "ask" and d["op"]["action"] == "reply"


def test_disarmed_the_gate_asks_about_an_act_that_cannot_run(monkeypatch):
    from nucleo.workers import exit_risk                    # the chat it answers, as the card reads it (P5b)
    monkeypatch.setattr(exit_risk, "_card_values", lambda *a: {"who": "w_Quinn", "channel": "WhatsApp"})
    monkeypatch.setattr(contract, "would_refuse", lambda *_a: None)
    d = confirm_gate.decide("mensajeria", "reply", {"text": "Hola Raquel"})
    assert d["kind"] == "ask"                              # the measured bug, reproduced with the check removed


def test_a_refused_act_says_its_own_reason_not_a_removal():
    d = confirm_gate.decide("mensajeria", "reply", {"text": "Hola Raquel"})
    assert d["sentence"] and "remove" not in d["sentence"].lower() and "quitar" not in d["sentence"].lower()

