"""A message asked to leave later wakes a sleeping engine at its time (V2-953, node 2.1891).

The class: a scheduled act fires from the background with the app closed. A send for later («mándaselo mañana a las
10:12») is an order in the messaging queue with `not_before`; the owner's beat sends it once that instant has come.
The wake report read the scheduler, the deadlines and the listeners — never that queue — so an engine suspended
before 10:12 reported the next listen pass (or nothing) and the message waited until somebody opened the app.
Now the queue's earliest `not_before` ahead is one more deadline (`deadlines.READERS`, `store.next_held_until`).
"""
from __future__ import annotations

import time

import pytest

from nucleo.pulse import deadlines, listeners, scheduler, wake


@pytest.fixture
def queue(tmp_path, monkeypatch):
    from widgets import store as wstore
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(wstore, "_last_hash", {})
    monkeypatch.setattr(scheduler, "next_due", lambda: None)
    monkeypatch.setattr(listeners, "active_listeners", lambda: set())
    from connectors.messaging import store
    return store, store.load()


def _schedule(store, db, at: float, *, reply: bool = False) -> None:
    """The order as the store holds it (`outbound.enqueue`'s shape): the queue, not the door that fills it, is read."""
    queue, order = ("pending_reply", {"platform": "email", "chatId": "c"}) if reply else \
        ("pending_send", {"platform": "whatsapp", "to": "+34600000003", "name": "Quinn Ferrer Soler", "scheduled": True})
    db.setdefault(queue, []).append({**order, "ref": f"r{len(db[queue])}", "text": "w_on my way", "not_before": at})
    store.save(db)


def test_a_send_for_later_is_the_instant_the_engine_reports(queue):
    now = time.time()
    _schedule(*queue, now + 3600)
    nxt, why = wake.next_due(now)
    assert nxt == pytest.approx(now + 3600) and why.get("send") == pytest.approx(now + 3600)


def test_a_reply_for_later_counts_too_and_the_earliest_wins(queue):
    now = time.time()
    _schedule(*queue, now + 7200)
    _schedule(*queue, now + 1800, reply=True)
    assert wake.next_due(now)[0] == pytest.approx(now + 1800)


def test_a_send_already_due_is_the_awake_beats_not_a_wake(queue):
    """Only instants ahead: a past one is drained by the pulse that is running now."""
    now = time.time()
    _schedule(*queue, now - 5)
    assert deadlines.upcoming(now).get("send") is None


def test_disarm_without_the_reader_the_engine_sleeps_through_the_send(queue, monkeypatch):
    now = time.time()
    _schedule(*queue, now + 3600)
    monkeypatch.setattr(deadlines, "READERS", tuple(r for r in deadlines.READERS if r[0] != "send"))
    assert wake.next_due(now)[0] is None, "the test cannot see the queue it claims to read"
