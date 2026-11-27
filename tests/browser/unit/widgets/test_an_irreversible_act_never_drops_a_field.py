"""An irreversible act never drops a field it does not read (V2-950 S0) — node 4.701.

Sandbox pass 9: a worker sent a timed WhatsApp as `{"when": "2026-11-28 10:12"}`. `send_to` declared `at`, so `when`
was read by nobody: the question went out with no time and «Sí.» sent the message at once. A synonym the table did not
fold yet is the next incident, whatever the act.

Now the contract refuses (`contract.undeclared`, one rule with the value rule of node 4.671, its scope as data), before
anything is asked or done, an IRREVERSIBLE act (it removes, leaves the machine or fans out) whose call carries a field
its manifest neither declares nor folds as a synonym — naming the field, in his
language, so the caller calls again with the declared one. Over every such act of every manifest, ES and EN, with its
disarm. The keys the engine adds itself (the order's name, a composer's ref, the exit door's citation) are not his.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from widgets import contract

ENGINE = pathlib.Path(__file__).resolve().parents[4]
IRREVERSIBLE = sorted(
    (p.parent.name, name, sorted(spec.get("payload") or {}))
    for p in ENGINE.glob("widgets/*/manifest.json")
    for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items()
    if isinstance(spec, dict) and (contract.is_destructive(spec, name) or spec.get("always_leaves") is True
                                   or spec.get("fans_out") is True))
IDS = [f"{w}.{a}" for w, a, _f in IRREVERSIBLE]
LINE = {"es": "no sabe leer «zz_unheard»", "en": "can't read «zz_unheard»"}


def _call(fields: list[str], **more) -> dict:
    return {**{k: "w_uno" for k in fields}, **more}


def test_there_are_irreversible_acts():
    assert len(IRREVERSIBLE) >= 20, IRREVERSIBLE


@pytest.mark.parametrize("lang", sorted(LINE))
@pytest.mark.parametrize("wid, action, fields", IRREVERSIBLE, ids=IDS)
def test_a_field_it_does_not_read_is_refused_and_named(monkeypatch, lang, wid, action, fields):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    got = contract.guard(wid, action, _call(fields, zz_unheard="w_dos"))
    assert got and got["error"] == contract.FIELD_UNKNOWN and got["field"] == "zz_unheard", got
    assert LINE[lang] in got["message"] and "zz_unheard" in got["detail"], got
    assert (contract.would_refuse(wid, action, _call(fields, zz_unheard="w_dos")) or {}).get("error") \
        == contract.FIELD_UNKNOWN, "refused before anyone is asked"


@pytest.mark.parametrize("wid, action, fields", IRREVERSIBLE, ids=IDS)
def test_its_own_fields_a_synonym_and_the_engines_keys_pass(wid, action, fields):
    syn = next(({a: "w_uno"} for k in fields for a in contract._ALIASES.get(k, ()) if a not in fields), {})
    got = contract.guard(wid, action, _call(fields, **syn, **{contract.ORDER_REF: "o1", "_work": True}))
    assert (got or {}).get("error") != contract.FIELD_UNKNOWN, got


def test_disarm_a_guard_that_reads_no_unknown_field_is_seen(monkeypatch):
    monkeypatch.setitem(contract.UNDECLARED_SCOPE, contract.FIELD_UNKNOWN, "no act")      # the field rule over nothing
    seen = [(w, a) for w, a, f in IRREVERSIBLE
            if (contract.guard(w, a, _call(f, zz_unheard="w_dos")) or {}).get("error") == contract.FIELD_UNKNOWN]
    assert not seen, "the class test cannot see a field dropped in silence"
