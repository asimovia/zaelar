"""Only a request starts work. The manager resolves doubt without an offer row."""
from __future__ import annotations

import asyncio
import json

import pytest

from nucleo import dispatch
from nucleo.acts import errand
from nucleo.conversation_host import acts_tasks, routing
from nucleo.dispatch import confirm as _dconf
from nucleo.request import asked, kind
from nucleo.workers.session_record import SessionRecord
from widgets import runtime

CHANGE = {"en": "Make the {w} widget look nicer, it looks really dull",
          "es": "Haz que el widget {w} se vea más bonito, está muy soso"}
NEW = {"en": "Build me a widget that tracks my water intake", "es": "Hazme un widget para seguir mis hábitos"}


@pytest.fixture(autouse=True)
def _his_install(tmp_path, monkeypatch):
    """A workspace with one widget of HIS beside the shipped ones; the gate's delivery and rows kept quiet."""
    mine = tmp_path / "widgets" / "huerto"
    mine.mkdir(parents=True)
    (mine / "manifest.json").write_text(json.dumps({"id": "huerto", "name": "Huerto", "origin": "user",
                                                    "aliases": ["huerto", "garden"]}))
    (mine / "widget.js").write_text("export default {};\n")
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    runtime.invalidate()
    monkeypatch.setattr(dispatch, "_deliver_confirm", lambda rec: asyncio.sleep(0))
    monkeypatch.setattr(dispatch, "_task_row", lambda *a, **k: None)
    monkeypatch.setattr(dispatch, "sync_state", lambda *a, **k: None)
    yield
    runtime.invalidate()


def _door(request: str, context: dict, monkeypatch, tid: str = "d10") -> bool:
    """Run the one door a worker starts through; True when the errand went beyond the card gate."""
    seen = {"passed": False}

    def passed(ctx):
        seen["passed"] = True
        dispatch._SESSIONS.pop(tid, None)
    monkeypatch.setattr(_dconf, "passed", passed)
    task = dispatch.Task(id=tid, request=request, kind="code", trusted=True, context=dict(context))
    dispatch._SESSIONS[tid] = SessionRecord(task_id=tid, goal=request[:200], kind="code")
    try:
        asyncio.run(dispatch._run_session(task))
    finally:
        dispatch._SESSIONS.pop(tid, None)
    return seen["passed"]


def _asked_for(request: str, work: str, monkeypatch, verdict: str = asked.REQUESTED, offered: bool = False, **named) -> list[dict]:
    """`start_task` of widget work with his words of this turn = the request, the reader's verdict pinned: the contexts
    it started with ([] when it only asked)."""
    monkeypatch.setitem(routing._last, "said", request)
    monkeypatch.setattr(asked, "_ask", lambda system, user: verdict)
    born = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: born.append(context) or "d10")
    offer = {"ask": "w_offer"} if offered else {}     # work he did not ask for is OUR offer, in the model's words
    assert acts_tasks.run("start", {"request": request, "kind": work, "class": "none", **offer, **named}).status == ("refused" if offered else "ok")
    return born


def _ids() -> list[str]:
    ids = [w["id"] for w in runtime.catalog()]
    assert "huerto" in ids and "timer" in ids, "the catalog holds his widget and the shipped ones"
    return ids


@pytest.mark.parametrize("lang", ["es", "en"])
def test_no_offer_row_for_unrequested_work(lang, monkeypatch):
    for wid in _ids():
        assert not _asked_for(CHANGE[lang].format(w=wid), kind.CHANGE, monkeypatch, asked.NOT_REQUESTED, offered=True, widget=wid)
        assert not _dconf.parked()


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_new_widget_he_asked_for_is_his_sure_order(lang, monkeypatch):
    ctx, = _asked_for(NEW[lang], kind.BUILD, monkeypatch)
    assert kind.sure_order(ctx) and kind.code_change(ctx[kind.KEY]) == "create"
    assert ctx["kind"] == "code" and ctx["surface"] == "widget" and ctx["widget"] == ""   # its first draft names it
    assert _door(NEW[lang], ctx, monkeypatch) and not _dconf.parked()


def test_disarmed_a_change_is_a_sure_order_again(monkeypatch):
    """With the reader's verdict ignored, the remark rewrites his timer unasked: the red this file guards."""
    request = CHANGE["es"].format(w="timer")
    monkeypatch.setattr(asked, "read", lambda *a, **k: asked.REQUESTED)
    ctx, = _asked_for(request, kind.CHANGE, monkeypatch, asked.NOT_REQUESTED)
    assert kind.sure_order(ctx) and _door(request, ctx, monkeypatch) and not _dconf.parked()
