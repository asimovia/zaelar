"""His EXACT answer to the consent question he was told last answers it before the model (node 2.1883, V2-950 P6).

Measured on a hosted session (v3.203): the gate asked «Voy a borrar 10 … ¿Lo borro?», his bare «Sí.» went to the
model, the model called the act again instead of `task_say`, the act came back refused, was called once more, and the
gate asked the same question again — four times, three yeses. Now, while a consent question is OPEN and was the last
thing he was told (`asked_last.last`), his words that ARE one of that row's two declared answers
(`consent_ask.declared_answer`: the whole reply, never a word table) are delivered to that row by the host's route
door (`routing.answered`, through the one answer door `switchboard.act.deliver`) before any model; the line said is
the acknowledgement `task_say` gets. Anything else — longer words, no question open, a question not the last thing he
heard — goes to the model, as always.

Over every action a manifest declares `confirm` or `fans_out`, in Spanish and English, «yes» and «no».

Disarm: the route door takes nothing (`answered` → None) → the model is called for his bare yes (red).
"""
from __future__ import annotations

import json
import pathlib

import pytest

from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.circuit import asked_last
from nucleo.conversation_host import routing
from nucleo.request import consent_ask

ENGINE = pathlib.Path(__file__).resolve().parents[4]
ASKED = sorted((p.parent.name, name) for p in ENGINE.glob("widgets/*/manifest.json")
               for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items()
               if isinstance(spec, dict) and (spec.get("confirm") is True or spec.get("fans_out") is True))
ANSWERS = {"es": ["Sí", "No"], "en": ["Yes", "No"]}
SAID = {"es": ("Sí.", "No."), "en": ("Yes.", "No.")}


@pytest.fixture(params=sorted(ANSWERS))
def lang(request, monkeypatch):
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS[request.param]))
    asked_last.reset()
    yield request.param
    asked_last.reset()


@pytest.fixture
def door(monkeypatch):
    """The answer door's last step (it hands the answer to the server loop): recorded, nothing else replaced."""
    got: list = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda ask_id, text, choice=None: got.append((ask_id, text)) or True)
    return got


def _asked(wid: str, action: str, *, told: bool = True) -> str:
    row, ask_id = consent_ask.ask_consent(wid, action, {}, f"¿{action}? / {action}?")
    assert row and ask_id
    asked_last.reset()
    if told:
        asked_last.ours(1.0, 2.0, True, ask_id, turn="T-asked")      # he heard it, in a turn before this one
    return ask_id


def test_there_are_acts_that_ask():
    assert len(ASKED) >= 10, ASKED


@pytest.mark.parametrize("answer", [0, 1], ids=["yes", "no"])
@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_his_exact_answer_is_delivered_to_that_row_before_the_model(lang, door, wid, action, answer):
    ask_id = _asked(wid, action)
    line = routing.answered(SAID[lang][answer])
    assert line, "his exact answer to the open question went to the model"
    assert door == [(ask_id, ANSWERS[lang][answer])], door


def test_other_words_or_no_question_he_heard_go_to_the_model(lang, door):
    wid, action = ASKED[0]
    _asked(wid, action)
    assert routing.answered("Sí, bórralo ya" if lang == "es" else "Yes, delete it now") is None
    assert routing.answered("w_something_else") is None
    asked_last.reset()                                    # the question was never heard (a restart): fail closed
    assert routing.answered(SAID[lang][0]) is None
    assert door == []


@pytest.fixture
def store():
    from conversation.store.memory import MemoryStore
    s = MemoryStore()
    yield s
    s.close()


def test_in_the_manager_his_bare_yes_never_reaches_the_model(lang, store, door):
    from conversation.ports import Done
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    asked_last.reset()
    _asked(*ASKED[0])
    h = Harness(store, grace=False)
    h.conv.route = routing.HostRoute()
    h.model.default = lambda ids: [reply("w9"), Done()]
    h.typed(SAID[lang][0], 0)
    h.settle(3000)
    assert not h.model.calls and len(door) == 1, (h.model.calls, door)
    assert [o.text for o in h.mouth.orders] and h.mouth.orders[0].text != "w9"
    asked_last.reset()


def test_in_the_manager_with_no_open_question_his_yes_goes_to_the_model(lang, store, door):
    from conversation.ports import Done
    from conversation.testing.scripted_model import reply
    from tests.conversation.unit.convkit import Harness
    asked_last.reset()
    h = Harness(store, grace=False)
    h.conv.route = routing.HostRoute()
    h.model.default = lambda ids: [reply("w9"), Done()]
    h.typed(SAID[lang][0], 0)
    h.settle(3000)
    assert len(h.model.calls) == 1 and [o.text for o in h.mouth.orders] == ["w9"] and door == []
