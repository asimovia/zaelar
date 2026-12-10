"""While the agent is ON the screen never turns off by itself (INI-090 S6.3, V2-964 P3) — pytest face of the .mjs next to it.

Measured on a ride: the phone's screen turned off mid-ride and nothing could keep it on. The operator's rule: while the
agent is on, the shell holds the screen on; ⏻ off releases it. He can still lock the screen by hand and the agent keeps
working behind. One holder in the shell (`frontend/app/services/screen-awake.js`, imported by both shells through
`screens.js`) follows the agent's power: the Screen Wake Lock API in a browser or the PWA, asked again when the page
comes back; inside the phone app the native keep-awake (`ZaelarNative.screen`, the `ZaelarScreen` plugin on iOS and
Android). Nothing here names a widget.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = Path(__file__).with_name("test_the_screen_stays_on_while_the_agent_is_on.mjs")
APP = ROOT / "mobile-app"


def test_the_shell_holds_the_screen_while_the_agent_is_on_and_lets_it_go_when_off():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required")
    r = subprocess.run([node, str(SCRIPT)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr


def test_both_shells_import_the_holder():
    """Both shells import `screens.js` (desktop and phone), which imports the holder once."""
    assert 'import "./screen-awake.js' in (ROOT / "frontend/app/services/screens.js").read_text()
    for main in ("frontend/app/main.js", "frontend/mobile/app/main.js"):
        assert "services/screens.js" in (ROOT / main).read_text(), main


def test_the_phone_app_has_one_native_keep_awake_on_both_platforms():
    """The glue exposes `ZaelarNative.screen.keepAwake(on)` through ONE plugin name, built on iOS and Android."""
    glue = (APP / "www/in-app.js").read_text()
    assert "native.screen" in glue and "ZaelarScreen" in glue
    ios = (APP / "ios/App/App/ScreenPlugin.swift").read_text()
    assert '"ZaelarScreen"' in ios and "isIdleTimerDisabled" in ios
    assert "ScreenPlugin()" in (APP / "ios/App/App/MainViewController.swift").read_text()
    pbx = (APP / "ios/App/App.xcodeproj/project.pbxproj").read_text()   # in the target like every plugin of the app
    assert len(re.findall(r"ScreenPlugin\.swift", pbx)) == len(re.findall(r"AttestPlugin\.swift", pbx)) > 0
    droid = (APP / "android/app/src/main/java/com/zaelar/app/ScreenPlugin.java").read_text()
    assert 'name = "ZaelarScreen"' in droid and "FLAG_KEEP_SCREEN_ON" in droid
    assert "registerPlugin(ScreenPlugin.class)" in (APP / "android/app/src/main/java/com/zaelar/app/MainActivity.java").read_text()
