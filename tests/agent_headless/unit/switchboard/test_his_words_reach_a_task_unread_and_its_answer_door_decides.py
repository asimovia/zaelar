"""His words reach a task unread, and only its answer door decides what it held (CRIT-C13, node 2.1826).

The conversation routes: `task_say #n` hands his words to the task as he said them — never the model's text, never
with a reading of them. The answer door bounds the consequence: the act a question retained runs on the screen's
pick, or on a reply that IS one of the question's two declared answers while that question is the last one he was
told and its row is inside its deadline. Anything else runs nothing: it resumes the worker that asked with his
words, or — on a consent question no worker stands behind — leaves the question open and says so to the caller.
"""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from memory import db as memdb
from memory import embeddings as mememb
from memory import tasks_store as ts
from nucleo.circuit import asked_last, asker
from nucleo.cli import worker_api, worker_api_answer, worker_api_resume
from nucleo.switchboard import act, board

YES = {"es": "sí", "en": "yes"}
LONGER = {"es": ["sí, créalo", "venga, mándalo", "¿qué tal va lo del grupo?"],
          "en": ["yes, go ahead", "sure, send it", "how is the group thing going?"]}


@pytest.fixture
def door(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    mememb.reset(), memdb.reset_db(), memdb.get_db()
    worker_api._ACTS.clear()
    asked_last.reset()
    ran, resumed = [], []

    async def _exec(action, payload, rec):
        ran.append(payload)
        return {"ok": True}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda uid, e: resumed.append((uid, dict(e))) or 1)
    from voice import observer
    monkeypatch.setattr(observer, "emit", lambda *a, **k: None)
    yield SimpleNamespace(ran=ran, resumed=resumed)
    worker_api._ACTS.clear()
    memdb.reset_db(), mememb.reset()


def _held(uid: str, question: str = "Shall I create the group «Trip» with Quinn?") -> str:
    """A worker's question on row `uid` that retains an act (one that does not leave: the door's own reading)."""
    now = int(time.time())
    ts.task_put({"id": uid, "goal": "create a group with Quinn called Trip", "title": "Group Trip", "state": "running",
                 "created_at": now - 60, "started_at": now - 60})
    rec = SimpleNamespace(task_id=uid.split("-")[-1], uid=uid, native_sid="s-" + uid, waiting_on="", ask="",
                          ask_corr="", parked=False)
    from nucleo.request.consent_ask import yes_no
    return worker_api._register_ask(rec, question, action="widget_data", options=yes_no(),
                                    retained={"action": "widget_data", "payload": {"note": uid}})


def _lang(monkeypatch, lang: str) -> None:
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "yes_no", lambda: {"es": ["Sí", "No"], "en": ["Yes", "No"]}[lang])


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_declared_answer_to_the_last_question_runs_what_it_held(door, monkeypatch, lang):
    _lang(monkeypatch, lang)
    ask = _held("b0-1")
    assert asyncio.run(worker_api.answer(ask, YES[lang] + ".")) is True
    assert door.ran == [{"note": "b0-1"}] and asker.artefact("b0-1")["state"] == "answered"


@pytest.mark.parametrize("lang, i", [(lang, i) for lang in ("es", "en") for i in range(3)])
def test_any_other_words_run_nothing_and_resume_the_worker_with_them(door, monkeypatch, lang, i):
    _lang(monkeypatch, lang)
    ask = _held("b0-1")
    assert asyncio.run(worker_api.answer(ask, LONGER[lang][i])) is True
    assert door.ran == [], "a reply that is not a declared answer is the worker's to read"
    assert door.resumed and door.resumed[0][1]["answer"] == LONGER[lang][i]
    assert door.resumed[0][1]["result"] == {"ok": False, "unclear": True}


def test_a_bare_yes_after_another_question_of_ours_is_not_this_ones(door):
    """Disarm: `asked_last.last` always true → the older question's act runs on a yes said after a newer one → red."""
    old, new = _held("b0-1"), _held("b0-2", "Shall I send «On my way» to Wren?")
    assert not asked_last.last(old) and asked_last.last(new)
    assert asyncio.run(worker_api.answer(old, "yes")) is True
    assert door.ran == [] and door.resumed[0][0] == "b0-1", "his words go to the worker; nothing ran on them"
    assert asyncio.run(worker_api.answer(new, "yes")) is True
    assert door.ran == [{"note": "b0-2"}]


def test_the_screens_pick_names_its_question_whatever_was_told_after(door):
    old, _new = _held("b0-1"), _held("b0-2", "Shall I send «On my way» to Wren?")
    assert asyncio.run(worker_api.answer_task("b0-1", old, "Yes")) is True
    assert door.ran == [{"note": "b0-1"}]


def test_an_answer_past_the_rows_deadline_runs_nothing(door):
    """Disarm: `refusal` no longer reads the row's deadline → the late yes runs the held act → red."""
    ask = _held("b0-1")
    ts.task_patch("b0-1", deadline=int(time.time()) - 5)
    assert worker_api_answer.refusal(ask) == worker_api_answer.EXPIRED
    assert asyncio.run(worker_api.answer(ask, "yes")) is False
    assert worker_api.answer_soon(ask, "yes") is False
    assert door.ran == [] and door.resumed == [] and asker.artefact("b0-1")["state"] == "pending"


def test_after_a_restart_nothing_is_known_and_nothing_is_refused_for_it(door):
    ask = _held("b0-1")
    asked_last.reset()
    assert asked_last.last(ask)
    assert asyncio.run(worker_api.answer(ask, "yes")) is True and door.ran == [{"note": "b0-1"}]


# ── one question per row: the next one inherits what he has not decided ─────────────────────────────────────────
def _asks_again(uid: str, question: str = "Shall I send it like this?", **kw) -> str:
    rec = SimpleNamespace(task_id=uid.split("-")[-1], uid=uid, native_sid="s-" + uid, waiting_on="", ask="",
                          ask_corr="", parked=False)
    return worker_api._register_ask(rec, question, **kw)


def test_the_workers_next_question_inherits_the_act_he_has_not_decided(door):
    """«Read it to me» answered the exit question and decided nothing; the worker read it and asked again. His yes to
    THAT question runs the act the first one held, once — no third question. Disarm: `_register_ask` inherits nothing
    → his yes answers a question that holds nothing and nothing runs → red."""
    first = _held("b0-1")
    assert asyncio.run(worker_api.answer(first, "read it to me first")) is True and door.ran == []
    again = _asks_again("b0-1")
    entry = asker.artefact("b0-1")
    assert entry["ask_id"] == again != first and entry["retained"] == {"action": "widget_data", "payload": {"note": "b0-1"}}
    assert asker.kind_of(entry) == asker.KIND_CONSENT and len(entry["options"]) == 2, "it asks his yes for the act now"
    assert asyncio.run(worker_api.answer(again, "yes")) is True and door.ran == [{"note": "b0-1"}]
    assert _asks_again("b0-1", "Anything else?") and asker.artefact("b0-1")["retained"] == {}, "it ran: nothing is left to inherit"


def test_a_longer_yes_to_the_inherited_question_is_the_workers_confirm_of_that_act(door):
    """«Yes, send it like that» is no declared answer: the worker reads it and confirms (`confirm_send`) the act the
    question holds — the inherited one — once."""
    first = _held("b0-1")
    asyncio.run(worker_api.answer(first, "read it to me first"))
    again = _asks_again("b0-1")
    assert asyncio.run(worker_api.answer(again, "yes, send it like that")) is True and door.ran == []
    rec = SimpleNamespace(task_id="1", uid="b0-1")
    assert asyncio.run(worker_api_answer.confirm_retained(rec)).get("ok") is True and door.ran == [{"note": "b0-1"}]
    assert asyncio.run(worker_api_answer.confirm_retained(rec)).get("ok") is False and len(door.ran) == 1


@pytest.mark.parametrize("decided", ["no", "confirmed", "choice"])
def test_what_he_decided_or_another_kind_of_question_inherits_nothing(door, decided):
    first = _held("b0-1")
    if decided == "no":
        assert asyncio.run(worker_api.answer(first, "no")) is True
    else:
        assert asyncio.run(worker_api.answer(first, "read it to me first")) is True
    if decided == "confirmed":
        asker.keep("b0-1", {**asker.artefact("b0-1"), "confirmed": time.time()})
    ts.task_patch("b0-1", state="running")
    _asks_again("b0-1", "Which one?", **({"options": ["Quinn", "Wren"]} if decided == "choice" else {}))
    assert asker.artefact("b0-1")["retained"] == {} and door.ran == []


# ── a consent question no worker stands behind: only its declared answers decide it ─────────────────────────────
def _inline(uid: str = "b0-9") -> str:
    now = int(time.time())
    ts.task_put({"id": uid, "goal": "delete the widget Trips", "state": "running", "created_at": now, "started_at": now})
    from nucleo.request.consent_ask import yes_no
    return asker.ask(uid, {"ask_id": uid + "-q", "corr_id": uid + "-q", "uid": uid, "task_id": "", "inline": True,
                           "consent": "ask_consent", "question": "Shall I delete the widget Trips?", "answer": "",
                           "result": None, "said": True, "options": yes_no(), "retained": {"kind": "delete"}})


@pytest.mark.parametrize("words", ["ok, delete it", "wait, which one was that?"])
def test_words_that_are_not_its_answer_leave_an_inline_consent_question_open(door, words):
    ask = _inline()
    assert worker_api_answer.refusal(ask, words) == worker_api_answer.UNDECIDED
    assert worker_api.answer_soon(ask, words) is False
    assert asker.artefact("b0-9")["state"] == "pending" and ts.task_get("b0-9")["state"] == "waiting"
    assert worker_api_answer.refusal(ask, "yes") == "" and worker_api_answer.refusal(ask, words, choice=0) == ""


# ── the conversation only routes ────────────────────────────────────────────────────────────────────────────────
def _say_to(p: dict, his: str, monkeypatch, **model_args):
    from nucleo.conversation_host import acts_tasks, routing
    monkeypatch.setattr(board, "open_processes", lambda: [p])
    monkeypatch.setitem(routing._last, "said", his)
    return acts_tasks._say({"task": p["key"], **model_args})


@pytest.mark.parametrize("his", ["sí", "sure, send it", "how is it going?"])
def test_task_say_hands_over_his_words_never_the_models_and_never_a_reading(door, monkeypatch, his):
    taken = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: taken.append((a, k)) or True)
    p = {"key": "b0-1", "dispatch": "", "title": "Group Trip", "state": board.WAITING, "question": "Shall I?",
         "ask_id": "ask-1", "since": 1}
    r = _say_to(p, his, monkeypatch, text="Yes")
    assert r.status == "ok" and r.data["delivered"] is True
    assert taken == [(("ask-1", his), {})], "his words, as he said them, with no pick"
    from nucleo import circuit
    from nucleo.conversation_host import acts
    monkeypatch.setattr(circuit, "receipt_waits", lambda: True)
    receipt = acts._unsaid(acts._with_done("task_say", r)).data      # as the manager reads it
    assert (receipt["done"], receipt["says"]) == ("started", "cover"), "handed over: nothing is done yet, the cover answers"


@pytest.mark.parametrize("task, reached", [("all", ["a-1", "a-2"]), ("k1 k2", ["a-1", "a-2"]), (["k2", "k3"], ["a-2", "d3"]),
                                           ("k1", ["a-1"])])
def test_yes_to_all_is_the_same_act_with_more_than_one_destination(door, monkeypatch, task, reached):
    """«Yes to all»: his words reach every task named — or every one waiting on a question (`all`) — each by the one
    delivery door; a task that only runs is not «all». Disarm: `_say` takes one target → red."""
    from nucleo import dispatch
    from nucleo.conversation_host import acts_tasks, routing
    procs = [{"key": "k1", "dispatch": "", "title": "w1", "state": board.WAITING, "question": "Shall I?", "ask_id": "a-1"},
             {"key": "k2", "dispatch": "", "title": "w2", "state": board.WAITING, "question": "And this?", "ask_id": "a-2"},
             {"key": "k3", "dispatch": "d3", "title": "w3", "state": board.RUNNING, "question": "", "ask_id": ""}]
    got = []
    monkeypatch.setattr(board, "open_processes", lambda: procs)
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, c=None: got.append(a) or True)
    monkeypatch.setattr(dispatch, "relay_his_words", lambda which, words: got.append(which) or True)
    monkeypatch.setitem(routing._last, "said", "yes to all of them")
    r = acts_tasks._say({"task": task})
    assert r.status == "ok" and got == reached and r.data["says"] == "cover", (r.data, got)
    if len(reached) > 1:
        assert r.data["tasks"] == [p["key"] for p in procs if (p["ask_id"] or p["dispatch"]) in reached]
    one_missing = acts_tasks._say({"task": "k1 nope"})
    assert one_missing.status == "ok" and one_missing.data["not_taken"][0]["reason"] == "not_open" \
        and "says" not in one_missing.data, "what was not taken is the model's to say"


def test_words_a_question_did_not_take_come_back_with_the_question(door, monkeypatch):
    ask = _inline()
    p = {"key": "b0-9", "dispatch": "", "title": "delete the widget Trips", "state": board.WAITING,
         "question": "Shall I delete the widget Trips?", "ask_id": ask, "since": 1}
    r = _say_to(p, "ok, delete it", monkeypatch)
    assert r.status == "failed" and r.data["delivered"] is False and r.data["question"] == p["question"]


# ── whoever drives the act reads the answer to its question ─────────────────────────────────────────────────────
def test_the_managers_pick_is_ignored_on_a_row_a_worker_drives(door, monkeypatch):
    """A worker's row + `is: yes` + a sentence that is no declared answer: nothing it held runs, the worker is resumed
    with his words. Disarm: `deliver` takes the pick on any row → the held act runs on the model's reading → red."""
    ask = _held("b0-1")
    p = {"key": "b0-1", "dispatch": "", "title": "Group Trip", "state": board.WAITING, "question": "Shall I?",
         "ask_id": ask, "since": 1}
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, c=None: asyncio.run(worker_api.answer(a, t, choice=c)))
    r = _say_to(p, "how is the group thing going?", monkeypatch, **{"is": "yes"})
    assert r.status == "ok" and door.ran == [], "a task reads its own answer"
    assert door.resumed and door.resumed[0][1]["answer"] == "how is the group thing going?"


def test_the_managers_pick_decides_its_own_one_step_question_under_the_same_bounds(door, monkeypatch):
    ask = _inline()
    p = {"key": "b0-9", "dispatch": "", "title": "delete the widget Trips", "state": board.WAITING,
         "question": "Shall I delete the widget Trips?", "ask_id": ask, "since": 1}
    taken = []
    real = worker_api_answer.refusal
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, c=None: taken.append(t) or not real(a, t, c))
    assert _say_to(p, "ok, delete it", monkeypatch, **{"is": "yes"}).status == "ok"
    assert taken == ["Yes"], "delivered as the question's declared answer"
    _held("b0-2", "Shall I send «On my way» to Wren?")               # another question of ours came after it
    r = _say_to(p, "ok, delete it", monkeypatch, **{"is": "yes"})
    assert r.status == "failed" and r.data["question"] == p["question"] and r.data["answers"] == ["Yes", "No"]


def test_a_parked_errand_keeps_words_its_start_question_did_not_take(door, monkeypatch):
    from nucleo.dispatch import confirm
    kept = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: False)
    monkeypatch.setattr(asker, "artefact", lambda uid: {"task_id": "t7", "retained": {"kind": "start"}})
    monkeypatch.setattr(confirm, "absorb_refinement", lambda tid, text: kept.append((tid, text)) or True)
    p = {"key": "b0-3", "dispatch": "", "title": "book the table", "state": board.WAITING, "question": "Shall I?",
         "ask_id": "ask-3", "since": 1}
    assert act.deliver(p, "for four people, not two") is True and kept == [("t7", "for four people, not two")]


@pytest.mark.parametrize("his, answered, relayed", [("yes", ["yes"], []), ("No.", ["No."], []),
                                                     ("yes, but the cheaper one", [], ["yes, but the cheaper one"])])
def test_a_parked_step_takes_its_declared_answer_and_the_worker_anything_else(monkeypatch, his, answered, relayed):
    from nucleo import dispatch
    from widgets.navegador import tasks as nav
    got, sent = [], []
    monkeypatch.setattr(nav, "answer", lambda step, text: got.append((step, text)))
    monkeypatch.setattr(dispatch, "relay_his_words", lambda which, words: sent.append((which, words)) or True)
    p = {"key": "b0-4", "dispatch": "d4", "title": "buy the tickets", "state": board.WAITING,
         "question": "Press «Pay»?", "ask_id": f"{board.STEP}17", "since": 1}
    assert act.deliver(p, his) is True
    assert got == [("17", t) for t in answered] and sent == [("d4", t) for t in relayed]


# ── which question he was told last ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("heard_chars, whole", [(None, True), (4, False)])
def test_the_mouth_notes_the_question_a_line_of_ours_voiced(monkeypatch, heard_chars, whole):
    from conversation.mouth import SayEnded, SayStarted
    from nucleo.conversation_host import wall
    from nucleo.conversation_host.mouth import WallMouth
    monkeypatch.setattr("bus.sse.publish", lambda ev: None)
    wall._reset_for_tests()
    asked_last.reset()
    asked_last.ours(0.0, 0.0, True, "ask-earlier")

    class Voice:
        def speak(self, order, ack):
            self.ack = ack
            return True
    v = Voice()
    m = WallMouth(SimpleNamespace(now_ms=lambda: 5), voice=v, ack_later=lambda s: None)
    asyncio.run(m.say(SimpleNamespace(say_id="s_1", text="w_shall I?", channels=frozenset({"voice"}),
                                      endpoint="holder", request_id="r_1", notice_key="ask:ask-m")))
    v.ack(SayStarted("s_1", 1))
    v.ack(SayEnded("s_1", "played" if whole else "cut", heard_chars, 2, "holder"))
    wall._reset_for_tests()
    assert asked_last.last("ask-m") and not asked_last.last("ask-earlier")


def test_a_line_of_ours_that_asks_nothing_changes_no_question(monkeypatch):
    asked_last.reset()
    asked_last.ours(1.0, 2.0, True, "ask-a")
    asked_last.ours(3.0, 4.0, True)                       # «still on it», a result: no question of the one asker
    assert asked_last.last("ask-a")


def test_only_a_question_notice_names_an_ask():
    """A task's line («the search is done») is `task:<id>:<digest>`, and «task:» holds «ask:»: it is never another ask."""
    from nucleo.conversation_host import mouth
    assert mouth.ask_of("ask:q1") == "q1" and mouth.ask_of("owed:ask:q1") == "q1"
    assert mouth.ask_of("task:15:ab12") == "" and mouth.ask_of("still:x") == "" and mouth.ask_of(None) == ""
