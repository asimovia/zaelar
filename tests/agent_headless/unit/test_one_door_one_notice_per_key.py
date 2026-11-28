"""A notice is scheduled through ONE door keyed by its caller, so the same thing at the same instant rings once
(V2-953 §#3, node 2.1892).

Three writers each had their own way not to ring twice — the appointment's `_twin`, `add_reminder`'s same-name lookup
and the worker's «any job at that instant». Now `scheduler.once(…, key=)` is the door: the live job with that key at
that instant IS the notice (`existed`), whoever asks; a job written before keys existed answers by its name's key.
"""
from __future__ import annotations

import pytest

from nucleo.pulse import scheduler

AT = "2099-03-14 17:00"


@pytest.fixture
def jobs():
    made: list = []
    yield made
    for jid in made:
        scheduler.cancel(str(jid))


def _once(jobs, what: str, at: str = AT, **k) -> dict:
    r = scheduler.once(f"w_{what}", at, what, key=scheduler.key_for(what), **k)
    if r.get("ok") and not r.get("existed"):
        jobs.append(r["id"])
    return r


def test_the_same_key_at_the_same_instant_is_one_job(jobs):
    first, again = _once(jobs, "renew the insurance"), _once(jobs, "Renew  the INSURANCE")
    assert again["id"] == first["id"] and again.get("existed") is True and len(jobs) == 1


def test_another_instant_or_another_thing_is_another_job(jobs):
    _once(jobs, "renew the insurance")
    _once(jobs, "renew the insurance", "2099-03-14 18:00")
    _once(jobs, "call the plumber")
    assert len(jobs) == 3


def test_an_appointments_notice_and_a_loose_one_with_its_words_are_one(jobs):
    """Every writer goes through the door: the agenda's `aviso: X` keyed by its name finds the same `aviso: X`."""
    a = _once(jobs, "aviso: Dentista", origin="agenda")
    b = _once(jobs, "aviso: Dentista")
    assert b["id"] == a["id"] and len(jobs) == 1


def test_a_job_written_before_keys_existed_answers_by_its_name(jobs):
    old = scheduler.create("w_x", AT, name="renew the insurance")
    jobs.append(old["id"])
    assert _once(jobs, "renew the insurance")["id"] == old["id"] and len(jobs) == 1


def test_disarm_without_the_keyed_lookup_it_rings_twice(jobs, monkeypatch):
    monkeypatch.setattr(scheduler, "_keyed", lambda key, display: None)
    _once(jobs, "renew the insurance"), _once(jobs, "renew the insurance")
    assert len(jobs) == 2, "the test cannot see the door it claims to read"
