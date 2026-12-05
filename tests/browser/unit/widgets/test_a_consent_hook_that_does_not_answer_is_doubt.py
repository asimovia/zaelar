"""A consent hook that does not answer is DOUBT, never absence (INI-083 #557 n1).

A widget made for the user runs its hooks in the widget host, where a hook can raise, hang or end by its time. The
door used to hand every reader NONE for all of these, and NONE is what a widget with NO such hook answers, so a
consent reader fell to the manifest's own (lighter) class when the widget's refinement simply did not come back. Now
each reader declares what «did not answer» means (`hooks.call(unanswered=…)`): a `consent_scope` or a `radius` that
did not answer is a scope nobody knows, so he is asked, and the class stays the manifest's (his «never» still reads
it). A widget with no such hook still gets NONE, and its manifest's declaration stands. The host's `health()` also says which modules came into the engine by another road.

Disarm: `unanswered` ignored (NONE again), or `_scope` reading only the radius, and the doubt cases go red.
"""
from __future__ import annotations

import json

import pytest

from widgets import host, paths, runtime, store
from widgets.check import budgets as B

WID = "zzdoubt"
_DATA = '''
import time


def _answer(how, value):
    if how == "hang":
        time.sleep(30)
    if how == "raise":
        raise RuntimeError("could not be read")
    return value


def consent_scope(action, payload):
    return _answer(payload.get("consent"), {"class": "messaging.send_new"} if payload.get("third") else {})


def radius(action, payload):
    return _answer(payload.get("radius"), 1)


def apply_action(action, payload):
    return {"ok": True}
'''
_MANIFEST = {"id": WID, "title": "Doubt zz", "actions": {
    "nudge": {"desc": "a light act", "payload": {"who": "string"}, "consent_class": "calendar.rsvp"},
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


def _call(**how) -> dict:
    return {"who": "x", **how}


@pytest.mark.parametrize("how", [{"consent": "raise"}, {"consent": "hang"}, {"radius": "raise"}, {"radius": "hang"}])
def test_a_hook_that_does_not_answer_is_a_scope_nobody_knows_and_he_is_asked(hosted, how):
    from nucleo import consent
    from nucleo.acts import frontend as fe
    assert fe._scope(WID, "nudge", _MANIFEST["actions"]["nudge"], _call(**how)) == (False, None)
    assert consent.asks(fe.action_verdict(WID, "nudge", _call(**how))), "a refinement that never came back ran"


@pytest.mark.parametrize("how", [{"consent": "raise"}, {"consent": "hang"}])
def test_the_class_stays_the_manifests_so_his_never_still_reads_it(hosted, how):
    from nucleo.acts import frontend as fe
    assert fe._policy_key(WID, "nudge", _MANIFEST["actions"]["nudge"], _call(**how)) == "calendar.rsvp"


def test_hooks_that_answer_refine_as_before(hosted):
    from nucleo.acts import frontend as fe
    spec = _MANIFEST["actions"]["nudge"]
    assert fe._scope(WID, "nudge", spec, _call()) == (True, 1)
    assert fe._policy_key(WID, "nudge", spec, _call(third=True)) == "messaging.send_new"


def test_a_widget_with_no_such_hook_keeps_its_manifest_class(hosted):
    (hosted / "data.py").write_text("def apply_action(action, payload):\n    return {'ok': True}\n", encoding="utf-8")
    paths.forget_modules(WID)
    from nucleo.acts import frontend as fe
    assert fe._policy_key(WID, "nudge", _MANIFEST["actions"]["nudge"], _call(consent="raise")) == "calendar.rsvp"
    assert fe.declared_radius(WID, "nudge", {"who": "x"}, unanswered="doubt") is None


def test_the_door_gives_each_reader_its_own_meaning_of_no_answer(hosted):
    from widgets import hooks
    mark = object()
    assert hooks.call(WID, "consent_scope", "nudge", {"consent": "raise"}, wait=1, unanswered=mark) is mark
    assert hooks.call(WID, "consent_scope", "nudge", {"consent": "raise"}, wait=1) is hooks.NONE
    assert hooks.call(WID, "no_such_hook", wait=1, unanswered=mark) is hooks.NONE


def test_the_health_says_what_came_into_the_engine_by_another_road(hosted, monkeypatch):
    import importlib
    import voice.observer as observer
    from widgets import hooks
    monkeypatch.setattr(observer, "emit", lambda *a, **k: None)
    assert host.health()["escaped"] == {}                  # the suite's reset starts every test with none
    paths.roots()
    importlib.import_module(f"widgets.{WID}.data")
    assert host.health()["escaped"].get(f"widgets.{WID}") == WID
