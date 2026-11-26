"""A read of the card waits a bounded time for the real mailbox (node 2.137): a slow mail server held one read — and
the turn behind it — for the whole tool cap. The ask goes on behind and indexes for the next read."""
from __future__ import annotations

import time

from widgets.mensajeria import views
from widgets.mensajeria.views import archive


def test_a_slow_mailbox_does_not_hold_the_read(monkeypatch):
    done = []
    monkeypatch.setattr(views, "mailbox_fill", lambda terms: (time.sleep(0.4), done.append(1), 3)[2])
    t0 = time.monotonic()
    assert archive._fill_within(["invoice"], wait_s=0.05) == 0
    assert time.monotonic() - t0 < 0.3
    time.sleep(0.5)
    assert done == [1]                       # it was not cut: what it found is indexed for the next read


def test_a_mailbox_that_answers_in_time_counts(monkeypatch):
    monkeypatch.setattr(views, "mailbox_fill", lambda terms: 2)
    assert archive._fill_within(["invoice"], wait_s=1.0) == 2
