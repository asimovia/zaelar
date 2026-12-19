"""A look-now question that closes unanswered ends its row with a CODE, never a sentence of the core (INI-083).

`notice_ask.close_quietly` is the one closer of a look-now question's row; it takes `why=` (a code of
`verdict.REASONS`) and `said=` (the only fact the outcome keeps: his decision). Each way it closes — no answer within its
wait, the turn ended, its line never sounded, his yes or no — leaves the code in the row's ending and no sentence in its
outcome; a word outside the vocabulary is not kept.
"""
from __future__ import annotations

import pytest

from memory import db as memdb
from memory import tasks_store as ts
from nucleo import circuit
from nucleo.circuit import verdict


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    yield
    memdb.reset_db()


def _asked(uid: str, monkeypatch) -> str:
    from tests.agent_headless.unit.asked_row import seed
    return seed(uid, {"ask_id": f"{uid}-n1", "corr_id": f"{uid}-n1", "uid": uid, "inline": True, "question": "q",
                      "said": True, "retained": {"kind": "notice"}})["ask_id"]


@pytest.mark.parametrize("close, code", [
    (lambda key: __import__("nucleo.conversation_host.look_now", fromlist=["x"])._lapse(key), "no_answer"),
    (lambda key: __import__("nucleo.conversation_host.look_now", fromlist=["x"]).turn_over(), "turn_ended"),
    (lambda key: __import__("nucleo.conversation_host.look_now", fromlist=["x"]).close(key, "never_sounded"),
     "never_sounded"),
])
def test_each_way_a_look_now_question_closes_leaves_its_code(fresh_db, monkeypatch, close, code):
    from nucleo.conversation_host import look_now, owed
    uid, key = f"ln-{code}", f"k-{code}"
    ask_id = _asked(uid, monkeypatch)
    monkeypatch.setattr(owed, "_back", lambda k: None)
    monkeypatch.setattr(look_now, "_back", lambda *a, **k: None, raising=False)
    look_now._asking.clear(), look_now._after_turn.clear()
    look_now._asking[key] = {"ask_id": ask_id, "row": uid, "timer": None}
    if code == "turn_ended":
        look_now._after_turn.add(key)
    close(key)
    assert code in verdict.REASONS
    assert circuit.ending_of(uid)["why"] == code
    assert ts.task_get(uid)["outcome"] == "", "no sentence of the core in the row's outcome"


@pytest.mark.parametrize("said", ["yes", "no"])
def test_his_answer_is_the_fact_the_outcome_keeps(fresh_db, monkeypatch, said):
    from nucleo.pulse import notice_ask
    uid = f"ln-ans-{said}"
    notice_ask.close_quietly(_asked(uid, monkeypatch), uid, why="answered", said=said)
    assert circuit.ending_of(uid)["why"] == "answered" and ts.task_get(uid)["outcome"] == said


def test_close_quietly_takes_no_text_as_its_reason(fresh_db, monkeypatch):
    from nucleo.pulse import notice_ask
    uid = "ln-text"
    with pytest.raises(TypeError):
        notice_ask.close_quietly(_asked(uid, monkeypatch), uid, "its line never sounded")
    notice_ask.close_quietly(_asked(uid, monkeypatch), uid, why="its line never sounded")
    assert circuit.ending_of(uid).get("why", "") == "" and ts.task_get(uid)["outcome"] == ""
