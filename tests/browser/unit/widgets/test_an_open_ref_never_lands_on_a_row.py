"""INI-083 H5, the navigation fire test's C-6: «la plaza Mayor de Segovia» landed on his stored «plaza Mayor de
Cercedilla». A draft's `ref` says what its key takes, and the check proves it:

- level 0: a CLOSED `ref` names a row the widget publishes (`ref_index`) — with no rows published it could never be
  one, so the draft is refused with the two declarations to choose from;
- level 1: an action whose `ref` is OPEN is called through the door (`refs.resolve`, then the action) with a value
  that is NOT a row — a row's own name plus a word no row has — and must not act on that row.

Varied: ES and EN rows; a widget that resolves the words itself (passes), one that matches them onto a stored row by
its words (fails), one whose answer names that row's id only under ANOTHER field (passes: the id field is read,
never any text), a closed `ref` with and without rows.
"""
from __future__ import annotations

import json

import pytest

from widgets import check

ROWS = {"es": "plaza Mayor de Cercedilla", "en": "Union Square Garage"}

_DATA = '''
from widgets import store

WID = "zzruta"
PLACES = [{"id": "p1", "label": __LABEL__}]


def view_data(q=""):
    return {"to": store.load(WID, {}).get("to", "")}


def ref_index():
    return [{"id": p["id"], "label": p["label"], "field": "to"} for p in PLACES]


def _a_go(payload):
    words = str(payload.get("to") or "")
    __RESOLVE__
    store.save(WID, {"to": to})
    return {"ok": True, "to": to}


ACTIONS = {"go": _a_go}


def apply_action(action, payload):
    fn = ACTIONS.get(action)
    return fn(payload or {}) if fn else {"ok": False, "error": "unknown_action"}
'''

#: the widget's own reading of his words: a free address it keeps as said ...
AS_SAID = "to = words"
#: ... or the class: a stored place whose words the value shares (the pass-1 widget's `_match`)
BY_WORDS = ("to = next((p['id'] for p in PLACES if set(p['label'].lower().split()) <= set(words.lower().split())),"
            " words)")


def _draft(tmp_path, lang: str, resolve: str, ref) -> str:
    d = tmp_path / "widget" / "zzruta"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({
        "id": "zzruta", "title": "Ruta zz", "keywords": ["ruta zz"], "screens": "shared", "uses": [],
        "state": {"order": {"to": "to"}, "report": {"shown": {"type": "text:40", "follows": "to", "rest": ""}}},
        "collections": {"places": {"id": "to", "label": "to", "from": "view", "ops": ["list"]}},   # a closed ref keys a collection (V2-965)
        "actions": {"go": {"desc": "route to a place", "payload": {"to": "a place"}, "direct": True, "ref": ref,
                           "done_when": {"widget": "zzruta", "field": "to", "expect": "changed"}}},
    }), encoding="utf-8")
    (d / "widget.js").write_text(
        "export function render(el, data, ctx){\n  const t = String((data || {}).to || '');\n  el.textContent = t;\n"
        "  if(ctx && typeof ctx.state === \"function\") ctx.state({shown: t}, {applied: true});\n}\n", encoding="utf-8")
    (d / "data.py").write_text(_DATA.replace("__LABEL__", repr(ROWS[lang])).replace("__RESOLVE__", resolve),
                               encoding="utf-8")
    return str(d)


def _level(report: dict, name: str) -> dict:
    return next(lv for lv in report["levels"] if lv["name"] == name)


@pytest.mark.parametrize("lang", sorted(ROWS))
def test_an_open_ref_the_widget_resolves_itself_passes(tmp_path, lang):
    report = check.run(_draft(tmp_path, lang, AS_SAID, {"key": "to", "open": True}), upto=1)
    assert report["ok"], check.lines(report)


@pytest.mark.parametrize("lang", sorted(ROWS))
def test_an_open_ref_that_lands_on_a_row_by_its_words_is_refused(tmp_path, lang):
    report = check.run(_draft(tmp_path, lang, BY_WORDS, {"key": "to", "open": True}), upto=1)
    problems = _level(report, "data")["problems"]
    assert not report["ok"] and any("is not a row, and it acted on the row" in p for p in problems), problems


@pytest.mark.parametrize("lang", sorted(ROWS))
def test_a_row_id_named_under_another_field_is_not_a_landing(tmp_path, lang):
    folder = _draft(tmp_path, lang, AS_SAID, {"key": "to", "open": True})
    data = tmp_path / "widget" / "zzruta" / "data.py"
    data.write_text(data.read_text().replace('return {"ok": True, "to": to}', 'return {"ok": True, "to": to, "near": "p1"}'),
                    encoding="utf-8")
    report = check.run(folder, upto=1)
    assert report["ok"], check.lines(report)


@pytest.mark.parametrize("lang", sorted(ROWS))
def test_a_closed_ref_with_no_rows_published_is_refused_at_level_0(tmp_path, lang):
    folder = _draft(tmp_path, lang, AS_SAID, "to")
    data = (tmp_path / "widget" / "zzruta" / "data.py")
    data.write_text(data.read_text().replace("def ref_index", "def _no_rows"), encoding="utf-8")
    report = check.run(folder, upto=1)
    problems = _level(report, "static")["problems"]
    # the row contract says it first (`widgets/check/ids.py`, V2-965 P3): a closed ref with no rows in screen order
    assert not report["ok"] and any("publishes no `ref_index`" in p for p in problems), problems


def test_a_closed_ref_over_published_rows_reads_clean(tmp_path):
    report = check.run(_draft(tmp_path, "es", AS_SAID, "to"), upto=0)
    assert report["ok"], check.lines(report)
