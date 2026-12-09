"""A worker's notice at an instant that already rings is not a second notice (V2-781 pair 3, 2026-10-10).

ES round: «avísame el día del estreno» → the turn's backstop scheduled 2026-10-30 09:00; three minutes later the
Brain Worker, verifying the date, scheduled its own «¡Hoy es el día!» at the SAME instant. Two alarms for one ask.
The worker's door asks the scheduler for the instant first; a live job there answers it.
"""
from __future__ import annotations

import datetime as _dt

from nucleo.pulse import scheduler as S

#: Instants in the FUTURE, always: fixed dates went stale on 2026-10-31 and the scheduler (rightly) refuses the past.
_D1 = (_dt.date.today() + _dt.timedelta(days=30)).isoformat() + " 09:00"
_D2 = (_dt.date.today() + _dt.timedelta(days=31)).isoformat() + " 09:00"


def test_the_same_instant_answers_with_the_live_job():
    first = S.create("Recuérdale al operador: Dexter", _D1, name="aviso")
    again = S.create_unless_ringing("¡Hoy es el día! Dexter", _D1, "Dexter [worker:7]")
    assert again["ok"] and again["id"] == first["id"] and again.get("existed") is True
    assert len([j for j in S.list_jobs() if j["schedule"] == _D1]) == 1


def test_another_instant_is_scheduled():
    S.create("x", _D1, name="aviso")
    other = S.create_unless_ringing("y", _D2, "y [worker:7]")
    assert other["ok"] and not other.get("existed")


def test_the_worker_door_answers_with_what_already_rings():
    """INI-090 S1 F1: the worker's door is the timed-row door; an instant that already rings answers it (`existed`)."""
    from nucleo.circuit import later
    first = S.create("Recuérdale al operador: Dexter", _D1, name="aviso")
    again = later.schedule("say", _D1, say="¡Hoy es el día! Dexter")
    assert again["ok"] and again.get("existed") and again["task"] == f"cron:{first['id']}"
    assert not later.live(), "no second row, no second clock"
