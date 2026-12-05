"""A consent hook that does not answer is DOUBT, never absence (INI-083 #557 n1).

A widget made for the user runs its hooks in the widget host, where a hook can raise, hang or end by its time. The
door used to hand every reader NONE for all of these, and NONE is what a widget with NO such hook answers, so a
consent reader fell to the manifest's own (lighter) class when the widget's refinement simply did not come back. Now
each reader declares what «did not answer» means (`hooks.call(unanswered=…)`): `consent_scope` takes the strictest
class the widget declares, `radius` an unknown scope (he is asked). A widget with no such hook still gets NONE, and
its manifest's declaration stands. The host's `health()` also says which modules came into the engine by another road.

Disarm: `unanswered` ignored (NONE again) and the doubt cases go red.
"""
from __future__ import annotations

import json

import pytest

from widgets import host, paths, runtime, store
from widgets.check import budgets as B

WID = "zzdoubt"
_DATA = '''
import time


def consent_scope(action, payload):
    if payload.get("how") == "hang":
        time.sleep(30)
    raise RuntimeError("the refinement could not be read")


def radius(action, payload):
    if payload.get("how") == "hang":
        time.sleep(30)
    raise RuntimeError("the count could not be read")


def apply_action(action, payload):
    return {"ok": True}
'''
_MANIFEST = {"id": WID, "title": "Doubt zz", "actions": {
    "nudge": {"desc": "a light act", "payload": {"who": "string"}, "consent_class": "calendar.rsvp"},
    "broadcast": {"desc": "a heavier act", "payload": {"text": "string"}, "consent_class": "messaging.send_new"},
}}


@pytest.fixture
def hosted(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "widgets" / "_data"))
    monkeypatch.setattr(host, "GRACE", 0.3)
    monkeypatch.setattr(B, "CALL_SECONDS", 0.3)
    folder = tmp_path / "widgets" / WID
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(_MANIFEST), encoding="utf-8")
    (folder / "data.py").write_text(_DATA, encoding="utf-8")
    (folder / "widget.js").write_text("export default {}\n", encoding="utf-8")   # a usable folder: in the catalog
    runtime.invalidate()
    paths.forget_modules(WID)
    yield folder
    paths.forget_modules(WID)
    runtime.invalidate()


def _key(how: str) -> str:
    from nucleo.acts import frontend as fe
    spec = _MANIFEST["actions"]["nudge"]
    return fe._policy_key(WID, "nudge", spec, {"who": "x", "how": how})


@pytest.mark.parametrize("how", ["raise", "hang"])
def test_a_consent_hook_that_does_not_answer_takes_the_strictest_class_the_widget_declares(hosted, how):
    assert _key(how) == "messaging.send_new", "the lighter manifest class stood while its refinement never came back"


@pytest.mark.parametrize("how", ["raise", "hang"])
def test_a_radius_that_does_not_answer_is_a_scope_nobody_knows(hosted, how):
    from nucleo.acts import frontend as fe
    assert fe._scope(WID, "nudge", _MANIFEST["actions"]["nudge"], {"who": "x", "how": how}) == (False, None)


def test_a_widget_with_no_such_hook_keeps_its_manifest_class(hosted):
    (hosted / "data.py").write_text("def apply_action(action, payload):\n    return {'ok': True}\n", encoding="utf-8")
    paths.forget_modules(WID)
    assert _key("raise") == "calendar.rsvp"
    from nucleo.acts import frontend as fe
    assert fe.declared_radius(WID, "nudge", {"who": "x"}, unanswered="doubt") is None


def test_the_door_gives_each_reader_its_own_meaning_of_no_answer(hosted):
    from widgets import hooks
    mark = object()
    assert hooks.call(WID, "consent_scope", "nudge", {"how": "raise"}, wait=1, unanswered=mark) is mark
    assert hooks.call(WID, "consent_scope", "nudge", {"how": "raise"}, wait=1) is hooks.NONE
    assert hooks.call(WID, "no_such_hook", wait=1, unanswered=mark) is hooks.NONE


def test_the_health_says_what_came_into_the_engine_by_another_road(hosted, monkeypatch):
    import importlib
    import voice.observer as observer
    from widgets import hooks
    monkeypatch.setattr(observer, "emit", lambda *a, **k: None)
    monkeypatch.setattr(hooks, "_escaped", {})
    assert host.health()["escaped"] == {}
    paths.roots()
    importlib.import_module(f"widgets.{WID}.data")
    assert host.health()["escaped"].get(f"widgets.{WID}") == WID
