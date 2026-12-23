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


def test_with_two_sends_pending_the_manager_routes_by_identity_and_the_gate_decides(fresh, monkeypatch):
    """Two held sends; the second was the last line of ours before his words. Routed to the first, his words reach it
    (its worker decides, and asks anew — that question becomes the last) but release nothing: it was not what he
    heard last. Routed to the second, its exact act leaves. Disarm: the gate's `heard` check off → the first one's
    send leaves → red."""
    from nucleo.conversation_host import acts_tasks, routing
    from tests.agent_headless.unit.heard import heard, told
    first = _ask()
    now = int(time.time())
    ts.task_put({"id": "b0-8", "goal": "message to Bruno", "title": "Message to Bruno", "state": "running",
                 "created_at": now - 30, "started_at": now - 30})
    rec = SimpleNamespace(task_id="8", uid="b0-8", native_sid="s", waiting_on="", ask="", ask_corr="", parked=False)
    bruno = _with(contact="Bruno Prueba")
    second = worker_api._register_ask(rec, "¿Se lo envío a Bruno?", action="widget_data", retained=bruno)
    told(first)
    heard(second)
    monkeypatch.setitem(routing._last, "said", "Mándasela ya.")
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **k:
                        asyncio.run(worker_api.answer(a, t, choice=choice, addressed=True, heard=k.get("heard"))))
    assert acts_tasks._say({"task": "b0-7"}).data.get("delivered") and fresh.resumed[-1][0] == "b0-7"
    assert not consent_ask.released_by_his_words("b0-7", SEND)
    assert acts_tasks._say({"task": "b0-8"}).data.get("delivered")
    assert consent_ask.released_by_his_words("b0-8", bruno)


def test_a_line_of_ours_between_the_question_and_his_yes_releases_nothing(fresh, monkeypatch):
    """The worker asks «send it?», we then say another line, he says «yes» — to THAT line: his words are not the
    question's answer, so the send never leaves; the last question told only decides where his words are routed.
    Disarm: stamp `heard` also from `asked_last.told_last` (questions only) → the send leaves → red."""
    from nucleo.conversation_host import acts_tasks, routing
    from tests.agent_headless.unit.heard import he_speaks, told
    first = _ask()
    told(first)
    told("")                               # another line of ours, no question: it displaces the question
    he_speaks()
    monkeypatch.setitem(routing._last, "said", "Sí.")
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **k:
                        asyncio.run(worker_api.answer(a, t, choice=choice, addressed=True)))
    acts_tasks._say({"task": "b0-7"})
    assert not consent_ask.released_by_his_words("b0-7", SEND)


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


def test_heard_is_read_where_his_words_enter_not_when_the_door_runs(fresh, monkeypatch):
    """His words entered after the question; our cover line («on it…») sounds before the answer door runs: they were
    still heard, so the exact act leaves. Disarm: `act.deliver` stops passing `heard` → the door reads it late, the
    cover displaced the question → nothing leaves → red."""
    from nucleo.conversation_host import acts_tasks, routing
    from tests.agent_headless.unit.heard import he_speaks, told
    first = _ask()
    told(first)
    he_speaks()
    monkeypatch.setitem(routing._last, "said", "Mándasela ya.")

    def soon(a, t, choice=None, **k):
        told("")                                   # our cover line, delivered before the door runs
        k.pop("wait", None)
        return asyncio.run(worker_api.answer(a, t, choice=choice, addressed=True, heard=k.get("heard")))
    monkeypatch.setattr(worker_api, "answer_soon", soon)
    assert acts_tasks._say({"task": "b0-7"}).data.get("delivered")
    assert consent_ask.released_by_his_words("b0-7", SEND)


@pytest.mark.parametrize("heard_first", [True, False])
def test_confirm_send_after_his_heard_words_runs_exactly_the_act_asked(fresh, monkeypatch, heard_first):
    """«Yes, send it» is not the literal yes: the worker reads it as approval and calls `confirm_send`, which runs the
    retained act EXACTLY as asked (never a call rebuilt by the worker) — only when his words were heard as that
    question's answer; otherwise nothing runs and it asks anew. Disarm: drop the release branch of
    `confirm_retained` → `his_words`, nothing runs → red."""
    from nucleo.cli import worker_api_retained
    from tests.agent_headless.unit.heard import heard
    ask_id = _ask()
    if heard_first:
        heard(ask_id)
    _answer(ask_id, "Yes, send it.")
    calls = []

    async def one(rec, action, payload):
        calls.append((action, payload))
        return {"ok": True, "status": "sent"}
    monkeypatch.setattr(worker_api, "_one_act", one)
    rec = SimpleNamespace(task_id="7", uid="b0-7")
    got = asyncio.run(worker_api_retained.confirm_retained(rec))
    if heard_first:
        assert calls == [(SEND["action"], SEND["payload"])] and got["ok"], (calls, got)
    else:
        assert calls == [] and got["outcome"] == "his_words", got
        # asked again, the act goes back through its own door: a plain question would hold no act (X10 en)
        assert "call the act again unchanged" in got["error"], got


def test_the_resume_after_his_words_hands_the_held_act_to_confirm_send_not_to_an_external_event(fresh):
    """A question's `event` is its consent class (`messaging.send_new`), not an event that satisfied the wait: the
    resume after «Yes, send it» says the act did not run and that `confirm_send` runs it — never «an external event
    satisfied this wait», which sent the worker off to verify a send that never happened. Disarm: drop the `ask_id`
    condition in `worker_api_resume.rebrief` → the event branch answers first → red."""
    from tests.agent_headless.unit.heard import heard
    ask_id = _ask()
    heard(ask_id)
    _answer(ask_id, "Yes, send it.")
    uid, e = fresh.resumed[-1]
    brief = worker_api_resume.rebrief(ts.task_get(uid), e)
    assert "confirm_send" in brief and "did NOT run" in brief and "external event" not in brief, brief
    assert "event" not in worker_api_resume.context_for(ts.task_get(uid), e)


def test_open_marks_the_question_said_last_where_his_unnamed_words_go(fresh):
    """Two questions waiting: OPEN marks the one said last, so his words naming no task go to it (the manager still
    routes by identity when he names one). Disarm: drop the `SAID LAST` mark in `open_block.line` → red."""
    from nucleo.conversation_host import open_block
    from tests.agent_headless.unit.heard import heard, told
    first = _ask()
    now = int(time.time())
    ts.task_put({"id": "b0-8", "goal": "message to Bruno", "title": "Message to Bruno", "state": "running",
                 "created_at": now - 30, "started_at": now - 30})
    rec = SimpleNamespace(task_id="8", uid="b0-8", native_sid="s", waiting_on="", ask="", ask_corr="", parked=False)
    second = worker_api._register_ask(rec, "¿Se lo envío a Bruno?", action="widget_data", retained=_with(contact="Bruno Prueba"))
    told(first)
    heard(second)
    alba, bruno = (open_block.line(ts.task_get(u), time.time()) for u in ("b0-7", "b0-8"))
    assert "SAID LAST" in bruno and "SAID LAST" not in alba, (alba, bruno)


def test_one_call_naming_two_tasks_gives_his_words_only_to_the_question_said_last(fresh, monkeypatch):
    """`task_say` «1, 2» with both workers asking: only the one said last takes his words; the other is not handed
    them, so it does not ask again. Disarm: `_group_takes` returns every task → the first one is resumed too → red."""
    from nucleo.conversation_host import acts_tasks, routing
    from tests.agent_headless.unit.heard import heard, told
    first = _ask()
    now = int(time.time())
    ts.task_put({"id": "b0-8", "goal": "message to Bruno", "title": "Message to Bruno", "state": "running",
                 "created_at": now - 30, "started_at": now - 30})
    rec = SimpleNamespace(task_id="8", uid="b0-8", native_sid="s", waiting_on="", ask="", ask_corr="", parked=False)
    bruno = _with(contact="Bruno Prueba")
    second = worker_api._register_ask(rec, "¿Se lo envío a Bruno?", action="widget_data", retained=bruno)
    told(first)
    heard(second)
    monkeypatch.setitem(routing._last, "said", "Mándasela ya.")
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **k:
                        asyncio.run(worker_api.answer(a, t, choice=choice, addressed=True, heard=k.get("heard"))))
    got = acts_tasks._say({"task": "b0-7, b0-8"})
    assert got.data.get("delivered") and [u for u, _e in fresh.resumed] == ["b0-8"], (got.data, fresh.resumed)
    assert consent_ask.released_by_his_words("b0-8", bruno) and asker.artefact("b0-7")["state"] == "pending"
