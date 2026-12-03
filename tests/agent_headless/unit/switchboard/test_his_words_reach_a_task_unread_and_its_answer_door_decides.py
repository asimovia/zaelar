"""His words reach a task unread, and only its answer door decides what it held (CRIT-C13, node 2.1826).

The conversation routes: `task_say #n` hands his words to the task as he said them — never the model's text, never
with a reading of them. The answer door bounds the consequence: the act a question retained runs on the screen's
pick, or on a reply that IS one of the question's two declared answers while that question is the last one he was
told and its row is inside its deadline. Anything else runs nothing: it resumes the worker that asked with his
words, or — on a consent question no worker stands behind — leaves the question open at the door itself (the screen's
path); routed by `task_say` they close it as not confirmed and the model that drives the act reads them (INI-042 E1).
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


def _held(uid: str, question: str = "Shall I create the group «Trip» with Quinn?") -> str:
    """A worker's question on row `uid` that retains an act (one that does not leave: the door's own reading)."""
    now = int(time.time())
    ts.task_put({"id": uid, "goal": "create a group with Quinn called Trip", "title": "Group Trip", "state": "running",
                 "created_at": now - 60, "started_at": now - 60})
    rec = SimpleNamespace(task_id=uid.split("-")[-1], uid=uid, native_sid="s-" + uid, waiting_on="", ask="",
                          ask_corr="", parked=False)
    from nucleo.request.consent_ask import yes_no
    return heard(worker_api._register_ask(rec, question, action="widget_data", options=yes_no(),
                                          retained={"action": "widget_data", "payload": {"note": uid}}))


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


def test_after_a_restart_an_unknown_question_is_never_the_last_one(door):
    """V2-950 C1: after a restart nothing is known of what he was told, so no question is the last one — it fails
    closed: his bare yes runs nothing and resumes the worker with his words; the screen's pick still names it."""
    ask = _held("b0-1")
    asked_last.reset()
    assert not asked_last.last(ask)
    assert asyncio.run(worker_api.answer(ask, "yes")) is True and door.ran == [] and door.resumed[0][0] == "b0-1"


# ── a question holds only the act it was asked for ────────────────────────────────────────────────────────────
def test_a_question_of_the_workers_own_never_holds_the_send_asked_about_before(door):
    """A send waits undecided («read it to me first»); the worker then asks something else of its own. His bare yes
    to THAT runs nothing: it resumes the worker with it. Disarm: the later question takes the act the one before
    held → his yes about a phone number sends the message → red."""
    first = _held("b0-1")
    assert asyncio.run(worker_api.answer(first, "read it to me first")) is True and door.ran == []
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
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **_k: got.append(a) or True)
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
    """The door refused them (a spent or expired question): the question comes back, as it stands."""
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: False)
    ask = _inline()
    p = {"key": "b0-9", "dispatch": "", "title": "delete the widget Trips", "state": board.WAITING,
         "question": "Shall I delete the widget Trips?", "ask_id": ask, "since": 1}
    r = _say_to(p, "ok, delete it", monkeypatch)
    assert r.status == "failed" and r.data["delivered"] is False and r.data["asked"] == p["question"]


# ── whoever drives the act reads the answer to its question ─────────────────────────────────────────────────────
def test_a_stray_is_on_a_row_a_worker_drives_runs_nothing(door, monkeypatch):
    """A worker's row + `is: yes` + a sentence that is no declared answer: nothing it held runs, the worker is resumed
    with his words. Disarm: `deliver` takes the pick on any row → the held act runs on the model's reading → red."""
    ask = _held("b0-1")
    p = {"key": "b0-1", "dispatch": "", "title": "Group Trip", "state": board.WAITING, "question": "Shall I?",
         "ask_id": ask, "since": 1}
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    r = _say_to(p, "how is the group thing going?", monkeypatch, **{"is": "yes"})   # a stray `is`: read by nobody
    assert r.status == "ok" and door.ran == [], "a task reads its own answer"
    assert door.resumed and door.resumed[0][1]["answer"] == "how is the group thing going?"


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


@pytest.mark.parametrize("lang, his", [("es", "Sí, te lo pido a ti"), ("es", "Sí. Adelante."), ("en", "Yes, go ahead")])
def test_his_longer_yes_with_is_yes_decides_past_a_line_of_ours_that_asked_nothing(door, monkeypatch, lang, his):
    """30-11: our «that's a yes, then» came after the question and his three yeses were refused. Disarm: `is` not
    read (no `proven`) or `last(any_line=True)` → nothing runs → red."""
    p = _to_held(monkeypatch, door, lang)
    told("")                                               # a line of ours that asked nothing
    he_speaks()
    _say_to(p, his, monkeypatch, **{"is": "yes"})
    assert door.ran == [{"note": "b0-1"}], "his yes, declared plain by the model, was not taken"


@pytest.mark.parametrize("his", ["Sí, pero espera", "Sí, pero cámbiale la hora", "Sí, ciérralo"])
def test_a_yes_with_a_condition_and_is_other_never_runs_the_act(door, monkeypatch, his):
    """Disarm: `is` ignored (the prefix alone decides) → the original act runs on a conditional yes → red."""
    p = _to_held(monkeypatch, door, "es")
    told("")
    he_speaks()
    _say_to(p, his, monkeypatch, **{"is": "other"})
    assert door.ran == [], "a conditional yes ran the original act"
    assert door.resumed and door.resumed[0][1]["answer"] == his, "the worker reads his words"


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
    _say_to(p, "Sí, te lo pido a ti", monkeypatch, **{"is": "yes"})
    assert seen == [], "a delivery that failed was counted as decided"
    fails[0] = False
    _say_to(p, "Sí, te lo pido a ti", monkeypatch, **{"is": "yes"})
    assert seen == [p["ask_id"]] and door.ran == [{"note": "b0-1"}]
