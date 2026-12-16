"""Deliver addressed words to the owning worker. Only declared choices grant a held act."""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from memory import tasks_store as ts
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (
    _held, _lang, door,
)
from nucleo.circuit import asker
from nucleo.cli import worker_api
from nucleo.conversation_host import acts_tasks, routing
from nucleo.switchboard import board

FREE = {"es": "¿A las 9:00 o a las 9:30?", "en": "9:00 or 9:30?"}
NOT_AN_ANSWER = {"es": ["¿cómo va?", "¿me estabas preguntando algo?"],
                 "en": ["how is it going?", "were you asking me something?"]}
AN_ANSWER = {"es": "a las nueve y media", "en": "at half past nine"}
YES = {"es": "sí", "en": "yes"}


@pytest.fixture
def waiting(monkeypatch):
    taken: list = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, **k: taken.append((a, t, k.get("changes"))) or True)
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))

    def ask(lang: str, question: str, options=None):
        monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
        p = {"key": "r-1", "dispatch": "", "title": "a table", "state": board.WAITING, "question": question,
             "ask_id": "ask-1", "since": 1}
        monkeypatch.setattr(board, "open_processes", lambda: [p])
        monkeypatch.setattr(asker, "artefact", lambda key: {"ask_id": "ask-1", "question": question,
                                                            **({"options": options} if options else {})})

        def say(words: str, **verdict):
            monkeypatch.setitem(routing._last, "said", words)
            return acts_tasks._say({"task": "r-1", **verdict})
        return say
    return taken, ask


@pytest.mark.parametrize("lang", sorted(FREE))
@pytest.mark.parametrize("verdict", [{"reads": "neither"}, {}])          # neither, or no verdict (doubt)
def test_the_named_worker_receives_even_uncertain_words(waiting, lang, verdict):
    taken, ask = waiting
    say = ask(lang, FREE[lang])
    for words in NOT_AN_ANSWER[lang]:
        r = say(words, **verdict)
        assert r.status == "ok" and r.data["delivered"]
    assert taken == [("ask-1", words, False) for words in NOT_AN_ANSWER[lang]]


@pytest.mark.parametrize("lang", sorted(FREE))
def test_his_answer_and_his_change_reach_it_by_the_managers_verdict(waiting, lang):
    taken, ask = waiting
    say = ask(lang, FREE[lang])
    assert say(AN_ANSWER[lang], reads="answers").status == "ok"
    assert say(AN_ANSWER[lang], reads="changes").status == "ok"
    assert taken == [("ask-1", AN_ANSWER[lang], False), ("ask-1", AN_ANSWER[lang], True)]


@pytest.mark.parametrize("lang", sorted(YES))
def test_one_of_its_declared_answers_is_taken_whatever_the_verdict(waiting, lang):
    taken, ask = waiting
    say = ask(lang, "Shall I?")
    assert say(YES[lang]).status == "ok" and taken == [("ask-1", YES[lang], False)]
    opts = ["la de las 9:30", "la de las 9:00"] if lang == "es" else ["the 9:30 one", "the 9:00 one"]
    say = ask(lang, FREE[lang], options=opts)                               # declared options, by identity
    assert say(opts[0], reads="neither").status == "ok" and taken[-1] == ("ask-1", opts[0], False)


@pytest.mark.parametrize("lang,words", [("en", "I already answered"), ("es", "sí, sí, ya te lo dije")])
def test_named_words_wake_the_worker_without_granting_consent(door, monkeypatch, lang, words):
    _lang(monkeypatch, lang)
    aid = _held("b0-1")
    assert asyncio.run(worker_api.answer_task("b0-1", aid, words))
    assert not asyncio.run(worker_api.answer_task("b0-1", aid, words))
    assert not door.ran and len(door.resumed) == 1
    entry = door.resumed[0][1]
    assert entry["answer"] == words and entry["result"]["undecided"]


def test_two_concurrent_picks_run_one_act(door, monkeypatch):
    _lang(monkeypatch, "en")
    aid = _held("b0-1")

    async def slow(action, payload, rec):
        await asyncio.sleep(0)
        door.ran.append(payload)
        return {"ok": True}

    async def both():
        return await asyncio.gather(*(worker_api.answer_task("b0-1", aid, "Yes") for _ in range(2)))

    monkeypatch.setattr(worker_api, "_exec_allow", slow)
    assert sorted(asyncio.run(both())) == [False, True]
    assert len(door.ran) == len(door.resumed) == 1


def test_third_identical_clarification_is_refused_but_new_details_can_be_asked(door):
    uid = "b0-1"
    ts.task_put({"id": uid, "goal": "Arrange a visit", "state": "running", "created_at": int(time.time())})
    rec = SimpleNamespace(task_id="1", uid=uid)
    for words in ("Tuesday", "Tuesday morning"):
        aid = worker_api._register_ask(rec, "When?")
        assert aid and asyncio.run(worker_api.answer_task(uid, aid, words))
    assert not worker_api._register_ask(rec, "When?")
    assert worker_api._register_ask(rec, "Where?")


@pytest.mark.parametrize("state,why", [("done", ""), ("failed", ""), ("failed", "no_answer"),
                                       ("cancelled", ""), ("cancelled", "ended_early")])
def test_settle_retires_the_question_and_refuses_a_late_pick(door, state, why):
    from nucleo import circuit
    aid = _held("b0-1")
    circuit.settle(row="b0-1", state=state, why=why)
    art = asker.artefact("b0-1")
    assert art["state"] == "closed" and art["outcome"] == ("expired" if why == "no_answer" else "closed")
    assert not asyncio.run(worker_api.answer_task("b0-1", aid, "Yes"))
    assert not door.ran and not door.resumed


def test_muting_only_the_selected_question_keeps_it_pending(door, monkeypatch):
    uid = "b0-1"
    aid = _held(uid)
    _held("b0-2")
    monkeypatch.setattr(acts_tasks, "numbered", lambda _: None)
    from nucleo.switchboard import act
    monkeypatch.setattr(act, "deliver", lambda *a, **k: pytest.fail("muting delivered an answer"))
    process = {"key": uid, "state": board.WAITING, "ask_id": aid, "question": "Proceed?"}
    monkeypatch.setattr(board, "open_processes", lambda: [process])
    result = acts_tasks._say_one(uid, {"mute_reminders": True})
    assert result.data == {"muted": aid}
    assert asker.artefact(uid)["reminder"]["enabled"] is False
    assert asker.artefact(uid)["state"] == "pending"
    assert asker.artefact("b0-2").get("reminder", {}).get("enabled", True)
    assert not door.ran and not door.resumed
