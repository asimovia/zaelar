"""The gate says the question, tied to its row (node 2.1881, V2-950 P2).

An act that waits for his yes used to hand the model a receipt (`asked`, `done: started`) and the model worded what
he heard — «the clearing is under way» said instead of the question, a question worded twice for one row. Now the
receipt of a question is its gate's own line (`says: door`, `asked`, `ask_id`): the manager publishes THAT question,
as is, with its row's label (`SayOrder.asks`: what the mouth notes as the last question he was told), and the run ends
— the model words nothing about an act that waits. The same when a question is handed back still open (`task_say`).
A conversational suggestion starts no work and requires no second model turn.

Over every action a manifest declares `confirm` or `fans_out`, the question from its own manifest.

Disarms: the gate's line ignored (`act._act` without it) → the model's words are said (red); the prose offer not
handed back → said as written (red).
"""
from __future__ import annotations

import json
import pathlib

import pytest

from conversation.ports import Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from nucleo.request import consent_ask
from tests.conversation.unit.convkit import Harness

ENGINE = pathlib.Path(__file__).resolve().parents[3]
ASKED = sorted((p.parent.name, name) for p in ENGINE.glob("widgets/*/manifest.json")
               for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items()
               if isinstance(spec, dict) and (spec.get("confirm") is True or spec.get("fans_out") is True))
WORDED = "the clearing is under way"
TEXT = {"es": "borra todo lo de esa lista ahora mismo, por favor", "en": "please clear everything on that list right now"}


def _asks(store, question: str, text: str, receipt_status: str = "ok", done: str | None = "started") -> Harness:
    """He orders an act; its gate answers with the question it waits on (its receipt's `done` as given, or none at all);
    the model would word something else."""
    h = Harness(store, grace=False)
    h.tools.answers["agenda_add"] = ToolResult(receipt_status, data={
        "asked": question, "ask_id": "ask-7", "says": "door", "waits_for": "his yes",
        **({"done": done} if done is not None else {})})
    calls = []

    def model(ids):
        calls.append(ids)
        return [ToolCall("c1", "agenda_add", {"widget": "w", "action": "a", "payload": {}}), Done()] \
            if len(calls) == 1 else [reply(WORDED), Done()]
    h.model.default = model
    h.typed(text, 0)
    h.at(1000).pump()
    h.settle()
    return h


def test_there_are_acts_that_ask():
    assert len(ASKED) >= 10, ASKED


@pytest.mark.parametrize("lang", sorted(TEXT))
@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_the_question_said_is_its_rows_own_with_its_label_and_nothing_else(store, wid, action, lang):
    from widgets import confirm_gate          # the one builder of a question (V2-950 P5b)
    question = confirm_gate.own_question(wid, action, {}) or f"{wid}.{action}?"
    h = _asks(store, question, TEXT[lang])
    said = [o for o in h.mouth.orders]
    assert [o.text for o in said] == [question], (wid, action, [o.text for o in said])
    assert said[0].asks == "ask-7" and said[0].origin == "door", said[0]
    assert len(h.model.calls) == 1, "the model was asked to word an act that waits"


@pytest.mark.parametrize("done", [None, "met"], ids=["no_done", "met"])
def test_a_receipt_that_asks_with_no_done_or_met_keeps_its_question(store, done):
    """A door whose receipt carries no `done` (a widget's delete or restore, a cluster, our offer) — or one read `met`
    — still says ITS question: the door line of a done act never overwrites it with an empty `say`."""
    h = _asks(store, "¿Borro el widget del tiempo?", TEXT["es"], done=done)
    assert [o.text for o in h.mouth.orders] == ["¿Borro el widget del tiempo?"] and h.mouth.orders[0].asks == "ask-7"
    assert len(h.model.calls) == 1


def test_a_question_handed_back_still_open_is_said_by_its_gate(store):
    """`task_say` that could not take his words: the question comes back as its gate's line, not an instruction."""
    h = _asks(store, "¿Borro la lista de la compra?", TEXT["es"], receipt_status="failed")
    assert [o.text for o in h.mouth.orders] == ["¿Borro la lista de la compra?"]
    assert h.mouth.orders[0].asks == "ask-7"


@pytest.mark.parametrize("lang", sorted(TEXT))
def test_an_offer_stays_in_conversation(store, lang):
    h = Harness(store, grace=False)
    h.model.default = lambda ids: [reply("w9", offers=True), Done()]
    h.typed(TEXT[lang], 0)
    h.at(1000).pump()
    h.settle()
    assert len(h.model.calls) == 1
    assert [o.text for o in h.mouth.orders] == ["w9"]
    assert not h.mouth.orders[0].asks


@pytest.mark.parametrize("lang", sorted(TEXT))
def test_his_next_words_read_the_question_they_answer_by_its_id(store, lang):
    """INI-103-T2 — a model that reads the question and then his answer knows what it answers: our line that put the
    question carries its id into TIMELINE (`[question <id>]`, the id OPEN shows ASKED), right before his words, so the
    binding is read, never guessed. Disarm (seen red): `timeline._asks` returning "" → the id is not in the prompt."""
    from conversation.composer import timeline, view_from
    from tests.conversation.unit.convkit import ACCT
    h = _asks(store, "w_send it to Ana?", TEXT[lang])
    h.typed("w_go ahead", 5000)
    h.settle()
    view = view_from(h.store.snapshot(ACCT), prefix="", now_ms=h.clock.now_ms())
    turns = timeline.layer([], -1, list(view.turns), [], h.clock.now_ms(), h.conv.cfg, 0)
    said = [(t.role, t.text) for t in turns]
    assert ("agent", "w_send it to Ana? [question ask-7]") in said, said
    asked = said.index(("agent", "w_send it to Ana? [question ask-7]"))
    assert said[asked + 1] == ("user", said[asked + 1][1]) and "w_go ahead" in said[asked + 1][1], said


def test_open_names_the_waiting_question_by_the_id_timeline_carries():
    """The other half: OPEN shows the waiting task `ASKED as question <id>`, the id our line in TIMELINE ends with.
    Disarm (seen red): drop `qid` in `open_block.line` → OPEN shows the question with no id."""
    from nucleo.conversation_host import open_block
    row = {"num": 1, "owner": "worker", "state": "waiting", "title": "w_send", "ask": "w_send it?", "ask_id": "ask-7"}
    assert "ASKED as question ask-7 " in open_block.line(row, 0.0)
