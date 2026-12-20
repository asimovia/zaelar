"""Only a reconnect may keep the microphone warm (node 4.272)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SRC = (Path(__file__).resolve().parents[4] / "frontend/app/services/session-lk.js").read_text()


def _fn(name: str) -> str:
    m = re.search(rf"(?:export )?(?:async )?function {name}\(.*?\n}}\n", SRC, re.S)
    assert m, f"{name} not found"
    return m.group(0)


def test_start_takes_the_warm_stream_before_asking_the_browser():
    start = _fn("start")
    take, ask = start.find("_takeWarm("), start.find("getUserMedia(")
    assert 0 <= take < ask, "start() must try the parked stream before a new getUserMedia"
    # The browser is asked only when nothing warm was taken back (a refusal there falls back to chat-only, 4.437).
    assert re.search(r"let captured = textOnly .*? : mic\.muted\(\) \? micDenial\.placeholder\(\) : warm;\s*if \(!captured\) \{\s*try \{ captured = await navigator\.mediaDevices\.getUserMedia", start)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("scenario", ["stop", "warm_only", "reconnect", "replacement", "stop_during_reconnect"])
def test_audio_ownership_during_disconnect(scenario):
    functions = "\n".join(_fn(name) for name in ("_releaseWarm", "_parkMic", "_takeWarm", "_down", "stop", "_resumeVoice"))
    warm_ms = re.search(r"const _WARM_MS = \d+;", SRC).group(0)
    script = """
import assert from "node:assert/strict";
let scheduled = true, resumes = 0;
const _rec = {cancel() { scheduled = false; }, now() { resumes++; }};
const noop = () => {}, mic = {useTransport: noop}, wake = {stop: noop};
const _setParkedSig = noop, _setNotReady = noop, _setConnectingSig = noop;
const _stopHeartbeat = noop, _stopSpeakerShadow = noop, health = {clearSession: noop};
const store = {setStarted: noop, setStarting: noop, setBotSpeaking: noop, setConnState: noop, setLatency: noop};
let _gen = 1, _want = true, started = true, starting = false, _tapParked, _waitReady, _notReadyShown, _readyTimer;
let _warm, _warmKey, _warmT, streamKey = "mic", resets = 0;
const audio = {reset() { resets++; }};
const output = {srcObject: {}, pause() { this.paused = true; }, removeAttribute: noop, load: noop};
let botAudioEl = output;
function capture() {
  const track = {readyState: "live", stop() { this.readyState = "ended"; }};
  return {track, getTracks: () => [track], getAudioTracks: () => [track]};
}
const original = capture(), calls = [];
let stream = original, release;
let room = {disconnect(flag) { calls.push(flag); return new Promise(resolve => { release = resolve; }); }};
""" + warm_ms + functions + """
const scenario = process.argv[2];
if (scenario === "warm_only") { _parkMic(stream, streamKey); stream = null; }
const pending = ["reconnect", "stop_during_reconnect"].includes(scenario) ? _down() : stop();
try {
  assert.deepEqual(calls, [false]);
  if (scenario === "replacement") {
    const fresh = capture(), nextRoom = {};
    _want = true; stream = fresh; room = nextRoom;
    const before = resets;
    release(); await pending;
    assert.equal(room, nextRoom);
    assert.equal(stream, fresh);
    assert.equal(fresh.track.readyState, "live");
    assert.equal(resets, before);
  } else if (scenario === "stop_during_reconnect") {
    assert.equal(_warm, original);
    assert.equal(original.track.readyState, "live");
    const stopped = stop();
    assert.equal(original.track.readyState, "ended");
    assert.equal(scheduled, false);
    assert.deepEqual(calls, [false]);
    release(); await Promise.all([pending, stopped]);
    _resumeVoice("online");
    assert.equal(resumes, 0);
    assert.equal(stream, null);
    assert.equal(_takeWarm(streamKey), null);
  } else if (scenario === "reconnect") {
    assert.equal(_takeWarm(streamKey), original);
    assert.equal(original.track.readyState, "live");
  } else {
    assert.equal(original.track.readyState, "ended");
    assert.equal(_takeWarm(streamKey), null);
    assert.equal(output.paused, true);
    assert.equal(output.srcObject, null);
    assert.equal(resets, 1);
  }
} finally {
  release?.(); await pending; _releaseWarm();
}
"""
    result = subprocess.run(["node", "--input-type=module", "-", scenario], input=script,
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr


def test_the_warm_window_is_short_and_leaving_the_page_releases_it():
    ms = int(re.search(r"const _WARM_MS = (\d+);", SRC).group(1))
    assert 1000 <= ms <= 10000, "the reconnect window must be short"
    assert re.search(r'addEventListener\("pagehide", _releaseWarm\)', SRC)
    assert "_warmKey === key" in _fn("_takeWarm"), "another device or capture mode must never get the old stream"
