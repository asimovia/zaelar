"""One mail poll is ONE IMAP login, shared by its steps (V2-950 L4).

Every read of `Mailbox` opened its own connection and logged in (`_imap()`), and a poll runs a dozen steps every few
seconds — new mail, reads, replies, disposals, flags… — so the mailbox server saw a login per step per poll. A poll
now opens one session (`begin_poll`), its steps borrow that connection (their own `logout()` is the poll's to do), and
the poll closes it. A step outside a poll keeps its own login, and a connection that broke mid-step is dropped so the
next step logs in again. The server is faked at `imaplib.IMAP4_SSL`; the address is invented.
"""
from __future__ import annotations

import asyncio
import imaplib

import pytest

from connectors.email import mailbox as M


class _Server:
    """Counts logins and real logouts; answers the few commands the reads send."""

    def __init__(self):
        self.logins = self.logouts = 0
        self.fail_next = False

    def make(self, *a, **k):
        srv = self

        class _Conn:
            def login(self, *_a):
                srv.logins += 1

            def logout(self):
                srv.logouts += 1

            def select(self, *_a):
                if srv.fail_next:
                    srv.fail_next = False
                    raise imaplib.IMAP4.abort("socket gone")
                return "OK", [b"1"]

            def uid(self, *_a):
                return "OK", [b"1 2"]

            def status(self, *_a):
                return "OK", [b"INBOX (UIDVALIDITY 7)"]
        return _Conn()


@pytest.fixture()
def server(monkeypatch):
    s = _Server()
    monkeypatch.setattr(imaplib, "IMAP4_SSL", s.make)
    return s


def _mailbox():
    return M.Mailbox("someone@example.invalid", "pw", "imap.example.invalid", 993, "smtp.example.invalid", 587)


def _three_steps(mb) -> None:
    mb.all_uids()
    mb.inbox_validity()
    mb.inbox_split()


async def _poll(mb, steps) -> None:
    token, holder = mb.begin_poll()
    try:
        for step in steps:
            await asyncio.to_thread(step)
    finally:
        await asyncio.to_thread(mb.close_poll, mb.end_poll(token, holder))


def test_three_steps_of_one_poll_log_in_once(server):
    mb = _mailbox()
    asyncio.run(_poll(mb, [mb.all_uids, mb.inbox_validity, mb.inbox_split]))
    assert (server.logins, server.logouts) == (1, 1), (server.logins, server.logouts)


def test_outside_a_poll_each_step_keeps_its_own_login(server):
    _three_steps(_mailbox())
    assert server.logins == 3 and server.logouts == 3


def test_a_connection_that_broke_is_replaced_for_the_next_step(server):
    mb = _mailbox()
    server.fail_next = True                       # the first step's select dies with the socket
    asyncio.run(_poll(mb, [mb.all_uids, mb.inbox_validity, mb.all_uids]))
    assert server.logins == 2, "after a dead socket the next step must log in again, once"


def test_the_service_poll_shares_one_login_across_its_steps(server, monkeypatch):
    """The wiring: the service loop opens one session per poll, with queued work in it (three of its steps read)."""
    from connectors.email import service as S
    mb = _mailbox()
    monkeypatch.setattr(S.config, "mailbox", lambda: mb)
    monkeypatch.setattr(S.config, "address", lambda: "someone@example.invalid")
    monkeypatch.setattr(S.config, "imap_host", lambda: "imap.example.invalid")
    monkeypatch.setattr(mb, "test_connection", lambda: (True, "ok"))
    monkeypatch.setattr(S, "seed_from_mailbox", lambda _mb: 0)
    monkeypatch.setattr(S.ingest, "v2_enabled", lambda: False)
    monkeypatch.setattr(S, "_set_status", lambda *a, **k: None)

    async def _idle(_mb):
        return None

    async def _read(_mb):
        await asyncio.to_thread(_mb.all_uids)
    monkeypatch.setattr(S, "_serve_demands", _idle)
    for name in ("_drain_sends", "_drain_history", "_drain_fetch", "_drain_mailbox", "_drain_replies",
                 "_drain_disposals", "_drain_unreads"):
        monkeypatch.setattr(S, name, _idle)
    for name in ("_ingest_new", "_drain_reads", "_poll_external_flags"):
        monkeypatch.setattr(S, name, _read)

    class _Stop(Exception):
        pass

    async def _nap(_s):
        raise _Stop

    monkeypatch.setattr(S, "_nap", _nap)
    monkeypatch.setattr(S, "_demand_task", None)

    async def _run():
        with pytest.raises(_Stop):
            await S._loop()
    asyncio.run(_run())
    assert (server.logins, server.logouts) == (1, 1), (server.logins, server.logouts)
