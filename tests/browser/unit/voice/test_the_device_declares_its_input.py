"""The device declares its input on its LiveKit participant: mic, rate, route (R11.1 client half, node 3.254).

The engine's «turn input» fact (node 3.253) reads `zaelar.mic`, `zaelar.rate` and `zaelar.route` from the person's
participant and said `unknown` until the client declared them. The session now sets them when the mic is published, on
a new capture and on every route change the phone app reports — the route from the app's audio bridge (input first),
in a browser from the capture's label, `unknown` where nothing says it. The `.mjs` beside this file drives it.
"""
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_device_declares_its_input():
    r = subprocess.run(["node", str(Path(__file__).with_suffix(".mjs"))], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
