"""A notice AT the moment of the thing it announces is a notice; only one AFTER the thing is refused.

`notice.bound` refused `notice_at == commitment_at` as «it would ring after the thing it announces»: the bound was
written on the wrong side of the limit, and «remind me at five, it is at five» cost a refusal and a retry every time.
The rule it stands for is unchanged — a notice never rings after the thing — and an instant equal to the thing is
not after it. Pure: `now` is injected.
"""
from __future__ import annotations

import datetime as _dt

NOW = _dt.datetime(2026, 11, 20, 9, 0)


def test_a_notice_at_the_moment_of_the_thing_is_scheduled():
    from widgets.agenda import notice
    got = notice.bound({"notice_at": "2026-11-23 17:00", "commitment_at": "2026-11-23 17:00"}, NOW)
    assert got == {"verdict": "met", "at": "2026-11-23 17:00", "why": ""}
    assert notice.bound({"before": "PT0M", "commitment_at": "2026-11-23 17:00"}, NOW)["verdict"] == "met"


def test_a_notice_after_the_thing_is_still_refused():
    from widgets.agenda import notice
    assert notice.bound({"notice_at": "2026-11-23 17:01", "commitment_at": "2026-11-23 17:00"}, NOW)["verdict"] == "asked"


def test_an_instant_already_gone_today_rings_soon_unless_the_thing_is_before_that():
    from widgets.agenda import notice
    soon = (NOW + _dt.timedelta(seconds=notice.SOON_S)).strftime("%Y-%m-%d %H:%M")
    at_soon = {"notice_at": "2026-11-20 08:00", "commitment_at": soon}
    assert notice.bound(at_soon, NOW) == {"verdict": "met", "at": soon, "why": ""}, "ringing AT the thing is fine"
    before = {"notice_at": "2026-11-20 08:00", "commitment_at": "2026-11-20 09:02"}
    assert notice.bound(before, NOW)["verdict"] == "cannot"
