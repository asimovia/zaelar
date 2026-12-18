"""A standalone notice reads the card's own day and hour.

Measured on a text session (2026-11-16): «Remind me tomorrow at 8am to water the plants, and on Friday at 5pm to call
the bank.» → two `add_reminder {title, date, time}` calls — the slots every other write of the card declares — and
the door refused both for a missing `notice_at`; the mouth then told him to «add a notice_at value». A day and an hour
ARE the instant and a title IS what to tell him (`notice.in_the_cards_shape`); words are still not a slot.
"""
from __future__ import annotations

import datetime as dt
import importlib
import pathlib
import time

import pytest

from widgets.agenda import notice

FAR = (dt.date.today() + dt.timedelta(days=40)).isoformat()


def _door(payload, _scheduler_never_touches_the_live_journal):
    r = notice._a_add_reminder("add_reminder", payload, {}, {})
    return r, list(_scheduler_never_touches_the_live_journal.values())


@pytest.mark.parametrize("payload, hour, told", [
    ({"title": "Water the ferns", "date": FAR, "time": "08:00"}, "08:00", "Water the ferns"),
    ({"title": "llamar a la gestoría", "date": FAR, "startTime": "17:30"}, "17:30", "llamar a la gestoría"),
    ({"commitment": "renew the passport", "date": FAR}, notice.DAY_HOUR, "renew the passport"),   # a day, no hour
])
def test_a_day_and_an_hour_are_the_instant(payload, hour, told, _scheduler_never_touches_the_live_journal):
    r, jobs = _door(payload, _scheduler_never_touches_the_live_journal)
    assert r.get("ok") and r.get("verdict") == "met", r
    assert jobs and jobs[-1]["schedule"] == f"{FAR} {hour}" and told in jobs[-1]["prompt"], jobs


def test_a_day_said_by_its_name_is_resolved_by_the_cards_own_reader(_scheduler_never_touches_the_live_journal,
                                                                     monkeypatch):
    _clock(monkeypatch, YEAR_END)                    # the agenda's clock and the scheduler's, at a year's last evening
    r, jobs = _door({"title": "feed the cat", "date": "tomorrow", "time": "07:15"},
                    _scheduler_never_touches_the_live_journal)
    assert r.get("ok") and jobs[-1]["schedule"] == "2027-01-01 07:15", (r, jobs)


def test_the_declared_slot_still_wins(_scheduler_never_touches_the_live_journal):
    r, jobs = _door({"notice_at": f"{FAR} 10:00", "date": "tomorrow", "time": "07:15", "commitment": "x"},
                    _scheduler_never_touches_the_live_journal)
    assert r.get("ok") and jobs[-1]["schedule"] == f"{FAR} 10:00"


def test_no_day_and_no_hour_still_asks(_scheduler_never_touches_the_live_journal):
    r, jobs = _door({"title": "water the ferns"}, _scheduler_never_touches_the_live_journal)
    assert r.get("ok") is False and r.get("verdict") == "asked" and not jobs, "a moment is never guessed"


def test_disarmed_the_cards_shape_is_refused_again(_scheduler_never_touches_the_live_journal):
    src = pathlib.Path(notice.__file__)
    original = src.read_text(encoding="utf-8")
    reader = "    p = in_the_cards_shape(payload)\n"
    assert reader in original, "the door no longer reads the card's shape where this disarm expects it"
    try:
        src.write_text(original.replace(reader, "    p = payload if isinstance(payload, dict) else {}\n"),
                       encoding="utf-8")
        mutated = importlib.reload(notice)
        r = mutated._a_add_reminder("add_reminder", {"title": "x", "date": FAR, "time": "08:00"}, {}, {})
        assert r.get("ok") is False, "the mutation did not land"
    finally:
        src.write_text(original, encoding="utf-8")
        for pyc in (src.parent / "__pycache__").glob("notice.*.pyc"):
            pyc.unlink()
        importlib.reload(notice)
    assert notice._a_add_reminder("add_reminder", {"title": "x", "date": FAR, "time": "08:00"}, {}, {}).get("ok")


# ── audit 2026-11-17: a slot that is not a day or an hour is not read as one, and an assumed one never lands behind ──

AT_THREE = dt.datetime(2026, 12, 31, 15, 0)        # an explicit clock: the case holds whatever day the suite runs
TODAY = "2026-12-31"
AFTER = "2027-02-09"                                 # a day after that clock
YEAR_END = dt.datetime(2026, 12, 31, 22, 0)


def _clock(monkeypatch, now: dt.datetime) -> None:
    from widgets.agenda import past
    monkeypatch.setattr(past, "_clock", lambda: now)
    monkeypatch.setattr(time, "time", lambda: now.timestamp())


@pytest.mark.parametrize("day, hour", [
    ("", "8am"),                 # no day, and the hour is gone today: five minutes from now is not what he asked
    ("today", ""),               # no hour, and the card's own hour for a day is gone
    ("", "in 2 hours"),          # not an hour
    ("", "after lunch"),
    ("next month", ""),          # not a day this reader knows: never today
    ("when the plumber leaves", "08:00"),
    (AFTER, "25:00"),
])
def test_what_is_not_a_day_or_an_hour_asks(day, hour):
    assert notice.instant_of(day, hour, AT_THREE) == "", "a moment was assumed"


@pytest.mark.parametrize("day, hour, at", [
    ("", "17h", f"{TODAY} 17:00"), ("", "17h30", f"{TODAY} 17:30"), ("", "5 p.m.", f"{TODAY} 17:00"),
    ("", "23:30", f"{TODAY} 23:30"), (AFTER, "12am", f"{AFTER} 00:00"), (f"{AFTER}T08:00", "", f"{AFTER} 08:00"),
    (AFTER, "", f"{AFTER} {notice.DAY_HOUR}"),
])
def test_a_day_or_an_hour_still_ahead_is_the_instant(day, hour, at):
    assert notice.instant_of(day, hour, AT_THREE) == at


def test_the_door_asks_in_its_own_words_and_schedules_nothing(_scheduler_never_touches_the_live_journal, monkeypatch):
    r, jobs = _door({"title": "feed the cat", "date": "next month"}, _scheduler_never_touches_the_live_journal)
    assert r.get("ok") is False and r.get("verdict") == "asked" and not jobs, (r, jobs)
    from nucleo.request import refusal_line
    for lang in ("en", "es"):
        monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
        said = refusal_line.speakable("agenda", r)
        assert said and "?" in said and "notice_at" not in said and said != r["error"], said


def test_disarmed_an_unread_day_is_today_again():
    src = pathlib.Path(notice.__file__)
    original = src.read_text(encoding="utf-8")
    strict = "    d = _when._read_date(day, hh, now) if day else _when._today(now)\n"
    assert strict in original, "the strict reading is not where this disarm expects it"
    try:
        src.write_text(original.replace(strict, "    d = _when._read_date(day, hh, now) or _when._today(now)\n"),
                       encoding="utf-8")
        mutated = importlib.reload(notice)
        assert mutated.instant_of("next month", "23:59", AT_THREE) == f"{TODAY} 23:59", "the mutation did not land"
    finally:
        src.write_text(original, encoding="utf-8")
        for pyc in (src.parent / "__pycache__").glob("notice.*.pyc"):
            pyc.unlink()
        importlib.reload(notice)
    assert notice.instant_of("next month", "23:59", AT_THREE) == ""


# ── one clock for the day a notice names and for «still ahead» (`instant_of` reads `now` once, the card's readers take it) ──

@pytest.mark.parametrize("day, hour, at", [
    ("", "23:30", "2026-12-31 23:30"),               # still ahead on the year's last evening
    ("tomorrow", "07:15", "2027-01-01 07:15"),       # the next day is in the next year
    ("mañana", "07:15", "2027-01-01 07:15"),
    ("January 1", "07:15", "2027-01-01 07:15"),      # a day by its name, no year: the next one
    ("el 1 de enero", "", f"2027-01-01 {notice.DAY_HOUR}"),
    ("friday", "09:00", "2027-01-01 09:00"),         # the weekday a year away, counted on the calendar
])
def test_the_day_and_the_hour_are_read_on_the_clock_given(day, hour, at):
    assert notice.instant_of(day, hour, YEAR_END) == at


def test_with_no_clock_given_it_is_the_agendas_own(monkeypatch):
    from widgets.agenda import past
    monkeypatch.setattr(past, "_clock", lambda: YEAR_END)
    assert notice.instant_of("tomorrow", "07:15") == "2027-01-01 07:15"
    assert notice.instant_of("", "23:30") == "2026-12-31 23:30"


def test_an_explicit_clock_wins_over_the_agendas(monkeypatch):
    from widgets.agenda import past
    monkeypatch.setattr(past, "_clock", lambda: dt.datetime(2031, 6, 1, 12, 0))
    assert notice.instant_of("tomorrow", "07:15", YEAR_END) == "2027-01-01 07:15"


def test_disarmed_a_reader_on_another_clock_misses_the_given_day(monkeypatch):
    """The card's day reader on a clock of its own (a second fixed one, standing for the wall's): «tomorrow» is that
    clock's tomorrow, never the one `instant_of` was given — whatever day the suite runs."""
    from widgets.agenda import when
    real, other = when._read_date, dt.datetime(2029, 3, 10, 12, 0)
    monkeypatch.setattr(when, "_read_date", lambda raw, at="", now=None: real(raw, at, other))
    got = notice.instant_of("tomorrow", "07:15", dt.datetime(2031, 12, 31, 22, 0))
    assert got == "2029-03-11 07:15", got


@pytest.mark.parametrize("now, day, want", [
    (dt.datetime(2026, 10, 25, 0, 30), "tomorrow", "2026-10-26"),           # EU clocks go back: a 25-hour day
    (dt.datetime(2026, 10, 24, 23, 30), "day after tomorrow", "2026-10-26"),
    (dt.datetime(2027, 3, 27, 23, 30), "tomorrow", "2027-03-28"),           # EU clocks go forward: a 23-hour day
    (dt.datetime(2027, 3, 28, 0, 30), "mañana", "2027-03-29"),
    (dt.datetime(2027, 3, 27, 23, 30), "monday", "2027-03-29"),
])
def test_days_are_counted_on_the_calendar_across_a_change_of_hour(now, day, want):
    """Days are calendar days, never 86 400 seconds: across a change of hour a day lasts 23 or 25, and a count in
    seconds lands on the same day or skips one, depending on the zone the engine runs in."""
    from widgets.agenda import when
    assert when._read_date(day, "10:00", now) == want
    assert notice.instant_of(day, "10:00", now) == f"{want} 10:00"
