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
    """The wiring: the listener's refresh (at connect, and at every change IDLE reports) is one session, with both of
    its steps reading in it."""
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
    for name in ("_ingest_new", "_poll_external_flags"):
        monkeypatch.setattr(S, name, _read)

    class _Stop(Exception):
        pass

    def _idle_line(*_a, **_k):
        raise _Stop
    from connectors.email import idle
    monkeypatch.setattr(idle, "wait_change", _idle_line)
    monkeypatch.setattr(S, "_demand_task", None)

    async def _sleep(_s):
        raise _Stop                          # the broken-line backoff: the test ends there

    monkeypatch.setattr(S.asyncio, "sleep", _sleep)

    async def _run():
        with pytest.raises(_Stop):
            await S._loop()
    asyncio.run(_run())
    assert (server.logins, server.logouts) == (1, 1), (server.logins, server.logouts)


# ── no step outlives the poll's session ───────────────────────────────────────────────────────────────────────────
# A task started inside the poll copies its context, so it would still see the poll's holder after `end_poll`: its
# first read would log in into a session nobody closes any more. Read 2026-11-27: no step of `_refresh` starts a task
# of its own (the bus only enqueues, and every other caller builds its own `Mailbox`), so this pins it.

def _wire_service(monkeypatch, mb):
    from connectors.email import service as S
    monkeypatch.setattr(S.config, "mailbox", lambda: mb)
    monkeypatch.setattr(S.config, "address", lambda: "someone@example.invalid")
    monkeypatch.setattr(S.ingest, "v2_enabled", lambda: False)
    return S


def _poll_tracking_tasks(S, mb) -> tuple[list, list]:
    """Run ONE real poll (every step as it is), recording each task started while the poll's session is open.
    Returns (the tasks still running once the poll closed, every task it started)."""
    spawned: list = []

    async def run():
        loop = asyncio.get_running_loop()

        def factory(lp, coro, **kw):
            task = asyncio.Task(coro, loop=lp, **kw)
            if task.get_context().get(M._POLL) is not None:      # it carries the poll's session
                spawned.append(task)
            return task
        loop.set_task_factory(factory)
        await S._refresh(mb)
        left = [t for t in spawned if not t.done()]
        await asyncio.sleep(0.05)              # what is left gets its chance to read after the poll
        for t in spawned:
            t.cancel()
        await asyncio.gather(*spawned, return_exceptions=True)
        return left
    return asyncio.run(run()), spawned


def test_no_step_of_a_poll_outlives_its_session(server, monkeypatch):
    mb = _mailbox()
    S = _wire_service(monkeypatch, mb)
    left, _spawned = _poll_tracking_tasks(S, mb)
    assert not left, f"a step started a task that outlives the poll's session: {left}"
    assert server.logins == server.logouts, ("a connection left open", server.logins, server.logouts)
