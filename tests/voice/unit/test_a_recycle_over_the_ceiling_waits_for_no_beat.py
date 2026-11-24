"""A voice process over its memory ceiling is recycled at the session's END, not at a heartbeat that never sees one
(node 3.251).

`check_ceiling` never cuts a live session: over the ceiling with a session live it says so once and waits. It read
«between sessions» only at the heartbeat (every 60 s), so a page that reconnects in seconds — or a host that freezes
with the session open and wakes into the next one — never left a beat without a session, and the recycle waited
forever. Now the two breaks that ARE the session's end take it at once:
  (a) the body closes its last voice room → the ceiling is checked right then, on a fresh reading of the process;
  (b) the host resumes with a recycle pending → the resume is already that break: the process is recycled
      (`voice_rooms._cure`), not only its room closed.

And a voice with an owner (the lock's beat within its TTL) is a conversation even between two rooms: it waits too (c).

Disarms (seen red): `remote_session._closed` without `voice_recycle.session_ended()` → (a); `after_resume` without
the `pending()` branch → (b); `check_ceiling` without the owner → (c).
"""
from __future__ import annotations

import asyncio
import types

import pytest

from nucleo.pulse import homeostasis, voice_recycle
from nucleo.pulse import voice_rooms as VR
from voice import remote_session


class _Voice:
    """The voice process as the body reads it: an RSS over the ceiling, a status poll that may be stale."""

    def __init__(self, *, live: bool, fresh_live: bool = False):
        self.status = {"live": live, "room": "zaelar-2" if live else "", "listener": False}
        self.fresh_live = fresh_live
        self.client = types.SimpleNamespace(post=self._post)
        self.posts = []

    async def _post(self, path, payload=None, timeout_s=3.0):
        self.posts.append(path)
        self.status = {**self.status, "live": False}
        return {"ok": True}

    async def _read_status(self):
        self.status = {**self.status, "live": self.fresh_live}

    def live(self):
        return bool(self.status.get("live"))

    def rss_mb(self):
        return 900.0


@pytest.fixture
def ceiling(monkeypatch):
    from voice import observer
    events, recycled = [], []
    monkeypatch.setattr(observer, "emit", lambda kind, label, text="", **kw: events.append(label))
    monkeypatch.setattr(VR, "policy", lambda: {"room_close_wait_s": 0.2, "room_owed_s": 30.0,
                                               "rooms_unserved_cure": 2.0, "room_cure_cooldown_s": 120.0})

    async def recycle(app):
        recycled.append(app)
        return True
    monkeypatch.setattr(homeostasis, "recycle_voice", recycle)
    saved_app = voice_recycle.app()
    VR._reset_for_tests()
    voice_recycle._state.pop("over_said", None)
    yield types.SimpleNamespace(events=events, recycled=recycled, recycle=recycle)
    voice_recycle._state.pop("over_said", None)
    voice_recycle.use_app(saved_app)
    VR._reset_for_tests()


def _over_in_session(voice) -> object:
    """The heartbeat's reading: over the ceiling with a session live — it waits, and says so once."""
    app = types.SimpleNamespace(state=types.SimpleNamespace(lk_server=voice))
    assert asyncio.run(voice_recycle.check_ceiling(app, homeostasis.recycle_voice)) == "in_session"
    assert voice_recycle.pending()
    return app


def test_a_pending_recycle_is_taken_on_the_resume(ceiling, monkeypatch):
    voice = _Voice(live=True)
    app = _over_in_session(voice)
    monkeypatch.setattr(VR, "_voice", lambda: voice)
    VR.note_resumed(1000.0)

    async def go():
        VR.tick(app, ceiling.recycle, 1000.0)
        await VR._state["busy"]
    asyncio.run(go())
    assert ceiling.recycled == [app], "the resume is the session's end: the recycle that waited for it must run"
    assert "voice_room_cure" in ceiling.events


def test_no_pending_recycle_a_resume_only_closes_the_room(ceiling, monkeypatch):
    voice = _Voice(live=True)
    monkeypatch.setattr(VR, "_voice", lambda: voice)
    VR.note_resumed(1000.0)

    async def go():
        VR.tick(object(), ceiling.recycle, 1000.0)
        await VR._state["busy"]
    asyncio.run(go())
    assert voice.posts == ["/voice/close"] and ceiling.recycled == []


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


@pytest.fixture
def body(monkeypatch):
    from nucleo.conversation_host import controls, entry, owed
    from voice import screens
    from voice.engine.speech import live_tts
    remote_session.reset_for_tests()
    screens._reset_for_tests()
    monkeypatch.setattr(live_tts, "attach", lambda *a, **k: None)
    monkeypatch.setattr(controls, "retire_if_off", lambda *a, **k: None)
    monkeypatch.setattr(entry, "device", lambda endpoint, **st: None)
    remote_session.use_client(_Client())
    yield
    owed.set_voice_live(False)
    remote_session.reset_for_tests()
    screens._reset_for_tests()


@pytest.mark.parametrize("pending", [True, False])
def test_the_last_room_closing_takes_a_pending_recycle_without_the_heartbeat(ceiling, body, pending):
    voice = _Voice(live=True, fresh_live=False)      # its poll still says live; a fresh reading says it ended
    app = _over_in_session(voice) if pending else types.SimpleNamespace(state=types.SimpleNamespace(lk_server=voice))
    voice_recycle.use_app(app)

    async def go():
        remote_session.handle_batch([{"k": "session", "what": "started", "room": "zaelar-2", "conv": True}])
        remote_session.handle_batch([{"k": "session", "what": "closed", "room": "zaelar-2"}])
        for _ in range(20):
            await asyncio.sleep(0.01)
    asyncio.run(go())
    if pending:
        assert ceiling.recycled == [app], "the session ended and the recycle still waits for the next heartbeat"
        assert not voice_recycle.pending()
    else:
        assert ceiling.recycled == [], "nothing pending: a session's end recycles nothing"


def test_a_voice_with_an_owner_is_not_recycled_between_two_rooms(ceiling):
    """No live session for a moment (a phone between two rooms), but the voice lock still has its owner: a conversation."""
    from voice import screens
    screens._reset_for_tests()
    voice = _Voice(live=False)
    app = types.SimpleNamespace(state=types.SimpleNamespace(lk_server=voice))
    try:
        screens.holder_beat("phone-1")
        assert asyncio.run(voice_recycle.check_ceiling(app, homeostasis.recycle_voice)) == "in_session"
        assert ceiling.recycled == [], "the voice was recycled under its owner"
        screens.holder_released()                         # the owner's beat lapsed (or it let the voice go)
        assert asyncio.run(voice_recycle.check_ceiling(app, homeostasis.recycle_voice)) == "recycled"
        assert ceiling.recycled == [app]
    finally:
        screens._reset_for_tests()
