"""The video player's state is what the PLAYER reports, never a flag the store kept (V2-884 1a, YouTube).

Measured (cloud sessions 2026-10-30 phone, 2026-11-11 desktop): `load` → the player reported `muted=true` 2-3 s later
(the autoplay start) → «el vídeo está sonando en silencio…» said within 30 ms → `muted=false` 0.5-1.3 s later → the
sentence said AGAIN over a video that was sounding; and once a stored `audio_blocked` outlived its condition for five
minutes. Now: YouTube declares its state (order · report · facts); `audio_blocked` is a FACT derived on every read from
what was ordered and what the player reports; its tell is armed when it turns on and withdrawn when it turns off
(a muted start that sounds within `SETTLE_S` is never said); the brain reads ONE state line (the digest says what is
loaded, never whether it plays); the player's ops answer `audio_blocked` from the fact; `player_audio` stores no flag.
Two desktops (`desktop:aaa`, `desktop:bbb`) and two tabs of one: the one-screen player is reported where it lives.
Disarmed (each named in the test) → red.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from voice import screens
from widgets import late_report, state, state_decl, state_render, store
from widgets.youtube import data as yt
from widgets.youtube import sound
from tests.on_screen import show, unconfirmed

A, B = "desktop:aaa", "desktop:bbb"
VID = "dQw4w9WgXcQ"


@pytest.fixture
def player(monkeypatch, tmp_path):
    from server import canvas_api
    from i18n import langs
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(langs, "current_code", lambda: "es")
    state._reset_for_tests()
    screens._reset_for_tests()
    import widgets.state_api  # noqa: F401 — the move listener
    for d in (A, B):
        screens.attach(d)
    show({A: ["youtube"], B: ["youtube"]})
    screens.note_playing("youtube", A)
    db = yt._load()
    db.update(videoId=VID, title="Never Gonna", channel="Rick", paused=False, muted=False)
    store.save("youtube", db)
    state.note_save("youtube", db)
    for _seam in ("_last_agent_order", "_order_row", "_settling", "_falsified", "_contrary"):   # every map it writes
        monkeypatch.setattr(late_report, _seam, {})
    yield
    state._reset_for_tests()
    screens._reset_for_tests()


def _report(n, patch, *, dev=A, mount="m1", full=False, ack=True):
    body = {"dev": dev, "mount": mount, "n": n, "full": full or n == 1, "patch": patch}
    if ack:
        body["ack"] = state.stamp("youtube")
    return state.report("youtube", body)


async def _route(n, patch, **k):
    from widgets import state_api
    body = {"dev": k.get("dev", A), "mount": k.get("mount", "m1"), "n": n, "full": n == 1, "patch": patch,
            "ack": state.stamp("youtube")}
    r = await state_api.widget_state("youtube", body)
    return r.status_code, json.loads(r.body)


def test_youtube_declares_its_state_and_derives_its_facts(player):
    assert state_decl.problem(json.load(open(yt.__file__.replace("data.py", "manifest.json")))) is None
    assert sound.facts({"muted": False}, {"playing": True, "muted": True}) == {"audio_blocked": True, "sound_on": False,
                                                                              "playing": False}
    assert sound.facts({"muted": True}, {"playing": True, "muted": True})["audio_blocked"] is False, \
        "his own mute read as blocked"
    assert sound.facts({"muted": False}, {"playing": True})["audio_blocked"] is False, "an unknown sound read as blocked"


def test_the_brain_reads_the_report_and_the_digest_no_state(player):
    assert unconfirmed(state_render.clause("youtube"))
    _report(1, {"playing": True, "playing_id": VID, "muted": True, "volume": 80, "screen": "player",
                "title": "Never Gonna"})
    assert state_render.clause("youtube") == ('youtube@computer(front): playing (stop: pause), playing_id=dQw4w9WgXcQ, muted, volume=80, '
                                              'screen=player, title="Never Gonna" · facts: audio_blocked')
    _report(9, {"playing": False})
    assert state_render.clause("youtube").startswith("youtube@computer(front): !playing,"), "a paused player read by omission"
    _report(10, {"playing": True})
    digest = yt.prompt_digest()
    assert "EN EL REPRODUCTOR: «Never Gonna»" in digest
    assert not any(w in digest for w in ("reproduciéndose", "en pausa", "SONIDO", "silenciado")), digest
    assert yt.apply_action("captions_on", {})["audio_blocked"] is True, "an op answered «blocked» from a stored flag"
    db = yt._load(); db["muted"] = True; store.save("youtube", db)                       # his mute, then…
    _report(11, {"muted": True})
    assert yt.apply_action("unmute", {})["audio_blocked"] == "unconfirmed", \
        "«unmute» answered `audio_blocked: false` while the player had not confirmed it (read as «it sounds»)"
    _report(12, {"muted": True})                                                         # the player acks: still silent
    assert yt.apply_action("captions_off", {})["audio_blocked"] is True
    _report(13, {"muted": False})
    assert yt.apply_action("captions_on", {})["audio_blocked"] is False


def test_an_acts_answer_says_what_the_player_says_never_the_order(player):
    """INI-042 #53 (phone, 2026-11-24): the answer carried the ORDER (`paused: false`, `muted: false`) and «ya está
    sonando» was said over a player at 0 that never started. The answer carries the player's word, None unconfirmed."""
    _report(1, {"playing": False, "playing_id": VID, "muted": True, "volume": 80})   # ordered to play: it did not
    r = yt.apply_action("captions_on", {})
    assert (r["playing"], r["muted"], r["volume"]) == (False, True, 80), r
    assert "paused" not in r, "the order is not the player's word"
    r = yt.apply_action("play", {})
    assert r["playing"] == "unconfirmed", "an order the player has not acked was answered as its word"
    _report(2, {"playing": True})
    assert yt.apply_action("captions_off", {})["playing"] is True


def test_no_report_is_stored_as_a_flag(player):
    _report(1, {"playing": True, "playing_id": VID, "muted": True})
    assert "audio_blocked" not in yt._load(), "a silence was stored as a flag"


@pytest.fixture
def told(monkeypatch):
    said: list = []

    async def _notify(title, text, **kw):
        said.append(text)
        return True
    from nucleo.pulse import notices
    monkeypatch.setattr(notices, "notify", _notify)
    monkeypatch.setattr(late_report, "SETTLE_S", 0.05)
    return said


def test_a_muted_start_that_sounds_is_never_said_and_a_blocked_one_is_said_once(player, told):
    async def run(sounds: bool):
        late_report.note_agent_order("youtube")
        code, out = await _route(1, {"playing": True, "playing_id": VID, "muted": True})
        assert code == 200 and out["facts"] == ["audio_blocked"] and "_on" not in out
        if sounds:
            await _route(2, {"muted": False})
        await asyncio.sleep(0.15)
    asyncio.run(run(True))
    assert told == [], "the muted autoplay start was said over a video that sounded"
    state._reset_for_tests()
    asyncio.run(run(False))
    assert len(told) == 1 and "silencio" in told[0]


def test_a_tell_queued_past_its_window_is_reread_against_the_report_before_it_is_said(player, monkeypatch):
    """INI-042 H4: «no se oye» was said 8 s after the player had reported sound — the tell had left its settling window
    and waited in the mouth's queue. It carries what it asserts (the card's report since it was armed), and the mouth's
    re-read (`circuit.still_owed_by`, read by `notice_ask.no_longer_so` right before it is said) finds the contrary.
    Disarm: no assertion for a tell with no end state, or `retract` not noting the contrary → still owed (red)."""
    from nucleo import circuit
    from nucleo.pulse import notices
    handed: list = []

    async def _notify(title, text, **kw):
        handed.append((kw.get("detail") or {}).get("asserts"))
        return True
    monkeypatch.setattr(notices, "notify", _notify)
    monkeypatch.setattr(late_report, "SETTLE_S", 0.01)

    async def run():
        late_report.note_agent_order("youtube")
        await _route(1, {"playing": True, "playing_id": VID, "muted": True})
        await asyncio.sleep(0.1)                      # past the window: handed to the mouth, queued
        assert handed and handed[0] and circuit.still_owed_by(handed[0]), "the queued tell asserts nothing to re-read"
        await _route(2, {"muted": False})             # the player sounds while the line waits in the queue
    asyncio.run(run())
    assert not circuit.still_owed_by(handed[0]), "a tell the card contradicted would still be said"


def test_two_desktops_and_two_tabs_report_where_the_player_lives(player):
    assert _report(1, {"playing": True}, dev=B)[0] == 409, "the desktop without the player reported it"
    assert _report(1, {"playing": True})[0] == 200
    assert _report(1, {"playing": False}, mount="tab2", full=True)[0] == 200, "a second tab's full snapshot"
    assert _report(5, {"playing": True}, mount="m1")[0] == 409, "the replaced tab took the player back"
    screens.note_playing("youtube", B)
    assert state.snapshots("youtube") == [] and unconfirmed(state_render.clause("youtube"))
    assert _report(1, {"playing": True}, dev=B)[0] == 200
    assert state_render.clause("youtube").startswith("youtube@computer(front): playing")


def test_a_native_start_refusal_is_distinct_from_muted_playback(player):
    _report(1, {"playing": False, "start_blocked": True, "muted": True})
    line = state_render.clause("youtube")
    assert "start_blocked" in line and "!playing" in line and "audio_blocked" not in line
    _report(2, {"playing": True, "start_blocked": False, "muted": False})
    assert state_render.read("youtube")["surfaces"][0]["fields"]["start_blocked"] is False


@pytest.mark.parametrize("name", ["results", "search", "resultados", "inicio"])
def test_tab_and_its_receipt_share_the_declared_name(player, name):
    from nucleo.circuit import spec, verify
    screens.begin_turn(A)
    payload = {"tab": name}
    goal = spec.render("youtube", "show_tab", payload)
    _report(1, {"screen": "player"})
    assert verify.check(goal) is not True
    assert yt.apply_action("show_tab", payload)["tab"] == "inicio"
    _report(2, {"screen": "inicio"})
    assert verify.check(goal) is True, goal
