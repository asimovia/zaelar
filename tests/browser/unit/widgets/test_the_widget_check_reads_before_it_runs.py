"""`widgets/check`: one check of a widget FOLDER, a draft included. It reads before it runs, and what it runs,
it runs in a child process over a temporary data container — never in this process, never on his data."""
from __future__ import annotations

import json
import os

import pytest

from widgets import check, store

_DATA = '''
import os
from widgets import store

WID = "zznotas"
__EXTRA__

def view_data(q=""):
    return {"count": len(store.load(WID, {"items": []}).get("items", []))}


def _a_add(payload):
    if os.environ.get("ZZ_TOKEN"):
        raise RuntimeError("a credential reached the draft")
    d = store.load(WID, {"items": []})
    d.setdefault("items", []).append(str(payload.get("text") or ""))
    store.save(WID, d)
    return {"ok": True}


ACTIONS = {"add": _a_add}


def apply_action(action, payload):
    fn = ACTIONS.get(action)
    return fn(payload or {}) if fn else {"ok": False, "error": "unknown_action"}
'''


@pytest.fixture
def draft(tmp_path):
    """A widget nobody installed: a folder under a task's work folder, with one action and its end state."""
    d = tmp_path / "widget" / "zznotas"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({
        "id": "zznotas", "title": "Notas zz", "keywords": ["notas zz"], "screens": "shared", "uses": [],
        "state": {"order": {"items": "items"},
                  "report": {"shown": {"type": "text:10", "follows": "items", "rest": "0"}}},
        "actions": {"add": {"desc": "add a note", "payload": {"text": "milk"}, "direct": True,
                            "done_when": {"widget": "zznotas", "field": "count", "is": "1"}}},
    }), encoding="utf-8")
    (d / "widget.js").write_text(
        "export function render(el, data, ctx){\n  const n = String((data || {}).count || 0);\n  el.textContent = n;\n"
        "  if(ctx && typeof ctx.state === \"function\") ctx.state({shown: n}, {applied: true});\n}\n", encoding="utf-8")
    (d / "data.py").write_text(_DATA.replace("__EXTRA__", ""), encoding="utf-8")
    return d


def _by_name(report: dict) -> dict:
    return {lv["name"]: lv for lv in report["levels"]}


def test_a_draft_passes_and_its_action_ran_on_a_container_of_its_own(draft, monkeypatch):
    monkeypatch.setenv("ZZ_TOKEN", "secret")            # the engine's environment never reaches the draft's code
    report = check.run(str(draft))
    lv = _by_name(report)
    assert report["ok"], check.lines(report)
    assert lv["static"]["status"] == "pass" and lv["data"]["status"] == "pass"
    assert lv["data"]["evidence"]["actions"] == [
        {"action": "add", "ms": lv["data"]["evidence"]["actions"][0]["ms"], "ok": True, "end_state": True}]
    assert not os.path.isdir(os.path.join(store.DATA_DIR, "zznotas"))      # his data folder never saw the run
    assert sorted(os.listdir(draft)) == ["data.py", "manifest.json", "widget.js"]   # and the draft was not written


def test_nothing_of_the_draft_runs_until_it_reads_clean(draft, tmp_path):
    mark = tmp_path / "ran"
    (draft / "data.py").write_text(
        _DATA.replace("__EXTRA__", f"import requests\nopen({str(mark)!r}, 'w').close()"), encoding="utf-8")
    report = check.run(str(draft))
    lv = _by_name(report)
    assert not report["ok"] and "non-stdlib 'requests'" in lv["static"]["problems"][0]
    assert lv["data"]["status"] == lv["syntax"]["status"] == "not_run" and not mark.exists()


def test_an_action_that_does_not_leave_what_it_declares_fails_the_data_level(draft):
    man = json.loads((draft / "manifest.json").read_text(encoding="utf-8"))
    man["actions"]["add"]["done_when"]["is"] = "7"
    (draft / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    lv = _by_name(check.run(str(draft)))
    assert lv["data"]["status"] == "fail" and "declared end state does not hold" in lv["data"]["problems"][0]


def test_a_green_check_shows_what_each_call_returned(draft):
    """A check is how a worker reads what a source answers: its report says what `view_data()` and each action it ran
    RETURNED, green too, cut by a budget that counts the rest — never a criterion written false to read its failure."""
    data = _DATA.replace("__EXTRA__", "").replace('return {"ok": True}',
                                                  'return {"ok": True, "source_said": "temp 21.5 · " + "x" * 900}')
    (draft / "data.py").write_text(data, encoding="utf-8")
    report = check.run(str(draft), upto=1)
    said = "\n".join(check.lines(report))
    assert report["ok"] is True, said
    assert '→ view_data() returned {"count": 0}' in said
    line = next(x for x in said.splitlines() if "→ action `add` returned" in x)
    assert '"source_said": "temp 21.5' in line
    assert "…+" in line and len(line.split("returned ", 1)[1].split("…+")[0]) == check.RETURNED_CHARS


def test_a_criterions_action_shows_what_it_returned(draft):
    (draft / "acceptance.json").write_text(json.dumps({"criteria": [{"id": "add", "slice": 1, "criterion": "a note can be added",
                                                       "check": {"action": "add", "payload": {"text": "tea"}}}]}))
    said = "\n".join(check.lines(check.run(str(draft))))
    assert '→ criterion «a note can be added» returned {"ok": true}' in said, said


@pytest.mark.parametrize("ends_on", [{}, {"field": "count", "is": "1"}, {"painted": "1"}])
def test_a_criterions_action_shows_what_it_returned_whatever_the_check_reads_after(draft, ends_on):
    """A criterion that runs an action says what it returned, whether it ends on the action, a view field or the
    screen (X1: one that also read a `field` dropped it)."""
    (draft / "acceptance.json").write_text(json.dumps({"criteria": [{"id": "add", "slice": 1, "criterion": "a note can be added",
                                                       "check": {"action": "add", "payload": {"text": "tea"},
                                                                 **ends_on}}]}))
    said = "\n".join(check.lines(check.run(str(draft))))
    assert '→ criterion «a note can be added» returned {"ok": true}' in said, said
