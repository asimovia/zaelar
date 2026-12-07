"""Every reader asks a widget's hook by name through one door (`widgets/hooks.py`): any name, no list; what the hook
takes of the call is what it gets; no hook, a raise or a hook that needs more than the call gives is NONE, and the
reader says what NONE means. `strict` lets a raise through for the readers that must report it."""
from __future__ import annotations

import json

import pytest

from widgets import hooks, paths, runtime

WID = "zzdoor"
_DATA = '''
def view_data(q=""):
    return {"q": q}


def old_view():
    return {"old": True}


def needs(reason):
    return reason


def broken(a, b):
    raise ValueError("boom")


def prompt_digest(sheet):
    return f"sheet {sheet}"
'''


@pytest.fixture(params=["host", "here"])
def card(request, tmp_path, monkeypatch):
    """A widget made for the user, asked where the door runs it (the widget host) and where a widget's own process
    runs it (`hooks.run_here`, the check's child): the door answers the same on both roads."""
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    monkeypatch.setitem(hooks._state, "here", request.param == "here")
    folder = tmp_path / "widgets" / WID
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"id": WID, "title": "Door zz"}), encoding="utf-8")
    (folder / "data.py").write_text(_DATA, encoding="utf-8")
    runtime.invalidate()
    paths.forget_modules(WID)
    yield folder
    paths.forget_modules(WID)
    runtime.invalidate()


def test_any_name_is_asked_and_gets_what_it_takes(card):
    assert hooks.call(WID, "view_data", q="x", wait=1) == {"q": "x"}
    assert hooks.call(WID, "old_view", "extra", q="dropped", wait=1) == {"old": True}
    assert hooks.call(f"{WID}::sheet-1", "prompt_digest", "sheet-1", wait=1) == "sheet sheet-1"   # an instance: its base
    assert hooks.has(WID, "needs") and not hooks.has(WID, "nothing_like_it")


def test_no_answer_is_none_and_the_reader_says_what_it_means(card):
    assert hooks.call(WID, "nothing_like_it", wait=1) is hooks.NONE
    assert hooks.call(WID, "needs", wait=1) is hooks.NONE                 # it needs more than the call gives
    assert hooks.call(WID, "broken", 1, 2, wait=1) is hooks.NONE
    with pytest.raises(Exception, match="boom") as raised:              # the host says what it raised by name
        hooks.call(WID, "broken", 1, 2, wait=1, strict=True)
    assert getattr(raised.value, "kind", type(raised.value).__name__) == "ValueError"
    assert hooks.call("no-such-widget", "view_data", wait=1) is hooks.NONE


def test_its_python_that_does_not_load_says_why(card):
    (card / "data.py").write_text("raise RuntimeError('top level')\n", encoding="utf-8")
    hooks.fresh(WID)
    assert "top level" in hooks.loads(WID) and not hooks.has(WID, "view_data")
    assert hooks.may_have(WID, "top") and not hooks.may_have(WID, "view_data")
