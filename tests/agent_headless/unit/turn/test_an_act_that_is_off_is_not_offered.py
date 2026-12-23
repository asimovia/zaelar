"""An act that is off is not offered (INI-103-T2).

Measured on the real sequence (text, real model): for a WhatsApp the model called `a2a_connect {to: <contact>}` and
the door refused it with `a2a_off` — it had been offered a door that was off. The owner of an act declares what must
be running for it (`runs_with` in `declared.json`, `module:function`) and the turn's catalogue reads it
(`acts.catalog`): off, the act is not in the catalogue, so neither in the tools nor in the prefix built from them.

Disarm (seen red): `acts._on` always True → `a2a_connect` offered with A2A off.
"""
from __future__ import annotations

import a2a
from nucleo.conversation_host import acts


def test_an_act_whose_runtime_is_off_is_not_in_the_catalogue_and_is_while_it_runs(monkeypatch):
    declared = {n for n, a in acts.ACTS.items() if a.get("runs_with")}
    assert {"a2a_connect", "a2a_grant"} <= declared, declared
    monkeypatch.setitem(a2a._RUNTIME, "agent", None)
    off = {t.name for t in acts.catalog()}
    assert not declared & off, declared & off
    assert "start_task" in off, "an act that declares nothing is always offered"
    monkeypatch.setitem(a2a._RUNTIME, "agent", object())
    assert declared <= {t.name for t in acts.catalog()}


def test_a_declaration_that_cannot_be_read_offers_nothing(monkeypatch):
    monkeypatch.setitem(acts.ACTS, "w_act", {**acts.ACTS["a2a_connect"], "runs_with": "no_such_module:runtime"})
    assert "w_act" not in {t.name for t in acts.catalog()}
