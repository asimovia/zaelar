"""A key typed `day` or `notice` carries its type on the key line, and a notice its form (node 4.768).

Measured (Tester on #665, real model): the notice lead with its hour (`1d 20:00`) existed and was written 0 of 16
times. No reader told the model the form of a notice; the per-manifest prose said it for one widget only, and the
refusal of a notice did not name the lead with its hour. 35 of 40 first calls carrying a day were refused.

Class: a notice relative to its item becomes a date the model computes. Owner: the `notice` type (`field_types`).
1. The type declares its form ONCE (`NOTICE_FORM`): as he said it — relative to its item, a lead (with its hour in
   whole days); an hour on its day; a day he NAMED, a day field.
2. The one key-line renderer (`field_types.key_line`) marks each key typed `day`/`notice` beside the key (never in
   it), read by the manager's brief (`brief._payload_keys`) and the worker's card (`widget_card.card`). Either one
   carries `NOTICE_FORM` once, and only when a notice key is offered.
3. The notice refusal (`model_form`) opens with the same `NOTICE_FORM`.

Varied: every action that any manifest types `day` or `notice`, read from the declarations; an act with no typed key
(no mark, no form); a key typed with a list of values beside a notice; the brief with several notice acts (the form once). Disarms seen red: the mark out of the key
line; the form out of the brief; the form out of the worker's card; the form out of the refusal.
"""
from __future__ import annotations

from widgets import brief, field_types, runtime
from nucleo.workers import widget_card


def _typed_acts() -> list[tuple[str, str, dict]]:
    out = []
    for wid in [w.get("id") for w in runtime.catalog() if w.get("id")]:
        for act, spec in ((runtime.get(wid) or {}).get("actions") or {}).items():
            types = (spec or {}).get("types") or {}
            if any(types.get(k) in (field_types.DAY, field_types.NOTICE) for k in (spec or {}).get("payload") or {}):
                out.append((wid, act, spec))
    return out


def test_the_notice_form_says_a_relative_notice_is_a_lead_and_a_named_day_a_day():
    f = field_types.NOTICE_FORM
    assert "as he said it" in f and "relative to its item, a lead" in f and "`1d 20:00`" in f and "NAMED" in f, f


def test_every_typed_key_is_marked_beside_its_key_on_the_brief_and_the_card():
    acts, checked = _typed_acts(), 0
    for wid, act, spec in acts:
        types, pay = spec["types"], spec["payload"]
        line = brief._payload_keys({act: {**spec, "direct": True}})    # "" for an internal op / a row verb: not offered
        card = widget_card.card(wid)["result"]
        for k in pay:
            if types.get(k) in (field_types.DAY, field_types.NOTICE):
                assert not line or f"{k} ({types[k]})" in line, (wid, act, k, line)
                assert card["actions"][act]["fields"][k].startswith(f"({types[k]}) "), (wid, act, k)
        has = field_types.NOTICE in {types.get(k) for k in pay}
        assert (field_types.NOTICE_FORM in line) == (has and bool(line)) and line.count(field_types.NOTICE_FORM) <= 1, (wid, act, line)
        assert ("notice_form" in card) or not has, (wid, act)
        checked += 1
    assert acts and checked == len(acts)


def test_an_act_with_no_typed_key_gets_no_mark_and_no_form():
    acts = {"add": {"direct": True, "payload": {"title": "…", "when": "…"}}}
    assert brief._payload_keys(acts) == "add: title·when"


def test_a_key_typed_with_a_list_of_values_is_read_as_unmarked():
    acts = {"set": {"direct": True, "payload": {"mode": "…", "at": "…"}, "types": {"mode": ["a", "b"], "at": "notice"}}}
    assert brief._payload_keys(acts) == f"set: mode·at (notice) — {field_types.NOTICE_FORM}"


def test_the_form_comes_once_for_several_notice_acts():
    spec = {"direct": True, "payload": {"title": "…", "at": "…"}, "types": {"at": "notice"}}
    line = brief._payload_keys({"a": spec, "b": spec})
    assert line.count(field_types.NOTICE_FORM) == 1 and line.startswith("a: title·at (notice) ; b: title·at (notice)")


def test_the_notice_refusal_opens_with_the_form():
    acts = [(w, a, s) for w, a, s in _typed_acts() if field_types.NOTICE in s["types"].values()]
    for wid, act, spec in acts:
        key = next(k for k, t in spec["types"].items() if t == field_types.NOTICE)
        got = field_types.model_form(wid, act, {key: "2027-01-14T20:00"})
        assert got and field_types.NOTICE_FORM in got["detail"], (wid, act, got)
    assert acts
