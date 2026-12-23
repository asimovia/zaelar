"""His answer to the consent question he heard last reaches it, or the reply says it did not (V2-965 live test).

Live, a worker held a send and asked «¿Se lo mando?»; he answered «Sí, mándalos.» a second later. Longer than a
declared answer, the words went to the model (right: `routing.answered` takes only the whole declared answer), which
replied «Hecho.» with no act — the question stayed open, nothing was sent, and «done» was said with no receipt. The
host already reads which question he heard last (`asked_last`); the manager now asks it (`Route.heard_open`): a reply
in a run with no act while that question waits is handed back ONCE with its `#n` — `task_say` it, or ask what is
missing. Never his words: the measure is the open row and what he heard last.

Varied: a reply with no act (handed back, the second reply said), a reply twice (the second is said, never a loop),
words about something else (C13: the reason leaves room for it — answered, the question stays open, untouched),
an act in the run (no hand-back), a read only (still handed back), no question open (as ever), a route without the
door (as ever).

Disarm: drop the `_question_open` branch in `conversation/manager/order._command` → the first case goes red.
"""
from __future__ import annotations

from conversation.ports import Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness


class _Route:
    def __init__(self, open_n="#79"):
        self.open_n = open_n

    async def take(self, account, text):
        return None

    def heard_open(self, account):
        return self.open_n


def _run(store, rounds, route):
    h = Harness(store, grace=False)
    h.conv.route = route
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    reasons = [res.data.get("reason", "") for c in h.model.calls for _c, res in (c.prompt.steps or [])
               if isinstance(res.data, dict)]
    return [o.text for o in h.mouth.orders], reasons


def test_a_reply_with_no_act_while_his_question_waits_is_handed_back_once(store):
    said, reasons = _run(store, [[reply("w_done"), Done()], [reply("w9"), Done()]], _Route())
    assert said == ["w9"], said                                        # «done» with nothing done was never said
    assert any(r.startswith("#79 is still waiting") for r in reasons), reasons


def test_handed_back_once_never_a_loop(store):
    said, reasons = _run(store, [[reply("w_done"), Done()]], _Route())
    assert said == ["w_done"] and sum(r.startswith("#79") for r in reasons) == 1, (said, reasons)


def test_an_act_in_the_run_is_not_handed_back(store):
    said, _ = _run(store, [[ToolCall("t1", "agenda_add", {"x": 1})], [reply("w9"), Done()]], _Route())
    assert said == ["w9"]


def test_a_read_only_run_is_still_handed_back(store):
    said, reasons = _run(store, [[ToolCall("t1", "search", {"q": "w"})], [reply("w_done"), Done()],
                                 [reply("w9"), Done()]], _Route())
    assert "w_done" not in said and any(r.startswith("#79") for r in reasons), (said, reasons)


def test_no_question_open_answers_as_ever(store):
    said, reasons = _run(store, [[reply("w9"), Done()]], _Route(""))
    assert said == ["w9"] and not any(r.startswith("#") for r in reasons)


def test_a_route_without_the_door_answers_as_ever(store):
    class _Old:
        async def take(self, account, text):
            return None
    said, _ = _run(store, [[reply("w9"), Done()]], _Old())
    assert said == ["w9"]


def test_words_about_something_else_are_answered_and_the_question_stays_open(store):
    """C13: his words on another subject are answered; the question is left open, never forced (the reason says so)."""
    said, reasons = _run(store, [[reply("w_other"), Done()], [reply("w_other"), Done()]], _Route())
    (why,) = [r for r in reasons if r.startswith("#79")]
    assert "something else, answer that and leave #79 open" in why, why
    assert said == ["w_other"], said                                   # said after the one hand-back, no act forced



def test_a_reply_that_asks_him_itself_is_handed_back_saying_only_its_task_asks(store):
    """INI-103-T14: with a task's question open the manager never asks him about it itself: its own question (no act)
    is handed back saying the question is its task's, and the reply that follows is said."""
    said, reasons = _run(store, [[reply("w_ask_it_myself", needs_input=True), Done()], [reply("w9"), Done()]], _Route())
    assert said == ["w9"], said
    (why,) = [r for r in reasons if r.startswith("#79")]
    assert "only its task asks" in why, why


def test_a_second_reply_that_still_asks_him_is_counted(store):
    """One repair round only: when the reply after the hand-back still asks him itself, an event says so, so the
    observability counts it. Disarm: drop the `asked_after_hand_back` emit in `order._command` → red."""
    h = Harness(store, grace=False)
    h.conv.route = _Route()
    rounds = [[reply("w_ask", needs_input=True), Done()], [reply("w_ask_again", needs_input=True), Done()]]
    h.model.default = lambda ids: rounds[min(len(h.model.calls) - 1, len(rounds) - 1)]
    h.typed("w1 w2", 10)
    h.settle(2000)
    got = [p for _k, _lab, p in h.tel.events if isinstance(p, dict) and p.get("command") == "asked_after_hand_back"]
    assert got and got[0].get("task") == "#79", got
