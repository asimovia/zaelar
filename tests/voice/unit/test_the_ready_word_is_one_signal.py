"""The voice raises ONE readiness signal and the ready word sounds at that instant.

Class: «the UI accepts speech before the pipeline can hear and answer, and nothing tells him when it can.»
Measured on the local engine's own sessions: the mic is granted 1-2 s before the agent joins, his VAD is on within
0.2 s of the join, `kickoff` greets nothing, so `ready` went out at once with no check, and no sound marked it.

What is held here, each with its disarm (a node counts once seen red):
* the pool picks at random and never the previous word twice in a row; an empty pool plays nothing;
* every shipped language has a pool, and it is a LangSpec field (the owner of the words), not a constant;
* the word is NOT a turn: `add_to_chat_ctx=False`, and it never touches the history;
* a cached word plays the cached frames, a miss speaks live and asks to be kept;
* the readiness is raised once, by what raised it, and the timeout path is LOGGED (`ready_by`);
* the client keeps the mic closed until `ready`, with a bounded wait.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

from voice.engine.pipeline.first_air import FirstAir
from voice.engine.speech import ready_word

ROOT = Path(__file__).resolve().parents[3]


def test_the_pool_never_repeats_the_previous_word():
    pool = ["a", "b", "c"]
    for last in pool:
        assert all(ready_word.pick(pool, last) != last for _ in range(60))
    assert ready_word.pick(["only"], "only") == "only"        # a pool of one may repeat: nothing else to say
    assert ready_word.pick([], "x") == "" and ready_word.pick(["", " "], "") == ""


def test_the_pool_is_random_not_fixed():
    assert len({ready_word.pick(["a", "b", "c", "d"], "") for _ in range(80)}) > 1


def test_every_shipped_language_owns_a_pool_in_its_pack():
    import json
    from i18n.langspec import LangSpec
    assert "ready_words" in LangSpec.__dataclass_fields__
    for code in ("es", "en"):
        pack = json.loads((ROOT / f"i18n/genesis/{code}/voice.json").read_text(encoding="utf-8"))
        words = pack.get("ready_words")
        assert isinstance(words, list) and len(words) >= 4 and len(set(words)) == len(words), code


class _Session:
    def __init__(self):
        self.said = []

    def say(self, text, **kw):
        self.said.append((text, kw))


def test_the_word_is_never_a_turn_and_a_hit_plays_the_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(ready_word, "cache_dir", lambda: tmp_path)
    ready_word._last["word"] = ""
    s = _Session()
    got = asyncio.run(ready_word.play(s, None, ["Hey"], "p", "v"))
    assert got["source"] == "live" and got["fill"] == "Hey"
    assert s.said[0][1]["add_to_chat_ctx"] is False and s.said[0][1]["allow_interruptions"] is False
    from livekit import rtc
    frame = rtc.AudioFrame(data=b"\0\0" * 240, sample_rate=24000, num_channels=1, samples_per_channel=240)
    import wave
    with wave.open(str(ready_word._path("p", "v", "Hey")), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\0\0" * 240)
    got = asyncio.run(ready_word.play(s, None, ["Hey"], "p", "v"))
    assert got["source"] == "cache" and "audio" in s.said[1][1] and s.said[1][1]["add_to_chat_ctx"] is False
    assert frame.sample_rate == 24000


def test_an_empty_pool_plays_nothing():
    s = _Session()
    assert asyncio.run(ready_word.play(s, None, [], "p", "v"))["source"] == "none" and not s.said


def test_ready_is_raised_once_and_says_what_raised_it():
    raised, logged = [], []
    air = FirstAir(ready=lambda: raised.append(1), emit=lambda *a, **k: logged.append(k.get("extra")))
    air.lift("checks"); air.lift("timeout")
    assert raised == [1] and air.by == "checks" and logged == [{"ready_by": "checks"}]


def test_a_slow_start_is_not_a_failure():
    got, logged = [], []
    air = FirstAir(ready=lambda ok=True: got.append(ok), emit=lambda *a, **k: logged.append(a[1]))

    async def go():
        await air._net(0.01)
    asyncio.run(go())
    assert not air.lifted and got == [], "the net only says it is slow: a failed check is what says not ready"
    assert any("slow start" in m for m in logged)


def test_a_timeout_is_upgraded_when_the_checks_pass_late():
    got = []
    air = FirstAir(ready=lambda ok=True: got.append(ok))
    air.lift("timeout"); air.lift("checks"); air.lift("greeted")
    assert got == [False, True] and air.by == "checks"


def test_the_checks_wait_for_the_tts_handshake_and_are_bounded():
    air = FirstAir(ready=lambda: None)

    async def go():
        fast = asyncio.ensure_future(asyncio.sleep(0))
        slow = asyncio.ensure_future(asyncio.sleep(5))
        ok1 = await air.when_live([fast], 1.0)
        ok2 = await air.when_live([slow], 0.05)
        slow.cancel()
        return ok1, ok2, await air.when_live([], 0.05)
    assert asyncio.run(go()) == (True, False, True)


def test_the_session_raises_ready_then_plays_the_word_from_the_language_pool():
    src = (ROOT / "voice/engine/pipeline/child_session.py").read_text()
    body = src[src.index("async def _ready_and_word"):src.index("async def _conv")]
    assert body.index("_lift_by_mouth(air)") < body.index("ready_word.play("), "the word sounds AFTER the one signal"
    assert "ready_words" in body and "add_to_chat_ctx" not in body
    assert "_ready_and_word(air, session, tts, ctx)" in src


def test_the_client_opens_the_mic_on_ready_only():
    js = (ROOT / "frontend/app/services/session-lk.js").read_text()
    assert re.search(r"const _micHeld = \(\) => _tapParked \|\| _waitReady;", js)
    assert "closed: mic.muted() || _micHeld()" in js, "the track is PUBLISHED closed until ready"
    assert '_micReady("ready")' in js and "m.ok === false" in js
    assert "READY_WAIT_MS" not in js and '_micReady("timeout")' not in js, "no timer opens the mic"
    assert 'setTimeout(() => _micNotReady("silence")' in js and "alert_not_ready" in js, "silence is an error with a retry"
    assert js.index("_holdMicUntilReady();") < js.index("await room.connect(url, token)")


def test_only_a_failed_mouth_says_not_ready_a_slow_one_says_nothing():
    from voice.engine.pipeline import child_session as cs
    from voice.engine.speech import tts as _tts

    async def run(make):
        got = []
        air = FirstAir(ready=lambda ok=True: got.append(ok))
        orig = _tts.pending_prewarm
        _tts.pending_prewarm = lambda: [make()]
        cs.READY_WAIT_S = 0.05
        try:
            up = await cs._lift_by_mouth(air)
        finally:
            _tts.pending_prewarm = orig
        return up, got

    async def failing():
        raise RuntimeError("tts handshake failed")

    async def slow():
        await asyncio.sleep(5)

    async def fine():
        return 1

    async def go():
        return (await run(lambda: asyncio.ensure_future(fine())),
                await run(lambda: asyncio.ensure_future(failing())),
                await run(lambda: asyncio.ensure_future(slow())))
    saved = cs.READY_WAIT_S
    try:
        ok, bad, slow_ = asyncio.run(go())
    finally:
        cs.READY_WAIT_S = saved
    assert ok == (True, [True]) and bad == (False, [False]) and slow_ == (False, []), (ok, bad, slow_)


def test_a_screen_that_joins_after_ready_hears_it_again():
    src = (ROOT / "voice/engine/pipeline/child_session.py").read_text()
    assert 'ctx.room.on("participant_connected"' in src and "air.again()" in src


def test_the_mic_says_connecting_until_ready():
    js = (ROOT / "frontend/app/services/session-lk.js").read_text()
    assert "export function micConnecting()" in js and "_setConnectingSig(true)" in js and "_setConnectingSig(false)" in js


def test_a_veil_lifted_by_timeout_says_the_pipeline_is_not_ready():
    got = []
    air = FirstAir(ready=lambda ok=True: got.append(ok))
    air.lift("timeout"); air.again()
    assert got == [False, False]
    fine = []
    good = FirstAir(ready=lambda ok=True: fine.append(ok))
    good.lift("checks")
    assert fine == [True]


def test_typed_lines_wait_for_ready_and_go_when_it_opens():
    js = (ROOT / "frontend/app/services/session-lk.js").read_text()
    assert "hold: () => _waitReady" in js
    body = js[js.index("function _micReady"):js.index("function _micNotReady")]
    assert "_drainOutbox()" in body


def test_a_screen_can_ask_for_the_barrier_and_the_error_lives_on_the_mic():
    src = (ROOT / "voice/engine/pipeline/child_session.py").read_text()
    assert 'topic == "zaelar-ready"' in src
    js = (ROOT / "frontend/app/services/session-lk.js").read_text()
    assert js.count('_publish("zaelar-ready"') == 2, "on connect and when the agent joins"
    assert "hold: () => _waitReady && !_notReadyShown" in js, "an error is not a hold: lines go out"
    assert "store.hideAlert()" in js[js.index("function _micReady"):js.index("function _micNotReady")], "a late ok clears it"
    assert '_setNotReady = (on, why) => health.setCondition("mic", "not_ready", on, why)' in js, "a mic condition"
    assert "_setNotReady(true, why)" in js and js.count("_setNotReady(false,") == 2, "set on error; a late ok and stop clear it"
    orb = (ROOT / "frontend/app/components/Orb.js").read_text()
    assert "micNotReady" not in orb, "the orb paints one verdict: store.micHealth()"


def test_a_greeting_that_never_sounds_still_raises_ready_by_the_mouth():
    src = (ROOT / "voice/engine/pipeline/child_session.py").read_text()
    body = src[src.index("async def _greet"):src.index("async def _ready_and_word")]
    assert "await greeting" in body and "if not air.lifted" in body and "when_live(" in body
    assert "_lift_by_mouth(air)" in body


def test_the_not_ready_caption_never_erases_a_real_mic_block():
    js = (ROOT / "frontend/app/services/session-lk.js").read_text()
    assert "if (!store.micBlocked().show)" in js and "if (_ownCaption) store.setMicBlocked" in js


def test_a_ready_request_from_a_screen_reaches_the_sessions_first_air():
    """Class: «a screen's ready request reached a name out of scope»: the data handler lives in `_wire`, the FirstAir
    in `entrypoint`; the handler reads it from the session (like `_zaelar_tap`), so the request is answered."""
    from types import SimpleNamespace
    from voice.engine.pipeline import child_session

    class _Reg:                                  # a stand-in for `.on(name)` decorators: keeps each handler
        def __init__(self): self.h = {}
        def on(self, name, cb=None):
            if cb is not None:
                self.h[name] = cb
                return cb
            return lambda f: self.h.setdefault(name, f)

    session, room, sent, calls = _Reg(), _Reg(), [], []
    session._zaelar_air = SimpleNamespace(again=lambda: calls.append("again"))
    ctx = SimpleNamespace(room=room)
    link = SimpleNamespace(send=sent.append)
    child_session._wire(session, ctx, link, SimpleNamespace(), lambda *a, **k: None, None, SimpleNamespace(ready=None))
    packet = SimpleNamespace(topic="zaelar-ready", data=b"{}")
    room.h["data_received"](packet)
    assert calls == ["again"], "a screen that asks for the barrier hears it again"
    session._zaelar_air = None                    # no air yet: the request is dropped quietly, never a NameError
    room.h["data_received"](packet)
    assert calls == ["again"]
