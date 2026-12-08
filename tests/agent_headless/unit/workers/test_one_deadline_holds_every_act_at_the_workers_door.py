"""One client deadline holds every act at the worker's door, declared once (INI-083 A13, part a).

Measured: the bridge gave a card act 15 s and the widget CLI 30 s (300 s for a build), while the server may wait for a
card act's real end far longer; the client cut first and the worker read a timeout it would repeat. Now both CLIs post
through ONE function (`bridge.post`) with ONE deadline (`bridge.ACT_WAIT_S`): the longest the server waits for any act
plus a margin; the server decides how long each act takes, the client never cuts per act. Varied: a card act, a read,
a build verb, a say. Disarm: a per-act deadline back in `post` → red; the widget CLI posting on its own → red; a
caller left on the old private `bridge._post` (the mesh gate, a remote agent's question) → red.

Limits: every act, `say` and `ask` included, now waits up to `ACT_WAIT_S` (~16 min) on a hung server, where it was 15 s.
The client reads the same env var as the server (`WIDGETS_DATA_PENDING_WAIT`); if the two processes see different
values, this test does not see it.
"""
from __future__ import annotations

import json
import os
import re

import pytest

from nucleo.cli import bridge, widget
from widgets import server_api

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(bridge.__file__)))
_REPO = os.path.dirname(_REPO)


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


_BRIDGE_ALIAS = re.compile(r"from nucleo\.cli import bridge as (\w+)|import nucleo\.cli\.bridge as (\w+)")


def _old_door(src: str) -> bool:
    """A reference to the bridge's old `_post` by any name the file gives the module: an attribute, a setattr
    target written as a string, a dotted patch path, or a direct import."""
    names = "|".join({"bridge"} | {a for pair in _BRIDGE_ALIAS.findall(src) for a in pair if a})
    return bool(re.search(rf"\b(?:{names})\._post\b|setattr\(\s*(?:{names})\s*,\s*[\'\"]_post[\'\"]"
                          r"|nucleo\.cli\.bridge\._post\b|from nucleo\.cli\.bridge import [^\n]*\b_post\b", src))


def _old_door_callers(root: str) -> list:
    """Every `.py` under `root` (the venv and git aside) that still calls the bridge's old private `_post`."""
    out = []
    for here, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules"]
        for f in files:
            if f.endswith(".py") and f != os.path.basename(__file__):
                path = os.path.join(here, f)
                if _old_door(open(path, encoding="utf-8", errors="ignore").read()):
                    out.append(os.path.relpath(path, root))
    return sorted(out)


def test_no_caller_is_left_on_the_old_private_door():
    """`bridge.post` is the one door; a caller left on `bridge._post` raises AttributeError the day it runs."""
    assert not hasattr(bridge, "_post")
    assert not (left := _old_door_callers(_REPO)), f"these still call bridge._post: {left}"


def test_the_scan_sees_a_caller_on_the_old_door(tmp_path):
    """Negative control: a module that still calls `bridge._post` is caught."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "caller.py").write_text("from nucleo.cli import bridge\nbridge._post('/x', {})\n")
    assert _old_door_callers(str(tmp_path)) == [os.path.join("pkg", "caller.py")]


@pytest.mark.parametrize("src", ["from nucleo.cli import bridge as WB\nWB._post('/x', {})\n",
                                 "from nucleo.cli import bridge as WB\nmonkeypatch.setattr(WB, \"_post\", f)\n",
                                 "mock.patch(\"nucleo.cli.bridge._post\")\n",
                                 "from nucleo.cli.bridge import post, _post\n"])
def test_the_scan_sees_the_old_door_by_any_name(src):
    """Negative control: an alias, a setattr string, a patch path and a direct import all reach the old door."""
    assert _old_door(src)
    assert not _old_door(src.replace("_post", "post"))
