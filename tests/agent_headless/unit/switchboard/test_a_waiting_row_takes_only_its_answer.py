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
def waiting(door, monkeypatch):
    from nucleo.cli import worker_api_resume
    ts.task_put({"id": "r-1", "goal": "Arrange a visit", "state": "running", "created_at": int(time.time())})
    rec = SimpleNamespace(task_id="1", uid="r-1")
    taken: list = []
    monkeypatch.setattr(worker_api_resume, "resume_soon",
                        lambda uid, e: taken.append((e["ask_id"], e["aside"], False)) or 1)
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, **k: taken.append((a, t, k.get("changes"))) or True)
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))

    def ask(lang: str, question: str, options=None):
        monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
        p = {"key": "r-1", "dispatch": "", "title": "a table", "state": board.WAITING, "question": question,
             "ask_id": "ask-1", "since": 1}
        monkeypatch.setattr(board, "open_processes", lambda: [p])

        def say(words: str, **verdict):
            assert worker_api._register_ask(rec, question, options=options, ask_id="ask-1") == "ask-1"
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


@pytest.mark.parametrize("lang", sorted(NOT_AN_ANSWER))
def test_progress_words_reach_the_worker_and_never_spend_its_question(door, lang):
    """`reads: neither` («how is it going?») wakes its worker with the words, ASIDE: the question stays open, nothing is
    filed as answered, and the worker that puts it again gets the SAME id — two of them never exhaust it; only the same
    question answered twice does (N5). Disarm: the aside taken as its answer → filed, and the bound refuses the
    worker's question once the two real answers come → red."""
    from nucleo.switchboard import act
    uid = "b0-1"
    ts.task_put({"id": uid, "goal": "Arrange a visit", "state": "running", "created_at": int(time.time())})
    rec = SimpleNamespace(task_id="1", uid=uid)
    aid = worker_api._register_ask(rec, "When?")
    for words in NOT_AN_ANSWER[lang]:
        assert worker_api._register_ask(rec, "When?") == aid, "the question that stood came back with a new id"
        assert act.deliver({"key": uid, "state": board.WAITING, "ask_id": aid}, words, reads=act.NEITHER)
        assert door.resumed[-1][0] == uid and not door.resumed[-1][1]["answer"], "taken as his answer"
        assert asker.artefact(uid)["state"] == "pending" and not asker.answered(uid), "his words spent the question"
    for words in ("Tuesday", "Tuesday morning"):
        aid = worker_api._register_ask(rec, "When?")
        assert aid and asyncio.run(worker_api.answer_task(uid, aid, words))
    assert not worker_api._register_ask(rec, "When?"), "the same question, answered twice, asked a third time"
    assert not door.ran


def test_the_managers_neither_is_handed_aside_and_only_it(monkeypatch):
    """Only `reads: neither` with no proven answer goes aside; an answer, a change or a proven yes goes to the answer
    door. Disarm: the aside dropped from `switchboard/act.deliver` → a progress question reaches the answer door → red."""
    from nucleo.switchboard import act
    aside, door_ = [], []
    monkeypatch.setattr(act, "_aside", lambda a, t: aside.append(t) or True)
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, **k: door_.append(t) or True)
    p = {"key": "r-1", "state": board.WAITING, "ask_id": "ask-1"}
    for n, reads in enumerate((act.NEITHER, act.ANSWERS, act.CHANGES, "")):
        assert act.deliver(p, f"w{n}", reads=reads)
    assert act.deliver(p, "yes", reads=act.NEITHER, proven="yes")       # a proven yes is an answer, whatever the read
    assert aside == ["w0"] and door_ == ["w1", "w2", "w3", "yes"]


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


@pytest.mark.parametrize("state", ["failed", "cancelled"])
def test_a_commission_that_ended_before_its_worker_started_retires_its_question(door, state):
    """The early exits of the start door (`ledger.ended_early`: provider chain asleep, cancelled in the pool queue)
    end the row through `settle` like every ending. Disarm: `waits.closed` out of `circuit._settle_row` → the
    question stays pending on an ended row and a late pick is taken → red (this test and the one above)."""
    from nucleo.circuit import ledger
    aid = _held("b0-1")
    ledger.ended_early(SimpleNamespace(uid="b0-1", result_summary=""), state=state)
    assert ts.task_get("b0-1")["state"] == state and asker.artefact("b0-1")["state"] == "closed"
    assert not asyncio.run(worker_api.answer_task("b0-1", aid, "Yes"))
    assert not door.ran and not door.resumed


def test_muting_only_the_selected_question_keeps_it_pending(door, monkeypatch):
    uid = "b0-1"
    aid = _held(uid)
    _held("b0-2")
    monkeypatch.setattr(acts_tasks, "numbered", lambda _: None)
    from nucleo.switchboard import act
    monkeypatch.setattr(act, "deliver", lambda *a, **k: pytest.fail("muting delivered an answer"))
    process = {"key": uid, "state": board.WAITING, "ask_id": aid, "gen": asker.artefact(uid)["gen"], "question": "Proceed?"}
    monkeypatch.setattr(board, "open_processes", lambda: [process])
    result = acts_tasks._say_one(uid, {"mute_reminders": True})
    assert result.data == {"muted": aid}
    assert asker.artefact(uid)["reminder"]["enabled"] is False
    assert asker.artefact(uid)["state"] == "pending"
    assert asker.artefact("b0-2").get("reminder", {}).get("enabled", True)
    assert not door.ran and not door.resumed


@pytest.mark.parametrize("fault", ["read", "row", "write", "claimed", "replace", "launch"])
def test_failed_progress_input_is_never_an_answer(door, monkeypatch, fault):
    from nucleo.circuit import answer_claim, ledger
    from nucleo.cli import worker_api_answer, worker_api_resume
    from nucleo.switchboard import act
    uid = "w_wait"
    ts.task_put({"id": uid, "goal": "Arrange a visit", "state": "running", "created_at": int(time.time())})
    aid = worker_api._register_ask(SimpleNamespace(task_id="1", uid=uid), "When?")
    p = {"key": uid, "state": board.WAITING, "ask_id": aid}
    before = ts.task_get(uid)
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: pytest.fail("progress treated as an answer"))
    if fault == "read":
        monkeypatch.setattr(worker_api_answer, "_entry", lambda *a: None)
    elif fault == "row":
        monkeypatch.setattr(ledger, "get", lambda uid: None)
    elif fault == "write":
        monkeypatch.setattr(ts, "artifact_move", lambda *a, **k: None)
    elif fault == "claimed":
        assert answer_claim.claim(uid, aid, channel="screen")[0]
    elif fault == "replace":
        resume = ledger.resumed

        def replaced(key, **kw):
            assert asker.ask(uid, {"ask_id": aid, "question": "Where?"}) == aid
            return resume(key, **kw)
        monkeypatch.setattr(ledger, "resumed", replaced)
    else:
        monkeypatch.setattr(worker_api_resume, "resume_soon", lambda *a: 0)
    assert not act.deliver(p, "How is it going?", reads=act.NEITHER)
    assert not door.resumed and not door.ran and not asker.answered(uid)
    after = ts.task_get(uid)
    assert after["state"] == "waiting" and after["ask_id"] == aid
    assert after["deadline"] == before["deadline"]
    if fault == "replace":
        assert asker.artefact(uid)["question"] == "Where?"


@pytest.mark.parametrize("stage", ["resume", "launch"])
def test_the_answer_after_a_failed_aside_reaches_the_worker(door, monkeypatch, stage):
    from nucleo.circuit import ledger
    from nucleo.cli import worker_api_resume
    from nucleo.switchboard import act
    uid = "w_follow"
    ts.task_put({"id": uid, "goal": "Arrange a visit", "state": "running", "created_at": int(time.time())})
    aid = worker_api._register_ask(SimpleNamespace(task_id="1", uid=uid), "When?")
    with monkeypatch.context() as patch:
        if stage == "resume":
            patch.setattr(ledger, "resumed", lambda *a, **k: False)
        else:
            patch.setattr(worker_api_resume, "resume_soon", lambda *a: 0)
        assert not act.deliver({"key": uid, "state": board.WAITING, "ask_id": aid}, "w_progress", reads=act.NEITHER)
    assert asyncio.run(worker_api.answer_task(uid, aid, "w_answer"))
    [(key, entry)] = door.resumed
    brief = worker_api_resume.context_for(ts.task_get(key), entry)["resume"]["rebrief"]
    assert "w_answer" in brief and "w_progress" not in brief
    assert not asker.artefact(uid).get("aside")


@pytest.mark.parametrize("fault", ["unreadable", "different", "claimed", "failed", "expired", "running", "queued"])
def test_an_unavailable_mute_never_delivers_words(door, monkeypatch, fault):
    from nucleo import dispatch
    from nucleo.circuit import answer_claim
    from nucleo.queue.sweep import CARRIED
    from nucleo.switchboard import act
    uid = "b0-1"
    aid = _held(uid)
    process = {"key": uid, "state": board.WAITING, "ask_id": aid, "gen": asker.artefact(uid)["gen"], "question": "Proceed?"}
    monkeypatch.setattr(acts_tasks, "numbered", lambda _: None)
    monkeypatch.setattr(board, "open_processes", lambda: [process])
    monkeypatch.setattr(act, "deliver", lambda *a, **k: pytest.fail("muting answered a question"))
    monkeypatch.setattr(dispatch, "relay_his_words", lambda *a: pytest.fail("muting relayed an instruction"))
    if fault == "unreadable":
        monkeypatch.setattr(asker, "artefact", lambda key: {})
    elif fault == "different":
        process["ask_id"] = "w_old"
    elif fault == "claimed":
        assert answer_claim.claim(uid, aid, channel="screen")[0]
    elif fault == "failed":
        monkeypatch.setattr(ts, "artifact_move", lambda *a, **kw: None)
    elif fault == "expired":
        ts.task_patch(uid, deadline=1)
    elif fault == "running":
        process.update(state=board.RUNNING, ask_id="", question="", dispatch="w_work")
    else:
        row = dict(id=uid, num=1, owner=next(iter(CARRIED)), state="queued")
        monkeypatch.setattr(acts_tasks, "numbered", lambda _: row)
        monkeypatch.setattr(board, "open_processes", lambda: [])
    result = acts_tasks._say_one(uid, {"mute_reminders": True})
    assert result.status == "failed" and "muted" not in result.data
    assert ts.artifact_get(uid, asker.ASK_SLOT)["reminder"]["enabled"]
    assert not door.ran and not door.resumed


def test_a_batch_mute_reports_only_saved_questions(door, monkeypatch):
    from nucleo.switchboard import act
    ids = {uid: _held(uid) for uid in ("b0-1", "b0-2")}
    ts.task_patch("b0-2", deadline=1)
    monkeypatch.setattr(acts_tasks, "numbered", lambda _: None)
    monkeypatch.setattr(act, "deliver", lambda *a, **k: pytest.fail("muting answered a question"))
    result = acts_tasks._say({"task": list(ids), "mute_reminders": True})
    assert result.status == "failed" and result.data["muted"] == [ids["b0-1"]]
    assert not result.data.get("delivered") and result.data["not_taken"][0]["task"] == "b0-2"
    assert not asker.artefact("b0-1")["reminder"]["enabled"]
    assert asker.artefact("b0-2")["reminder"]["enabled"]


@pytest.mark.parametrize("reuse", [False, True])
def test_mute_all_cannot_follow_a_replacement(door, monkeypatch, reuse):
    uid = "b0-1"
    aid = _held(uid)
    original = board.open_processes
    selected = original()
    assert asker.ask(uid, {"ask_id": aid if reuse else "w_other", "question": "Where?"})
    views = [selected]
    monkeypatch.setattr(board, "open_processes", lambda: views.pop() if views else original())
    result = acts_tasks._say({"task": "all", "mute_reminders": True})
    assert result.status == "failed" and "muted" not in result.data
    assert asker.artefact(uid)["reminder"]["enabled"]
    assert not door.ran and not door.resumed


@pytest.mark.parametrize("lang,words", [("es", "¿Ya lo enviaste?"), ("en", "Did it go through?")])
def test_status_goes_aside_while_consent_is_pending(door, monkeypatch, lang, words):
    from conversation.manager import before_model
    from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (
        _to_held, _say_to,
    )
    p = _to_held(monkeypatch, door, lang)
    uid = p["key"]
    entry = asker.artefact(uid)
    state = before_model.observation.set({"typed": True})
    proof = before_model.Answer(entry["ask_id"], entry["gen"], words, "not_an_answer", "aside")
    token = before_model.answer.set(proof)
    try:
        result = _say_to(p, words, monkeypatch, reads="neither")
    finally:
        before_model.answer.reset(token)
        before_model.observation.reset(state)
    assert result.status == "ok" and result.data["delivered"]
    owner, receipt = door.resumed[-1]
    assert owner == uid and receipt["aside"] == words and not receipt["answer"]
    assert asker.artefact(uid)["gen"] == entry["gen"] and asker.artefact(uid)["state"] == "pending"
    assert not door.ran and not asker.answered(uid)
