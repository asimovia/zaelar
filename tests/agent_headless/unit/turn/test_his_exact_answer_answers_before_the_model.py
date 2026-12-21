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

Through the one answer door, so E1 holds here too: the host's yes is written `approved` on the row before its act
runs, and a second yes runs nothing.

Disarms: the route door takes nothing (`answered` → None) → the model is called for his bare yes (red); `approved` not
written before the act (E1's own disarm) → red here too.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.circuit import asked_last
from tests.agent_headless.unit.heard import heard, told
from nucleo.cli import worker_api
from nucleo.conversation_host import routing
from nucleo.request import consent_ask
from tests.agent_headless.unit.workers.test_an_irreversible_act_waits_for_his_yes_on_its_row import world  # noqa: F401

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
    from nucleo.circuit import asker
    read, receipts = asker.artefact, {}

    def acknowledge(ask_id, text, choice=None, *, observed, **kw):
        uid, entry = observed
        assert entry["ask_id"] == ask_id
        got.append((ask_id, text, choice))
        if choice is None:
            return True
        receipts[uid] = {**entry, "decision": ("yes", "no")[choice],
                         "claim": {"state": "done", "receipts": {"started": True}}}
        return True

    monkeypatch.setattr(worker_api, "answer_soon", acknowledge)
    monkeypatch.setattr(asker, "artefact", lambda uid: receipts.get(uid) or read(uid))
    return got


def _asked(wid: str, action: str, *, told: bool = True) -> str:
    row, ask_id = consent_ask.ask_consent(wid, action, {}, f"¿{action}? / {action}?")
    assert row and ask_id
    asked_last.reset()
    if told:
        heard(ask_id)                                    # the mouth delivered it, then he spoke (P3)
    return ask_id


def test_there_are_acts_that_ask():
    assert len(ASKED) >= 10, ASKED


@pytest.mark.parametrize("answer", [0, 1], ids=["yes", "no"])
@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_his_exact_answer_is_delivered_to_that_row_before_the_model(lang, door, wid, action, answer):
    ask_id = _asked(wid, action)
    line = routing.answered(SAID[lang][answer])
    assert line, "his exact answer to the open question went to the model"
    assert door == [(ask_id, SAID[lang][answer], answer)], door   # his words, with the host's proof as the pick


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
    question = _asked(*ASKED[0])
    h = Harness(store, grace=False)
    h.conv.route = routing.HostRoute()
    h.model.default = lambda ids: [reply("w9"), Done()]
    h.typed(SAID[lang][0], int(asked_last.told_at(question) * 1000) + 1)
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


@pytest.mark.parametrize("lang", sorted(ANSWERS))
def test_a_host_taken_yes_is_approved_before_its_act_runs_and_a_second_runs_nothing(world, monkeypatch, lang):
    """Through the ONE answer door (E1, #373): the host's «Sí.» writes `approved` on the row before its act runs, the act
    runs once, and a second «Sí.» finds the question spent — nothing runs again."""
    import asyncio
    from nucleo.acts import data_ops
    from nucleo.circuit import asker, waits
    from nucleo.cli import worker_api_answer as wa
    from tests.agent_headless.unit.workers.test_an_irreversible_act_waits_for_his_yes_on_its_row import _ask
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS[lang]))
    asked_last.reset()
    row, ask_id = _ask(world, lang)
    heard(ask_id)
    states, ran = [], []

    async def _dispatch(wid, action, payload, **kw):
        states.append(asker.artefact(row).get("state"))
        ran.append((wid, action))
        return {"ok": True}
    monkeypatch.setattr(data_ops, "dispatch_and_report", _dispatch)
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, c=None, choice=None, **_k: asyncio.run(wa.answer(a, t, choice=c if c is not None else choice)))
    assert routing.answered(SAID[lang][0]), "the host did not take his exact yes"
    assert ran == [("agenda", "clear_all")] and states == [waits.APPROVED], (ran, states)
    routing.answered(SAID[lang][0])
    assert ran == [("agenda", "clear_all")], "a second yes ran the act again"
    asked_last.reset()


@pytest.mark.parametrize("lang", sorted(ANSWERS))
def test_the_acknowledgement_noted_before_the_answer_lands_never_loses_the_yes(world, monkeypatch, lang):
    """Sandbox pass 13 (3 of 12): the answer door runs in the background, and by then the mouth had noted the
    acknowledgement — the question was no longer «the last said», the yes came out undecided and vanished. The host
    already proved it at `take`: it hands that proof on as the declared pick, so «last said» is checked ONCE. Forced
    here: the acknowledgement is noted between the take and the answer; the act still runs once."""
    import asyncio
    from nucleo.acts import data_ops
    from nucleo.cli import worker_api_answer as wa
    from tests.agent_headless.unit.workers.test_an_irreversible_act_waits_for_his_yes_on_its_row import _ask
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS[lang]))
    asked_last.reset()
    row, ask_id = _ask(world, lang)
    heard(ask_id)
    ran, later = [], []

    async def _dispatch(wid, action, payload, **kw):
        ran.append((wid, action))
        return {"ok": True}
    monkeypatch.setattr(data_ops, "dispatch_and_report", _dispatch)
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, c=None, choice=None, **_k: later.append((a, t, c if c is not None else choice)) or wa.refusal(a, t, later[-1][2]) == "")   # runs later
    assert routing.answered(SAID[lang][0]) == "", "taken silently until there is a start receipt"
    assert later == [(ask_id, SAID[lang][0], 0)] and not ran
    told("")                                                       # the mouth notes «Sí…» BEFORE the answer lands
    assert not asked_last.last(ask_id), "the race is not forced: the question is still the last said"
    for a, t, c in later:
        asyncio.run(wa.answer(a, t, choice=c))
    assert ran == [("agenda", "clear_all")], "the yes was lost once the acknowledgement was noted"
    asked_last.reset()


def test_an_answer_the_door_does_not_take_leaves_its_event(world, monkeypatch):
    """Never a silent drop: a background answer the door refuses says why (`answer not taken`)."""
    import asyncio
    from nucleo.cli import worker_api_answer as wa
    from tests.agent_headless.unit.workers.test_an_irreversible_act_waits_for_his_yes_on_its_row import _ask
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS["en"]))
    asked_last.reset()
    _row, ask_id = _ask(world, "en")
    seen = []
    monkeypatch.setattr(wa, "_refused", lambda a, why, **k: seen.append((a, why)))
    assert asyncio.run(wa.answer(ask_id, "Yes, clear it")) is False   # not a declared answer: undecided
    assert seen == [(ask_id, wa.UNDECIDED)], seen
