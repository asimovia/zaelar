"""The same act asked again is ONE question, never a second row (node 2.1829, CRIT-C13d).

V2-950 C2, a regression #364 made visible in the sandbox: confirming «clear the list» never ended. `_ask` opened a NEW
row each time the model repeated the act; each new question displaced the old one as «the last», and handing the old
one back displaced the new one — with two rows open, no question was ever the last one when his yes came. Now an act
whose open question waits (same card, same action, the same DECLARED fields, case aside — a loose key the model adds
is not another act) reuses that question and notes it said in this turn; another selector value is another question.
C1 stays closed: a yes after a line of ours of another turn still runs nothing.

Over every action a manifest declares `confirm` or `fans_out`, ES and EN.
"""
from __future__ import annotations

import json
import pathlib
from types import SimpleNamespace

import pytest

from tests.agent_headless.unit.heard import he_speaks, heard, told

from nucleo.cli import worker_api
from nucleo.conversation_host import acts_widget, mouth
from nucleo.request import consent_ask
from nucleo.switchboard import board
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (  # noqa: F401
    _lang, _say_to, door)
from tests.agent_headless.unit.switchboard.test_the_models_yes_is_never_his import ASKED, YES, ran  # noqa: F401

ENGINE = pathlib.Path(__file__).resolve().parents[4]


def _declared(wid: str, action: str) -> list[str]:
    return list((json.loads((ENGINE / "widgets" / wid / "manifest.json").read_text("utf-8"))["actions"][action]
                 .get("payload") or {}))


WITH_A_FIELD = [(w, a) for w, a in ASKED if _declared(w, a)]


@pytest.fixture
def asks(monkeypatch):
    from widgets import confirm_gate
    monkeypatch.setattr(confirm_gate, "decide", lambda card, action, payload: {"kind": "ask", "question": f"Shall I {action}?"})


def _open(wid: str, action: str) -> list[dict]:
    return [a for a in worker_api.open_asks()
            if consent_ask._same_act(wid, action, None, (__import__("nucleo.circuit.asker", fromlist=["x"])
                                                         .artefact(a["task_id"]).get("retained") or {}))]


def _process(wid: str, action: str) -> dict:
    a = consent_ask.open_for_widget(wid, action)
    return {"key": a["task_id"], "dispatch": "", "title": action, "state": board.WAITING, "question": a["question"],
            "ask_id": a["ask_id"], "since": 1}


def _payload(wid: str, action: str, value: str = "W_Uno") -> dict:
    return {k: value for k in _declared(wid, action)[:1]}


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_asked_again_it_is_the_same_question_and_his_next_yes_runs_it_once(ran, asks, monkeypatch, wid, action, lang):
    _lang(monkeypatch, lang)
    pay = _payload(wid, action)
    first = acts_widget._ask(wid, action, dict(pay))
    assert first.status == "ok"
    heard(first.data["ask_id"])
    mouth._ours(__import__("time").monotonic(), True, "", SimpleNamespace(text="w_x", request_id="r_other"))
    he_speaks()
    r = _say_to(_process(wid, action), YES[lang], monkeypatch, **{"is": "yes"})
    assert ran == [] and r.status == "failed", "C1: a line of ours came in between — nothing runs"
    again = acts_widget._ask(wid, action, {**{k: v.upper() for k, v in pay.items()}, "confirmar": True})
    assert again.status == "ok" and again.data["asked"] == f"Shall I {action}?"
    assert len(_open(wid, action)) == 1, "the same act asked again opens no second row"
    heard(again.data["ask_id"])                              # its gate said it again; he answered after
    assert _say_to(_process(wid, action), YES[lang], monkeypatch, **{"is": "yes"}).status == "ok"
    assert len(ran) == 1, (wid, action, ran)


@pytest.mark.parametrize("wid, action", WITH_A_FIELD)
def test_another_selector_is_another_question(ran, asks, monkeypatch, wid, action):
    acts_widget._ask(wid, action, _payload(wid, action, "W_Uno"))
    acts_widget._ask(wid, action, _payload(wid, action, "W_Dos"))
    assert len(_open(wid, action)) == 2, "another list is another question"


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_a_yes_in_the_batch_that_says_it_again_runs_nothing_and_the_next_turn_runs_it(ran, asks, monkeypatch, wid,
                                                                                    action, lang):
    """C2, now by causality (P3): the act reused (or handed back) in a batch is said AFTER his words of that batch
    began, so the model's chained `task_say` with his earlier «Sí.» runs nothing; his «Sí.» begun after it runs it once."""
    _lang(monkeypatch, lang)
    pay = _payload(wid, action)
    heard(acts_widget._ask(wid, action, dict(pay)).data["ask_id"])
    mouth._ours(__import__("time").monotonic(), True, "", SimpleNamespace(text="w_x", request_id="r_other"))
    he_speaks()                                              # his «Sí.» begins; the model asks the act again first
    again = acts_widget._ask(wid, action, dict(pay))
    told(again.data["ask_id"])                               # its gate says it — after his words began
    r = _say_to(_process(wid, action), YES[lang], monkeypatch, **{"is": "yes"})
    assert ran == [] and r.status == "failed", "said again after his words began: his yes came before it"
    he_speaks()                                              # his next words
    assert _say_to(_process(wid, action), YES[lang], monkeypatch, **{"is": "yes"}).status == "ok" and len(ran) == 1
