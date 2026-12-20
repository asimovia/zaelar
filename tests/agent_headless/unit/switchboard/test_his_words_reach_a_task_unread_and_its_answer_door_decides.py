"""His words reach a task unread, and only its answer door decides what it held (CRIT-C13, node 2.1826).

The conversation routes: `task_say #n` hands his words to the task as he said them — never the model's text, never
with a reading of them. The answer door bounds the consequence: the act a question retained runs on the screen's
pick, or on a reply that IS one of the question's two declared answers while that question is the last one he was
told and its row is inside its deadline. Anything else runs nothing and leaves the question as it was: it comes back to
the manager with its question (on an inline one, routed by `task_say`, it is closed as not confirmed and the act handed
back, INI-042 E1). Only the manager's verdict `changes` — his words change the held act — takes them to the worker that
drives it, which redoes the act with them (2026-12-05, the class of #522: words the door could not take reached the
worker as an answer).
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
from tests.agent_headless.unit.heard import he_speaks, heard, told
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


def _held(uid: str, question: str = "Shall I create the group «Trip» with Quinn?", action: str = "widget_data") -> str:
    """A worker's question on row `uid` that retains an act (one that does not leave: the door's own reading)."""
    now = int(time.time())
    ts.task_put({"id": uid, "goal": "create a group with Quinn called Trip", "title": "Group Trip", "state": "running",
                 "created_at": now - 60, "started_at": now - 60})
    rec = SimpleNamespace(task_id=uid.split("-")[-1], uid=uid, native_sid="s-" + uid, waiting_on="", ask="",
                          ask_corr="", parked=False)
    from nucleo.request.consent_ask import yes_no
    return heard(worker_api._register_ask(rec, question, action=action, options=yes_no(),
                                          retained={"action": action, "payload": {"note": uid}}))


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
def test_any_other_words_run_nothing_and_leave_the_question_as_it_was(door, monkeypatch, lang, i):
    """Disarm: a worker's question taken out of `refusal`'s `undecided` → the worker is resumed with them → red."""
    _lang(monkeypatch, lang)
    ask = _held("b0-1")
    assert worker_api_answer.refusal(ask, LONGER[lang][i]) == worker_api_answer.UNDECIDED
    assert asyncio.run(worker_api.answer(ask, LONGER[lang][i])) is False
    assert door.ran == [] and door.resumed == [], "words that are no declared answer reach neither the act nor the worker"
    assert asker.artefact("b0-1")["state"] == "pending"


def test_a_bare_yes_after_another_question_of_ours_is_not_this_ones(door):
    """Disarm: `asked_last.last` always true → the older question's act runs on a yes said after a newer one → red."""
    old, new = _held("b0-1"), _held("b0-2", "Shall I send «On my way» to Wren?")
    assert not asked_last.last(old) and asked_last.last(new)
    assert asyncio.run(worker_api.answer(old, "yes")) is False
    assert door.ran == [] and door.resumed == [], "not this question's: nothing ran, the question stands"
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


def test_after_a_restart_an_unknown_question_is_never_the_last_one(door):
    """V2-950 C1: after a restart nothing is known of what he was told, so no question is the last one — it fails
    closed: his bare yes runs nothing and its question stands; the screen's pick still names it."""
    ask = _held("b0-1")
    asked_last.reset()
    assert not asked_last.last(ask)
    assert asyncio.run(worker_api.answer(ask, "yes")) is False and door.ran == [] and door.resumed == []


# ── a question holds only the act it was asked for ────────────────────────────────────────────────────────────
def test_a_question_of_the_workers_own_never_holds_the_send_asked_about_before(door):
    """A send waits; his words change it (the manager's `changes`) and the worker then asks something else of its own.
    His bare yes to THAT runs nothing: it resumes the worker with it. Disarm: the later question takes the act the one
    before held → his yes about a phone number sends the message → red."""
    first = _held("b0-1")
    assert asyncio.run(worker_api.answer(first, "w_his_change", changes=True)) is True and door.ran == []
    rec = SimpleNamespace(task_id="1", uid="b0-1", native_sid="s-1", waiting_on="", ask="", ask_corr="", parked=False)
    again = worker_api._register_ask(rec, "Shall I use the work number?")
    assert asker.artefact("b0-1")["retained"] == {} and asker.kind_of(asker.artefact("b0-1")) == asker.KIND_CLARIFY
    assert asyncio.run(worker_api.answer(again, "yes")) is True
    assert door.ran == [] and door.resumed[-1][1]["answer"] == "yes"


# ── a consent question no worker stands behind: only its declared answers decide it ─────────────────────────────
def _inline(uid: str = "b0-9") -> str:
    now = int(time.time())
    ts.task_put({"id": uid, "goal": "delete the widget Trips", "state": "running", "created_at": now, "started_at": now})
    from nucleo.request.consent_ask import yes_no
    return heard(asker.ask(uid, {"ask_id": uid + "-q", "corr_id": uid + "-q", "uid": uid, "task_id": "", "inline": True,
                                 "consent": "ask_consent", "question": "Shall I delete the widget Trips?", "answer": "",
                                 "result": None, "said": True, "options": yes_no(), "retained": {"kind": "delete"}}))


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


def _clarifications(monkeypatch, rows):
    from nucleo.circuit import asker
    snapshots = {p["key"]: {"ask_id": p["ask_id"], "kind": asker.KIND_CLARIFY, "state": "pending"}
                 for p in rows if p.get("ask_id")}
    monkeypatch.setattr(asker, "artefact", lambda key: snapshots.get(key, {}))


@pytest.mark.parametrize("his", ["sí", "sure, send it", "a las nueve y media"])
def test_task_say_hands_over_his_words_never_the_models_and_never_a_reading(door, monkeypatch, his):
    taken = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: taken.append((a, k)) or True)
    p = {"key": "b0-1", "dispatch": "", "title": "Group Trip", "state": board.WAITING, "question": "Shall I?",
         "ask_id": "ask-1", "since": 1}
    _clarifications(monkeypatch, [p])
    r = _say_to(p, his, monkeypatch, text="Yes", reads="answers")
    assert r.status == "ok" and r.data["delivered"] is True
    assert taken == [(("ask-1", his), {"changes": False})], "his words, as he said them, with no pick and no verdict"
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
    _clarifications(monkeypatch, procs)
    monkeypatch.setattr(board, "open_processes", lambda: procs)
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **_k: got.append(a) or True)
    monkeypatch.setattr(dispatch, "relay_his_words", lambda which, words: got.append(which) or True)
    monkeypatch.setitem(routing._last, "said", "yes to all of them")
    r = acts_tasks._say({"task": task, "reads": "answers"})
    assert r.status == "ok" and got == reached and r.data["says"] == "cover", (r.data, got)
    if len(reached) > 1:
        assert r.data["tasks"] == [p["key"] for p in procs if (p["ask_id"] or p["dispatch"]) in reached]
    one_missing = acts_tasks._say({"task": "k1 nope", "reads": "answers"})
    assert one_missing.status == "ok" and one_missing.data["not_taken"][0]["reason"] == "not_open" \
        and "says" not in one_missing.data, "what was not taken is the model's to say"


def test_words_a_question_did_not_take_come_back_with_the_question(door, monkeypatch):
    """The door refused them (a spent or expired question): the question comes back, as it stands."""
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: False)
    ask = _inline()
    p = {"key": "b0-9", "dispatch": "", "title": "delete the widget Trips", "state": board.WAITING,
         "question": "Shall I delete the widget Trips?", "ask_id": ask, "since": 1}
    r = _say_to(p, "ok, delete it", monkeypatch)
    assert r.status == "failed" and r.data["delivered"] is False and r.data["asked"] == p["question"]


# ── whoever drives the act reads the answer to its question ─────────────────────────────────────────────────────
def test_a_stray_is_on_a_row_a_worker_drives_runs_nothing(door, monkeypatch):
    """A worker's row + `is: yes` + a sentence that is no declared answer: nothing it held runs and its question comes
    back. Disarm: `deliver` takes the pick on any row → the held act runs on the model's reading → red."""
    ask = _held("b0-1")
    p = {"key": "b0-1", "dispatch": "", "title": "Group Trip", "state": board.WAITING, "question": "Shall I?",
         "ask_id": ask, "since": 1}
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    r = _say_to(p, "how is the group thing going?", monkeypatch, **{"is": "yes"})   # a stray `is`: read by nobody
    assert r.status == "failed" and door.ran == [] and door.resumed == [], "no answer: nothing moves"
    assert r.data["asked"] == p["question"], "its question comes back to the manager as it stands"


def test_only_his_words_decide_its_own_one_step_question_under_the_same_bounds(door, monkeypatch):
    ask = _inline()
    p = {"key": "b0-9", "dispatch": "", "title": "delete the widget Trips", "state": board.WAITING,
         "question": "Shall I delete the widget Trips?", "ask_id": ask, "since": 1}
    taken = []
    real = worker_api_answer.refusal
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **_k: taken.append(t) or not real(a, t, choice))
    r = _say_to(p, "ok, delete it", monkeypatch, **{"is": "yes"})   # a stray `is`: there is no pick to stand in (P4)
    assert r.status == "ok" and r.data["done"] == "cancelled" and "asked" not in r.data, "not a declared answer: not done (E1)"
    assert _say_to(p, "Yes.", monkeypatch).data["delivered"] is True
    assert taken[-1] == "Yes.", "his words, as he said them: the door reads them"
    _held("b0-2", "Shall I send «On my way» to Wren?")               # another question of ours came after it
    r = _say_to(p, "Yes.", monkeypatch)
    assert r.status == "failed" and r.data["asked"] == p["question"] and r.data["answers"] == ["Yes", "No"]


def test_a_parked_errand_keeps_words_its_start_question_did_not_take(door, monkeypatch):
    from nucleo.dispatch import confirm
    kept = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: False)
    monkeypatch.setattr(asker, "artefact", lambda uid: {"task_id": "t7", "retained": {"kind": "start"}})
    monkeypatch.setattr(confirm, "absorb_refinement", lambda tid, text: kept.append((tid, text)) or True)
    p = {"key": "b0-3", "dispatch": "", "title": "book the table", "state": board.WAITING, "question": "Shall I?",
         "ask_id": "ask-3", "since": 1}
    assert act.deliver(p, "for four people, not two", reads=act.CHANGES) is True and kept == [("t7", "for four people, not two")]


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
    he_speaks()
    assert asked_last.last("ask-m") and not asked_last.last("ask-earlier")


def test_any_line_of_ours_after_the_question_displaces_it(monkeypatch):
    """V2-950 C1, P3: the gate says the question and the run ends; any line of ours delivered after it — a result, an
    offer, whatever it says — is what he heard last, and a bare yes after it is not this question's."""
    asked_last.reset()
    heard("ask-a")
    assert asked_last.last("ask-a")
    told("")                                               # «still on it»
    he_speaks()
    assert not asked_last.last("ask-a")


def test_a_yes_that_began_before_the_question_ended_is_not_its_answer(monkeypatch):
    """V2-950 P3, the causality that replaces the same-turn rule: words of his already on their way when the question
    sounded are not its answer — they began before it ended; words begun after it are."""
    import time as _t
    asked_last.reset()
    asked_last.began(_t.time() - 1.0)                      # he began speaking…
    told("ask-a")                                          # …and the question ended after that
    assert not asked_last.last("ask-a")
    he_speaks()
    assert asked_last.last("ask-a")


def test_a_question_created_but_never_delivered_is_never_the_last(door):
    """Only the mouth notes: the asker creating a row tells him nothing (disarm: note at creation → red)."""
    from nucleo.cli import worker_api as _wa
    rec = SimpleNamespace(task_id="9", uid="b0-9x", native_sid="s-b0-9x", waiting_on="", ask="", ask_corr="", parked=False)
    from nucleo.request.consent_ask import yes_no
    ask = _wa._register_ask(rec, "Shall I?", action="widget_data", options=yes_no(), retained={"action": "widget_data"})
    he_speaks()
    assert not asked_last.last(ask)


def test_only_a_question_notice_names_an_ask():
    """A task's line («the search is done») is `task:<id>:<digest>`, and «task:» holds «ask:»: it is never another ask."""
    from nucleo.conversation_host import mouth
    assert mouth.ask_of("ask:q1") == "q1" and mouth.ask_of("owed:ask:q1") == "q1"
    assert mouth.ask_of("task:15:ab12") == "" and mouth.ask_of("still:x") == "" and mouth.ask_of(None) == ""


# ── INI-042 H2: a question never said twice in one turn, a row following its receipt ──────────────────────────────────────
def test_a_refused_answer_never_says_its_question_twice_in_the_turn_that_said_it(door, monkeypatch):
    """30-11: each refused `task_say` had the gate say the whole question again. Said once in this turn (after his
    words began) → the refusal carries the question for the model, never `says: door`.
    Disarm: `told_since_he_began` always False → `says: door` again → red."""
    ask = _inline()
    p = {"key": "b0-9", "dispatch": "", "title": "delete the widget Trips", "state": board.WAITING,
         "question": "Shall I delete the widget Trips?", "ask_id": ask, "since": 1}
    monkeypatch.setattr(asker, "artefact", lambda uid: {"options": ["Yes", "No"]})    # a worker's row, not our own
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: False)
    r = _say_to(p, "wait, which one?", monkeypatch)
    assert r.status == "failed" and r.data["says"] == "door", "not said in this turn yet: the gate says it"
    told(ask)                                              # the gate said it again, in this very turn
    r = _say_to(p, "which one?", monkeypatch)
    assert r.status == "failed" and r.data["asked"] == p["question"] and "says" not in r.data
    assert r.data["already_asked"] is True


def test_a_row_following_its_receipt_answers_already_approved(door, monkeypatch):
    """30-11: his yes sent the message; «send it» then hit `task_say #26` three times and came back `not_open`.
    Disarm: no FOLLOWING branch → `not_open` → red."""
    from nucleo import queue
    from nucleo.conversation_host import acts_tasks
    monkeypatch.setattr(acts_tasks, "numbered", lambda w: {"id": "b0-5", "num": 26, "title": "Message", "state":
                                                            queue.RUNNING, "phase": queue.FOLLOWING, "owner": "worker"})
    monkeypatch.setattr(board, "open_processes", lambda: [])
    r = acts_tasks._say({"task": "#26"})
    assert r.status == "ok" and r.data["already_approved"] is True and r.data["task"] == "#26", r.data


# ── INI-042 H2 part 2: his longer yes decides only with the model's `is: yes` beside it (a veto, never a yes-maker) ───
def _to_held(monkeypatch, door, lang: str) -> dict:
    _lang(monkeypatch, lang)
    ask = _held("b0-1")
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    return {"key": "b0-1", "dispatch": "", "title": "Group Trip", "state": board.WAITING, "question": "Shall I?",
            "ask_id": ask, "since": 1}


def _interpret(p, his, monkeypatch, *, reading="yes", judge="clear", bound=None, reads="answers"):
    from conversation.manager import before_model
    token = before_model.answer.set(before_model.Answer(bound or p["ask_id"], his, reading, judge))
    try:
        return _say_to(p, his, monkeypatch, reads=reads)
    finally:
        before_model.answer.reset(token)


@pytest.mark.parametrize("reason", ["veto", "unknown", "other", "changes", "wrong", "cut"])
def test_a_semantic_yes_needs_its_own_complete_clear_answer(door, monkeypatch, reason):
    p = _to_held(monkeypatch, door, "en")
    his = "Go ahead with it"
    _interpret(p, his, monkeypatch, reading="not_an_answer" if reason in ("other", "cut") else "yes",
               judge=reason if reason in ("veto", "unknown") else "clear",
               bound="unrelated" if reason == "wrong" else None, reads="changes" if reason == "changes" else "answers")
    assert not door.ran
    assert worker_api._ACTS[p["ask_id"]]["state"] == "pending"


@pytest.mark.parametrize("lang, his", [("es", "Mejor déjalo estar"), ("en", "I'd rather you didn't")])
def test_an_unambiguous_refusal_closes_only_its_question(door, monkeypatch, lang, his):
    p = _to_held(monkeypatch, door, lang)
    _interpret(p, his, monkeypatch, reading="no", judge="veto")
    assert not door.ran
    assert worker_api._ACTS[p["ask_id"]]["state"] != "pending"


@pytest.mark.parametrize("lang, his", [("es", "Adelante, mándalo"), ("es", "Sí. Adelante."), ("en", "Go right ahead"), ("en", "Yes, go ahead")])
def test_a_clear_answer_uses_the_whole_utterance_in_any_language(door, monkeypatch, lang, his):
    """30-11: our «that's a yes, then» came after the question and his three yeses were refused. Disarm: `is` not
    read (no `proven`) or `last(any_line=True)` → nothing runs → red."""
    p = _to_held(monkeypatch, door, lang)
    told("")                                               # a line of ours that asked nothing
    he_speaks()
    _interpret(p, his, monkeypatch)
    assert door.ran == [{"note": "b0-1"}], "his yes, declared plain by the model, was not taken"


@pytest.mark.parametrize("his", ["Sí, pero espera", "Sí, pero cámbiale la hora", "Sí, ciérralo"])
def test_a_yes_with_a_condition_and_is_other_never_runs_the_act(door, monkeypatch, his):
    """Disarm: `is` ignored (the prefix alone decides) → the original act runs on a conditional yes → red."""
    p = _to_held(monkeypatch, door, "es")
    told("")
    he_speaks()
    _say_to(p, his, monkeypatch, **{"is": "other"})
    assert door.ran == [], "a conditional yes ran the original act"
    assert door.resumed == [], "without the manager's `changes` his words do not reach the worker"


@pytest.mark.parametrize("his", ["sí, créalo", "Sí, te lo pido a ti"])
def test_without_is_a_longer_yes_is_todays_strict_path(door, monkeypatch, his):
    p = _to_held(monkeypatch, door, "es")
    _say_to(p, his, monkeypatch)
    assert door.ran == [], "no declaration: a longer yes is the worker's to read, as before"


def test_a_longer_yes_after_another_question_of_ours_is_not_this_ones_even_with_is_yes(door, monkeypatch):
    p = _to_held(monkeypatch, door, "es")
    _held("b0-2", "Shall I send «On my way» to Wren?")
    _say_to(p, "Sí, adelante", monkeypatch, **{"is": "yes"})
    assert door.ran == [], "a newer question of ours displaced it"


@pytest.mark.parametrize("declared", [{}, {"is": "other"}, {"is": "yes"}])
def test_a_bare_yes_after_a_free_line_of_ours_is_still_displaced_whatever_is_says(door, monkeypatch, declared):
    """C1 stands: a bare «sí» carries nothing the model can check, and after any line of ours it may answer that line
    (a free question is no row). Whatever `is` says, it is not this question's. Disarm: the exact answer let into
    `consent_ask.vouched_yes` → the held act runs on `is: yes` → red."""
    p = _to_held(monkeypatch, door, "es")
    told("")
    he_speaks()
    _say_to(p, "sí", monkeypatch, **declared)
    assert door.ran == []


def test_the_vouched_yes_is_counted_only_when_the_door_took_it(door, monkeypatch):
    """Disarm: the event emitted before `deliver` returns → a delivery that failed is counted → red."""
    from nucleo.request import consent_ask
    seen, fails = [], [True]
    monkeypatch.setattr(consent_ask, "vouched_taken", lambda a, s: seen.append(a))
    p = _to_held(monkeypatch, door, "es")
    real = act.deliver
    monkeypatch.setattr(act, "deliver", lambda *a, **k: False if fails[0] else real(*a, **k))
    _interpret(p, "Sí, te lo pido a ti", monkeypatch)
    assert seen == [], "a delivery that failed was counted as decided"
    fails[0] = False
    _interpret(p, "Sí, te lo pido a ti", monkeypatch)
    assert seen == [p["ask_id"]] and door.ran == [{"note": "b0-1"}]


# 2026-12-05 (the class of #522): his words reach a worker's held act only by the manager's verdict that they change it.
# Variants: a message in EN and an appointment in ES change their act; another subject, with no verdict, touches nothing.
_CHANGES = [
    ("en", "Shall I send «On my way» to Wren?", "send_to", "w_change_the_recipient_en"),
    ("es", "¿Reservo la cita del martes a las 10?", "book", "w_change_the_day_es"),
]


@pytest.mark.parametrize("lang, question, action, his", _CHANGES, ids=["en-message", "es-appointment"])
def test_his_change_to_a_held_act_reaches_its_worker_only_by_the_managers_verdict(door, monkeypatch, lang, question,
                                                                                  action, his):
    """Disarm: the verdict `reads: changes` not passed by `task_say` → his change never reaches the worker → red."""
    _lang(monkeypatch, lang)
    ask = _held("b0-1", question, action)
    p = {"key": "b0-1", "dispatch": "", "title": "w1", "state": board.WAITING, "question": question, "ask_id": ask,
         "since": 1}
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, changes=False, **_k:
                        asyncio.run(worker_api.answer(a, t, choice=choice, changes=changes)))
    r = _say_to(p, his, monkeypatch, reads="changes")
    assert r.status == "ok" and door.ran == [], "a change runs nothing"
    assert [(u, e["answer"], e["result"]) for u, e in door.resumed] == [("b0-1", his, {"ok": False, "changes": True})]
    note = worker_api_resume.rebrief({"title": "w1", "waiting_for": "user_answer"}, door.resumed[0][1])
    assert f"({action}) did NOT run" in note and "CHANGES" in note


def test_another_subject_while_a_held_act_waits_touches_nothing(door, monkeypatch):
    ask = _held("b0-1", "Shall I send «On my way» to Wren?", "send_to")
    p = {"key": "b0-1", "dispatch": "", "title": "w1", "state": board.WAITING, "question": "Shall I send «On my way» to Wren?",
         "ask_id": ask, "since": 1}
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, changes=False, **_k:
                        asyncio.run(worker_api.answer(a, t, choice=choice, changes=changes)))
    r = _say_to(p, "w_another_subject", monkeypatch)
    assert r.status == "failed" and r.data["asked"] == p["question"]
    assert door.ran == [] and door.resumed == [] and asker.artefact("b0-1")["state"] == "pending"


# ── INI-083 N16: his proven yes counts on ANY yes/no question, and a yes that carries a change stays undecided ──────
def _decides(monkeypatch, lang: str) -> dict:
    """A worker's own yes/no question that decides a requirement (`ask --decides`): no act held, kind clarify."""
    _lang(monkeypatch, lang)
    now = int(time.time())
    ts.task_put({"id": "b0-9", "goal": "build a widget", "title": "Widget", "state": "running",
                 "created_at": now - 60, "started_at": now - 60})
    rec = SimpleNamespace(task_id="9", uid="b0-9", native_sid="s-b0-9", waiting_on="", ask="", ask_corr="", parked=False)
    from nucleo.request.consent_ask import yes_no
    ask = heard(worker_api._register_ask(rec, "Shall it count only the open ones?", options=yes_no(), decides="r-open"))
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    return {"key": "b0-9", "dispatch": "", "title": "Widget", "state": board.WAITING, "question": "Shall it?",
            "ask_id": ask, "since": 1}


@pytest.mark.parametrize("lang, his", [("es", "Sí, hazlo así"), ("en", "Yes, do it that way")])
def test_his_longer_yes_decides_a_question_that_decides_a_requirement(door, monkeypatch, lang, his):
    """Pass 4: a `--decides` question took only a bare «Sí»; «Sí, hazlo así» with `is: yes` stayed undecided, as
    `vouched_yes` read only consent questions. Disarm: `yes_no` back to `KIND_CONSENT` only → undecided → red."""
    p = _decides(monkeypatch, lang)
    told("")
    he_speaks()
    _interpret(p, his, monkeypatch)
    e = worker_api._ACTS[p["ask_id"]]
    assert e["state"] != "pending" and not e.get("declined"), "his plain yes to the requirement was not taken"


@pytest.mark.parametrize("lang, his", [("es", "Sí, pero solo las de este mes"), ("en", "Yes, but only this month's")])
def test_a_yes_that_carries_a_change_stays_undecided_whatever_is_says(door, monkeypatch, lang, his):
    """The other direction: the manager reads a change in it (`reads: changes`), so the yes is not proven, even with
    `is: yes`, and the door's own reading of his words decides. Disarm: `reads` ignored → decided → red."""
    p = _decides(monkeypatch, lang)
    told("")
    he_speaks()
    _say_to(p, his, monkeypatch, **{"is": "yes", "reads": "changes"})
    assert worker_api._ACTS[p["ask_id"]]["state"] == "pending", "a yes with a change decided the requirement"


@pytest.mark.parametrize("lang, opts, his", [("es", ["Mañana", "El jueves", "La semana que viene"], "Mañana, por la tarde"),
                                             ("en", ["Tomorrow", "Thursday", "Next week"], "Tomorrow, in the afternoon")])
def test_a_question_with_options_that_is_not_declared_yes_no_is_never_a_proven_yes(door, monkeypatch, lang, opts, his):
    """#625 R1: yes/no is what a question DECLARES (consent, or `decides`), never «it has options». A worker's own
    three-option question, his words starting with its first option and `is: yes`, must not be taken as choice 0.
    Disarm: `yes_no` reading `options` → the first option is picked → red."""
    now = int(time.time())
    ts.task_put({"id": "b0-5", "goal": "w_plan", "title": "Plan", "state": "running", "created_at": now - 60,
                 "started_at": now - 60})
    rec = SimpleNamespace(task_id="5", uid="b0-5", native_sid="s-b0-5", waiting_on="", ask="", ask_corr="", parked=False)
    ask = heard(worker_api._register_ask(rec, "w_when?", options=opts))
    seen = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **_k: seen.append(choice) or True)
    p = {"key": "b0-5", "dispatch": "", "title": "Plan", "state": board.WAITING, "question": "w_when?", "ask_id": ask,
         "since": 1}
    told("")
    he_speaks()
    _say_to(p, his, monkeypatch, **{"is": "yes"})
    assert 0 not in seen, "a three-option question took his words as its first option"

@pytest.mark.parametrize("reads,reading", [("changes", "changes"), ("neither", "not_an_answer")])
def test_an_unrelated_literal_cannot_fall_back_to_another_question(door, monkeypatch, reads, reading):
    p = _to_held(monkeypatch, door, "en")
    _interpret(p, "Yes", monkeypatch, reading=reading, bound="another", reads=reads)
    assert not door.ran
    assert worker_api._ACTS[p["ask_id"]]["state"] == "pending"


def test_an_observed_consent_requires_evidence(door, monkeypatch):
    from conversation.manager import before_model
    p = _to_held(monkeypatch, door, "en")
    token = before_model.observation.set({"words": "Yes", "iv": "entry", "calls": {}})
    try:
        result = _say_to(p, "Yes", monkeypatch, reads="answers", again="false")
    finally:
        before_model.observation.reset(token)
    assert result.status == "failed" and not door.ran
    assert worker_api._ACTS[p["ask_id"]]["state"] == "pending"


@pytest.mark.parametrize("reads,reading,words,own", [
    ("changes", "changes", "Use a different title", True),
    ("neither", "not_an_answer", "Has the group been created?", True),
    ("neither", "not_an_answer", "Send a different message", False)])
def test_revisions_and_status_stay_with_their_own_question(door, monkeypatch, reads, reading, words, own):
    from nucleo.switchboard import act
    p = _to_held(monkeypatch, door, "en")
    delivered = []
    monkeypatch.setattr(act, "deliver", lambda row, text, **kw: delivered.append((row["key"], text, kw)) or True)
    _interpret(p, words, monkeypatch, reading=reading, reads=reads, bound="another")
    assert not delivered
    if own:
        _interpret(p, words, monkeypatch, reading=reading, reads=reads)
        assert delivered == [(p["key"], words, {"reads": reads})]


@pytest.mark.parametrize("snapshot", [{}, {"ask_id": "other", "state": "pending"}])
def test_unreadable_question_never_falls_through_to_literal_delivery(door, monkeypatch, snapshot):
    from nucleo.circuit import asker
    from nucleo.switchboard import act
    p = _to_held(monkeypatch, door, "en")
    real = asker.artefact
    first = [snapshot]
    monkeypatch.setattr(asker, "artefact", lambda key: first.pop() if first else real(key))
    delivered = []
    monkeypatch.setattr(act, "deliver", lambda *a, **kw: delivered.append(kw) or True)
    result = _interpret(p, "Yes", monkeypatch, bound="another")
    assert result.status == "failed" and not delivered
    assert worker_api._ACTS[p["ask_id"]]["state"] == "pending"


@pytest.mark.parametrize("case", ["duplicate", "missing", "replaced"])
def test_a_screen_needs_a_unique_choice_on_the_same_pending_question(door, monkeypatch, case):
    from nucleo.cli import worker_api_answer
    ask = _held("b0-1")
    art = worker_api_answer._artefact("b0-1")
    snapshot = {"duplicate": {**art, "options": ["Yes", "Yes"]}, "missing": {},
                "replaced": {**art, "ask_id": "other"}}[case]
    monkeypatch.setattr(worker_api_answer, "_artefact", lambda uid: snapshot)
    async def unexpected(*args, **kwargs):
        pytest.fail("unverified screen choice reached the answer door")
    monkeypatch.setattr(worker_api, "answer", unexpected)
    assert not asyncio.run(worker_api.answer_task("b0-1", ask, "Yes"))
