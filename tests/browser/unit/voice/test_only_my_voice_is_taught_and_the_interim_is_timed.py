"""The dock opens voice setup before enabling the lock. The wall bridge times interim lines."""
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_suffix(".mjs")


def _run(section):
    r = subprocess.run(["node", str(SCRIPT), section], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_dock_opens_setup_and_never_says_on_without_a_profile():
    _run("teach")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_interim_is_timed_from_the_engine_to_the_paint():
    _run("timed")
