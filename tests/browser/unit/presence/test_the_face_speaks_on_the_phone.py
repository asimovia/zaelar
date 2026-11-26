"""The face moves its lips on the phone too (V2-928, node 4.636).

On mobile WebKit the face's lip sync opened an AudioContext of its own, outside any gesture: it stayed suspended, the
model heard silence and the mouth never moved, while the desktop (which allows a later resume) moved it. The lip sync
now listens on the SESSION's graph (`services/audio.js`, opened and resumed inside the taps that start and wake the
voice), and when no level can be read while the engine says the agent is speaking, the mouth moves from that state.

What is pinned (lips.mjs, node with stubs):
  1. with a context lent by the page, the avatar opens no AudioContext of its own, listens on the lent one and never
     closes it;
  2. `capturing()` is false until audio of the stream reaches the model, true once it does;
  3. the «speaking» fallback opens and closes the mouth;
  4. the desk's face (both shells mount PresenceLayer) lends the session context, and face.js falls back when blind.

Disarm: the lent context ignored → a private context is opened again.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[4]
PRESENCE = ENGINE / "frontend/app/presence"
VENDOR = ENGINE / "frontend/vendor/talking-avatar"
SCRIPT = Path(__file__).with_name("lips.mjs")
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def _run(vendor: Path) -> dict:
    r = subprocess.run(["node", str(SCRIPT), str(vendor), str(PRESENCE)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_lip_sync_listens_on_the_page_context_and_never_opens_its_own():
    run = _run(VENDOR)
    assert run["opened"] == 0 and run["borrowed"], f"the lip sync opened a context of its own: {run}"
    assert not run["closed"], "the avatar closed a context it did not open"
    assert run["before"] is False and run["after"] is True, f"capturing() must follow the audio reaching the model: {run}"
    assert run["openRange"] > 0.2, f"the «speaking» fallback leaves the mouth still: {run['openRange']:.3f}"


def test_the_face_on_the_desk_lends_the_session_context_and_falls_back_when_blind():
    layer = (PRESENCE / "PresenceLayer.js").read_text(encoding="utf-8")
    assert "context as audioContext" in layer and "context: audioContext" in layer, \
        "the desk's face must listen on the session's audio graph (services/audio.js)"
    face = (PRESENCE / "face.js").read_text(encoding="utf-8")
    assert "context: opts.context" in face and "speakingHint && !(avatar && avatar.capturing())" in face \
        and "babble(" in face, "face.js must lend the context and move the mouth from «speaking» when no level is read"


def test_disarm_the_lent_context_ignored_opens_a_private_one(tmp_path):
    copy = tmp_path / "talking-avatar"
    shutil.copytree(VENDOR, copy)
    src = (copy / "TalkingAvatar.js").read_text(encoding="utf-8")
    line = 'this.contextOf = typeof options.context === "function" ? options.context : null;'
    assert line in src
    (copy / "TalkingAvatar.js").write_text(src.replace(line, "this.contextOf = null;"), encoding="utf-8")
    run = _run(copy)
    assert run["opened"] == 1 and not run["borrowed"], run
