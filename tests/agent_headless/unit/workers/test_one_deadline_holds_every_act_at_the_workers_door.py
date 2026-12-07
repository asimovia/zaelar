"""One client deadline holds every act at the worker's door, declared once (INI-083 A13, part a).

Measured: the bridge gave a card act 15 s and the widget CLI 30 s (300 s for a build), while the server may wait for a
card act's real end far longer; the client cut first and the worker read a timeout it would repeat. Now both CLIs post
through ONE function (`bridge.post`) with ONE deadline (`bridge.ACT_WAIT_S`): the longest the server waits for any act
plus a margin; the server decides how long each act takes, the client never cuts per act. Varied: a card act, a read,
a build verb, a say. Disarm: a per-act deadline back in `post` → red; the widget CLI posting on its own → red.
"""
from __future__ import annotations

import json

import pytest

from nucleo.cli import bridge, widget
from widgets import server_api


def test_the_deadline_outlasts_the_longest_wait_of_the_server():
    assert bridge.ACT_WAIT_S > server_api._PENDING_WAIT + server_api._TIMEOUT


@pytest.mark.parametrize("call", [lambda: widget._act("widget_data", {"widget_id": "agenda", "action": "clear_all"}),
                                  lambda: widget._act("read_widget", {"id": "agenda"}),
                                  lambda: widget._act("widget_build", {"verb": "check", "folder": "/x"}),
                                  lambda: bridge.post("/api/worker/say", {"text": "x"})])
def test_every_act_is_posted_once_with_the_one_deadline(monkeypatch, call):
    monkeypatch.setenv("ZAELAR_TASK_ID", "t-1")
    seen = []

    class _R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"ok": True}).encode()

    monkeypatch.setattr(bridge.urllib.request, "urlopen", lambda req, timeout=None: seen.append(timeout) or _R())
    assert call() == {"ok": True}
    assert seen == [bridge.ACT_WAIT_S]
