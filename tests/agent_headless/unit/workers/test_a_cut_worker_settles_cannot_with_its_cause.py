"""V2-968 C9 · A worker cut by the account's energy settles `cannot` with that cause — never by its end state.

Audit 2026-12-13: a worker died on the gateway's «out of energy»; its end state happened to read true already, so the
circuit said «cumplido y comprobado», and the mouth said «un fallo del proveedor». A worker that ended NOT ok while the
account's energy is out (the engine's own declared state, `energy.limits.exhausted`) was CUT: `cannot`, why
`out_of_energy`, and what he hears is the energy's line for the stop's cause. Varied: the cause (an empty account, an
unrenewed lease) and the end state (true, false); disarmed by the state, an ending is judged as before.
"""
from __future__ import annotations

import pytest

from i18n import langs
from memory import db as memdb
from nucleo import circuit
from nucleo.circuit import ending, spec
from nucleo.circuit import ledger as T
from nucleo.energy import limits

THERE = {"all": [{"widget": "agenda", "collection": "meetings", "where": {"title~": "Inspection"}}]}
GONE = {"all": [{"widget": "agenda", "collection": "meetings", "where": {"title~": "Inspection"}, "expect": "absent"}]}
PROVIDER = 'API Error: 402 {"error":"out_of_energy"}'


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    memdb.reset_db()
    memdb.get_db()
    spec.reset()
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "w"))
    from widgets.agenda import data as agenda, gcal
    monkeypatch.setattr(gcal, "svc", lambda: None)
    db = agenda.load_db()
    db["meetings"] = [{"id": "m1", "title": "Inspection", "date": "2026-12-14", "startTime": "16:30", "endTime": "17:00"}]
    store.save(agenda.WIDGET_ID, db)
    monkeypatch.setattr(limits, "_publish", lambda: None)
    yield
    limits._exhausted.update(reason=None, at=0.0)
    spec.reset()
    memdb.reset_db()


def _rec(done_when, **kw):
    from nucleo.workers.session import SessionRecord
    r = SessionRecord(task_id="t1", goal="book the car inspection and put it in the agenda", done_when=done_when)
    r.ok, r.result_summary = False, PROVIDER
    for k, v in kw.items():
        setattr(r, k, v)
    return r


@pytest.mark.parametrize("reason", ["balance_depleted", "lease_unrenewed"])
@pytest.mark.parametrize("dw", [THERE, GONE], ids=["end-state-true", "end-state-false"])
def test_a_worker_cut_by_the_energy_is_cannot_with_its_cause(world, reason, dw):
    limits.note_exhausted(reason)
    rec = _rec(dw)
    T.opened(rec, {"src": "voice"})
    assert circuit.close(rec, relay_cap=2) == "cannot" and rec.verdict == "cannot"
    assert rec.handoff == "", "a cut is never relaunched: the next worker would be cut the same way"
    assert rec.result_summary.startswith(limits.spoken_line(reason)) and "402" not in rec.result_summary
    rec.status = "error"                                 # as the session's ending sets it
    T.closed(rec)
    kept = ending.of(rec.uid)                            # a task of the queue keeps its verdict in its ending
    assert T.store().task_get(rec.uid)["state"] == "failed"
    assert kept.get("verdict") == "cannot" and kept.get("why") == ending.OUT_OF_ENERGY


def test_the_line_is_the_stops_own_never_a_providers(world):
    limits.note_exhausted("energy_denied")
    rec = _rec(THERE)
    circuit.close(rec, relay_cap=2)
    spoken = langs.current_language()
    assert rec.result_summary == spoken.energy_exhausted
    assert spoken.worker_failed not in rec.result_summary and spoken.worker_provider_problem not in rec.result_summary


def test_with_energy_an_ending_is_judged_as_before(world):
    """The disarm: no declared cut, so a worker that ended not ok over a true end state is judged by it."""
    rec = _rec(THERE)
    assert circuit.close(rec, relay_cap=2) == "met" and rec.ending_why == ""


def test_a_worker_that_finished_is_not_cut(world):
    limits.note_exhausted("balance_depleted")
    rec = _rec(THERE, ok=True, result_summary="Booked for Monday 16:30.")
    assert circuit.close(rec, relay_cap=2) == "met"


@pytest.mark.parametrize("where", ["step_result", "result", "error"])
def test_the_audits_shape_a_worker_that_put_the_refusal_in_words_and_ended_ok_is_cut(world, where):
    """The record keeps the refusal its worker received — read as the gateway's `error` code, never words — so a worker
    that ended «ok» after it (it worded the error) is still cut; the account's state is not read at all."""
    from nucleo.workers.session import SessionRecord
    from nucleo.workers import session_events
    rec = SessionRecord(task_id="t1", goal="book the car inspection", done_when=THERE)
    T.opened(rec, {"src": "voice"})
    data = {"step_result": {"text": 'tool error: {"error":"out_of_energy"}'},
            "result": {"summary": PROVIDER, "ok": True},
            "error": {"message": PROVIDER}}[where]
    host = type("H", (), {"_rec": rec, "_bus": lambda *a, **k: None, "_emit_step_result": lambda *a: None,
                          "_maybe_unstick_permission": lambda *a: None, "_maybe_hand_web": lambda *a: None,
                          "_model": "", "_base_url": "", "_provider": ""})()
    session_events._on_event(host, type("E", (), {"type": where, "data": data})())
    rec.ok, rec.result_summary = True, "I could not finish: the service said I am out of energy."
    assert limits.exhausted() is None and rec.cut == ending.OUT_OF_ENERGY
    assert circuit.close(rec, relay_cap=2) == "cannot", "never «done and checked» over a cut"


@pytest.mark.parametrize("text, cut", [('API Error: 402 {"error":"out_of_energy"}', True),
                                       ('{"error": "rate_limited"}', False),
                                       ("out_of_energy, it said", False), ("", False)])
def test_the_refusal_is_the_gateways_code_read_as_data(text, cut):
    assert limits.refused(text) is cut


def test_another_failure_while_the_energy_is_out_is_not_labelled_energy(world):
    limits.note_exhausted("balance_depleted")
    rec = _rec(GONE, error_class="network")
    assert circuit.close(rec, relay_cap=2) != "cannot" and rec.ending_why == ""


def test_energy_renewed_before_the_close_still_settles_the_cut(world):
    rec = _rec(THERE, cut=ending.OUT_OF_ENERGY)
    assert limits.exhausted() is None and circuit.close(rec, relay_cap=2) == "cannot"
