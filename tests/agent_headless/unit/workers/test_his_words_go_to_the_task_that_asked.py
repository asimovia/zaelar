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
