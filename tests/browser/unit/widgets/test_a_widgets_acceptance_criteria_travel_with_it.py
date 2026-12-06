"""A widget's acceptance criteria live in its folder (`acceptance.json`), are checked by level 4 of `widgets/check`
with evidence, and are read by the circuit's verdict as the widget's `acceptance` collection."""
from __future__ import annotations

import json

import pytest

from widgets import acceptance, check, paths, rows, runtime
from widgets.check import paint

_DATA = '''
from widgets import store

WID = "zzaccept"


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
  const n = String((data || {}).count || 0);
  el.className = "zza";
  el.innerHTML = "";
  const b = document.createElement("div");
  b.style.cssText = "padding:16px;font-size:15px";
  b.textContent = "Notes: " + n;
  el.appendChild(b);
  if(ctx && typeof ctx.state === "function") ctx.state({shown: n}, {applied: true});
}
"""
_CRITERIA = [
    {"criterion": "adding a note counts it",
     "check": {"action": "add", "payload": {"text": "milk"}, "field": "count", "is": "1"}},
    {"criterion": "the count is painted", "check": {"action": "add", "payload": {"text": "eggs"}, "painted": "Notes: 2"}},
    {"criterion": "it says the count it shows", "check": {"state": "shown", "is": "2"}},
    {"criterion": "with no network it still answers", "check": {"offline": True, "field": "count", "expect": "present"}},
]


def _write(folder, criteria):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_text(json.dumps({
        "id": "zzaccept", "title": "Accept zz", "keywords": ["accept zz"], "screens": "shared", "uses": [],
        "state": {"order": {"items": "items"}, "report": {"shown": {"type": "text:10", "follows": "items", "rest": "0"}}},
        "actions": {"add": {"desc": "add a note", "payload": {"text": "milk"}, "direct": True,
                            "done_when": {"widget": "zzaccept", "field": "count", "expect": "present"}}},
    }), encoding="utf-8")
    (folder / "widget.js").write_text(_JS, encoding="utf-8")
    (folder / "data.py").write_text(_DATA, encoding="utf-8")
    (folder / "__init__.py").write_text("", encoding="utf-8")
    criteria = [{"id": f"c{n}", "slice": 1, **c} for n, c in enumerate(criteria)]   # one slice (D6)
    (folder / "acceptance.json").write_text(json.dumps({"criteria": criteria}), encoding="utf-8")
    return folder


def _accept(folder, tmp_path) -> dict:
    report = check.run(str(folder), shots=str(tmp_path / "shots"))
    assert report["levels"][0]["status"] == "pass", report["levels"][0]["problems"]
    return report["levels"][4]


def test_each_criterion_is_checked_with_evidence_on_data_and_on_the_screen(tmp_path):
    lv = _accept(_write(tmp_path / "widget" / "zzaccept", _CRITERIA), tmp_path)
    got = {r["criterion"]: (r["status"], r["evidence"]) for r in lv["evidence"]["criteria"]}
    if lv["status"] == "unchecked":
        pytest.skip("no browser on this machine")
    assert lv["status"] == "pass", lv["problems"]
    assert got["adding a note counts it"] == ("met", "count = 1")
    assert got["the count is painted"][0] == "met" and "phone" in got["the count is painted"][1]
    assert got["it says the count it shows"] == ("met", "state shown = '2'")
    assert got["with no network it still answers"] == ("met", "count = 2")


def test_a_criterion_that_does_not_hold_fails_the_level_and_one_with_no_check_is_never_run(tmp_path):
    wrong = [dict(_CRITERIA[0], check={**_CRITERIA[0]["check"], "is": "5"})]
    lv = _accept(_write(tmp_path / "a" / "zzaccept", wrong), tmp_path)
    assert lv["status"] == "fail" and lv["problems"] == ["not met: adding a note counts it — count = 1"]
    report = check.run(str(_write(tmp_path / "b" / "zzaccept", [{"criterion": "it is nice", "check": {}}])))
    assert "has no check that can be run" in report["levels"][0]["problems"][0]


def test_with_no_browser_a_painted_criterion_is_unchecked_never_met(tmp_path, monkeypatch):
    async def none(_pw):
        raise paint.NoBrowser("no browser on this machine")
    monkeypatch.setattr(paint, "_open", none)
    lv = _accept(_write(tmp_path / "widget" / "zzaccept", _CRITERIA), tmp_path)
    got = {r["criterion"]: r["status"] for r in lv["evidence"]["criteria"]}
    assert lv["status"] == "unchecked"
    assert got == {"adding a note counts it": "met", "the count is painted": "unchecked",
                   "it says the count it shows": "unchecked", "with no network it still answers": "met"}


def test_the_verdict_reads_the_installed_widgets_criteria_as_its_collection(tmp_path, monkeypatch):
    from nucleo.circuit import verify
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    runtime.invalidate()
    try:
        said = [{"criterion": c["criterion"], "check": c["check"], "status": "met", "evidence": "…", "date": "2026-12-04"}
                for c in _CRITERIA]
        folder = _write(tmp_path / "widgets" / "zzaccept", said)
        end = acceptance.done_when("zzaccept")
        assert verify.check(end) is True
        assert [r["status"] for r in rows.select("zzaccept", "acceptance", None)] == ["met"] * 4
        assert rows.plan("zzaccept", "put", {"collection": "acceptance", "row": {"criterion": "x", "status": "met"}})["ok"] is False
        said[2]["status"] = "unmet"
        _write(folder, said)
        assert verify.check(end) is False
        (folder / "acceptance.json").unlink()
        assert verify.check(end) is not True and "acceptance" not in rows.declared("zzaccept")
    finally:
        paths.forget_modules("zzaccept")
        runtime.invalidate()
