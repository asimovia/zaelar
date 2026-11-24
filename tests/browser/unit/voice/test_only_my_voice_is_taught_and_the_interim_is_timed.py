"""«Stick to my voice» is taught from the dock, never «on» while it filters nothing; his interim's lag is timed (node 4.622).

voz a tope R3 (soft part) and R6. On the phone the switch was on with no voice learned for a whole session
(`no_enrollment`, no verdicts) and read «on»: the dock's tap now opens the existing training and keeps the voice, and
until then the button says «learn your voice». How late his words reach the screen was measured nowhere: the engine
stamps his live wall line with `at`, and the wall bridge logs a sampled «interim painted» with the lag to the next
frame. The `.mjs` beside this file drives the real modules.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_suffix(".mjs")


def _run(section):
    r = subprocess.run(["node", str(SCRIPT), section], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_dock_teaches_the_voice_and_never_says_on_without_one():
    _run("teach")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_interim_is_timed_from_the_engine_to_the_paint():
    _run("timed")
