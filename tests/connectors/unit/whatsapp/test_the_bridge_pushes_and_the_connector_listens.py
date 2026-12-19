"""WhatsApp: the bridge PUSHES and the connector listens (operator 2026-12-11, T-pulse-one-waker: the pulse is the one
waker; arrivals become events).

  · The bridge announces every queue that grows and every change of state on `GET /events`; the queues stay the
    source of truth, so a dropped stream loses a notice, never a message.
  · `client.events` yields each burst as a set of kinds; `_on_event` drains only what a burst names, and everything
    once on `open` and on a connect (what queued while nobody listened), then registers the pulse's row for the
    address book and the pairing history on its declared `background` cadence (8 h).
  · A dropped stream is reopened through `bridge.start` with a growing backoff; his orders are served only while
    connected, the moment they arrive.
The bridge is faked; the numbers are invented.
Disarm: drop the `announce` after a queue push → the bridge case goes red; drain everything on every burst → the
burst case goes red.
"""
from __future__ import annotations

import asyncio
import pathlib
import re

import pytest

from connectors.whatsapp import client
from connectors.whatsapp import service as S

BRIDGE = pathlib.Path("connectors/whatsapp/bridge/bridge.js")


def test_every_queue_that_grows_is_announced():
    src = BRIDGE.read_text(encoding="utf-8")
    assert "app.get('/events'" in src and "eventClients.add(res)" in src
    lines = src.splitlines()
    for i, line in enumerate(lines):
        if re.search(r"\b(messageQueue|readQueue|syncQueue)\.push\(", line):
            window = "\n".join(lines[i:i + 14])
            assert "announce(" in window, f"bridge.js:{i + 1} grows a queue nobody is told about"
    assert src.count("announce('status')") == 3, "connect, disconnect and a new QR each say so"
    assert "next.updatedAt = Date.now(); announce('contacts');" in src, "a contact's identity changing says so"


def test_the_stream_yields_each_burst_as_kinds(monkeypatch):
    from aiohttp import web

    async def run():
        async def events(_req):
            res = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
            await res.prepare(_req)
            for chunk in (b"data: open\n\n", b": alive\n\n", b"data: messages,reads\n\n"):
                await res.write(chunk)
            return res
        app = web.Application()
        app.router.add_get("/events", events)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        monkeypatch.setattr(client.config, "bridge_url", lambda: f"http://127.0.0.1:{port}")
        got = [k async for k in client.events()]
        await runner.cleanup()
        return got
    assert asyncio.run(run()) == [{"open"}, {"messages", "reads"}]


@pytest.fixture
def wired(monkeypatch):
    done: list[str] = []

    def step(name):
        async def fn(*_a):
            done.append(name)
        return fn
    for name in ("_ingest_new", "_drain_external_reads", "_drain_sync", "_drain_contact_changes"):
        monkeypatch.setattr(S, name, step(name))
    monkeypatch.setattr(S, "_set_status", lambda *a, **k: None)
    monkeypatch.setattr(S, "_held", [])
    health = {"status": "connected", "me": "34600000000@s.whatsapp.net"}

    async def fake_health():
        return dict(health)
    monkeypatch.setattr(client, "health", fake_health)
    from nucleo.pulse import syncs
    syncs.clear()
    S._up.clear()
    yield done, health, syncs
    syncs.clear()
    S._up.clear()


def test_open_drains_everything_once_and_registers_the_row(wired):
    done, _health, syncs = wired
    asyncio.run(S._on_event({"open"}))
    assert done == ["_ingest_new", "_drain_external_reads", "_drain_sync", "_drain_contact_changes"]
    assert S._account_id == S.ingest.account_ref("whatsapp", _health["me"])
    assert S._up.is_set() and syncs.owners() == ["connector:whatsapp"]
    assert syncs._rows["connector:whatsapp"]["every"] == 8 * 3600


def test_a_burst_drains_only_what_it_names(wired):
    done, _health, _syncs = wired
    asyncio.run(S._on_event({"open"}))
    done.clear()
    asyncio.run(S._on_event({"messages"}))
    assert done == ["_ingest_new"]
    done.clear()
    asyncio.run(S._on_event({"reads"}))
    assert done == ["_drain_external_reads"]
    done.clear()
    asyncio.run(S._on_event({"contacts"}))
    assert done == ["_drain_contact_changes"], "a rename on the phone arrives as a push, not on a cadence"


def test_a_disconnect_drains_nothing_and_holds_his_orders(wired):
    done, health, _syncs = wired
    asyncio.run(S._on_event({"open"}))
    done.clear()
    health["status"] = "connecting"
    asyncio.run(S._on_event({"status", "messages"}))
    assert done == [] and not S._up.is_set()


def test_a_dropped_stream_is_reopened_through_the_bridge_with_backoff(monkeypatch):
    opened, naps, starts = [], [], []

    async def events():
        opened.append(1)
        if len(opened) == 3:
            raise asyncio.CancelledError
        yield {"open"}
        raise ConnectionResetError("dropped")

    async def on_event(_k):
        return None

    async def nap(s):
        naps.append(s)

    async def start():
        starts.append(1)
    monkeypatch.setattr(client, "events", events)
    monkeypatch.setattr(S, "_on_event", on_event)
    monkeypatch.setattr(S, "_set_status", lambda *a, **k: None)
    monkeypatch.setattr(S.asyncio, "sleep", nap)
    monkeypatch.setattr(S.bridge, "start", start)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(S._listen())
    assert naps == [S._BACKOFF_S, S._BACKOFF_S], "a stream that delivered resets the backoff"
    assert len(starts) == 2, "each reopen goes through the bridge (a dead one is relaunched)"


def test_his_order_waits_for_the_connection_and_is_served_at_once(monkeypatch):
    import bus
    from connectors.messaging import ingest
    served = []

    async def run():
        send = ingest.SendInbox("whatsapp")
        for n in ("_mark_inbox", "_reply_inbox", "_history_inbox", "_contacts_inbox", "_chats_inbox", "_group_inbox",
                  "_group_leave_inbox", "_trash_inbox", "_unread_inbox"):
            monkeypatch.setattr(S, n, None)
        monkeypatch.setattr(S, "_send_inbox", send)

        async def drain_sends():
            served.extend(e["n"] for e in send.drain())
        monkeypatch.setattr(S, "_drain_sends", drain_sends)
        for n in ("_drain_reads", "_drain_replies", "_drain_history", "_drain_contacts", "_drain_chats",
                  "_drain_groups", "_drain_group_leaves", "_drain_unsends", "_drain_unread"):
            async def nothing():
                return None
            monkeypatch.setattr(S, n, nothing)
        S._up.clear()
        task = asyncio.create_task(S._serve_demands())
        bus.emit_sync(ingest.TOPIC_SEND, {"platform": "whatsapp", "n": 1})
        await asyncio.sleep(0.1)
        assert served == [], "not connected: the order waits"
        S._up.set()
        await asyncio.sleep(0.1)
        task.cancel()
        send.close()
        S._up.clear()
    asyncio.run(run())
    assert served == [1], "connected: served at once"


def test_a_held_send_is_retried_or_said_expired_by_the_pulse_without_traffic(monkeypatch):
    """Auditor, #764: a send held on a link failure must not wait for bridge traffic to be retried or said expired."""
    import time
    from nucleo.pulse import syncs
    from connectors.whatsapp.service import outbound
    syncs.clear()
    said = []
    monkeypatch.setattr(S, "_note", said.append)
    monkeypatch.setattr(S, "_held", [{"order": {"to": "Ines"}, "kind": "send", "chatId": "34600000311@s.whatsapp.net",
                                      "at": time.time() - outbound.RETRY_WITHIN_S - 1}])
    S.hold_row()
    row = syncs._rows["connector:whatsapp:held"]
    assert row["every"] == outbound.SETTLE_S
    changed = asyncio.run(row["run"]())
    assert changed and S._held == [] and len(said) == 1, "expired: said once, with no bridge event at all"
    assert "connector:whatsapp:held" not in syncs.owners(), "nothing held: the row goes"
    syncs.clear()
