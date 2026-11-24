"""A yes the model claims is taken only when HIS words read as one (CRIT-C13, node 2.1826).

Replayed from his engine (2026-11-22, run_16x000031): a task asked «¿Te creo el grupo «Viaje» con Tony…?»,
he said «¿Qué tal va lo del grupo?», and the manager called `task_say {"text": "Sí", "is": "yes"}` — the asker took
choice 0 and the group was created. What reaches a row is now his batch (`routing.said()`), never the model's
`text`; a claimed yes to an open question passes only when the one go-ahead reading (`switchboard/act.GO_AHEAD`,
in doubt false) reads his answer as his yes; otherwise the tool fails `not_his_yes`, nothing is answered and the
question stays open. A no is not read (a false no costs one question). The reading here is a double that answers by
his words; the real model is measured in the sandbox.
"""
from __future__ import annotations

import json

import pytest

from memory import tasks_store as ts
from nucleo import queue
from nucleo.conversation_host import acts_tasks, routing
from nucleo.switchboard import act, board
from voice import attention as _attention

_REAL_WAS_TYPED = _attention.was_typed   # the real one: some tests patch it, the typed-line tests read it as it is

QUESTION = {"es": "¿Te creo el grupo «Viaje» con Tony?", "en": "Shall I create the group «Viaje» with Tony?"}
ORDER = {"es": "crea un grupo de WhatsApp con Tony que se llame Viaje",
         "en": "create a WhatsApp group with Tony called Viaje"}
HIS_YES = {"es": ["sí, créalo", "vale, hazlo"], "en": ["yes, go ahead", "sure, create it"]}
NOT_YES = {"es": ["¿Qué tal va lo del grupo?", "uf, qué día llevo", "vale, ¿y mañana qué tiempo hace?"],
           "en": ["How is the group thing going?", "what a day I'm having", "ok, and what's the weather tomorrow?"]}


def _waiting(lang: str, monkeypatch) -> tuple[dict, list]:
    tid = queue.add("worker", ORDER[lang])
    queue.signal(tid, "start", by="pulse")
    queue.signal(tid, "wait", by="owner", ask=QUESTION[lang], waiting_for="user_answer")
    p = {"key": tid, "dispatch": "", "title": ORDER[lang], "state": board.WAITING, "question": QUESTION[lang],
         "ask_id": f"ask-{tid}", "since": 1}
    monkeypatch.setattr(board, "open_processes", lambda: [p])
    from nucleo.circuit import asked_last          # asked, and said to him whole: the yes guards hold (`_heard`)
    asked_last.note(p["ask_id"])
    _heard(p, monkeypatch)
    answered: list = []
    from nucleo.cli import worker_api
    monkeypatch.setattr(worker_api, "answer_soon", lambda ask_id, text, choice: answered.append((ask_id, text, choice)) or True)
    read: list = []

    def _model(words, what=""):
        read.append((words, what))
        last = words.strip().splitlines()[-1]
        return json.dumps({"confirmed": any(f"he answered: {y}" in last for ys in HIS_YES.values() for y in ys),
                           "why": "his answer to the question"})
    monkeypatch.setattr(act, "_go_ahead_model", _model)
    return p, answered


def _say(text: str, monkeypatch, model_text: str = "Sí"):
    monkeypatch.setitem(routing._last, "said", text)
    return acts_tasks._say({"task": f"#{ts.task_get(next(iter(board.open_processes()))['key'])['num']}",
                            "text": model_text, "is": "yes"})


@pytest.mark.parametrize("lang", ["es", "en"])
def test_the_status_question_of_12_33_releases_nothing(lang, monkeypatch):
    p, answered = _waiting(lang, monkeypatch)
    r = _say(NOT_YES[lang][0], monkeypatch)
    assert r.status == "failed" and r.data["reason"] == "not_his_yes" and answered == []
    assert ts.task_get(p["key"])["state"] == "waiting"
    slot = ts.artifact_get(p["key"], act.EARLY_YES) or {}
    assert slot.get("confirmed") is False and slot.get("why") and not slot.get("at")   # never a yes a later act takes


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("i", [1, 2])
def test_a_remark_or_an_unrelated_vale_is_not_his_yes(lang, i, monkeypatch):
    _p, answered = _waiting(lang, monkeypatch)
    assert _say(NOT_YES[lang][i], monkeypatch).data.get("reason") == "not_his_yes" and answered == []


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("i", [0, 1])
def test_his_yes_to_the_question_is_delivered_as_he_said_it(lang, i, monkeypatch):
    p, answered = _waiting(lang, monkeypatch)
    said = HIS_YES[lang][i]
    r = _say(said, monkeypatch, model_text="w_the_model_s_own_word")
    assert r.status == "ok" and answered == [(p["ask_id"], said, 0)]      # his words, never the model's `text`
    assert (ts.artifact_get(p["key"], act.EARLY_YES) or {}).get("confirmed") is True


def test_the_reading_sees_the_question_and_his_answer_not_earlier_answers(monkeypatch):
    p, _ = _waiting("es", monkeypatch)
    seen = []
    monkeypatch.setattr(act, "_go_ahead_model", lambda words, what="": seen.append(words) or "")
    _say("¿Qué tal va lo del grupo?", monkeypatch)
    assert seen and f"asked «{QUESTION['es']}» he answered: ¿Qué tal va lo del grupo?" in seen[0]
    assert "Sí" not in seen[0].split("he answered:")[-1]


@pytest.mark.parametrize("model", [lambda w, what="": "", lambda w, what="": "not json",
                                   lambda w, what="": (_ for _ in ()).throw(TimeoutError("late"))])
def test_an_unread_late_or_failing_reading_leaves_the_question(model, monkeypatch):
    p, answered = _waiting("en", monkeypatch)
    monkeypatch.setattr(act, "_go_ahead_model", model)
    r = _say("yes, go ahead", monkeypatch)
    assert r.status == "failed" and answered == [] and ts.task_get(p["key"])["state"] == "waiting"


def test_a_no_is_not_read_and_reaches_the_question(monkeypatch):
    p, answered = _waiting("es", monkeypatch)
    monkeypatch.setattr(act, "_go_ahead_model", lambda *a, **k: pytest.fail("a no is never read"))
    monkeypatch.setitem(routing._last, "said", "no, déjalo")
    assert acts_tasks._say({"task": f"#{ts.task_get(p['key'])['num']}", "is": "no"}).status == "ok"
    assert answered == [(p["ask_id"], "no, déjalo", 1)]


def test_the_reading_is_said_as_a_go_ahead_event_with_its_why(monkeypatch):
    _p, _ = _waiting("en", monkeypatch)
    events = []
    import voice.observer as obs
    monkeypatch.setattr(obs, "emit", lambda *a, **k: events.append((a, k)))
    _say("How is the group thing going?", monkeypatch)
    ev = [k["extra"] for _a, k in events if (k.get("extra") or {}).get("event") == "go_ahead"]
    assert ev and ev[0]["confirmed"] is False and ev[0]["why"]


@pytest.mark.parametrize("said, taken", [("How is the group thing going?", False), ("yes, go ahead", True)])
def test_a_parked_step_s_yes_is_read_from_his_words_too(said, taken, monkeypatch):
    p, _ = _waiting("en", monkeypatch)
    p["ask_id"] = f"{board.STEP}s1"
    clicked = []
    from widgets.navegador import tasks as nav
    monkeypatch.setattr(nav, "answer", lambda step, answer: clicked.append((step, answer)))
    assert act.deliver(p, said, act.YES) is taken and bool(clicked) is taken


def test_a_parked_step_of_a_session_with_no_row_takes_his_yes(monkeypatch):
    _waiting("en", monkeypatch)
    p = {"key": "session:x", "dispatch": "x", "title": "w_trip", "state": board.WAITING,
         "question": "Shall I press «Book»?", "ask_id": f"{board.STEP}s9", "since": 1}
    clicked = []
    from widgets.navegador import tasks as nav
    monkeypatch.setattr(nav, "answer", lambda step, answer: clicked.append(step))
    assert act.deliver(p, "yes, go ahead", act.YES) is True and clicked == ["s9"]
    assert act.deliver(p, "How is the group thing going?", act.YES) is False and clicked == ["s9"]


def test_the_answer_s_verdict_keeps_what_the_read_before_asking_left(monkeypatch):
    p, _ = _waiting("es", monkeypatch)
    ts.artifact_put(p["key"], act.EARLY_YES, {"read": 1.0, "n": 1})
    _say("¿Qué tal va lo del grupo?", monkeypatch)
    slot = ts.artifact_get(p["key"], act.EARLY_YES)
    assert slot["read"] == 1.0 and slot["n"] == 1 and slot["confirmed"] is False



def _heard(p: dict, monkeypatch, *, whole: bool = True, onset: float = 0.0, another: bool = False) -> float:
    """Our line said after the question was asked (whole or cut), his onset, and another line of ours after it."""
    from nucleo.circuit import asked_last
    from nucleo.input import typed
    from voice import attention
    monkeypatch.setattr(attention, "was_typed", lambda within_s=45.0, now=None: False)
    start = asked_last.asked_at(p["ask_id"]) + 1.0
    asked_last.ours(start, start + 2.0, whole)
    if another:
        asked_last.ours(start + 3.0, start + 4.0, True, "ask-other" if another == "question" else "")
    monkeypatch.setitem(typed._state, "last_onset", onset or start + 5.0)
    return start


@pytest.mark.parametrize("case, why", [("unheard", "not heard"), ("cut", "not heard"), ("early", "began before"),
                                        ("after", "another question")])
def test_a_yes_to_a_question_he_did_not_hear_or_answer_releases_nothing(case, why, monkeypatch):
    """His yes answers a question only when he HEARD it whole, his sentence began after it began to sound, and no other
    line of ours came after it (the guards a message's yes had, for every question at the one door)."""
    from nucleo.circuit import asked_last
    p, answered = _waiting("en", monkeypatch)
    asked_last.reset()
    asked_last.note(p["ask_id"])
    if case == "cut":
        _heard(p, monkeypatch, whole=False)
    elif case == "early":
        start = _heard(p, monkeypatch)
        __import__("nucleo.input.typed", fromlist=["x"])._state["last_onset"] = start - 0.5
    elif case == "after":
        _heard(p, monkeypatch, another="question")
    r = _say(HIS_YES["en"][0], monkeypatch)
    assert r.status == "failed" and r.data["reason"] == "not_heard" and why in r.data["why"] and answered == [], r


def test_disarmed_the_heard_guards_take_the_yes(monkeypatch):
    from nucleo.circuit import asked_last
    p, answered = _waiting("en", monkeypatch)
    asked_last.reset()
    asked_last.note(p["ask_id"])                      # nothing of ours said since it was asked
    monkeypatch.setattr(act, "not_his_answer", lambda p, words="": "")
    assert _say(HIS_YES["en"][0], monkeypatch).status == "ok" and answered, "the guard the test exists for"


@pytest.mark.parametrize("heard_chars, whole", [(None, True), (11, True), (4, False)])
def test_the_mouth_notes_each_line_of_ours_that_sounded_for_the_yes_it_may_be_asked(monkeypatch, heard_chars, whole):
    """The guards read what the mouth that says a line reports: a line said after the question, whole or cut by him
    (`mouth._sounded` → `asked_last.ours`). Without it no yes would ever be taken."""
    import asyncio
    from types import SimpleNamespace
    from conversation.mouth import SayEnded, SayStarted
    from nucleo.circuit import asked_last
    from nucleo.conversation_host import wall
    from nucleo.conversation_host.mouth import WallMouth
    monkeypatch.setattr("bus.sse.publish", lambda ev: None)
    wall._reset_for_tests()
    asked_last.reset()
    asked_last.note("ask-m")

    class Voice:
        def speak(self, order, ack):
            self.ack = ack
            return True
    v = Voice()
    m = WallMouth(SimpleNamespace(now_ms=lambda: 5), voice=v, ack_later=lambda s: None)
    asyncio.run(m.say(SimpleNamespace(say_id="s_1", text="w_shall I?", channels=frozenset({"voice"}),
                                      endpoint="holder", request_id="r_1", notice_key=None)))
    v.ack(SayStarted("s_1", 1))
    v.ack(SayEnded("s_1", "played" if whole else "cut", heard_chars, 2, "holder"))
    wall._reset_for_tests()
    got = asked_last.said_since("ask-m")
    assert got is not None and got[1] is whole and got[2] is False, got



def test_a_line_of_ours_that_asks_nothing_after_it_keeps_his_yes(monkeypatch):
    """With two workers, task B's «still on it» after task A's question does not take A's yes away: only another
    QUESTION of ours does."""
    p, answered = _waiting("en", monkeypatch)
    _heard(p, monkeypatch, another="still")
    assert _say(HIS_YES["en"][0], monkeypatch).status == "ok" and len(answered) == 1


def test_after_a_restart_the_read_of_his_words_decides(monkeypatch):
    """The question's time lives in the process: after a restart it is not known, and the read decides (never
    «not heard» for ever)."""
    from nucleo.circuit import asked_last
    p, answered = _waiting("en", monkeypatch)
    asked_last.reset()                                # a restart: no note of the ask, a line of ours after it
    asked_last.ours(1.0, 2.0, True)
    assert _say(HIS_YES["en"][0], monkeypatch).status == "ok" and len(answered) == 1


def test_a_refused_yes_lets_the_question_said_again_take_the_next(monkeypatch):
    """Refused because another question of ours followed: the door notes the ask again, the model says it again, and
    his next yes answers it."""
    from nucleo.circuit import asked_last
    from nucleo.input import typed
    from voice import attention
    clock = [100.0]
    monkeypatch.setattr(asked_last.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(attention, "was_typed", lambda within_s=45.0, now=None: False)
    p, answered = _waiting("en", monkeypatch)
    asked_last.reset()
    asked_last.note(p["ask_id"])                                   # asked at 100
    asked_last.ours(101.0, 102.0, True, p["ask_id"])              # the question
    asked_last.ours(103.0, 104.0, True, "ask-other")              # another question of ours after it
    monkeypatch.setitem(typed._state, "last_onset", 105.0)
    clock[0] = 106.0
    assert _say(HIS_YES["en"][0], monkeypatch).status == "failed" and answered == []   # noted again at 106
    asked_last.ours(107.0, 108.0, True)                           # said again by the conversation
    monkeypatch.setitem(typed._state, "last_onset", 109.0)
    r = _say(HIS_YES["en"][1], monkeypatch)
    assert r.status == "ok" and len(answered) == 1, r
    monkeypatch.setattr(asked_last, "again", lambda ask_id: None)  # disarmed: refused for ever
    asked_last.note(p["ask_id"]); clock[0] = 110.0                  # noqa: E702
    asked_last.ours(111.0, 112.0, True, p["ask_id"])
    asked_last.ours(113.0, 114.0, True, "ask-other")
    _say(HIS_YES["en"][0], monkeypatch)
    asked_last.ours(115.0, 116.0, True)
    assert _say(HIS_YES["en"][1], monkeypatch).status == "failed", "the guard the test exists for"

def test_a_typed_yes_to_a_question_shown_as_a_card_is_taken(monkeypatch):
    """In a text session the question arrives as a notice card, shown and not spoken: the mouth notes it as read, and
    a typed yes (no onset) answers it."""
    import asyncio
    from types import SimpleNamespace
    from nucleo.circuit import asked_last
    from nucleo.conversation_host import mouth, wall
    from voice import attention
    p, answered = _waiting("en", monkeypatch)
    asked_last.reset()
    asked_last.note(p["ask_id"])
    monkeypatch.setattr(attention, "was_typed", lambda within_s=45.0, now=None: True)
    monkeypatch.setattr("bus.sse.publish", lambda ev: None)
    monkeypatch.setattr(mouth, "_card", lambda order: None)
    wall._reset_for_tests()
    m = mouth.WallMouth(SimpleNamespace(now_ms=lambda: 5), voice=None, ack_later=lambda s: None)
    asyncio.run(m.say(SimpleNamespace(say_id="s_2", text=QUESTION["en"], channels=frozenset({"text"}),
                                      endpoint="holder", request_id="r_2", notice_key="n_1")))
    wall._reset_for_tests()
    assert _say(HIS_YES["en"][0], monkeypatch).status == "ok" and len(answered) == 1


def test_a_question_the_one_asker_puts_on_his_screen_is_read_there(monkeypatch):
    """Measured on the sandbox (2026-11-22): a worker's question reached him only as its card, and his first yes was
    refused «not heard». The one asker puts it on screen whole: that is the line his yes answers."""
    from nucleo.circuit import asked_last, asker
    asked_last.reset()
    monkeypatch.setattr(asker, "keep", lambda uid, entry: None)
    monkeypatch.setattr(asker, "_subscribe", lambda: None)
    asker.ask("", {"ask_id": "ask-c", "question": "w_shall I?"})
    got = asked_last.said_since("ask-c")
    assert got and got[1] is True and got[2] is False, got



@pytest.mark.parametrize("then, taken", [("same", True), ("same_cut", True), ("other", False)])
def test_a_question_shown_and_then_spoken_is_one_question(monkeypatch, then, taken):
    """A voice session: the asker puts its question on screen, then its notice SPEAKS it — the same ask, never «another
    question after it» (the Auditor, reproduced at the guard); only another ask's question takes his yes away."""
    import time
    from nucleo.circuit import asked_last, asker
    from nucleo.conversation_host import mouth
    from nucleo.input import typed
    from voice import attention
    p, answered = _waiting("en", monkeypatch)
    asked_last.reset()
    monkeypatch.setattr(attention, "was_typed", lambda within_s=45.0, now=None: False)
    monkeypatch.setattr(asker, "keep", lambda uid, entry: None)
    monkeypatch.setattr(asker, "_subscribe", lambda: None)
    asker.ask("", {"ask_id": p["ask_id"], "question": QUESTION["en"]})         # its card
    t = time.monotonic()
    if then == "other":
        asked_last.ours(t, t + 0.1, True, "ask-other")
    else:
        mouth._ours(t, then == "same", f"owed:ask:{p['ask_id']}")             # its notice, spoken (or cut)
    monkeypatch.setitem(typed._state, "last_onset", time.monotonic() + 1.0)
    r = _say(HIS_YES["en"][0], monkeypatch)
    assert (r.status == "ok") is taken and len(answered) == int(taken), r


def test_only_a_question_notice_names_an_ask():
    """A task's line («the search is done») is `task:<id>:<digest>`, and «task:» holds «ask:»: it is never another ask."""
    from nucleo.conversation_host import mouth
    assert mouth.ask_of("ask:q1") == "q1" and mouth.ask_of("owed:ask:q1") == "q1"
    assert mouth.ask_of("task:15:ab12") == "" and mouth.ask_of("still:x") == "" and mouth.ask_of(None) == ""


def _card_only(monkeypatch, clock):
    """A worker's question put on his screen as its card at 100 and never said; he had spoken aloud long before."""
    from nucleo.circuit import asked_last
    from nucleo.input import typed
    monkeypatch.setattr(asked_last.time, "monotonic", lambda: clock[0])
    p, answered = _waiting("es", monkeypatch)
    asked_last.reset()
    monkeypatch.setitem(typed._state, "last_onset", 40.0)          # his last utterance ALOUD, long before
    monkeypatch.setitem(typed._state, "end", 44.0)
    asked_last.note(p["ask_id"])                                   # asked at 100
    asked_last.ours(100.0, 100.0, True, p["ask_id"])              # its card on his screen, never said
    return p, answered


def _typed_by_the_inbox(text: str) -> None:
    """His line as the BODY's inbox takes it — the one door that knows it was typed (`turns.listen`)."""
    from nucleo.conversation_host import turns
    turns.listen("conv_inbox", "accepted", {"kind": "user.text", "text": text, "refs": {"iv": "iv_t1", "env": "e_t1"}})


def test_a_typed_yes_to_a_card_never_said_is_taken_even_with_an_old_voice_and_after_a_refusal(monkeypatch):
    """2026-11-24, his engine (Tester, 01:43-01:50): a worker's question was put on his screen as its card and never
    said; his TYPED «sí» was refused «his sentence began before the question was said» — judged by the last thing he
    had said aloud, because the typed stamp lived only in the voice's own process — and every «sí» after it «he has
    not heard the question»: the refusal's `again` dropped the card from what tells it. The body's inbox now marks a
    typed line where the guard reads it, and a painted card stays seen. `was_typed` is NOT patched here: the mark comes
    from the real door. Disarms: `turns.listen` not marking a typed line → red; the card not counted after `again` →
    red."""
    from voice import attention
    clock = [100.0]
    p, answered = _card_only(monkeypatch, clock)
    monkeypatch.setattr(attention, "was_typed", _REAL_WAS_TYPED)  # the real one (`_waiting` stubs it), as the
    monkeypatch.setitem(attention._state, "typed_at", 0.0)        # inbox's mark leaves it
    clock[0] = 160.0
    _typed_by_the_inbox(HIS_YES["es"][0])
    r = _say(HIS_YES["es"][0], monkeypatch)
    assert r.status == "ok" and len(answered) == 1, f"a typed yes to the card he sees was refused: {r.data}"
    answered.clear()
    from nucleo.circuit import asked_last
    asked_last.again(p["ask_id"]); clock[0] = 170.0                # noqa: E702 — a refusal asked it said again
    _typed_by_the_inbox(HIS_YES["es"][1])
    r = _say(HIS_YES["es"][1], monkeypatch)
    assert r.status == "ok" and len(answered) == 1, f"the card stopped counting after `again`: {r.data}"


def test_a_spoken_yes_that_began_and_ended_before_the_question_is_refused(monkeypatch):
    """The consent hole the auditor named (2026-11-24): a «sí» SPOKEN between t=10 and t=11 is not an answer to a
    question said at t=12 — the guard reads when his voice began, and nothing typed marks it. Disarm: excusing an
    utterance that ended before the question → red."""
    from nucleo.circuit import asked_last
    from nucleo.input import typed
    from voice import attention
    clock = [12.0]
    monkeypatch.setattr(asked_last.time, "monotonic", lambda: clock[0])
    p, answered = _waiting("es", monkeypatch)
    monkeypatch.setattr(attention, "was_typed", _REAL_WAS_TYPED)  # the real one: nothing typed marks it
    monkeypatch.setitem(attention._state, "typed_at", 0.0)
    asked_last.reset()
    monkeypatch.setitem(typed._state, "last_onset", 10.0)          # his «sí» aloud, 10 → 11
    monkeypatch.setitem(typed._state, "end", 11.0)
    asked_last.note(p["ask_id"])                                   # the question, said at 12
    asked_last.ours(12.0, 13.0, True, p["ask_id"])
    clock[0] = 14.0
    r = _say(HIS_YES["es"][0], monkeypatch)
    assert r.status == "failed" and answered == [] and "began before" in r.data.get("why", ""), r.data


def test_a_spoken_yes_twenty_seconds_after_he_typed_the_same_words_is_still_spoken(monkeypatch):
    """The auditor's case (2026-11-24): he TYPED a line, and 20 s later SAID the same words aloud, beginning before the
    question was said. A typed mark only covers the line he just typed (10 s), never a later sentence of his voice.
    Disarm: the typed line's window back at its 45 s default → red."""
    import time as _time
    from nucleo.circuit import asked_last
    from nucleo.input import typed
    clock = [12.0]
    monkeypatch.setattr(asked_last.time, "monotonic", lambda: clock[0])
    p, answered = _waiting("es", monkeypatch)
    monkeypatch.setattr(_attention, "was_typed", _REAL_WAS_TYPED)
    asked_last.reset()
    _typed_by_the_inbox(HIS_YES["es"][0])                          # typed…
    monkeypatch.setitem(_attention._state, "typed_at", _time.time() - 20.0)   # …20 s ago
    monkeypatch.setitem(typed._state, "last_onset", 10.0)          # now the same words aloud, from 10
    monkeypatch.setitem(typed._state, "end", 13.5)
    asked_last.note(p["ask_id"])                                   # the question, said at 12
    asked_last.ours(12.0, 13.0, True, p["ask_id"])
    clock[0] = 14.0
    r = _say(HIS_YES["es"][0], monkeypatch)
    assert r.status == "failed" and answered == [] and "began before" in r.data.get("why", ""), r.data
