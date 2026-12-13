"""Every route change, cut, app state and repair of the voice's audio is ONE row label, a step of an episode (V2-970).

`frontend/app/services/audio-trace.js` is the client audio trace: a cut opens an episode, `free` marks when something
said the audio is free again, `back` (the capture carrying sound on an open wire) closes it with the gap from `free`.
The phone app keeps its own rows while the page is frozen and the page reads them when it is shown, each with the time
it happened. Rows carry numbers, booleans and short lowercase kinds only — never what a device is called.

The behaviour is driven in the `.mjs` beside this file (name, call with no end, zeros after a route change, a frozen
page, the dedupe, the caps). Each disarm mutates ONE guard in a COPY of `frontend/app` and must turn the `.mjs` red.
The server keeps the same rule for what a client row may carry (`server/voice_api.trace_row`).
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("test_the_audio_trace_tells_every_episode.mjs")
ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "frontend" / "app"
NODE = shutil.which("node")

# (file under frontend/app, the guard, its disarmed form, what must break)
DISARMS = [
    ("services/audio-trace.js", 'typeof v === "string" && _KIND.test(v) ? v', 'typeof v === "string" ? v',
     "a device's name leaves the phone"),
    ("services/audio-trace.js", " #${seq}`", "`", "the client log's per-text budget drops a step"),
    ("services/audio-trace.js", "(!freeAt && !byHeal)", "false", "a capture inside a call is said back"),
    ("services/audio-trace.js", "if (open && epRows >= MAX_PER_EPISODE)", "if (false)", "an episode is unbounded"),
    ("services/voice-heal.js", 'if (episode() && w !== false) trace("back"', 'if (false) trace("back"',
     "the capture back is never said"),
    ("services/voice-heal.js", "if (mk !== was.mic) {", "if (true) {", "a steady capture is a row per tick"),
    ("services/native-audio.js", 'if (typeof bridge.trail === "function")', "if (false)",
     "what the app kept while the page was frozen is lost"),
    ("services/native-audio.js", "if (n && n <= _nseq) return false;", "", "a kept row is sent twice"),
    ("services/native-audio.js", "!!store.started() || reason", "true || reason", "a phone moved with no voice opens an episode"),
    ("services/mic-device.js", '"zaelar.mic": port || route', '"zaelar.mic": track.label', "the capture's label is declared"),
    ("services/device-health.js", "const label = () => inputRoute(null, track.label);", "const label = () => track.label;",
     "a lost capture is told by its label"),
    ("services/device-health.js", "inputRoute(null, _micTrack && _micTrack.label));", "_micTrack.label);",
     "a lost capture's note carries its label"),
]


def _run(script: Path) -> subprocess.CompletedProcess:
    return subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=60)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_every_audio_episode_is_told_in_one_trace():
    r = _run(SCRIPT)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")


@pytest.mark.skipif(NODE is None, reason="node not installed")
@pytest.mark.parametrize("rel,guard,disarmed,why", DISARMS, ids=[d[3] for d in DISARMS])
def test_disarm_each_guard_turns_red(tmp_path, rel, guard, disarmed, why):
    shutil.copytree(APP, tmp_path / "frontend" / "app")
    script = tmp_path / "tests" / "browser" / "unit" / "voice" / SCRIPT.name
    script.parent.mkdir(parents=True)
    shutil.copy(SCRIPT, script)
    assert _run(script).returncode == 0, "the copy must be green before it is disarmed"
    target = tmp_path / "frontend" / "app" / rel
    src = target.read_text(encoding="utf-8")
    assert src.count(guard) == 1, f"the guard moved: {guard}"
    target.write_text(src.replace(guard, disarmed), encoding="utf-8")
    assert _run(script).returncode != 0, f"disarmed ({why}) and still green: the test does not guard it"


def test_the_server_keeps_only_typed_trace_fields():
    from server.voice_api import trace_row
    x = trace_row({"step": "route", "out": "bt_hfp", "prev_out": "speaker", "at": 1.7e12, "seq": 4, "should_resume": True,
                   "by": "Pat's AirPods", "name": "Pat's AirPods", "in": "Car Kit", "Pat": 1})
    assert x == {"step": "route", "out": "bt_hfp", "prev_out": "speaker", "at": 1.7e12, "seq": 4, "should_resume": True}
    assert trace_row("Pat's AirPods") == {}


def test_no_native_audio_event_carries_a_device_name():
    ios = (ROOT / "mobile-app" / "ios" / "App" / "App" / "AudioPlugin.swift").read_text(encoding="utf-8")
    android = (ROOT / "mobile-app" / "android" / "app" / "src" / "main" / "java" / "com" / "zaelar" / "app"
               / "AudioPlugin.java").read_text(encoding="utf-8")
    assert "portName" not in ios, "iOS says a port by its type, never by what it is called"
    assert "getProductName" not in android, "Android says a device by its type, never by its product name"
    assert '"trail"' in ios and "void trail(PluginCall" in android, "both apps keep a trail the page reads when shown"
