"""A new instant that has already passed is not stored: the agenda refuses it with the next week's (INI-083 H7).

Measured (Tester round 4, `8f664e5`): the same weekday said after its hour («el miércoles a las 9», on a Wednesday at
noon) was stored TODAY, in the past, 0/6; «Saturday at 9am» on a Saturday morning was stored on Sunday, unchecked,
because the weekday code and the date were both the model's. Both are one situation: the instant he named has
already passed today. The agenda, which resolves day and hour with its own fields, refuses it (`in_the_past`, through
its `would_refuse`, read at every door a MODEL writes through — never in the act: a past slot he picks on the screen
is his choice and saves, #571 R1) with the instant it resolved and the same weekday one week on as data, in the form a
day field takes; the model calls again or asks him, and nothing is said for it. A meeting or task he tells of as done
says so (`happened`) and is kept. A bare date asserts no weekday: past it is refused, future it passes unchecked.

Disarms: `past.refusal` → None, and the refusal cases go red; the refusal back inside the act → the screen's past
slot is refused (red); `brain_action` reading only the form → the manager's past instant is stored (red).
"""
from __future__ import annotations

import datetime as dt
import time

import pytest

WED_NOON = (2026, 12, 9, 11, 58)
SAT_TEN = (2026, 12, 12, 10, 0)


@pytest.fixture
def at(tmp_path, monkeypatch):
    from widgets import store
    from widgets.agenda import past
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    real = time.localtime

    def set_now(y, mo, d, h, mi):
        now = dt.datetime(y, mo, d, h, mi)
        st = now.timetuple()
        monkeypatch.setattr(time, "localtime", lambda *a: st if not a else real(*a))
        monkeypatch.setattr(past, "_clock", lambda: now)
    return set_now


def _add(action: str, payload: dict) -> dict:
    """A model's call as the owner reads it: its dry refusal first (the half of `contract.would_refuse` that is the
    agenda's), then the act."""
    from widgets import field_types
    from widgets.agenda import data as agenda
    payload = field_types.coerce("agenda", action, payload)
    return agenda.would_refuse(action, payload) or agenda.apply_action(action, payload)


def _stored(title: str) -> list[dict]:
    from widgets.agenda import data as agenda
    db = agenda.load_db()
    return [r for r in db.get("meetings", []) + db.get("tasks", []) if r.get("title") == title]


@pytest.mark.parametrize("now,payload,resolved,nxt", [
    (WED_NOON, {"title": "w_futbol", "date": "wed 2026-12-09", "startTime": "09:00"},
     "wed 2026-12-09 09:00", "wed 2026-12-16 09:00"),
    (WED_NOON, {"title": "w_futbol", "date": "2026-12-09", "startTime": "9:00"},
     "wed 2026-12-09 09:00", "wed 2026-12-16 09:00"),
    (SAT_TEN, {"title": "w_run", "when": "sat 2026-12-12 09:00"}, "sat 2026-12-12 09:00", "sat 2026-12-19 09:00"),
    (SAT_TEN, {"title": "w_run", "date": "2026-12-01"}, "tue 2026-12-01", "tue 2026-12-15"),
])
def test_a_meeting_already_past_is_refused_with_the_same_weekday_one_week_on(at, now, payload, resolved, nxt):
    at(*now)
    got = _add("add_meeting", payload)
    assert got.get("ok") is False and got.get("error") == "in_the_past", got
    assert (got["resolved"], got["next"]) == (resolved, nxt) and "message" not in got and not got.get("say")
    assert not _stored(payload["title"]), "a past instant was stored"


@pytest.mark.parametrize("action", ["add_task", "add_reminder"])
def test_a_task_or_reminder_already_past_is_refused_too(at, action):
    at(*WED_NOON)
    got = _add(action, {"title": "w_call", "date": "wed 2026-12-09", "time": "09:00"})
    assert got.get("error") == "in_the_past", got


def test_what_he_tells_of_as_done_is_kept_and_a_reminder_never_is(at):
    at(*WED_NOON)
    assert _add("add_meeting", {"title": "w_dentist", "date": "2026-12-08", "startTime": "10:00",
                                "happened": True}).get("ok") is not False
    assert _stored("w_dentist")
    assert _add("add_reminder", {"title": "w_pills", "date": "2026-12-08", "time": "10:00",
                                 "happened": True}).get("error") == "in_the_past"


@pytest.mark.parametrize("payload", [
    {"title": "w_later", "date": "wed 2026-12-09", "startTime": "18:00"},   # later today
    {"title": "w_later", "date": "2026-12-09"},                             # today, no hour
    {"title": "w_later", "date": "miércoles", "startTime": "09:00"},        # words: the owner's 0c → next week
    {"title": "w_later", "date": "2026-12-10", "startTime": "08:00"},
])
def test_an_instant_still_to_come_is_stored(at, payload):
    at(*WED_NOON)
    assert _add("add_meeting", payload).get("ok") is not False
    assert _stored("w_later")


def test_every_door_reads_the_same_refusal_before_asking(at):
    at(*WED_NOON)
    from widgets import contract
    got = contract.would_refuse("agenda", "add_meeting", {"title": "w_x", "when": "wed 2026-12-09 09:00"})
    assert got and got["error"] == "in_the_past" and got["next"] == "wed 2026-12-16 09:00", got
    assert contract.would_refuse("agenda", "add_meeting", {"title": "w_x", "when": "wed 2026-12-16 09:00"}) is None


@pytest.mark.parametrize("date", ["2026-02-31", "", "someday"])
def test_what_names_no_instant_is_not_its_to_refuse(at, date):
    at(*WED_NOON)
    from widgets.agenda import past
    assert past.refusal("add_meeting", {"title": "w", "date": date, "startTime": "09:00"}) is None
    assert past.refusal("add_meeting", {"title": "w", "date": "2026-12-01", "startTime": "27:75"}) is None


@pytest.mark.parametrize("payload", [{"title": "w_slot", "date": "2026-12-08", "startTime": "10:00"},   # yesterday
                                     {"title": "w_slot", "date": "2026-12-09", "startTime": "09:00"}])  # this morning
def test_a_past_slot_he_picks_on_the_screen_is_saved(at, payload):
    """R1 (#571): the screen sends a bare date for any slot he taps (`pickSlot`); what he picks is his choice, not a
    model's guess, so the act saves it — the refusal is asked only where a model writes."""
    at(*WED_NOON)
    from widgets.agenda import data as agenda
    assert agenda.apply_action("add_meeting", dict(payload)).get("ok") is not False
    assert _stored("w_slot")


def test_the_managers_door_refuses_a_past_instant_and_the_workers_reads_the_same(at):
    """The manager writes through `server_api.brain_action`, the worker's exit through `contract.would_refuse`: both
    read the owner's dry refusal, so a past instant a model names is never stored."""
    import asyncio
    from widgets import contract, server_api
    at(*WED_NOON)
    got = asyncio.run(server_api.brain_action("agenda", "add_meeting", {"title": "w_mgr", "when": "wed 2026-12-09 09:00"}))
    assert got.get("error") == "in_the_past", got
    assert not _stored("w_mgr")
    assert contract.would_refuse("agenda", "add_meeting", {"title": "w_mgr", "when": "wed 2026-12-09 09:00"})["error"] \
        == "in_the_past"


# ── one clock: the day his words name and «has it passed?» are read on the same `now` ─────────────────────────────
# Tested on `past.refusal` itself: at a model's door `field_types.model_form` refuses a word for a day BY FORMAT before
# the agenda's hook runs, so the relative branch is reached by the card's own callers (the screen, a worker's payload).

YEAR_END = dt.datetime(2026, 12, 31, 22, 0)


@pytest.mark.parametrize("payload, resolved, nxt", [
    ({"date": "today", "startTime": "21:00"}, "thu 2026-12-31 21:00", "thu 2027-01-07 21:00"),
    ({"date": "hoy", "startTime": "21:00"}, "thu 2026-12-31 21:00", "thu 2027-01-07 21:00"),
])
def test_a_relative_day_already_gone_is_read_on_the_clock_given(payload, resolved, nxt):
    from widgets.agenda import past
    got = past.refusal("add_meeting", {"title": "w_x", **payload}, now=YEAR_END)
    assert got and (got["resolved"], got["next"]) == (resolved, nxt), got


@pytest.mark.parametrize("payload", [{"date": "tomorrow", "startTime": "07:15"}, {"date": "mañana"},
                                     {"date": "today", "startTime": "23:30"}, {"date": "January 1", "startTime": "09:00"},
                                     {"date": "thursday", "startTime": "21:00"}])    # 0c: today's hour gone → next week
def test_a_relative_day_still_ahead_on_that_clock_passes(payload):
    from widgets.agenda import past
    assert past.refusal("add_meeting", {"title": "w_x", **payload}, now=YEAR_END) is None


def test_with_no_clock_given_it_is_the_agendas_and_an_explicit_one_wins(monkeypatch):
    from widgets.agenda import past
    monkeypatch.setattr(past, "_clock", lambda: YEAR_END)
    assert past.refusal("add_meeting", {"title": "w_x", "date": "today", "startTime": "21:00"})["resolved"] \
        == "thu 2026-12-31 21:00"
    early = dt.datetime(2026, 12, 31, 8, 0)                       # an explicit clock the same day, before 21:00
    assert past.refusal("add_meeting", {"title": "w_x", "date": "today", "startTime": "21:00"}, now=early) is None


def test_disarm_a_day_read_on_another_clock_misjudges_it(monkeypatch):
    """The day reader on a second fixed clock (not the one `refusal` judges with): «today 21:00» read a year on is
    ahead of YEAR_END, so the instant he named, already gone, passes."""
    from widgets.agenda import past, when
    real, other = when._read_date, dt.datetime(2027, 12, 31, 22, 0)
    monkeypatch.setattr(when, "_read_date", lambda raw, at="", now=None: real(raw, at, other))
    assert past.refusal("add_meeting", {"title": "w_x", "date": "today", "startTime": "21:00"}, now=YEAR_END) is None
