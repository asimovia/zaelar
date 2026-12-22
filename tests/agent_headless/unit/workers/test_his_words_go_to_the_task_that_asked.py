"""INI-103-T14 · the manager routes, the owner reads. His words to a worker's held act are delivered as he said them;
delivering closes that question (nothing asks it again but the worker, with a NEW question); the worker decides by
its playbook, and the send gate lets out only the EXACT act asked, after his words to the question he heard last.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from memory import db as memdb
from memory import embeddings as mememb
from memory import tasks_store as ts
from nucleo.circuit import asked_last, asker
from nucleo.cli import worker_api, worker_api_resume
from nucleo.request import consent_ask

SEND = {"action": "widget_data", "payload": {"widget_id": "mensajeria", "action": "send_to",
                                             "payload": {"contact": "Alba Prueba", "text": "ya estoy en casa"}}}


def _with(**inner):
    return {**SEND, "payload": {**SEND["payload"], "payload": {**SEND["payload"]["payload"], **inner}}}


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    mememb.reset()
    memdb.reset_db()
    memdb.get_db()
    asked_last.reset()
    worker_api._ACTS.clear()
    resumed, ran = [], []

    async def _exec(action, payload, rec):
        ran.append(action)
        return {"ok": True}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda uid, e: resumed.append((uid, dict(e))) or 1)
    yield SimpleNamespace(resumed=resumed, ran=ran)
    worker_api._ACTS.clear()
    asked_last.reset()
    memdb.reset_db()
    mememb.reset()


def _ask():
    now = int(time.time())
    ts.task_put({"id": "b0-7", "goal": "message to Alba", "title": "Message to Alba", "state": "running",
                 "created_at": now - 60, "started_at": now - 60})
    rec = SimpleNamespace(task_id="7", uid="b0-7", native_sid="s", waiting_on="", ask="", ask_corr="", parked=False)
    return worker_api._register_ask(rec, "¿Se lo envío a Alba?", action="widget_data", retained=SEND)


def _answer(ask_id, text):
    return asyncio.run(worker_api.answer(ask_id, text, addressed=True))


def test_his_words_close_the_question_and_resume_its_worker(fresh):
    from tests.agent_headless.unit.heard import heard
    heard(_ask())
    assert _answer(asker.artefact("b0-7")["ask_id"], "Mándasela ya.")
    e = asker.artefact("b0-7")
    assert e["state"] == "answered" and e["result"] == {"ok": False, "undecided": True} and e["heard"]
    assert fresh.ran == [], "his words decide nothing at the door: the worker reads them"
    assert fresh.resumed and fresh.resumed[0][1]["answer"] == "Mándasela ya."
    assert worker_api.open_asks() == [], "delivered: no reminder, relay, reshow or card reads it as open"


def test_the_gate_lets_out_only_the_exact_act_asked_after_he_heard_it(fresh):
    from tests.agent_headless.unit.heard import heard
    heard(_ask())
    _answer(asker.artefact("b0-7")["ask_id"], "Mándasela ya.")
    assert consent_ask.released_by_his_words("b0-7", SEND)
    assert not consent_ask.released_by_his_words("b0-7", _with(text="llego en diez minutos")), "another text: a new question"
    assert not consent_ask.released_by_his_words("b0-7", _with(contact="Bruno Prueba")), "another recipient: a new question"


def test_words_before_he_heard_the_question_release_nothing(fresh):
    _answer(_ask(), "Mándasela ya.")                    # never said to him (C13c)
    assert not asker.artefact("b0-7").get("heard")
    assert not consent_ask.released_by_his_words("b0-7", SEND)


def test_his_no_releases_nothing(fresh):
    from tests.agent_headless.unit.heard import heard
    heard(_ask())
    _answer(asker.artefact("b0-7")["ask_id"], consent_ask.yes_no()[1])
    assert fresh.ran == [] and not consent_ask.released_by_his_words("b0-7", SEND)


def test_the_manager_names_the_task_and_hands_over_his_words_only():
    root = Path(__file__).resolve().parents[4]
    d = json.loads((root / "nucleo/conversation_host/declared.json").read_text())
    assert set(d["acts"]["task_say"]["schema"]["properties"]) == {"task", "text"}
    assert not {"answer_reading", "answer_certainty", "answer_veto", "revision_scope"} & set(d)
    assert not hasattr(asked_last, "again"), "nothing but its worker asks a question again"


@pytest.mark.parametrize("heard_first", [True, False])
def test_the_exit_door_runs_on_his_words_only_the_act_he_heard(fresh, monkeypatch, heard_first):
    from nucleo.workers import exit_gate
    from tests.agent_headless.unit.heard import heard
    from widgets import contract
    monkeypatch.setattr(contract, "would_refuse", lambda *a, **k: None)
    monkeypatch.setattr(exit_gate, "his_rule", lambda cls: "ask")
    monkeypatch.setattr(exit_gate, "asks_by_itself", lambda *a: True)
    ask_id = _ask()
    if heard_first:
        heard(ask_id)
    _answer(ask_id, "Mándasela ya.")
    rec = SimpleNamespace(task_id="7", uid="b0-7", playbook_chosen="message", started=time.time(), depth=0,
                          trace_id="", surface="", sheet="", mandate={}, reading=None, heard=[], own_words=True)
    same = exit_gate.leave(rec, "widget_data", SEND["payload"]).verdict
    assert same == ("released" if heard_first else "ask")
    assert exit_gate.leave(rec, "widget_data", _with(text="llego en diez minutos")["payload"]).verdict == "ask"


def test_with_two_sends_pending_his_words_go_only_to_the_question_he_heard_last(fresh, monkeypatch):
    """Two held sends; he heard the second last. Words routed to the first are not delivered: the model is told whose
    question he heard last. Disarm: `acts_tasks._heard_later` → None → the first task takes them → red."""
    from nucleo.conversation_host import acts_tasks, routing
    from tests.agent_headless.unit.heard import heard
    first = _ask()
    now = int(time.time())
    ts.task_put({"id": "b0-8", "goal": "message to Bruno", "title": "Message to Bruno", "state": "running",
                 "created_at": now - 30, "started_at": now - 30})
    rec = SimpleNamespace(task_id="8", uid="b0-8", native_sid="s", waiting_on="", ask="", ask_corr="", parked=False)
    second = worker_api._register_ask(rec, "¿Se lo envío a Bruno?", action="widget_data", retained=_with(contact="Bruno Prueba"))
    from tests.agent_headless.unit.heard import told
    told(first)
    heard(second)
    monkeypatch.setitem(routing._last, "said", "Mándasela ya.")
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **k:
                        asyncio.run(worker_api.answer(a, t, choice=choice, addressed=True)))
    wrong = acts_tasks._say({"task": "b0-7"})
    assert not wrong.data.get("delivered") and wrong.data["reason"] == "not_last" and wrong.data["heard_last"] in ("b0-8", "#8") and "task_say" in wrong.data["do"]
    assert asker.artefact("b0-7")["state"] == "pending" and not fresh.resumed
    right = acts_tasks._say({"task": "b0-8"})
    assert right.data.get("delivered") and fresh.resumed[-1][0] == "b0-8"
    again = acts_tasks._say({"task": "b0-7"})    # #8's question closed: the last told is still not #7's
    assert not again.data.get("delivered") and again.data["reason"] == "not_last" and asker.artefact("b0-7")["state"] == "pending"


def test_typed_with_two_open_the_last_told_is_heard_and_its_exact_act_leaves(fresh, monkeypatch):
    """Typed, two questions open: the sealed reader names no owner (`last` False), yet the last question told is the
    one he answered, so its exact act is released. Disarm: `asked_last.told_last` → None → nothing leaves → red."""
    from nucleo.circuit import asked_last
    from nucleo.conversation_host import acts_tasks, routing
    from tests.agent_headless.unit.heard import he_speaks, told
    first = _ask()
    now = int(time.time())
    ts.task_put({"id": "b0-8", "goal": "message to Bruno", "title": "Message to Bruno", "state": "running",
                 "created_at": now - 30, "started_at": now - 30})
    rec = SimpleNamespace(task_id="8", uid="b0-8", native_sid="s", waiting_on="", ask="", ask_corr="", parked=False)
    bruno = _with(contact="Bruno Prueba")
    second = worker_api._register_ask(rec, "¿Se lo envío a Bruno?", action="widget_data", retained=bruno)
    told(first)
    told(second)
    he_speaks()
    monkeypatch.setattr(asked_last, "last", lambda *a, **k: False)
    monkeypatch.setitem(routing._last, "said", "Mándasela ya.")
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **k:
                        asyncio.run(worker_api.answer(a, t, choice=choice, addressed=True)))
    assert acts_tasks._say({"task": "b0-8"}).data.get("delivered")
    assert consent_ask.released_by_his_words("b0-8", bruno) and not consent_ask.released_by_his_words("b0-7", SEND)


def test_the_manager_is_handed_back_to_the_last_question_told_when_no_sealed_reader_names_one(fresh, monkeypatch):
    """Typed with two open, the sealed reader names no question; the hand-back still names the last one told, so the
    manager routes to it instead of asking him itself. Disarm: drop the `told_last` fallback in `heard_open` → "" → red."""
    from nucleo.circuit import asked_last
    from nucleo.conversation_host import routing
    from tests.agent_headless.unit.heard import told
    first = _ask()
    now = int(time.time())
    ts.task_put({"id": "b0-8", "goal": "message to Bruno", "title": "Message to Bruno", "state": "running",
                 "created_at": now - 30, "started_at": now - 30})
    rec = SimpleNamespace(task_id="8", uid="b0-8", native_sid="s", waiting_on="", ask="", ask_corr="", parked=False)
    second = worker_api._register_ask(rec, "¿Se lo envío a Bruno?", action="widget_data", retained=_with(contact="Bruno Prueba"))
    told(first)
    told(second)
    monkeypatch.setattr(asked_last, "last", lambda *a, **k: False)
    assert routing.HostRoute.heard_open(object.__new__(routing.HostRoute), "acc") in ("#8", "#b0-8")


def test_a_group_spares_no_worker_question_that_was_not_told_last(fresh, monkeypatch):
    """The model sent «send it now» to «1, 2»: a group is no exemption for a worker's question — only the last told
    takes his words; the other stays shown, nothing resumes it to ask again. Disarm: a group spares every row → red."""
    from nucleo.conversation_host import acts_tasks, routing
    from tests.agent_headless.unit.heard import he_speaks, told
    first = _ask()
    now = int(time.time())
    ts.task_put({"id": "b0-8", "goal": "message to Bruno", "title": "Message to Bruno", "state": "running",
                 "created_at": now - 30, "started_at": now - 30})
    rec = SimpleNamespace(task_id="8", uid="b0-8", native_sid="s", waiting_on="", ask="", ask_corr="", parked=False)
    second = worker_api._register_ask(rec, "¿Se lo envío a Bruno?", action="widget_data", retained=_with(contact="Bruno Prueba"))
    told(first)
    told(second)
    he_speaks()
    monkeypatch.setitem(routing._last, "said", "Mándasela ya.")
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **k:
                        asyncio.run(worker_api.answer(a, t, choice=choice, addressed=True)))
    acts_tasks._say({"task": "b0-7, b0-8"})
    assert [r[0] for r in fresh.resumed] == ["b0-8"] and asker.artefact("b0-7")["state"] == "pending", fresh.resumed
