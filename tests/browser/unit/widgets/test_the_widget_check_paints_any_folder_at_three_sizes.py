"""Level 3 of `widgets/check`: the folder's real `widget.js`, mounted and measured at three sizes — a shipped
widget and one that lives nowhere in the catalog alike. No browser on the machine is `unchecked`, never `pass`."""
from __future__ import annotations

import json
import os

import pytest

from widgets import check, paths
from widgets.check import paint

_JS = """export function render(el, data, ctx){
  el.className = "zzp";
  el.innerHTML = "";
  const b = document.createElement("div");
  b.style.cssText = "__STYLE__";
  b.textContent = "Notes " + String((data || {}).count || 0);
  el.appendChild(b);
  if(ctx && typeof ctx.state === "function") ctx.state({shown: String((data || {}).count || 0)}, {applied: true});
}
"""


@pytest.fixture
def user_widget(tmp_path):
    """A widget of the user's: a folder outside the engine's source, with client code only."""
    d = tmp_path / "_user" / "zzpaint"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({
        "id": "zzpaint", "title": "Paint zz", "keywords": ["paint zz"], "screens": "shared", "uses": [],
        "state": {"static": "a fixture whose face nothing moves"}, "size": {"w": 400, "h": 260}}), encoding="utf-8")
    (d / "widget.js").write_text(_JS.replace("__STYLE__", "padding:16px;font-size:15px"), encoding="utf-8")
    return d


def _paint(folder, shots) -> dict:
    lv = check.run(str(folder), shots=str(shots))["levels"][3]
    if lv["status"] == "unchecked":
        pytest.skip(lv["unchecked"][0])
    return lv


def test_a_shipped_widget_is_painted_at_three_sizes_with_a_screenshot_each(tmp_path):
    lv = _paint(os.path.join(paths.BUILTIN_ROOT, "clock"), tmp_path)
    assert lv["status"] == "pass", lv["problems"]
    assert [lv["evidence"][s]["size"] for s in ("phone", "card", "maximized")] == [[390, 844], [380, 240], [1400, 900]]
    assert all(os.path.getsize(lv["evidence"][s]["shot"]) > 0 for s in lv["evidence"])


def test_a_users_widget_is_painted_too_and_says_the_state_it_painted(user_widget, tmp_path):
    lv = _paint(user_widget, tmp_path)
    assert lv["status"] == "pass", lv["problems"]
    assert lv["evidence"]["phone"]["state"] == {"shown": "0"}


def test_a_widget_that_pushes_the_phone_sideways_fails_and_names_the_size(user_widget, tmp_path):
    (user_widget / "widget.js").write_text(_JS.replace("__STYLE__", "width:900px;font-size:15px"), encoding="utf-8")
    lv = _paint(user_widget, tmp_path)
    assert lv["status"] == "fail" and any(p.startswith("phone: ") for p in lv["problems"])
    assert not any(p.startswith("maximized: ") for p in lv["problems"])


def test_a_machine_without_a_browser_says_unchecked(user_widget, tmp_path, monkeypatch):
    async def none(_pw):
        raise paint.NoBrowser("no browser on this machine")
    monkeypatch.setattr(paint, "_open", none)
    report = check.run(str(user_widget), shots=str(tmp_path))
    assert report["ok"] and report["levels"][3]["status"] == "unchecked"
    assert report["unchecked"] == ["paint: no browser on this machine"]
