"""The client's recovery ladder: one reconnection policy, the agent leaving is an empty room, no restart for a mic (node 3.252).

voz a tope V3 (2026-11-24). Session 25e4c7d0: the engine closed the rooms and the phone, still `Connected`, never saw
the agent go — deaf until the lock expired. On the desktop a dropped room never came back (`autoReconnect` retried
only `if (started)`, right after the stop that cleared it); on the phone the ⏻ effect read `started` and relaunched
every drop at once. Now his intention (`_want`) is not the session's state, one policy with backoff brings a fallen
room back on both shells, an agent leaving a connected room takes the empty-room way out, and a revived mic that does
not flow never restarts a connected room. The `.mjs` beside this file drives the real modules; one section per case.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_suffix(".mjs")


def _run(section):
    r = subprocess.run(["node", str(SCRIPT), section], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_a_dropped_room_is_asked_for_again_once_per_backoff_step():
    _run("reconnect")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_an_agent_that_leaves_a_connected_room_is_an_empty_room():
    _run("agent_left")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_a_revive_never_restarts_a_connected_room():
    _run("mic")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_a_transient_refusal_gets_the_real_mic_in_the_same_room():
    _run("silent")


# ── the REAL `session-lk.js` in Chromium, LiveKit replaced by a room the test drives (Advisor's review, 2026-11-24) ────
# The text checks above cannot see a race. Here the module runs: a dropped room with his intention standing is asked
# for ONCE after the backoff; an agent leaving a connected room takes the empty-room way out; and a tab that fell
# asleep while that way out was armed does not wake the host.

FAKE_LIVEKIT = """
export const RoomEvent = { Disconnected: 'disconnected', ParticipantConnected: 'participantConnected',
  ParticipantDisconnected: 'participantDisconnected', TrackSubscribed: 'trackSubscribed',
  ConnectionStateChanged: 'connectionStateChanged', AudioPlaybackStatusChanged: 'audioPlaybackChanged',
  DataReceived: 'dataReceived', TranscriptionReceived: 'transcriptionReceived' };
export const ConnectionState = { Connected: 'connected', Disconnected: 'disconnected', Reconnecting: 'reconnecting',
  Connecting: 'connecting' };
export class LocalAudioTrack {
  constructor(t) { this.mediaStreamTrack = t; this.kind = 'audio'; }
  async mute() {} async unmute() {} async replaceTrack(t) { this.mediaStreamTrack = t; }
  async getRTCStatsReport() { return new Map(); }
}
const AGENT = { identity: 'agent-AJ_1', isAgent: true };
export class Room {
  constructor() {
    this.h = {}; this.state = 'disconnected'; this.remoteParticipants = new Map(); this.canPlaybackAudio = true;
    const pubs = new Map();
    this.localParticipant = { identity: 'me', audioTrackPublications: pubs,
      async publishTrack(t) { pubs.set('mic', { track: t, isMuted: false }); return pubs.get('mic'); },
      async unpublishTrack() { pubs.clear(); }, async setMicrophoneEnabled() {}, publishData() {} };
    (window.__rooms ||= []).push(this);
  }
  on(ev, fn) { (this.h[ev] ||= []).push(fn); return this; }
  emit(ev, ...a) { for (const fn of this.h[ev] || []) fn(...a); }
  async connect(url, token, options) {
    this.options = options;
    this.state = 'connected'; this.remoteParticipants.set(AGENT.identity, AGENT);
    this.emit('connectionStateChanged', 'connected');
  }
  async disconnect() { this.state = 'disconnected'; }
  async startAudio() {}
  drop() { this.state = 'disconnected'; this.emit('connectionStateChanged', 'disconnected'); this.emit('disconnected'); }
  agentLeaves() { this.remoteParticipants.delete(AGENT.identity); this.emit('participantDisconnected', AGENT); }
}
"""

SESSION = """
  localStorage.setItem('hb_mic_muted', '0');
  navigator.mediaDevices.getUserMedia = async () => {
    const c = new AudioContext(); const d = c.createMediaStreamDestination(); c.createOscillator().connect(d); return d.stream;
  };
  window.__session = await import('/frontend/app/services/session-lk.js?v=3');
  window.__presence = await import('/frontend/app/services/presence.js?v=1');
  const a = document.createElement('audio'); document.body.append(a); window.__session.attachBotAudio(a);
  window.__session.start();
"""


def _routes():
    def lk(r):
        r.fulfill(status=200, content_type="application/javascript", body=FAKE_LIVEKIT)

    def token(r):
        r.fulfill(status=200, content_type="application/json", body='{"token": "t", "url": "ws://fake"}')
    return [("**/frontend/vendor/livekit-client.esm.js", lk), ("**/api/token", token)]


def _rooms(pg):
    return pg.evaluate("() => (window.__rooms || []).length")


def _up(pg, n):
    pg.wait_for_function(f"() => (window.__rooms || []).length === {n} && window.__rooms[{n - 1}].state === 'connected'"
                         " && window.__session.isActive()", timeout=10000)


def test_the_real_session_comes_back_once_and_a_sleeping_tab_does_not_wake_the_host():
    from tests.browser.unit.mobile.phone_page import open_phone
    with open_phone(SESSION, routes=_routes()) as pg:
        _up(pg, 1)
        # a room that fell while he wants the voice: ONE new room, after the backoff's first step — never at once
        pg.evaluate("() => window.__rooms[0].drop()")
        pg.wait_for_timeout(400)
        assert _rooms(pg) == 1, "a dropped room is not asked for again at once"
        _up(pg, 2)
        pg.wait_for_timeout(2500)
        assert _rooms(pg) == 2, "one drop, one new room"
        # the agent leaves a room that stays connected: the empty-room way out, a new room
        pg.evaluate("() => window.__rooms[1].agentLeaves()")
        _up(pg, 3)
        # the agent leaves again, and the tab falls asleep before the armed start fires: the host is not woken
        pg.evaluate("() => { window.__rooms[2].agentLeaves(); window.__presence.sleep('engine'); }")
        pg.wait_for_timeout(2500)
        assert _rooms(pg) == 3, "a start armed before the tab slept must not open a room (it would wake the host)"
        assert not pg._errors, pg._errors


def test_muting_on_ios_closes_the_room_until_the_next_explicit_open():
    from tests.browser.unit.mobile.phone_page import open_phone
    ios = "Object.defineProperty(navigator, 'platform', {value:'MacIntel'}); Object.defineProperty(navigator, 'maxTouchPoints', {value:5});"
    with open_phone(ios + SESSION, routes=_routes()) as pg:
        _up(pg, 1)
        for n in (1, 2):
            pg.evaluate("""async () => {
                const mic = await import('/frontend/app/services/mic.js?v=1');
                window.beforeMute = window.__rooms.at(-1).localParticipant.audioTrackPublications.get('mic').track.mediaStreamTrack;
                window.__session.setTapParked(true);
                mic.setMuted(true, 'voice');
                document.dispatchEvent(new Event('visibilitychange'));
                await window.__session.start();
            }""")
            pg.wait_for_function("() => window.__rooms.at(-1).state === 'disconnected'", timeout=2500)
            assert pg.evaluate("() => window.beforeMute.readyState") == "ended"
            assert _rooms(pg) == n
            pg.evaluate("() => window.__session.openMicHere('dock')")
            _up(pg, n + 1)


def test_typing_while_muted_on_ios_needs_no_audio_tracks():
    from tests.browser.unit.mobile.phone_page import open_phone
    calls = []

    def chat(route):
        calls.append(route.request.post_data_json["cid"])
        route.fulfill(json={"ok": len(calls) > 1, "reason": "no_session"})

    setup = SESSION.replace("localStorage.setItem('hb_mic_muted', '0');",
                            "(await import('/frontend/app/services/mic.js?v=1')).setMuted(true, 'dock');").replace(
        "const c = new AudioContext()", "window.captures++; const c = new AudioContext()")
    with open_phone("window.captures = 0; Object.defineProperty(navigator, 'userAgent', {value:'iPhone'});" + setup,
                    routes=[*_routes(), ("**/api/chat", chat)]) as pg:
        assert _rooms(pg) == 0
        pg.evaluate("() => window.__session.sendText('hello', 'typed-1')")
        _up(pg, 1)
        assert pg.evaluate("() => window.__rooms[0].options.autoSubscribe") is False
        assert pg.evaluate("() => window.__rooms[0].localParticipant.audioTrackPublications.size") == 0
        assert pg.evaluate("() => window.captures") == 0
        pg.evaluate("() => window.__rooms[0].emit('dataReceived', new TextEncoder().encode(JSON.stringify({type:'ready'})), null, null, 'vl2')")
        pg.wait_for_function("() => !window.__session.micConnecting()", timeout=3000)
        pg.wait_for_timeout(1700)
        assert calls == ["typed-1", "typed-1"]
        pg.evaluate("() => window.__session.openMicHere('dock')")
        _up(pg, 2)
        assert pg.evaluate("() => window.captures") == 1
