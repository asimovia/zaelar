"""Exposes the one-chip-per-row contract to pytest. The reason is in the .mjs, which MOUNTS the real store and SSE
handler and replays a baton being passed from one session to the next."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("test_a_relayed_task_keeps_its_chip.mjs")


def test_a_relayed_task_keeps_its_chip() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required to mount the store and the SSE handler")
    result = subprocess.run([node, str(SCRIPT)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
