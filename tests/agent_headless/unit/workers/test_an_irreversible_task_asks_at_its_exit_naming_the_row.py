"""An irreversible task asks at its EXIT, naming the row it found — never at its birth on his words (INI-083 H5c).

Measured (Tester round 2, H5c): «borra a Tony» started as `account_change`, and the task door asked before any row was
located, quoting his request («esto puede ser irreversible («borrar el contacto…»)»); the question then came back every
turn re-worded by the model («sigue esperando tu sí para borrar a …»), which no yes of his could answer.

  · only a class that DECLARES it (`EventType.asks_first`: money, whose act has no row) asks before it starts;
  · a worker's card act that needs his yes asks by the turn's one gate verdict (`confirm_gate.decide`): the act's own
    question, naming the row — or nothing is asked when no row is named (no such contact: the worker says so);
  · a waiting question is said again by its id (`task_say again`): its door says it as it was asked, never re-worded.

Disarm: `asks_first` reading the level alone, `exit_risk.card_ask` → None, or `task_say` without `again`, and these go red.
"""
from __future__ import annotations

import pytest

from nucleo.acts import errand
from nucleo.events import vocabulary


def test_an_account_change_starts_unasked_and_money_still_asks_first():
    assert not errand.asks_first("account_change", confirmed=False), "asked on his words before any row was found"
    assert errand.asks_first("moves_money", confirmed=False)


def test_only_a_class_that_declares_it_asks_before_it_starts():
    for t in vocabulary.TYPES:
        if t.name.startswith("errand.") and t.level == "critical":
            cls = t.name.split(".", 1)[1]
            assert errand.asks_first(cls, confirmed=False) is bool(t.asks_first), cls


@pytest.fixture
def ct(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.contactos import data as d
    for name in ("Tony Ferrán", "Lucy Hart"):
        d.apply_action("add_contact", {"name": name})
    return d


def _id(ct, name):
    return next(c["id"] for c in ct.load_db()["contacts"] if c["name"] == name)


def _remove(contact_id: str) -> dict:
    return {"widget_id": "contactos", "action": "remove_contact", "payload": {"contactId": contact_id}}


@pytest.mark.parametrize("who", ["Tony Ferrán", "Lucy Hart"])
def test_the_exit_question_names_the_row_it_found(ct, who):
    from nucleo.workers import exit_gate
    got = exit_gate.card_ask("widget_data", _remove(_id(ct, who)))
    assert got and who in got.get("question", ""), got


@pytest.mark.parametrize("ref", ["Ramón Pérez", "c_does_not_exist"])
def test_a_row_that_does_not_exist_is_said_and_nothing_is_asked(ct, ref):
    from nucleo.workers import exit_gate
    got = exit_gate.card_ask("widget_data", _remove(ref))
    assert got and got.get("refused") and not got.get("question"), got


def test_an_act_that_is_not_a_card_act_keeps_its_own_line():
    from nucleo.workers import exit_gate
    assert exit_gate.card_ask("propose_rule", {"sentence": "x"}) is None


QUESTION = "¿Borro «Tony Ferrán» del directorio? Lo podrás recuperar."


@pytest.fixture
def waiting(monkeypatch):
    from nucleo.circuit import asked_last, asker
    from nucleo.conversation_host import acts_tasks
    from nucleo.switchboard import act, board
    procs = [{"key": "k_h5c", "question": QUESTION, "ask_id": "ask_h5c", "title": "w_remove"}]
    monkeypatch.setattr(board, "open_processes", lambda: procs)
    monkeypatch.setattr(acts_tasks, "numbered", lambda which: None)
    monkeypatch.setattr(asker, "artefact", lambda key: {"options": ["sí", "no"]})
    monkeypatch.setattr(asked_last, "told_since_he_began", lambda ask_id: False)
    monkeypatch.setattr(act, "deliver", lambda *a, **k: pytest.fail("his words were handed over to be asked again"))
    return procs


def test_a_waiting_question_is_said_again_by_its_id_as_it_was_asked(waiting):
    from nucleo.conversation_host import acts_tasks
    r = acts_tasks._say_one("k_h5c", {"task": "k_h5c", "again": True})
    assert r.status == "ok" and r.data["asked"] == QUESTION and r.data["ask_id"] == "ask_h5c", r.data
    assert r.data.get("says") == "door" and r.data["answers"] == ["sí", "no"]


def test_again_on_a_task_with_no_question_is_not_open(waiting):
    from nucleo.conversation_host import acts_tasks
    waiting.clear()
    r = acts_tasks._say_one("k_h5c", {"task": "k_h5c", "again": True})
    assert r.status == "failed" and r.data["reason"] == "not_open"


def test_the_task_door_declares_again():
    import json
    from pathlib import Path
    import nucleo.conversation_host as ch
    spec = json.loads((Path(ch.__file__).parent / "declared.json").read_text())["acts"]["task_say"]
    assert spec["schema"]["properties"]["again"]["type"] == "boolean"


@pytest.mark.parametrize("own, refused", [("", False), (None, True)])
def test_an_irreversible_act_with_no_sentence_of_its_own_is_asked_never_refused(monkeypatch, own, refused):
    """R1 (#573): an irreversible act that declares no sentence and has no rows («clear all» on a generated widget) is
    asked by the generic confirmation; «which?» only when a fact its question needs cannot be named. Disarm: the
    `which` branch refusing whatever `own_question` says → red."""
    from nucleo import on_his_behalf
    from nucleo.workers import exit_risk
    from widgets import confirm_gate
    monkeypatch.setattr(on_his_behalf, "_resolve", lambda p: ("w-notes", "clear_all", {}))
    monkeypatch.setattr(confirm_gate, "decide", lambda wid, act, inner: {"kind": "which"})
    monkeypatch.setattr(confirm_gate, "own_question", lambda wid, act, inner: own)
    monkeypatch.setattr(confirm_gate, "asks_which", lambda wid, act, inner: {"which": []})
    got = exit_risk.card_ask("widget_data", {"widget_id": "w-notes", "action": "clear_all", "payload": {}})
    assert (got is not None and "refused" in got) is refused, got
