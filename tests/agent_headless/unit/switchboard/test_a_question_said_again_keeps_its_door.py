"""INI-103-T2: a question said again keeps its identity — a mute in the same `task_say` never swallows `again`."""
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
