"""A series' notice belongs to ONE occurrence, chosen in one place, and a tick that changes nothing writes nothing.

The class: two readers of the same series did not pick the same occurrence. The agenda's tick asked «the first day
≥ today», which is still today once today's appointment has begun; the hand-over then moved past today (its notice
could not be scheduled, or had rung), and the next tick asked again and got today back. Each round cancelled the
valid notice for the next occurrence, failed to schedule one in the past, and left the series with no notice until
the round after: a cancel and a create on every tick, with a window in which nothing would ring.

The scheduler is a ledger here (every create and cancel counted) and the clock is fixed; the notice writer itself
(`_schedule_reminder`, which refuses an instant already gone) is the real one. Google is never reached.
"""
from __future__ import annotations

import copy
import datetime as dt
import itertools
import os
import time

import pytest

from nucleo.pulse import scheduler
from widgets.agenda import reminders


class _Ledger:
    """The scheduler's notice doors, counted: `once` creates, `cancel` cancels, `is_pending` reads."""

    def __init__(self) -> None:
        self.ids = itertools.count(1)
        self.pending: dict[str, str] = {}             # id → stamp
        self.creates: list[str] = []
        self.cancels: list[str] = []

    def once(self, prompt, stamp, name="", *, key, origin="cron", repeat=""):
        jid = str(next(self.ids))
        self.pending[jid] = stamp
        self.creates.append(stamp)
        return {"ok": True, "id": jid}

    def cancel(self, ref) -> bool:
        self.cancels.append(str(ref))
        return self.pending.pop(str(ref), None) is not None

    def is_pending(self, jid):
        return str(jid) in self.pending

    def ring(self, jid) -> None:
        self.pending.pop(str(jid), None)

    def writes(self) -> int:
        return len(self.creates) + len(self.cancels)


@pytest.fixture
def ledger(monkeypatch):
    led = _Ledger()
    monkeypatch.setattr(scheduler, "once", led.once)
    monkeypatch.setattr(scheduler, "cancel", led.cancel)
    monkeypatch.setattr(scheduler, "is_pending", led.is_pending)
    return led


@pytest.fixture
def clock(monkeypatch):
    """`clock(datetime)` sets the wall clock every reader of the notice uses (`time.time`, and `strftime` with no
    instant, which reads the real clock underneath)."""
    real = time.strftime
    monkeypatch.setattr(time, "strftime", lambda fmt, t=None: real(fmt, time.localtime(time.time()) if t is None else t))

    def _set(when: dt.datetime) -> None:
        monkeypatch.setattr(time, "time", lambda: time.mktime(when.timetuple()))
    return _set


def _instant(day: dt.date, hhmm: str) -> float:
    return time.mktime(time.strptime(f"{day.isoformat()} {hhmm}", "%Y-%m-%d %H:%M"))


TUE = dt.date(2031, 3, 4)                     # a Tuesday, far from any clock the suite runs under


def _series(start: str = "10:00", first: dt.date = TUE - dt.timedelta(weeks=3), **extra) -> dict:
    return {"title": "Piano", "date": first.isoformat(), "startTime": start, "endTime": "11:00",
            "repeat": {"freq": "weekly", "interval": 1, "days": [first.weekday()], "until": ""}, **extra}


def _db(*rows: dict) -> dict:
    return {"meetings": [dict(r) for r in rows]}


def _tick(db: dict, saves: list) -> bool:
    return reminders.roll_series(lambda: db, lambda d: saves.append(copy.deepcopy(d)))


def _held(db: dict, ledger: _Ledger) -> list[str]:
    """The notices the rows hold that the scheduler is still waiting to ring."""
    return [ledger.pending[str(m["reminder_id"])] for m in db["meetings"]
            if str(m.get("reminder_id") or "") in ledger.pending]


# ── the measured cycle ───────────────────────────────────────────────────────────────────────────────────
def test_ticks_after_todays_occurrence_began_settle_on_one_future_notice(ledger, clock):
    clock(dt.datetime.combine(TUE, dt.time(12, 0)))           # today's 10:00 occurrence has begun
    db, saves = _db(_series()), []
    for _ in range(6):
        _tick(db, saves)
        assert _held(db, ledger) == [f"{(TUE + dt.timedelta(weeks=1)).isoformat()} 08:00"], \
            "a tick left the series with no notice for its next occurrence"
    assert len(ledger.creates) == 1 and ledger.cancels == [], (ledger.creates, ledger.cancels)
    assert len(saves) == 1, "a tick that changed nothing wrote the store"


def test_a_notice_that_rang_before_the_appointment_is_not_rung_again(ledger, clock):
    """The notice rang at 08:00 for 10:00; the appointment is still ahead. The series moves on to next week, once."""
    clock(dt.datetime.combine(TUE, dt.time(7, 0)))
    db, saves = _db(_series()), []
    _tick(db, saves)
    assert _held(db, ledger) == [f"{TUE.isoformat()} 08:00"]
    clock(dt.datetime.combine(TUE, dt.time(8, 30)))
    rung = db["meetings"][0]["reminder_id"]
    ledger.ring(rung)
    for _ in range(5):
        _tick(db, saves)
        assert _held(db, ledger) == [f"{(TUE + dt.timedelta(weeks=1)).isoformat()} 08:00"]
    assert len(ledger.creates) == 2, "the rung occurrence was scheduled again"
    assert ledger.cancels == [rung], "only the hand-over's own close of the rung job, once"


def test_the_day_changing_moves_nothing(ledger, clock):
    clock(dt.datetime.combine(TUE, dt.time(12, 0)))
    db, saves = _db(_series()), []
    _tick(db, saves)
    before = ledger.writes()
    for days in range(1, 7):
        clock(dt.datetime.combine(TUE + dt.timedelta(days=days), dt.time(0, 1)))
        _tick(db, saves)
    assert ledger.writes() == before and len(saves) == 1


def test_a_daily_series_hands_over_day_by_day(ledger, clock):
    row = _series(first=TUE - dt.timedelta(days=3))
    row["repeat"] = {"freq": "daily", "interval": 1, "until": ""}
    clock(dt.datetime.combine(TUE, dt.time(12, 0)))
    db, saves = _db(row), []
    for _ in range(3):
        _tick(db, saves)
    assert _held(db, ledger) == [f"{(TUE + dt.timedelta(days=1)).isoformat()} 08:00"]
    assert len(ledger.creates) == 1 and ledger.cancels == []


def test_two_twin_series_keep_their_one_shared_notice(ledger, clock, monkeypatch):
    """E0: identical twins ring as one job (the scheduler's keyed door answers the same id)."""
    stamps: dict[str, str] = {}

    def keyed(prompt, stamp, name="", *, key, origin="cron", repeat=""):
        if (key, stamp) in stamps:
            return {"ok": True, "id": stamps[(key, stamp)]}
        r = ledger.once(prompt, stamp, name, key=key, origin=origin)
        stamps[(key, stamp)] = r["id"]
        return r
    monkeypatch.setattr(scheduler, "once", keyed)
    clock(dt.datetime.combine(TUE, dt.time(12, 0)))
    db, saves = _db(_series(), _series()), []
    for _ in range(4):
        with reminders.rows_in_hand(db):
            _tick(db, saves)
    ids = {m.get("reminder_id") for m in db["meetings"]}
    assert len(ids) == 1 and ids <= set(ledger.pending)
    assert len(ledger.creates) == 1 and ledger.cancels == []


def test_a_legitimate_change_reschedules_once(ledger, clock):
    """The series moves to 18:00: today's 18:00 is still ahead, so its notice is today's — once, then stable."""
    clock(dt.datetime.combine(TUE, dt.time(12, 0)))
    db, saves = _db(_series()), []
    _tick(db, saves)
    m = db["meetings"][0]
    reminders._cancel_reminder(m)                              # what a move does to the row (actions.move_meeting)
    for k in ("reminder_id", "remindAt", "remindFor"):
        m.pop(k, None)
    m["startTime"] = "18:00"
    writes = ledger.writes()
    for _ in range(4):
        _tick(db, saves)
    assert _held(db, ledger) == [f"{TUE.isoformat()} 16:00"]
    assert ledger.writes() == writes + 1, "a legitimate change is one create, not a churn"


def test_a_restart_reads_the_stored_rows_and_writes_nothing(ledger, clock):
    clock(dt.datetime.combine(TUE, dt.time(12, 0)))
    db, saves = _db(_series()), []
    _tick(db, saves)
    reread = copy.deepcopy(saves[-1])                          # the rows as the store gives them back
    writes = ledger.writes()
    for _ in range(3):
        _tick(reread, saves)
    assert ledger.writes() == writes and reread["meetings"][0] == saves[0]["meetings"][0]


@pytest.fixture
def madrid():
    old = os.environ.get("TZ")
    os.environ["TZ"] = "Europe/Madrid"
    time.tzset()
    yield
    if old is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = old
    time.tzset()


def test_the_clock_change_moves_nothing(ledger, clock, madrid):
    """Across the spring clock change (last Sunday of March) the notice stays the one it was."""
    sun = dt.date(2031, 3, 23)                                 # the Sunday before the change (2031-03-30)
    clock(dt.datetime.combine(sun, dt.time(12, 0)))
    db, saves = _db(_series(first=sun - dt.timedelta(weeks=2))), []
    _tick(db, saves)
    assert _held(db, ledger) == [f"{(sun + dt.timedelta(weeks=1)).isoformat()} 08:00"]
    writes = ledger.writes()
    for hhmm in ((0, 30), (1, 59), (3, 1), (7, 59)):
        clock(dt.datetime.combine(sun + dt.timedelta(weeks=1), dt.time(*hhmm)))
        _tick(db, saves)
    assert ledger.writes() == writes


def test_the_tick_with_google_off_settles_too(ledger, clock, monkeypatch):
    """Through the widget's own tick, its store read back each time, Google disconnected."""
    from widgets import store
    from widgets.agenda import data as agenda, gcal
    monkeypatch.setattr(gcal, "svc", lambda: None)
    kept: dict = {"db": _db(_series())}
    monkeypatch.setattr(agenda, "load_db", lambda: copy.deepcopy(kept["db"]))
    monkeypatch.setattr(store, "save", lambda wid, db: kept.__setitem__("db", copy.deepcopy(db)))
    monkeypatch.setattr(reminders, "drop_orphans", lambda db: [])
    clock(dt.datetime.combine(TUE, dt.time(12, 0)))
    for _ in range(5):
        agenda.tick(None)
    assert len(ledger.creates) == 1 and ledger.cancels == []
    assert _held(kept["db"], ledger) == [f"{(TUE + dt.timedelta(weeks=1)).isoformat()} 08:00"]
