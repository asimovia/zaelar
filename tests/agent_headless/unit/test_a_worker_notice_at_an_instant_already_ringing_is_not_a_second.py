"""A worker's notice at an instant that already rings is not a second notice (V2-781 pair 3, 2026-10-10).

ES round: «avísame el día del estreno» → the turn scheduled 2026-10-30 09:00; three minutes later the Brain Worker,
verifying the date, scheduled its own reminder at the SAME instant. Two alarms for one ask. Since INI-090 S1 F4 every
writer's notice is a timed row (`later.schedule`), and the row that already says this at that minute answers it.
"""
from __future__ import annotations

import datetime as _dt

import pytest

from memory import db as memdb

#: Instants in the FUTURE, always: fixed dates went stale on 2026-10-31 and the scheduler (rightly) refuses the past.
_D1 = (_dt.date.today() + _dt.timedelta(days=30)).isoformat() + " 09:00"
_D2 = (_dt.date.today() + _dt.timedelta(days=31)).isoformat() + " 09:00"


@pytest.fixture(autouse=True)
def _fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "z.db"))
    memdb.reset_db()
    yield
    memdb.reset_db()


def test_the_same_instant_answers_with_the_live_row():
    from nucleo.circuit import later
    first = later.schedule("say", _D1, say="el estreno de Dexter")
    again = later.schedule("say", _D1, say="El estreno de Dexter")
    assert first["ok"] and again["ok"] and again.get("existed") and again["task"] == first["task"]
    assert len(later.live()) == 1, "no second row, no second clock"


def test_another_instant_is_scheduled():
    from nucleo.circuit import later
    first = later.schedule("say", _D1, say="x")
    other = later.schedule("say", _D2, say="x")
    assert other["ok"] and not other.get("existed") and other["task"] != first["task"]
