"""4.735 — pytest face of the .mjs next to it: the mic alone chooses the audio route."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("test_music_on_bluetooth_closes_the_voice.mjs")
ROOT = Path(__file__).resolve().parents[4]


def test_only_the_mic_switch_changes_the_route() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required")
    r = subprocess.run([node, str(SCRIPT)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr


def test_media_cannot_take_the_switch_and_foreground_cannot_force_recording():
    for path in ("mobile/app/main.js", "app/services/session-lk.js", "app/services/session.js", "app/components/Dock.js"):
        src = (ROOT / "frontend" / path).read_text()
        assert "mediaHold" not in src and "mediaHeld" not in src
    ios = ROOT / "mobile-app/ios/App/App"
    assert "setCategory" not in (ios / "AppDelegate.swift").read_text()
    plugin = (ios / "AudioPlugin.swift").read_text()
    assert ".playback" in plugin and ".playAndRecord" in plugin


def test_no_volume_of_ours_reaches_a_player_or_the_phone() -> None:
    # Operator 2026-11-28: «que no se bajen nunca… ya no tengamos ningún tipo de control del volumen». No card posts a
    # level to its player, and the phone shell shows no slider: the device's buttons are the only volume.
    for p in (ROOT / "widgets").rglob("*.js"):
        assert '"setVolume"' not in p.read_text(), f"{p}: a card must not set its player's volume"
    for p in (ROOT / "frontend/mobile/app/shell").glob("*.js"):
        assert "VolumeSlider(" not in p.read_text(), f"{p}: no volume slider on the phone"
    na = (ROOT / "frontend/app/services/native-audio.js").read_text()
    assert "audio.bypassGain(true)" in na, "inside the app the agent's voice is the element's, never our gain"
