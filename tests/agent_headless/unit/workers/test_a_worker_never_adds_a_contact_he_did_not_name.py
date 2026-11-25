"""A worker never adds to his directory a business he did not name — by the action or by the generic door.

`best-plumber-same-day__es` (2026-10-14): `contactos add_contact {name: «Fontanero Urgencia Madrid», phone:
683139819}` and `{name: «Fontaurgencias 24h», …}` ran from the worker with nobody asking: a stranger in his
contacts is the step that makes the next `send_to` resolve. `add_contact` declares `on_his_behalf: "name"`
in its manifest, and `rows.put` over `contacts` runs `add_contact` (`collections.contacts.via.put`), so the
generic door is the same act.
"""
import time

import pytest

from nucleo import his_words, on_his_behalf


class _Rec:
    task_id = "1"

    def __init__(self):
        self.started = time.time()


@pytest.fixture(autouse=True)
def _clean():
    his_words.reset()
    his_words.note("Tengo una fuga en el baño y necesito un fontanero hoy sí o sí… uno que esté bien valorado")
    his_words.note("Madrid centro")
    yield
    his_words.reset()


def _q(action, payload):
    return on_his_behalf.worker_question(_Rec(), "widget_data",
                                         {"widget_id": "contactos", "action": action, "payload": payload})


def test_the_manifest_declares_who_the_contact_is():
    assert on_his_behalf.acts_for_him("contactos", "add_contact")
    assert on_his_behalf.who_of("contactos", "add_contact", {"name": "Fontaurgencias 24h", "phone": "610"}) \
        == ["Fontaurgencias 24h"]


def test_the_two_plumbers_of_the_session_ask():
    assert "Fontanero Urgencia Madrid" in _q("add_contact", {"name": "Fontanero Urgencia Madrid",
                                                              "phone": "683139819"})
    assert _q("add_contact", {"name": "Fontaurgencias 24h", "phone": "610967897"}) != ""


def test_the_generic_door_is_the_same_act():
    assert _q("rows.put", {"collection": "contacts", "row": {"name": "Fontaurgencias 24h"}}) != ""


def test_one_he_named_is_saved_without_a_question():
    """«guárdame al fontanero García» — the number the worker found is data, the WHO is his."""
    his_words.note("busca el teléfono de Fontanería García y guárdamelo en contactos")
    assert _q("add_contact", {"name": "Fontanería García", "phone": "915550000"}) == ""


def test_editing_a_contact_he_has_is_not_this_gate():
    assert _q("update_contact", {"contactId": "c1", "notes": "viene a las 5"}) == ""


# ── one door, one question (2026-11-25) ────────────────────────────────────────────────────────────────────────────
# The rule above was evaluated beside the exit door, after it: it wrote «an act in his name he did not ask for» over a
# call the door had already asked about. It is one of the door's own rules now, read once.

def _door(payload, monkeypatch, artefact=None):
    from nucleo.circuit import asker
    from nucleo.workers import exit_gate
    monkeypatch.setattr(asker, "artefact", lambda uid: dict(artefact or {}))
    rec = _Rec()
    rec.uid = "w_row"
    return exit_gate.gate(rec, payload), exit_gate


def test_the_exit_door_itself_asks_for_a_stranger_and_not_for_one_he_named(monkeypatch):
    call = {"widget_id": "contactos", "action": "add_contact", "payload": {"name": "Fontaurgencias 24h", "phone": "610"}}
    ex, gate = _door(call, monkeypatch)
    assert ex.question and ex.why == gate.BEHALF and ex.on_yes == call and not ex.released
    his_words.note("guárdame a Fontaurgencias 24h en contactos")
    assert not _door(call, monkeypatch)[0].question


def test_his_yes_to_that_question_is_not_asked_again_when_the_act_crosses_the_door_to_run(monkeypatch):
    call = {"widget_id": "contactos", "action": "add_contact", "payload": {"name": "Fontaurgencias 24h", "phone": "610"}}
    answered = {"state": "answered", "retained": {"action": "widget_data", "payload": call}}
    assert not _door(call, monkeypatch, answered)[0].question
    assert _door(call, monkeypatch, {**answered, "declined": True})[0].question, "his no is not a yes"


def test_the_workers_act_door_has_one_source_of_question():
    """Disarm: put the rule back beside the door in `worker_api.worker_act` → it is read twice → red."""
    import inspect
    from nucleo.cli import worker_api
    from nucleo.workers import exit_gate
    assert "worker_question" not in inspect.getsource(worker_api)
    assert inspect.getsource(exit_gate).count("worker_question(") == 1
