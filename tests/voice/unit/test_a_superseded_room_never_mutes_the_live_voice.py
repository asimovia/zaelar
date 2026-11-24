"""A room a newer one replaced takes back only what is its own: the live voice stays live (node 3.249).

A screen may open a new voice room before the old one is closed (the voice moving, or a client restarting its audio):
the old room's close arrives seconds after the new one started. The voice the conversation speaks through is ONE
shared holder (`voice_session._voice`), so an old room's close that reached it muted the new room until its end —
every reply after it went out as text only (`voice_unavailable`). Likewise the ear's spans and the voice's health are
the live room's: a superseded room dying on an error is not the voice dying, and must not recycle it.

Disarm (seen red): `current = True` in `remote_session._closed` → the holder goes `voice_live=False` and a superseded
error-close records the voice dead and asks for a recycle.
"""
from __future__ import annotations

import asyncio

import pytest

from voice import remote_session


class _FakeClient:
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
def seen(monkeypatch):
    from nucleo.conversation_host import controls, entry, owed
    from nucleo.pulse import homeostasis
    from voice import health_state, screens
    from voice.engine.speech import live_tts, relay_bound
    remote_session.reset_for_tests()
    screens._reset_for_tests()
    got = dict(device=[], recycle=[], dead=[], ear_reset=0)
    monkeypatch.setattr(live_tts, "attach", lambda *a, **k: None)
    monkeypatch.setattr(controls, "retire_if_off", lambda *a, **k: None)
    monkeypatch.setattr(entry, "device", lambda endpoint, **st: got["device"].append((endpoint, st["voice_live"])))
    monkeypatch.setattr(homeostasis, "request_recycle", lambda why: got["recycle"].append(why))
    monkeypatch.setattr(health_state, "record", lambda *a, **k: got["dead"].append(a))
    monkeypatch.setattr(relay_bound, "ear_reset", lambda: got.__setitem__("ear_reset", got["ear_reset"] + 1))
    remote_session.use_client(_FakeClient())
    yield got
    owed.set_voice_live(False)
    remote_session.reset_for_tests()
    screens._reset_for_tests()


def _session(what: str, room: str, **kw) -> None:
    remote_session.handle_batch([{"k": "session", "what": what, "room": room, "conv": True, **kw}])


def test_the_old_room_closing_after_the_new_one_started_leaves_the_voice_live(seen):
    from nucleo.conversation_host import owed

    async def _run():
        _session("started", "zaelar-5")
        _session("started", "zaelar-6")             # the screen opened a new room without closing the old one
        _session("closed", "zaelar-5")              # …and the old one closes 30 s later
        return owed._voice["live"], list(seen["device"])
    live, devices = asyncio.run(_run())
    assert live, "the owed lines lost the voice when a superseded room closed"
    assert devices[-1] == ("holder", True), f"the holder was muted by a room that was no longer its own: {devices}"
    assert seen["ear_reset"] == 0, "the live room's ear spans were wiped by a superseded room's close"
    assert remote_session.live() and remote_session._M["room"] == "zaelar-6"

    asyncio.run(_close("zaelar-6"))
    assert seen["device"][-1] == ("holder", False) and not owed._voice["live"], "the current room's close mutes it"
    assert seen["ear_reset"] == 1


async def _close(room: str, **kw) -> None:
    _session("closed", room, **kw)


def test_a_superseded_room_dying_on_an_error_does_not_recycle_the_live_voice(seen):
    async def _run():
        _session("started", "zaelar-5")
        _session("started", "zaelar-6")
        _session("closed", "zaelar-5", error="ConnectionError: room gone")
    asyncio.run(_run())
    assert seen["recycle"] == [] and seen["dead"] == [], "the live room was recycled for an old room's death"

    asyncio.run(_close("zaelar-6", error="ConnectionError: room gone"))
    assert len(seen["recycle"]) == 1 and seen["dead"], "the current room dying on an error is still the voice's death"
