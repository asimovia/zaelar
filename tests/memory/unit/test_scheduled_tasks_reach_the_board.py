"""V2-728 F6 — the system's own timed work shows on the calendar; an appointment's notice is not a second mark.

Since INI-090 S1 F4 a timed commission IS its row (`nucleo/circuit/later`): there is no copy of a scheduler clock on
the board, so the calendar reads the rows, and an appointment's notice — a clock its appointment holds — has no row
to draw a second time.
"""
import datetime as _dt

import pytest

from memory import db as memdb
from nucleo.pulse import scheduler

_FUTURE = (_dt.datetime.now() + _dt.timedelta(days=3)).strftime("%Y-%m-%d 09:00")


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    yield
    memdb.reset_db()


def test_the_calendar_marks_the_systems_own_timed_work(fresh_db):
    """«Si te digo la semana que viene, haz esto… se puede ver perfectamente en la agenda, aunque es una
    tarea no para nosotros, sino para el sistema» (operator, 2026-09-20)."""
    from nucleo.circuit import later
    from widgets.agenda import system_tasks as ST
    assert later.schedule("say", "every 7d", say="mira el precio del monitor", title="precio del monitor")["ok"]
    rows = ST.system_tasks()
    assert [r["title"] for r in rows] == ["precio del monitor"]
    assert rows[0]["recurring"] is True and rows[0]["date"] and rows[0]["startTime"]


def test_an_APPOINTMENTS_OWN_NOTICE_is_not_marked_a_second_time(fresh_db):
    """An appointment's alarm is a clock its appointment holds: no row, so nothing to mark beside the appointment."""
    from nucleo.circuit import later
    from widgets.agenda import system_tasks as ST
    scheduler.once("Recuérdale la cita", _FUTURE, name="aviso: Dentista", key="aviso: dentista", origin="agenda")
    later.schedule("say", "every 7d", say="mira el precio del monitor", title="precio del monitor")
    assert [x["title"] for x in ST.system_tasks()] == ["precio del monitor"]
