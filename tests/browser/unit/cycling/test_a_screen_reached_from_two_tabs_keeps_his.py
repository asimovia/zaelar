"""V2-961 P8 — a screen reached from two sections lives under the tab he came from (the .mjs beside this file):
the segment editor opened by «redraw» on a segment marks Segments, made from a ride marks Rides. Class: an address
reached from two places declaring one fixed tab."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


def test_a_screen_reached_from_two_tabs_keeps_his():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required")
    script = Path(__file__).with_suffix(".mjs")
    r = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
