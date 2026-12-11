"""A reference in a key the act does not read is refused and the declared keys named (INI-083 H5b) — node 4.759.

Tester 08, note 1: the model wrote the row it meant under `query`, `item` or `name` where the act reads `title` or
`contactId`. The declared reference arrived empty, nobody read the undeclared key, and the act's own fallback answered
for it: the agenda moved the meeting in its focus (the dentist), contacts said «not found» and the model gave up.

Now the contract (`contract.undeclared`, scope `irreversible or no ref`) refuses any act whose declared reference
(`refs.id_field_for_action`) arrived empty while a key it does not declare came with it — before anything runs, naming
the field in his language and the keys the act takes, so the caller calls again right. Over every such act of every
manifest, ES and EN, with its disarm. A call whose reference is filled is never refused for an extra key here (an
irreversible act keeps its own rule, node 4.701).
"""
from __future__ import annotations

import json
import pathlib

import pytest

from widgets import contract, refs

ENGINE = pathlib.Path(__file__).resolve().parents[4]


def _acts():
    out = []
    for p in sorted(ENGINE.glob("widgets/*/manifest.json")):
        for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items():
            if not isinstance(spec, dict) or not isinstance(spec.get("payload"), dict):
                continue
            if contract.is_destructive(spec, name) or spec.get("always_leaves") is True or spec.get("fans_out") is True:
                continue                                   # node 4.701 owns those
            key = refs.id_field_for_action(p.parent.name, name)
            if key and key in spec["payload"]:
                out.append((p.parent.name, name, key, sorted(spec["payload"])))
    return out


ACTS = _acts()
IDS = [f"{w}.{a}" for w, a, _k, _f in ACTS]
LINE = {"es": "no sabe leer «zz_ref»", "en": "can't read «zz_ref»"}


def test_the_class_spans_widgets():
    widgets = {w for w, *_ in ACTS}
    assert {"agenda", "contactos"} <= widgets and len(widgets) >= 4, sorted(widgets)


@pytest.mark.parametrize("lang", sorted(LINE))
@pytest.mark.parametrize("wid, action, key, fields", ACTS, ids=IDS)
def test_an_empty_reference_with_an_undeclared_key_is_refused_naming_the_keys(monkeypatch, lang, wid, action, key,
                                                                              fields):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    got = contract.guard(wid, action, {"zz_ref": "el dentista"})
    assert got and got["error"] == contract.FIELD_UNKNOWN and got["field"] == "zz_ref", got
    assert LINE[lang] in got["message"], got
    assert key in got["detail"] and "Nothing was done" in got["detail"], got


@pytest.mark.parametrize("wid, action, key, fields", ACTS, ids=IDS)
def test_a_filled_reference_lets_an_extra_key_through(wid, action, key, fields):
    got = contract.guard(wid, action, {key: "w_uno", "zz_ref": "w_dos"})
    assert (got or {}).get("error") != contract.FIELD_UNKNOWN, got


@pytest.mark.parametrize("payload", [{"query": "dentista", "newTime": "10:00"}, {"item": "dentist", "newTime": "10:00"}])
def test_the_testers_agenda_move_is_refused_not_run_on_the_focus(payload):
    got = contract.guard("agenda", "move_meeting", contract.fold_aliases("agenda", "move_meeting", payload))
    assert got and got["error"] == contract.FIELD_UNKNOWN and "meetingId" in got["detail"], got   # its id (V2-965)


def test_disarm_a_scope_without_the_empty_reference_sees_nothing(monkeypatch):
    monkeypatch.setitem(contract.UNDECLARED_SCOPE, contract.FIELD_UNKNOWN, "irreversible")
    seen = [(w, a) for w, a, _k, _f in ACTS
            if (contract.guard(w, a, {"zz_ref": "x"}) or {}).get("error") == contract.FIELD_UNKNOWN]
    assert not seen, "the class test cannot see a reference dropped into a key nobody reads"
