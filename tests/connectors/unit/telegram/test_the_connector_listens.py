"""Telegram: the connector LISTENS (operator 2026-12-11, T-pulse-one-waker: the pulse is the one waker).

  · Telethon's handlers buffer what arrives and say so (`_arrival`); `_serve` wakes on that or on one of his
    orders, never on an interval, and only while connected — an order queued while down waits.
  · A lost connection is awaited (`_client.disconnected`) and reconnected with a growing backoff.
  · The history walk is a row of the pulse's table on the declared `background` cadence; a turn that starts no page
    records nothing.
  · A failed order is re-queued later (`ingest.retry_later`), at most `RETRY_MAX` tries in all: a listener awaiting
    its queue would otherwise retry it in a loop. The walk's 5 s pace holds only while there is a walk or an ask.
The client is faked.
Disarm: drop `_arrival()` from the handlers' path (no wake on arrival) → the arrival case goes red; re-queue at once
→ the retry case goes red.
"""
from __future__ import annotations

import asyncio

import pytest

from connectors.messaging import ingest
from connectors.telegram import service as S

_DRAINS = ("_drain_inbox", "_drain_reads", "_drain_replies", "_drain_sends", "_drain_outbox", "_drain_read_marks",
           "_drain_history", "_drain_fetch", "_drain_contacts", "_drain_chats", "_drain_groups",
           "_drain_group_leaves", "_drain_unread")
_ORDERS = ("_mark_inbox", "_reply_inbox", "_send_inbox", "_history_inbox", "_fetch_inbox", "_contacts_inbox",
           "_chats_inbox", "_group_inbox", "_group_leave_inbox", "_unread_inbox")


@pytest.fixture
def wired(monkeypatch):
    rounds: list[int] = []

    async def inbox():
        rounds.append(len(S._inbox))
        S._inbox.clear()
    monkeypatch.setattr(S, "_drain_inbox", inbox)
    for name in _DRAINS[1:]:
        async def nothing():
            return None
        monkeypatch.setattr(S, name, nothing)
    for name in _ORDERS:
        monkeypatch.setattr(S, name, None)
    S._up.clear()
    S._arrived.clear()
    yield rounds
    S._up.clear()
    S._arrived.clear()


def test_an_arrival_wakes_it_at_once_and_only_while_connected(wired):
    rounds = wired

    async def run():
        task = asyncio.create_task(S._serve())
        S._inbox.append({"messageId": "1"})
        S._arrival()
        await asyncio.sleep(0.05)
        assert rounds == [], "down: nothing is served"
        S._up.set()
        await asyncio.sleep(0.05)
        assert rounds == [1], "connected: what arrived is served at once"
        await asyncio.sleep(0.1)
        assert rounds == [1], "nothing new: it waits, no interval"
        S._inbox.append({"messageId": "2"})
        S._arrival()
        await asyncio.sleep(0.05)
        task.cancel()
    asyncio.run(run())
    assert rounds == [1, 1]


def test_the_handlers_say_what_they_buffered():
    import inspect
    src = inspect.getsource(S._loop)
    for buf in ("_inbox.append", "_outbox.append", "_reads.append"):
        at = src.index(buf)
        assert "_arrival()" in src[at:src.index("except", at)], f"{buf} without a wake"      # in its own handler, however long


def test_a_lost_connection_is_reconnected_with_backoff(monkeypatch):
    naps, tries = [], []

    class _Client:
        def __init__(self):
            self.disconnected = None

        async def connect(self):
            tries.append(1)
            if len(tries) == 1:
                raise ConnectionError("down")
            if len(tries) == 3:
                raise asyncio.CancelledError

    async def nap(s):
        naps.append(s)
    client = _Client()

    async def run():
        async def done():
            return None
        client.disconnected = asyncio.ensure_future(done())
        monkeypatch.setattr(S, "_client", client)
        monkeypatch.setattr(S, "_set_status", lambda *a, **k: None)

        async def own():
            return ""
        monkeypatch.setattr(S, "_own_chat", own)
        monkeypatch.setattr(S.asyncio, "sleep", nap)
        S._up.set()
        with pytest.raises(asyncio.CancelledError):
            await S._keep_connected()
    asyncio.run(run())
    assert naps == [S._BACKOFF_S, S._BACKOFF_S * 2, S._BACKOFF_S], "a failure doubles it, a success resets it"


def test_the_walk_is_a_row_of_the_pulse_paced_only_while_there_is_work(monkeypatch):
    """Auditor, #765: 5 s is the walk's pace between pages, not a forever cadence — once the walk is done and nothing
    is asked, the row falls back to the relist cadence; an ask brings the pace back at the next beat."""
    from connectors.telegram import backfill
    from nucleo.pulse import syncs
    syncs.clear()
    S._walk_row()
    row = syncs._rows["connector:telegram"]
    assert row["every"] == 5 and row["empty"](False) and not row["empty"](True)
    busy = {"v": True}
    monkeypatch.setattr(backfill.walker, "busy", lambda: busy["v"])
    assert row["due"](105.0, 100.0, 0.0), "walking: the pace"
    busy["v"] = False
    assert not row["due"](105.0, 100.0, 0.0) and row["due"](100.0 + backfill.RELIST_S, 100.0, 0.0), "done: the relist"
    syncs.clear()


def test_a_failed_order_is_retried_later_never_at_once(monkeypatch):
    monkeypatch.setattr(ingest, "RETRY_AFTER_S", 0.2)
    sent = []

    async def run():
        ingest.retry_later(sent.append, [{"n": 1}, {"n": 2}])
        await asyncio.sleep(0.05)
        assert sent == [], "not at once"
        await asyncio.sleep(0.3)
    asyncio.run(run())
    assert sent == [{"n": 1, "_attempt": 2}, {"n": 2, "_attempt": 2}]


def test_an_order_that_always_fails_is_tried_at_most_retry_max_times(monkeypatch):
    """Auditor, #765: a mark-read that fails for good (the message is gone) is dropped after `RETRY_MAX` tries."""
    monkeypatch.setattr(ingest, "RETRY_AFTER_S", 0.01)
    tries = []

    async def run():
        def publish(o):
            tries.append(o)
            ingest.retry_later(publish, [o])      # it fails again, every time
        publish({"platform": "telegram", "chatId": "1", "messageId": "2"})
        await asyncio.sleep(0.2)
    asyncio.run(run())
    assert len(tries) == ingest.RETRY_MAX
