"""A pending order wakes every polling connector, and only while its link is up (`connectors/messaging/ingest.nap`).

The email connector's nap was already cut short by an on-demand order (`test_an_on_demand_mail_order_wakes_the_poll`);
WhatsApp and Telegram slept their whole interval with a send queued. Now the three share ONE nap: it returns the
moment one of the inboxes it is handed holds an order, and sleeps the whole interval on an empty tuple. WhatsApp and
Telegram hand it their send/reply/history inboxes only while connected — a queue nothing drains would wake every nap.

Disarm (seen red, in memory): the nap made blind to its inboxes (`pending` never read) → the wake test goes red.
"""
from __future__ import annotations

import asyncio
import inspect
import time

import pytest

from connectors.messaging import ingest


class _Inbox:
    def __init__(self, has=False):
        self.has = has

    def pending(self):
        return self.has


def _woken_after(total, inboxes, arrive_at=0.2, flip=None):
    async def run():
        async def arrive():
            await asyncio.sleep(arrive_at)
            if flip is not None:
                flip.has = True
        t = time.monotonic()
        await asyncio.gather(ingest.nap(total, inboxes), arrive())
        return time.monotonic() - t
    return asyncio.run(run())


def test_the_shared_nap_wakes_when_an_inbox_holds_an_order():
    send = _Inbox()
    assert _woken_after(20, (None, send, _Inbox()), flip=send) < 2.0


def test_an_order_already_pending_returns_at_once():
    t = time.monotonic()
    asyncio.run(ingest.nap(20, (_Inbox(True),)))
    assert time.monotonic() - t < 0.2


def test_on_an_empty_tuple_it_sleeps_the_whole_interval():
    t = time.monotonic()
    asyncio.run(ingest.nap(1.0, ()))
    assert time.monotonic() - t >= 0.95


def test_with_nothing_pending_it_sleeps_the_whole_interval():
    t = time.monotonic()
    asyncio.run(ingest.nap(1.0, (_Inbox(), None)))
    assert time.monotonic() - t >= 0.95


@pytest.mark.parametrize("name,fn", [("whatsapp", "_serve_demands"), ("telegram", "_woken")])
def test_the_messaging_connectors_no_longer_nap_they_listen(name, fn):
    """WhatsApp and Telegram moved off the nap (T-pulse-one-waker): their orders are awaited (`ingest.wait_any`)."""
    import importlib
    module = importlib.import_module(f"connectors.{name}.service")
    assert "ingest.nap(" not in inspect.getsource(module)
    assert "ingest.wait_any(_orders())" in inspect.getsource(getattr(module, fn))


def test_the_mail_connector_no_longer_polls_it_listens():
    """Email moved to IMAP IDLE (T-pulse-one-waker): its orders are awaited (`ingest.wait_any`), never napped on."""
    from connectors.email import service
    assert not hasattr(service, "_nap") and "ingest.wait_any(_on_demand())" in inspect.getsource(service._serve_demands)


def test_disarmed_a_nap_blind_to_its_inboxes_turns_the_wake_red(monkeypatch):
    """Disarm: the nap's inboxes are never read (handed an empty tuple) → it sleeps through the order."""
    real = ingest.nap
    monkeypatch.setattr(ingest, "nap", lambda total, inboxes: real(min(total, 2.5), ()))
    with pytest.raises(AssertionError):
        test_the_shared_nap_wakes_when_an_inbox_holds_an_order()
