"""A media request's time and length are READ once and APPLIED by code (INI-090 S5, step 1).

Measured on a ride (2026-12-09): «ponme el cierre de mercados de hoy» played a six-day-old video and the agent said
today's was playing. The class: an act picked from a list before the request's condition reached the picker, and the
model was left to apply «today» itself. Here the condition is read by one structured call in a RELATIVE shape
(unit · back · calendar|rolling, a length in seconds), never from a table of our words, and code turns it into a
window on his clock and keeps only the rows that carry fields inside it.

The reader's answers below are the ones the fast model gave on the 12-sentence bank (ES + EN, 2026-12-10): the test
pins the CONTRACT (what the door does with each reading), not the model. Disarm: `fits` returning True → red.
"""
from __future__ import annotations

import datetime as dt
import json
import time

import pytest

from search import hooks
from search import media as M

#: Thursday 2026-12-10, 15:00 on the process clock.
NOW = time.mktime((2026, 12, 10, 15, 0, 0, 0, 0, -1))


def _day(s: str) -> float:
    return dt.datetime.fromisoformat(s).timestamp()


def _cal(unit, back):
    return {"unit": unit, "back": back, "span": "calendar"}


#: (his sentence, what the reader answered, the window code must compute, the length band)
BANK = [
    ("ponme el cierre de mercados de hoy", _cal("day", 0), ("2026-12-10", "2026-12-11"), (None, None)),
    ("put on today's market close", _cal("day", 0), ("2026-12-10", "2026-12-11"), (None, None)),
    ("el resumen del partido de ayer", _cal("day", 1), ("2026-12-09", "2026-12-10"), (None, None)),
    ("yesterday's match highlights", _cal("day", 1), ("2026-12-09", "2026-12-10"), (None, None)),
    ("vídeos de recetas de la semana pasada", _cal("week", 1), ("2026-11-30", "2026-12-07"), (None, None)),
    ("cooking videos from last week under five minutes", _cal("week", 1), ("2026-11-30", "2026-12-07"), (None, 300)),
    ("documentales de los últimos 10 días de menos de 20 minutos", {"unit": "day", "back": 10, "span": "rolling"},
     ("2026-11-30T15:00", "2026-12-10T15:00"), (None, 1200)),
    ("el mejor disco de jazz del año pasado", _cal("year", 1), ("2025-01-01", "2026-01-01"), (None, None)),
    ("history podcast episodes from last year", _cal("year", 1), ("2025-01-01", "2026-01-01"), (None, None)),
    ("charlas del último mes", {"unit": "month", "back": 1, "span": "rolling"},
     ("2026-11-10T15:00", "2026-12-10T15:00"), (None, None)),
    ("talks from the past two weeks", {"unit": "week", "back": 2, "span": "rolling"},
     ("2026-11-26T15:00", "2026-12-10T15:00"), (None, None)),
]


@pytest.fixture
def reader(monkeypatch):
    """The host's model, answering what the fast model answered for each sentence of the bank."""
    answers: dict[str, dict] = {}
    seen: list[str] = []

    def model(system, user):
        seen.append(user)
        return json.dumps(answers.get(user.split("\n")[0], {"topic": user, "when": None, "min_s": None, "max_s": None}))
    monkeypatch.setattr(hooks, "model", model)
    monkeypatch.setattr(hooks, "sentence", None)
    return answers, seen


@pytest.mark.parametrize("said, when, win, band", BANK, ids=[b[0][:32] for b in BANK])
def test_the_condition_he_states_becomes_a_window_on_his_clock(reader, said, when, win, band):
    answers, _ = reader
    answers[said] = {"topic": "x", "when": when, "min_s": band[0], "max_s": band[1]}
    cond = M.read_condition(sentence=said)
    assert cond["when"] == when
    assert M.window(cond, NOW) == (_day(win[0]), _day(win[1]))
    assert cond.get("max_s") == band[1]


@pytest.mark.parametrize("said", ["pon algo de Rosalía", "play some Rosalía", "un vídeo de yoga"])
def test_a_request_that_states_nothing_has_no_condition(reader, said):
    assert M.read_condition(sentence=said) == {}


def test_with_no_reader_nothing_is_read_and_nothing_is_guessed(monkeypatch):
    monkeypatch.setattr(hooks, "model", None)
    assert M.read_condition(sentence="ponme las noticias de hoy") == {}
    monkeypatch.setattr(hooks, "model", lambda s, u: "not json at all")
    assert M.read_condition(sentence="ponme las noticias de hoy") == {}
    monkeypatch.setattr(hooks, "model", lambda s, u: (_ for _ in ()).throw(RuntimeError("down")))
    assert M.read_condition(sentence="ponme las noticias de hoy") == {}


def test_his_words_this_turn_are_read_with_the_query_the_model_wrote(reader, monkeypatch):
    """The query can drop «today» (measured: «cierre de mercados …» for «el cierre de mercados de hoy»)."""
    _, seen = reader
    monkeypatch.setattr(hooks, "sentence", lambda: "ponme el cierre de mercados de hoy")
    M.read_condition("cierre de mercados")
    assert seen[-1] == "ponme el cierre de mercados de hoy\n(search: cierre de mercados)"
    M.read_condition("ponme el cierre de mercados de hoy")
    assert seen[-1].endswith("(search: ponme el cierre de mercados de hoy)"), "both, whatever their words share"
    M.read_condition("cierre de mercados", sentence="")
    assert seen[-1] == "cierre de mercados", "no turn: the query alone is read"


@pytest.mark.parametrize("raw", [
    {"when": {"unit": "fortnight", "back": 1, "span": "calendar"}},
    {"when": {"unit": "day", "back": -2, "span": "calendar"}},
    {"when": {"unit": "day", "back": 0, "span": "rolling"}},
    {"when": {"unit": "day", "back": "x", "span": "calendar"}},
    {"min_s": -5, "max_s": "long"},
    "[]", "", None,
])
def test_a_malformed_reading_is_dropped_never_repaired(raw):
    assert M.condition_of(raw) == {}


def _row(day=None, at=None, dur=None):
    return {"published_on": day or "", **({"published_at": at} if at else {}), "duration_s": dur}


def test_code_keeps_only_the_rows_inside_the_window():
    today = {"when": _cal("day", 0)}
    assert M.fits(_row("2026-12-10"), today, NOW)
    assert not M.fits(_row("2026-12-04"), today, NOW), "six days old is not today's"
    assert not M.fits(_row("2026-12-09"), today, NOW)
    assert not M.fits(_row(""), today, NOW), "a row without its date never meets a date condition"
    assert M.fits(_row(at=_day("2026-12-10T09:14")), today, NOW)
    assert not M.fits(_row(at=_day("2026-12-09T23:59")), today, NOW)
    last10 = {"when": {"unit": "day", "back": 10, "span": "rolling"}}
    assert M.fits(_row("2026-11-30"), last10, NOW), "a day that touches the window fits"
    assert not M.fits(_row("2026-11-29"), last10, NOW)


def test_code_keeps_only_the_rows_inside_the_length():
    under5 = {"max_s": 300}
    assert M.fits(_row(dur=290), under5) and not M.fits(_row(dur=301), under5)
    assert not M.fits(_row(dur=None), under5), "a row without its length never meets a length condition"
    about30 = {"min_s": 1800, "max_s": 1800}
    assert M.fits(_row(dur=1700), about30) and M.fits(_row(dur=2100), about30)
    assert not M.fits(_row(dur=1200), about30)
    both = {"when": _cal("day", 1), "max_s": 600}
    assert M.fits(_row("2026-12-09", dur=500), both, NOW)
    assert not M.fits(_row("2026-12-09", dur=900), both, NOW)
    assert not M.fits(_row("2026-12-10", dur=500), both, NOW)


def test_no_condition_keeps_every_row():
    assert M.fits(_row(""), {}) and M.fits({}, None)


@pytest.mark.parametrize("unit, back, lo, hi", [
    ("hour", 0, "2026-12-10T15:00", "2026-12-10T16:00"),
    ("week", 0, "2026-12-07", "2026-12-14"),
    ("month", 0, "2026-12-01", "2027-01-01"),
    ("month", 12, "2025-12-01", "2026-01-01"),
    ("year", 0, "2026-01-01", "2027-01-01"),
])
def test_calendar_units_are_whole_and_cross_their_boundaries(unit, back, lo, hi):
    assert M.window({"when": _cal(unit, back)}, NOW) == (_day(lo), _day(hi))


def test_just_after_midnight_today_is_the_new_day():
    late = time.mktime((2026, 12, 11, 0, 5, 0, 0, 0, -1))
    assert M.window({"when": _cal("day", 0)}, late)[0] == _day("2026-12-11")


def test_the_engine_wires_the_reader_and_his_words():
    from pathlib import Path
    boot = Path(__file__).resolve().parents[3].joinpath("server/boot/surfaces.py").read_text(encoding="utf-8")
    assert "_search_hooks.model" in boot and "media_condition" in boot and "_search_hooks.sentence" in boot
    from nucleo.memory_agent.processor import llm_routes
    assert llm_routes._DEFAULTS["media_condition"][2] is True, "the reader runs with reasoning off"


def test_a_rolling_month_keeps_the_day_clamped_to_the_target_month():
    jul31 = time.mktime((2026, 7, 31, 12, 0, 0, 0, 0, -1))
    lo, _ = M.window({"when": {"unit": "month", "back": 1, "span": "rolling"}}, jul31)
    assert dt.datetime.fromtimestamp(lo) == dt.datetime(2026, 6, 30, 12, 0)
    mar31 = time.mktime((2026, 3, 31, 12, 0, 0, 0, 0, -1))
    lo, _ = M.window({"when": {"unit": "month", "back": 1, "span": "rolling"}}, mar31)
    assert dt.datetime.fromtimestamp(lo) == dt.datetime(2026, 2, 28, 12, 0)


def test_a_rolling_day_is_counted_on_the_local_calendar(monkeypatch):
    """Across a daylight-saving change, «the last 3 days» starts at the same wall-clock hour, not 72 h back."""
    if not hasattr(time, "tzset"):
        pytest.skip("no tzset on this platform")
    monkeypatch.setenv("TZ", "Europe/Madrid")
    time.tzset()
    try:
        after = time.mktime((2026, 3, 30, 12, 0, 0, 0, 0, -1))      # the clocks went forward on 29 March
        lo, _ = M.window({"when": {"unit": "day", "back": 3, "span": "rolling"}}, after)
        assert dt.datetime.fromtimestamp(lo) == dt.datetime(2026, 3, 27, 12, 0)
        assert after - lo == 3 * 86400 - 3600
    finally:
        monkeypatch.undo()
        time.tzset()
