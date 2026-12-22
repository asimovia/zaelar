"""INI-103-T2: a question said again keeps its identity — a mute in the same `task_say` never swallows `again`."""
import pytest

from nucleo.circuit import asker
from nucleo.switchboard import board
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (  # noqa: F401
    _say_to, door)


def test_a_question_said_again_with_a_mute_keeps_its_id_and_gen(door, monkeypatch):
    """INI-103-T2: «read it to me again» came as `again` together with `mute_reminders`; the mute answered first and the
    model said the question in its own words, a line with no id — his next yes bound to nothing. Said again, the door
    says ITS question with the same id and gen, and the mute still holds.
    Disarm (seen red): the mute returning before `again` → no `says: door`, no `ask_id`."""
    kept = []
    monkeypatch.setattr(asker, "keep", lambda key, art, **kw: kept.append(art["reminder"]) or True)
    p = {"key": "b0-7", "dispatch": "", "title": "Send Alba", "state": board.WAITING, "question": "Shall I send it?",
         "ask_id": "w_q7", "gen": "w_g7", "since": 1}
    monkeypatch.setattr(asker, "artefact", lambda uid: {"ask_id": "w_q7", "gen": "w_g7", "state": "pending"})
    r = _say_to(p, "read it to me again", monkeypatch, again=True, mute_reminders=True, reads="answers")
    assert r.status == "ok" and (r.data["says"], r.data["ask_id"], r.data["ask_gen"], r.data["asked"]) == (
        "door", "w_q7", "w_g7", "Shall I send it?"), r.data
    assert kept == [{"enabled": False}]
    muted = _say_to(p, "stop reminding me", monkeypatch, mute_reminders=True)
    assert muted.data == {"muted": "w_q7"}


def test_his_answer_with_a_mute_still_reaches_its_door(door, monkeypatch):
    """INI-103-T2: «go ahead» came as `is: yes` with `mute_reminders` in the same call; the mute answered «muted» and
    his yes reached no door — nothing read, nothing sent. A mute silences the reminder and the answer still goes.
    And the mute is moot then: silencing first moved the question's revision under the answer's claim, refused as
    `unrecorded` (seen in a real run). Disarm (seen red): the mute returning whatever the call carries → `muted`,
    nothing handed over; the mute kept with an answer → `kept` not empty."""
    from nucleo.cli import worker_api
    taken, kept = [], []
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: taken.append((a, k.get("observed"))) or True)
    monkeypatch.setattr(asker, "keep", lambda key, art, **kw: kept.append(key) or True)
    p = {"key": "b0-8", "dispatch": "", "title": "Send Alba", "state": board.WAITING, "question": "Shall I send it?",
         "ask_id": "w_q8", "gen": "w_g8", "since": 1}
    monkeypatch.setattr(asker, "artefact", lambda uid: {"ask_id": "w_q8", "gen": "w_g8", "state": "pending"})
    r = _say_to(p, "go ahead", monkeypatch, text="go ahead", reads="answers", mute_reminders=True, **{"is": "yes"})
    assert "muted" not in r.data and [t[0] for t in taken] == [("w_q8", "go ahead")], (r.status, r.data, taken)
    assert kept == [], "with his answer the mute is moot: it never moves the question his answer claims (unrecorded)"


def test_his_second_yes_with_a_mute_that_finds_nothing_to_silence_still_reaches_its_door(door, monkeypatch):
    """INI-103-T2: his second yes came with `mute_reminders`; the reminder could not be kept (nothing left to silence)
    and the mute failed the whole call (`delivered: false`) — the model tried again, was cut and timed out, and he heard
    «I could not complete it» while the send went out. A mute that finds nothing never fails the answer it travels with.
    Disarm (seen red): the failed mute returning first → `delivered: false`, nothing handed over."""
    from nucleo.cli import worker_api
    taken = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: taken.append(a) or True)
    monkeypatch.setattr(asker, "keep", lambda key, art, **kw: False)
    p = {"key": "b0-9", "dispatch": "", "title": "Send Alba", "state": board.WAITING, "question": "Shall I send it?",
         "ask_id": "w_q9", "gen": "w_g9", "since": 1}
    monkeypatch.setattr(asker, "artefact", lambda uid: {"ask_id": "w_q9", "gen": "w_g9", "state": "pending"})
    r = _say_to(p, "and you send it", monkeypatch, text="and you send it", reads="answers", mute_reminders=True,
                **{"is": "yes"})
    assert r.data.get("delivered") is not False and taken == [("w_q9", "and you send it")], (r.status, r.data, taken)
    alone = _say_to(p, "stop reminding me", monkeypatch, mute_reminders=True)
    assert (alone.status, alone.data.get("delivered")) == ("failed", False)


@pytest.mark.parametrize("held", ["answered", "claimed"])
@pytest.mark.parametrize("reads, taken", [("answers", True), (None, True), ("changes", False)])
def test_words_after_his_taken_yes_are_no_new_answer_and_ask_nothing(door, monkeypatch, reads, taken, held):
    """INI-103-T2: his yes was taken (the question `answered`, decision yes) and the send waits for his next words to be
    routed; «and you send it» was read `retry` because the question was no longer pending, and the door asked it
    AGAIN — a new question for a second yes, 0.2 s before the send went out. Words after a taken yes that change
    nothing are no new answer: it stands, nothing is asked. A change still goes as a change. `held`: the question
    already `answered`, or still pending with his answer's claim running its act (the send waiting on these words).
    Disarm (seen red): anything but `pending` read `retry` → `uncertain_answer` with the door's question again."""
    from nucleo.cli import worker_api
    monkeypatch.setattr(worker_api, "answer_soon", lambda *a, **k: True)
    p = {"key": "b0-10", "dispatch": "", "title": "Send Alba", "state": board.WAITING, "question": "Shall I send it?",
         "ask_id": "w_q10", "gen": "w_g10", "since": 1}
    art = {"ask_id": "w_q10", "gen": "w_g10", "retained": {"action": "widget_data"},
           **({"state": "answered", "decision": "yes"} if held == "answered" else {"state": "pending", "claim": {"state": "accepted"}})}
    monkeypatch.setattr(asker, "artefact", lambda uid: art)
    r = _say_to(p, "and you send it", monkeypatch, text="and you send it", **({"reads": reads} if reads else {}))
    if taken:
        assert (r.status, r.data.get("answer_taken"), r.data.get("says")) == ("ok", True, None), r.data
    else:                                  # a change is never taken as the yes it follows: not delivered as one
        assert r.status == "failed" and r.data.get("delivered") is False, r.data


def test_a_question_whose_answer_is_taken_is_never_said_again(door, monkeypatch):
    """INI-103-T2: «and you send it» came as `again` with `is: yes` while his yes's claim was running the send; `again`
    said the question once more — a new question for a second yes. A question whose answer is taken (its claim running,
    or answered) is never said again: the call says the answer is taken. Disarm (seen red): `again` ignoring the claim →
    `says: door` with the question."""
    monkeypatch.setattr(asker, "keep", lambda key, art, **kw: True)
    p = {"key": "b0-11", "dispatch": "", "title": "Send Alba", "state": board.WAITING, "question": "Shall I send it?",
         "ask_id": "w_q11", "gen": "w_g11", "since": 1}
    monkeypatch.setattr(asker, "artefact", lambda uid: {"ask_id": "w_q11", "gen": "w_g11", "state": "pending",
                                                         "claim": {"state": "started"}})
    r = _say_to(p, "and you send it", monkeypatch, again=True, mute_reminders=True, reads="answers", **{"is": "yes"})
    assert (r.status, r.data.get("answer_taken"), r.data.get("says")) == ("ok", True, None), r.data
