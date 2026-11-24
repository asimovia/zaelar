"""The client's recovery ladder: one reconnection policy, the agent leaving is an empty room, no restart for a mic (node 3.252).

voz a tope V3 (2026-11-24). Session 25e4c7d0: the engine closed the rooms and the phone, still `Connected`, never saw
the agent go — deaf until the lock expired. On the desktop a dropped room never came back (`autoReconnect` retried
only `if (started)`, right after the stop that cleared it); on the phone the ⏻ effect read `started` and relaunched
every drop at once. Now his intention (`_want`) is not the session's state, one policy with backoff brings a fallen
room back on both shells, an agent leaving a connected room takes the empty-room way out, and a revived mic that does
not flow never restarts a connected room. The `.mjs` beside this file drives the real modules; one section per case.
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
def test_a_dropped_room_is_asked_for_again_once_per_backoff_step():
    _run("reconnect")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_an_agent_that_leaves_a_connected_room_is_an_empty_room():
    _run("agent_left")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_a_revive_never_restarts_a_connected_room():
    _run("mic")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_a_transient_refusal_gets_the_real_mic_in_the_same_room():
    _run("silent")
