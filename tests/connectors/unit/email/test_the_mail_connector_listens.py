"""The email connector LISTENS instead of polling (operator 2026-12-11, T-pulse-one-waker: the pulse is the one waker;
email moves to IMAP IDLE).

  · `idle.wait_change` holds INBOX in IDLE and returns `changed` the moment the server reports EXISTS / EXPUNGE /
    FETCH, `renew` when the RFC 2177 window ends, `unsupported` on a server without IDLE; a line that closes raises.
  · The service refreshes (new mail in, then his client's moves) at every (re)connect and every change, nothing in
    between; a broken line is reopened with a growing backoff; a server without IDLE becomes a row of the pulse's sync
    table on its declared `background` cadence.
  · His orders are awaited (`ingest.wait_any`), never polled: an order arriving is served at once, nothing pending
    serves nothing, and an order taken to see it arrive is not lost and keeps its place.
The server is faked; the address is invented.
Disarm: make `wait_change` ignore the EXISTS line → the change case goes red; make `wait` drop what it took → the
order case goes red.
"""
from __future__ import annotations

import asyncio
import socket

import pytest

from connectors.email import idle


class _Sock:
    def __init__(self):
        self.timeouts = []

    def settimeout(self, t):
        self.timeouts.append(t)


class _Im:
    """A fake IMAP connection: answers IDLE with the lines handed to it."""

    def __init__(self, lines, caps=b"IMAP4rev1 IDLE"):
        self.lines, self.caps, self.sent, self.sock = list(lines), caps, [], _Sock()
        self.closed = False

    def capability(self):
        return "OK", [self.caps]

    def select(self, *_a, **_k):
        return "OK", [b"3"]

    def _new_tag(self):
        return b"A1"

    def send(self, data):
        self.sent.append(data)

    def socket(self):
        return self.sock

    def readline(self):
        if not self.lines:
            return b""
        got = self.lines.pop(0)
        if isinstance(got, BaseException):
            raise got
        return got

    def shutdown(self):
        self.closed = True


class _Mb:
    def __init__(self, im):
        self.im = im

    def _login(self):
        return self.im


def test_a_change_the_server_reports_ends_the_wait():
    im = _Im([b"+ idling\r\n", b"* OK still here\r\n", b"* 4 EXISTS\r\n", b"A1 OK IDLE terminated\r\n"])
    assert idle.wait_change(_Mb(im)) == idle.CHANGED
    assert im.sent == [b"A1 IDLE\r\n", b"DONE\r\n"] and im.closed


@pytest.mark.parametrize("line", [b"* 2 EXPUNGE\r\n", b"* 3 FETCH (FLAGS (\\\\Seen))\r\n"])
def test_mail_leaving_or_its_flags_moving_is_a_change_too(line):
    assert idle.wait_change(_Mb(_Im([b"+ idling\r\n", line, b"A1 OK\r\n"]))) == idle.CHANGED


def test_the_window_ends_with_a_renew_and_a_dropped_line():
    im = _Im([b"+ idling\r\n", socket.timeout()])
    assert idle.wait_change(_Mb(im), renew_s=5) == idle.RENEW
    assert 5 in im.sock.timeouts and im.closed and b"DONE\r\n" not in im.sent


def test_mail_that_arrived_before_the_idle_ends_the_wait_at_once():
    """No window between the last read and the IDLE (auditor, #763): mail past what the caller holds, seen on SELECT
    or reported before the IDLE is confirmed, is a change at once — never a 25-minute wait."""
    im = _Im([])
    im.untagged_responses = {"UIDNEXT": [b"42"]}
    assert idle.wait_change(_Mb(im), since=41) == idle.CHANGED and im.sent == []
    im = _Im([b"* 5 EXISTS\r\n", b"+ idling\r\n", b"A1 OK\r\n"])
    assert idle.wait_change(_Mb(im), since=None) == idle.CHANGED and b"DONE\r\n" in im.sent


def test_a_skipped_uid_does_not_loop_and_new_mail_still_ends_the_wait():
    """UIDs have gaps (auditor, #763): the highest UID held is 40 but UIDNEXT is 45 (41..44 expunged or skipped).
    Compared with the UIDNEXT recorded at the refresh (45), nothing is new: it idles. A mail after it (46): at once."""
    class _Status(_Im):
        def status(self, *_a):
            return "OK", [b"INBOX (UIDNEXT 45)"]

        def logout(self):
            return "OK", [b""]

    class _Mb2(_Mb):
        def _imap(self):
            return self.im
    since = idle.uidnext_now(_Mb2(_Status([])))
    assert since == 45
    im = _Im([b"+ idling\r\n", socket.timeout()])
    im.untagged_responses = {"UIDNEXT": [b"45"]}
    assert idle.wait_change(_Mb(im), renew_s=5, since=since) == idle.RENEW, "a gap is not mail: no refresh loop"
    im = _Im([])
    im.untagged_responses = {"UIDNEXT": [b"46"]}
    assert idle.wait_change(_Mb(im), since=since) == idle.CHANGED and im.sent == [], "new mail: at once"


def test_a_server_without_idle_says_so_and_a_closed_line_raises():
    im = _Im([], caps=b"IMAP4rev1")
    assert idle.wait_change(_Mb(im)) == idle.UNSUPPORTED and im.closed
    with pytest.raises(OSError):
        idle.wait_change(_Mb(_Im([b"+ idling\r\n"])))


# ── the service ────────────────────────────────────────────────────────────────────────────────────────────────────

def _service(monkeypatch, answers):
    from connectors.email import service as S
    seen = []
    mb = object()
    monkeypatch.setattr(S.config, "mailbox", lambda: mb)

    async def refresh(_mb):
        seen.append("refresh")
    monkeypatch.setattr(S, "_refresh", refresh)
    it = iter(answers)

    def wait_change(*_a, **_k):
        got = next(it)
        if isinstance(got, BaseException):
            raise got
        return got
    monkeypatch.setattr(idle, "wait_change", wait_change)
    return S, mb, seen


class _End(Exception):
    pass


def test_it_refreshes_at_connect_and_at_each_change_and_reopens_a_broken_line(monkeypatch):
    S, mb, seen = _service(monkeypatch, [idle.CHANGED, OSError("reset"), idle.RENEW, OSError("reset")])
    naps = []

    async def nap(s):
        naps.append(s)
        if len(naps) == 2:
            raise _End                       # the second broken line ends the test
    monkeypatch.setattr(S.asyncio, "sleep", nap)
    with pytest.raises(_End):
        asyncio.run(S._listen(mb))
    assert seen == ["refresh"] * 4, "connect, the change, the reopened line, the renew"
    assert naps == [S._BACKOFF_S, S._BACKOFF_S], "a broken line waits its backoff; a sound one in between resets it"


def test_a_server_without_idle_is_a_row_of_the_pulse(monkeypatch):
    from nucleo.pulse import syncs
    S, mb, seen = _service(monkeypatch, [idle.UNSUPPORTED])
    syncs.clear()
    asyncio.run(S._listen(mb))
    assert syncs.owners() == ["connector:email"] and syncs._rows["connector:email"]["every"] == 60
    syncs.clear()


def test_an_order_is_served_the_moment_it_arrives_and_none_serves_nothing(monkeypatch):
    import bus
    from connectors.email import service as S
    from connectors.messaging import ingest
    served = []

    async def run():
        send, hist = ingest.SendInbox("email"), ingest.HistoryAskInbox("email")
        for n in ("_history_inbox", "_fetch_inbox", "_mailbox_inbox", "_mark_inbox", "_reply_inbox",
                  "_archive_inbox", "_trash_inbox", "_unread_inbox"):
            monkeypatch.setattr(S, n, None)
        monkeypatch.setattr(S, "_send_inbox", send)
        monkeypatch.setattr(S, "_history_inbox", hist)

        async def drain_sends(_mb):
            served.extend(e["n"] for e in send.drain())
        monkeypatch.setattr(S, "_drain_sends", drain_sends)
        for n in ("_drain_history", "_drain_fetch", "_drain_mailbox", "_drain_reads", "_drain_replies",
                  "_drain_disposals", "_drain_unreads"):
            async def nothing(_mb):
                return None
            monkeypatch.setattr(S, n, nothing)
        task = asyncio.create_task(S._serve_demands(object()))
        await asyncio.sleep(0.1)
        assert served == [], "nothing pending, nothing served"
        bus.emit_sync(ingest.TOPIC_SEND, {"platform": "email", "n": 1})
        bus.emit_sync(ingest.TOPIC_SEND, {"platform": "email", "n": 2})
        await asyncio.sleep(0.1)
        task.cancel()
        send.close(), hist.close()
    asyncio.run(run())
    assert served == [1, 2], "served at once, in order, nothing lost"


def test_a_failed_wait_does_not_end_the_listener(monkeypatch):
    from connectors.email import service as S
    from connectors.messaging import ingest
    calls = []

    async def wait_any(_inboxes):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        raise asyncio.CancelledError          # the stop: the one thing that ends it

    async def nap(_s):
        return None
    monkeypatch.setattr(ingest, "wait_any", wait_any)
    monkeypatch.setattr(S.asyncio, "sleep", nap)
    for n in ("_drain_sends", "_drain_history", "_drain_fetch", "_drain_mailbox", "_drain_reads", "_drain_replies",
              "_drain_disposals", "_drain_unreads"):
        async def nothing(_mb):
            return None
        monkeypatch.setattr(S, n, nothing)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(S._serve_demands(object()))
    assert len(calls) == 2, "the failure was logged and the listener waited again"
