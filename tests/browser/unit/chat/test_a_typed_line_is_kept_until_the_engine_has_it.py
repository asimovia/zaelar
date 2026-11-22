"""A typed line is kept until the engine has it, and a waiting line is the session's first turn (operator, 2026-11-08).

Live: he typed «put some music here… an artist from "Vicios ocultos"» while the engine was stalled (the machine out of
memory). The line went down the room's data channel, which never says whether anything received it; the agent had just
dropped; the in-memory queue died with the reload; the next session greeted him «good to have you».

  · the browser's outbox (`frontend/app/services/outbox.js`) sends over HTTP and keeps the line until `ok` — node test;
  · `/api/chat` answers `no_session` until the session has STARTED (the typed door opens after `session.start`);
  · a page that holds undelivered lines says so when it asks for its room (`/api/token?pending=1`), and a line that
    arrives marks the moment — either way the session's kickoff is not a greeting (`screens.typed_waiting`).
"""
from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

import pytest

from voice import screens

SCRIPT = Path(__file__).with_name("test_a_typed_line_is_kept_until_the_engine_has_it.mjs")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_outbox_keeps_a_line_until_the_engine_has_it():
    r = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")


@pytest.fixture(autouse=True)
def _clean():
    screens._reset_for_tests()
    yield
    screens._reset_for_tests()


