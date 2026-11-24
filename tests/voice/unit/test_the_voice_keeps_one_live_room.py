"""The voice process keeps ONE live room: a session that starts shuts the live one down (node 3.250).

A page that reloads cannot close the room it held, so rooms pile up in the voice process (each with its ear, its
mouth and its memory) unless the process itself keeps one: a session starting for room B while room A is live shuts A
down on A's own loop (a job is a thread with its loop), and A's close reaches the body marked `superseded`. A job a
newer one replaced IN THE SAME ROOM is told apart by its job id, so its late close never closes the room's new handles.

Disarms (seen red): `take` without the shutdown → the first entry is never shut down; `_of` without the job check →
the old job's close in the same room mutes the new session.
"""
from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace

import pytest

from voice import remote_session
from voice.engine.pipeline import child_session


class _Ctx:
    def __init__(self, room: str, job: str):
        self.room = SimpleNamespace(name=room)
        self.job = SimpleNamespace(id=job)
        self.shut: list = []

    def shutdown(self, reason: str = "user requested") -> None:
        self.shut.append((reason, threading.current_thread().name))


@pytest.fixture(autouse=True)
def _live(monkeypatch):
    from voice import observer
    saved = dict(child_session.LIVE)
    monkeypatch.setattr(observer, "emit", lambda *a, **k: None)
    child_session.LIVE.update(session=None, ctx=None, loop=None, room="", sessions=0)
    yield
    child_session.LIVE.clear()
    child_session.LIVE.update(saved)


def test_two_entries_in_a_row_shut_the_first_down_on_its_own_loop():
    old_loop = asyncio.new_event_loop()
    t = threading.Thread(target=old_loop.run_forever, name="job-A", daemon=True)
    t.start()
    try:
        a, b = _Ctx("zaelar-5", "AJ_a"), _Ctx("zaelar-6", "AJ_b")
        sa, sb = SimpleNamespace(), SimpleNamespace()
        child_session.take(a, sa, old_loop)
        assert a.shut == [], "the first room has nothing to replace"
        child_session.take(b, sb, asyncio.new_event_loop())
        asyncio.run_coroutine_threadsafe(asyncio.sleep(0), old_loop).result(2)
        assert a.shut == [("superseded", "job-A")], f"the live room was not shut down on its own loop: {a.shut}"
        assert b.shut == [] and getattr(sa, "_zaelar_superseded", False), "its close must say it was superseded"
        assert child_session.LIVE["ctx"] is b and child_session.LIVE["session"] is sb
        assert child_session.LIVE["room"] == "zaelar-6" and child_session.LIVE["sessions"] == 2
        child_session.take(b, sb, child_session.LIVE["loop"])
        assert b.shut == [], "a session never shuts itself down"
    finally:
        old_loop.call_soon_threadsafe(old_loop.stop)
        t.join(2)


class _Client:
    base = "http://127.0.0.1:1"

    def bind(self, loop):
        pass

    def env_diff(self):
        return {}

    def post_soon(self, path, payload=None):
        pass

    async def post(self, path, payload=None, timeout_s=3.0):
        return {"ok": True}


def test_an_old_job_closing_late_in_the_same_room_leaves_the_new_one_live(monkeypatch):
    from nucleo.conversation_host import controls, entry, owed
    from voice import screens
    from voice.engine.speech import live_tts
    remote_session.reset_for_tests()
    screens._reset_for_tests()
    devices = []
    monkeypatch.setattr(live_tts, "attach", lambda *a, **k: None)
    monkeypatch.setattr(controls, "retire_if_off", lambda *a, **k: None)
    monkeypatch.setattr(entry, "device", lambda endpoint, **st: devices.append(st["voice_live"]))
    remote_session.use_client(_Client())

    def _session(what, job, **kw):
        remote_session.handle_batch([{"k": "session", "what": what, "room": "zaelar-7", "job": job, "conv": True,
                                      **kw}])

    async def _run():
        _session("started", "AJ_a")
        _session("started", "AJ_b")                       # the same room dispatched again
        _session("closed", "AJ_a", cause="superseded")    # …and the old job's close lands after
        return owed._voice["live"], remote_session.live()
    try:
        live, session = asyncio.run(_run())
        assert live and devices[-1] is True, f"the old job's close muted the room's new session: {devices}"
        assert session, "the old job's close took the room's new handles"
        asyncio.run(_close(_session))
        assert devices[-1] is False and not remote_session.live(), "the new job's own close still ends it"
    finally:
        owed.set_voice_live(False)
        remote_session.reset_for_tests()
        screens._reset_for_tests()


async def _close(session) -> None:
    session("closed", "AJ_b")


class _Link:
    def __init__(self):
        self.sent = []

    def send(self, ev):
        self.sent.append(ev)


def test_a_job_replaced_while_starting_is_never_announced_and_its_close_leaves_the_new_one_live(monkeypatch):
    """B took the voice while A's session was still starting: A's late «started» would make the body take A for the
    live room, and A's close would then empty the voice with B alive — mute for the whole session."""
    from nucleo.conversation_host import controls, entry, owed
    from voice import screens
    from voice.engine.speech import live_tts
    a, b, link = _Ctx("zaelar-8", "AJ_a"), _Ctx("zaelar-9", "AJ_b"), _Link()
    child_session.take(a, SimpleNamespace(), None)
    child_session.take(b, SimpleNamespace(), None)
    assert child_session.announce(b, link, {"conv": True}) is True
    assert child_session.announce(a, link, {"conv": True}) is False, "a replaced job announced its late start"
    remote_session.reset_for_tests()
    screens._reset_for_tests()
    devices = []
    monkeypatch.setattr(live_tts, "attach", lambda *x, **k: None)
    monkeypatch.setattr(controls, "retire_if_off", lambda *x, **k: None)
    monkeypatch.setattr(entry, "device", lambda endpoint, **st: devices.append(st["voice_live"]))
    remote_session.use_client(_Client())
    closed_a = {"k": "session", "what": "closed", "room": "zaelar-8", "job": "AJ_a", "cause": "superseded"}

    async def _run():
        remote_session.handle_batch(link.sent + [closed_a])
        return owed._voice["live"], remote_session._M["room"]
    try:
        live, room = asyncio.run(_run())
        assert live and devices[-1] is True and room == "zaelar-9", f"B was muted by A's late start: {devices}"
    finally:
        owed.set_voice_live(False)
        remote_session.reset_for_tests()
        screens._reset_for_tests()


def test_a_shutdown_that_fails_never_fails_the_new_session():
    class _Dying(_Ctx):
        def shutdown(self, reason="user requested"):
            raise RuntimeError("job already gone")
    a, b = _Dying("zaelar-1", "AJ_1"), _Ctx("zaelar-2", "AJ_2")
    child_session.take(a, SimpleNamespace(), None)
    child_session.take(b, SimpleNamespace(), None)
    assert child_session.LIVE["ctx"] is b
