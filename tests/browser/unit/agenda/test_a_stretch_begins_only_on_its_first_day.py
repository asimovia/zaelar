"""V2-980-T11 — a stretch begins only on its first day, in either shape it is stored in.

A five-day trip stored as one row with its end began on its first day only; the same trip as Google folds it (its
days in `googleDays`, with its end) began on every one of them, so a bulk notice for any day of it went to the trip
under way. A weekly series folded by Google still begins on each of its days."""
from __future__ import annotations

from widgets.agenda import series

DAYS = ["2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05", "2026-03-06"]
ROW = {"title": "Viaje a Oporto", "date": DAYS[0], "endDate": DAYS[-1], "allDay": True}
FOLDED = {**ROW, "googleDays": [{"date": d, "id": f"g{i}"} for i, d in enumerate(DAYS)]}
WEEKLY = {"title": "Yoga", "date": "2026-03-02", "startTime": "18:00",
          "googleDays": [{"date": d, "id": d} for d in ("2026-03-02", "2026-03-09", "2026-03-16")]}


def test_a_trip_as_one_row_begins_on_its_first_day_only():
    assert [series.starts_on(ROW, d) for d in DAYS] == [True, False, False, False, False]


def test_the_same_trip_folded_by_google_begins_on_its_first_day_only():
    assert [series.starts_on(FOLDED, d) for d in DAYS] == [True, False, False, False, False]


def test_the_folded_trip_is_still_on_every_one_of_its_days():
    assert all(series.on(FOLDED, d) for d in DAYS)


def test_a_folded_weekly_series_begins_on_each_of_its_days():
    assert [series.starts_on(WEEKLY, d) for d in ("2026-03-02", "2026-03-09", "2026-03-10")] == [True, True, False]
