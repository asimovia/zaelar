"""After ANY interruption of the phone's audio, the voice comes back by itself through ONE door (V2-970).

Measured in the car (iOS app over Bluetooth): a call left the mic deaf after it ended (63 s, no audio reached the
engine) and a route change left 4 minutes of pure silence on the wire while the page said «mic revived» — each repair
was a one-shot. `frontend/app/services/voice-heal.js` is the standing duty: while his mic is open, a dead capture
(ended, muted by its source, digital silence, a wire that does not carry it, a mic owed after a transient refusal) is
revived, never inside an OS interruption unless it outlived its cap, retried with backoff, and after a few failures the
screen asks for one tap.

The behaviour is driven in the `.mjs` beside this file, one section per interruption kind (lock, call, call with no end,
route change, focus lost, the tap, a device that never answers, a capture off the wire). Each disarm below mutates ONE guard in a COPY of
`frontend/app` and must turn the `.mjs` red. The wiring check holds the session engine to ONE door.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("test_every_interruption_ends_in_one_heal.mjs")
ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "frontend" / "app"

NODE = shutil.which("node")

# (file under frontend/app, the guard, its disarmed form, what must break)
DISARMS = [
    ("services/voice-heal.js", "fails += 1;", "return;", "a failed revive is the last word"),
    ("services/voice-heal.js", "if (t0 - intSince < INTERRUPTION_CAP_MS) return;", "return;",
     "an interruption whose end never comes holds the mic forever"),
    ("services/voice-heal.js", "if (interrupted()) {", "if (false) {", "a capture is asked for inside a call"),
    ("services/voice-heal.js", 'if (level === 0) return ["dead_air", DEAD_AIR_MS];', "",
     "digital silence on a live track is believed"),
    ("services/voice-heal.js", 'if (wire === false) return ["wire_closed", MUTED_GRACE_MS];', "",
     "a wire that does not carry the open mic is believed"),
    ("services/voice-heal.js", "if (r === undefined) return;", "if (r === undefined) r = [\"unknown\", 0];",
     "an unknown level is taken for dead"),
    ("services/voice-heal.js", "if (fails >= TELL_AFTER) tell();", "", "a mic that will not come back stays silent"),
    ("services/voice-heal.js", "!store.spkHealth().ok && t0 - spkAt >= SPK_WAKE_MS)",
     "false)", "a speaker that cannot sound waits for an event"),
    ("services/voice-heal.js", "if (live && !store.spkHealth()", "if (!store.spkHealth()",
     "the speaker is woken with no live voice"),
    ("services/voice-heal.js", 'if (told && why === "dead_air") return;', "",
     "a gate on a healthy mic is revived in a loop"),
    ("services/voice-heal.js", "if (a && a.from === ALERT) store.hideAlert();", "store.hideAlert();",
     "healing hides another piece's alert"),
    ("services/mic-device.js", "if (!p.muted && p.wired !== false && (p.level == null",
     "if (!p.muted && (p.level == null", "a revived capture off the wire is believed"),
    ("services/mic-device.js", "late = true; rej(", "late = true; if (false) rej(", "a device that never answers holds the revive"),
]


def _run(script: Path) -> subprocess.CompletedProcess:
    return subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=60)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_every_interruption_kind_heals_through_one_door():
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
    assert guard not in target.read_text(encoding="utf-8"), "the disarm did not land"
    assert _run(script).returncode != 0, f"disarmed ({why}) and still green: the test does not guard it"


def test_the_session_has_one_door_back_for_the_mic():
    s = re.sub(r"(?m)^\s*//.*$", "", (APP / "services" / "session-lk.js").read_text(encoding="utf-8"))
    assert "health.onMicLost((why) => _heal.poke(why));" in s, "a lost track goes to the heal, not around it"
    assert s.count("_reviveMic(") == 3, "the heal and the tap are the only callers of the revive (+ its definition)"
    assert "revive: (why) => _reviveMic(why, { force: true })" in s, "the heal owns the bound (its backoff)"
    assert "recover: (why) => recoverMic(why)" in s, "the heal's tap is the mic's recover door"
    assert "level: tr.enabled ? await _capLevel() : null" in s, "a revive is proved by the same level the heal judges"
    assert "const p = audio.micPeak(); return p != null ? p : (room ? sentLevel(room) : null);" in s, \
        "the capture's own peak is read first (the sender's stats lag a replaced track), the sender's level as a fallback"
    assert "_realMic" not in s, "the old one-shot transient retry is absorbed by the heal"
