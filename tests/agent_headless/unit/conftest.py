"""Shared headless fixtures. `fixed_dates_to_come` (INI-083 H7): `past._clock`, which says whether a new instant has
passed, is frozen before the fixed dates a file writes (2026-…) — files written when those dates were to come and that
are about something else than the past take it with `pytestmark = pytest.mark.usefixtures("fixed_dates_to_come")`.
The past rule's own tests pass their `now`."""
import pytest


@pytest.fixture
def fixed_dates_to_come(monkeypatch):
    import datetime as _dt

    from widgets.agenda import past
    monkeypatch.setattr(past, "_clock", lambda: _dt.datetime(2020, 1, 1, 0, 0))
