"""Pytest face of the .mjs next to it: the host's account notice (HostNotice.js)."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("test_the_host_can_show_an_account_notice.mjs")


def test_the_host_can_show_an_account_notice_through_one_door_and_a_refusal_is_a_value() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required")
    r = subprocess.run([node, str(SCRIPT)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
