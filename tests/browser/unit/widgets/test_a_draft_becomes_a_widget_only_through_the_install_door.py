"""A worker builds a widget in a draft under its task's folder; `widgets/install.py` is the only way into the
catalog: it runs the check itself, refuses what does not pass, a stale base and a folder that is not this task's,
and keeps the copy it replaces."""
from __future__ import annotations

import asyncio
import json
import os
import types

import pytest

from nucleo.cli import worker_api_widget, worker_policy
from nucleo.workers import reports, workdir
from widgets import install, paths, runtime
from widgets.check import paint

WID = "zzdoor"
_DATA = '''
from widgets import store

WID = "zzdoor"


def view_data(q=""):
    return {"count": len(store.load(WID, {"items": []}).get("items", []))}


def _a_add(payload):
    d = store.load(WID, {"items": []})
    d.setdefault("items", []).append(str(payload.get("text") or ""))
    store.save(WID, d)
    return {"ok": True}


ACTIONS = {"add": _a_add}


def apply_action(action, payload):
    fn = ACTIONS.get(action)
    return fn(payload or {}) if fn else {"ok": False, "error": "unknown_action"}
'''
_JS = """export function render(el, data, ctx){
  el.innerHTML = "";
  const b = document.createElement("div");
  b.style.cssText = "padding:16px;font-size:15px";
  b.textContent = "Notes: " + String((data || {}).count || 0);
  el.appendChild(b);
  if(ctx && typeof ctx.state === "function") ctx.state({shown: String((data || {}).count || 0)}, {applied: true});
}
"""
_COUNTS = {"criterion": "adding a note counts it",
           "check": {"action": "add", "payload": {"text": "milk"}, "field": "count", "is": "1"}}


def _fill(folder: str, criteria: list, title: str = "Door zz") -> None:
    def put(name, text):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    put("manifest.json", json.dumps({
        "id": WID, "title": title, "keywords": ["door zz"], "screens": "shared", "uses": [],
        "state": {"order": {"items": "items"}, "report": {"shown": {"type": "text:10", "follows": "items", "rest": "0"}}},
        "actions": {"add": {"desc": "add a note", "payload": {"text": "milk"}, "direct": True,
                            "done_when": {"widget": WID, "field": "count", "expect": "present"}}}}))
    put("widget.js", _JS)
    put("data.py", _DATA)
    put("__init__.py", "")
    criteria = [{"id": f"c{n}", "slice": 1, **c} for n, c in enumerate(criteria)]   # one slice unless it says (D6)
    put("acceptance.json", json.dumps({"criteria": criteria}))
    _asked(folder)


def _asked(folder: str) -> None:
    """What the build was asked, with how it fits (INI-083 N6): every draft states it, a draft taken never carries it."""
    with open(os.path.join(folder, "requirements.json"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"requirements": [{"id": "notes", "what": "count his notes", "fit": "rails", "by": "said request"}]}))


@pytest.fixture
def task(tmp_path, monkeypatch):
    """A worker's row on a machine with no browser: its folder, an empty catalog, and the notes its row got."""
    async def none(_pw):
        raise paint.NoBrowser("no browser on this machine")
    notes = []
    monkeypatch.setattr(paint, "_open", none)
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setattr(workdir, "for_task", lambda key: str(tmp_path / "task"))
    monkeypatch.setattr(reports, "session_progress", lambda tid, note="", **_: notes.append(note))
    runtime.invalidate()
    told = []
    monkeypatch.setattr("voice.observer.emit", lambda kind, label, **k: told.append((kind, label, k.get("extra"))))
    rec = types.SimpleNamespace(uid="u1", task_id="t1", notes=notes, told=told)
    yield rec
    paths.forget_modules(WID)
    runtime.invalidate()


def _do(rec, **payload) -> dict:
    assert worker_policy.classify_act("widget_build", payload) == worker_policy.ALLOW
    return asyncio.run(worker_api_widget.run(rec, payload))


def test_the_door_rejects_a_draft_that_does_not_pass_the_check_and_installs_one_that_does(task):
    made = _do(task, verb="draft", id=WID)["result"]
    assert made["new"] is True and made["folder"] == os.path.join(worker_api_widget.drafts_of(task), WID)
    _fill(made["folder"], [dict(_COUNTS, check={**_COUNTS["check"], "is": "5"})])
    refused = _do(task, verb="install", folder=made["folder"])
    assert refused["ok"] is False and "nothing was installed" in refused["error"]
    assert "not met: adding a note counts it" in refused["error"] and paths.dir_for(WID) is None
    _fill(made["folder"], [_COUNTS])
    assert _do(task, verb="check", folder=made["folder"])["ok"] is True and paths.dir_for(WID) is None
    done = _do(task, verb="install", folder=made["folder"])["result"]
    assert done["criteria_met"] == 1 and done["previous_kept"] is False and "paint" in " ".join(done["unchecked"])
    installed = paths.dir_for(WID)
    assert installed == paths.new_dir(WID) and done["revision"] == install.installed_revision(WID)
    said = json.load(open(os.path.join(installed, "acceptance.json"), encoding="utf-8"))["criteria"]
    assert [(c["status"], c["evidence"]) for c in said] == [("met", "count = 1")]
    assert json.load(open(os.path.join(installed, "manifest.json"), encoding="utf-8"))["origin"] == "user"
    assert task.notes == [f"installed widget {WID} ({done['revision']})"]
    assert task.told == [("widget", "installed", {"id": WID, "rev": done["revision"]})]     # the screens: one event


def test_a_criterion_about_what_is_painted_is_not_installed_from_a_machine_with_no_browser(task):
    folder = _do(task, verb="draft", id=WID)["result"]["folder"]
    _fill(folder, [_COUNTS, {"criterion": "the count is painted", "check": {"painted": "Notes: 1"}}])
    refused = _do(task, verb="install", folder=folder)
    assert refused["ok"] is False and "could not be checked" in refused["error"] and paths.dir_for(WID) is None


def test_a_change_keeps_the_copy_he_had_before_it_and_a_draft_taken_before_it_is_refused(task, tmp_path):
    first = _do(task, verb="draft", id=WID)["result"]["folder"]
    _fill(first, [_COUNTS])
    assert _do(task, verb="install", folder=first)["result"]["previous_kept"] is False       # new: nothing before it
    title = lambda *where: json.load(open(os.path.join(*where, "manifest.json"), encoding="utf-8"))["title"]
    previous = os.path.join(paths.generated_root(), "_previous", WID)
    change = install.draft(WID, str(tmp_path / "change"))["folder"]          # a later build changes it…
    stale = install.draft(WID, str(tmp_path / "other"))["folder"]            # …and another takes its draft now
    _fill(change, [_COUNTS], title="Door zz two")
    assert install.install(change)["previous_kept"] is True and title(previous) == "Door zz"
    _fill(change, [_COUNTS], title="Door zz three")                          # the same build installs a second cut:
    again = install.install(change)                                          # the copy kept is still the one he had
    assert again["ok"] is True and again["previous_kept"] is True
    assert title(previous) == "Door zz" and title(paths.dir_for(WID)) == "Door zz three"
    _asked(stale)
    late = install.install(stale)
    assert late["ok"] is False and "changed since this draft was taken" in late["error"]
    assert [w for w, _ in paths.iter_folders() if w.startswith("_")] == []
    assert os.listdir(os.path.join(paths.generated_root(), "_staging")) == []


def test_only_a_draft_of_this_task_reaches_the_door(task, tmp_path):
    outside = tmp_path / "elsewhere" / WID
    outside.mkdir(parents=True)
    _fill(str(outside), [_COUNTS])
    for verb in ("check", "install"):
        refused = _do(task, verb=verb, folder=str(outside))
        assert refused["ok"] is False and "is not a draft of this task" in refused["error"]
    assert _do(task, verb="draft", id="check")["ok"] is False and paths.dir_for(WID) is None
