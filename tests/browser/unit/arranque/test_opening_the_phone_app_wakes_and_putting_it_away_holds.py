"""Opening the app on his phone wakes the agent; putting it away holds what plays (node 4.553, V2-969).

Measured by the operator (2026-11-16): the phone app found the agent asleep and asked him to press a button. In the app
— the native companion or the page installed on the home screen — coming to the foreground is the gesture
(`frontend/app/services/presence.js::installedApp`). A browser tab keeps the rule that becoming visible is not a person.
Putting the app away says nothing (V2-969, operator 2026-12-13: a video kept playing on a phone in a pocket and the
agent fell asleep under it): the engine alone decides sleep, from his timeout, and a screen gone silent keeps its last
word (`nucleo/idle_stop`, `widgets/state_render.in_use`).

Disarmed (seen red): the foreground no longer counted as input in the app → the `.mjs` fails; the beat taking a
`left` again → the leave test fails.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("test_opening_the_phone_app_wakes_and_putting_it_away_holds.mjs")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("mode", ["app", "pwa", "tab", "desk"])
def test_the_foreground_is_a_gesture_in_the_app_and_only_there(mode):
    r = subprocess.run(["node", str(SCRIPT), mode], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")


def test_a_screen_put_away_is_not_someone_gone():
    """No second sleeper: neither the beat door nor the decision knows a «left» any more."""
    from nucleo import idle_stop
    from voice import screens
    assert not hasattr(screens, "left") and not hasattr(screens, "last_left_ms")
    assert "left_ms" not in idle_stop.decide.__code__.co_varnames
    assert "left" not in Path("server/screens_api.py").read_text(encoding="utf-8").split("def beat", 1)[1][:900]
