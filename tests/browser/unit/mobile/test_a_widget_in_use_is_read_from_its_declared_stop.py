"""A widget in use is read from its declared stop on the client (INI-090 S6.3b) — pytest face of the .mjs next to it.

Measured: a video in the YouTube embed, phone locked — the app's presence read the page's own media, saw nothing inside
the embed, said he LEFT, and the engine slept under the video. `state-reporter.js` `inUseNow` reads what the widget's
manifest declares (a reported field at its stop's `when`, any output); `services/presence.js` asks it before saying he
left and before its own tab sleep.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("test_a_widget_in_use_is_read_from_its_declared_stop.mjs")


def test_a_widget_in_use_is_read_from_its_declared_stop():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required")
    r = subprocess.run([node, str(SCRIPT)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
