"""A key only a card's own screen writes is declared ONCE, beside the act's payload (`"screen_only": [...]`), and one
mechanism reads it both ways (INI-083 #649 R1):
- the model is never offered it: it is not in `payload`, so `brief._payload_keys` (and every reader of the declared
  payload) never lists it;
- a model's call that carries it is refused at the model's doors (`contract.would_refuse` → `field_types.screen_key`,
  read by `server_api.brain_action`), silently, nothing done;
- the funnel every caller shares (`contract.undeclared`, `guard`) accepts it, so the card's own button runs.
Any widget gets it by declaring: the test runs over every act of every widget that declares `screen_only`.
Varied: three acts of mensajeria (a list tap, a draft box, a Send), a key the act reads (`text`) and one only an older
screen sends (`at`).
Disarms: `screen_key` answering None → the model's door test is red; `undeclared` without `screen_keys` → the funnel
test is red; a screen key back in `payload` → the offer test is red.
"""
from __future__ import annotations

import asyncio
import json
import os

import pytest

from widgets import brief, contract, field_types, server_api

_ROOT = os.path.dirname(contract.__file__)


def _screen_acts() -> list:
    out = []
    for wid in sorted(os.listdir(_ROOT)):
        path = os.path.join(_ROOT, wid, "manifest.json")
        if not os.path.isfile(path):
            continue
        acts = json.load(open(path, encoding="utf-8")).get("actions") or {}
        for act, spec in (acts.items() if isinstance(acts, dict) else ()):
            for key in sorted(field_types.screen_keys(spec)):
                out.append((wid, act, key, spec, acts))
    return out


CASES = _screen_acts()


def test_some_widget_declares_a_screen_key():
    assert {(w, a) for w, a, *_ in CASES} >= {("mensajeria", "send_draft"), ("mensajeria", "draft"),
                                              ("mensajeria", "open")}


@pytest.mark.parametrize("wid,act,key,spec,acts", CASES, ids=[f"{c[0]}.{c[1]}.{c[2]}" for c in CASES])
def test_a_screen_key_is_never_offered_to_the_model(wid, act, key, spec, acts):
    assert key not in (spec.get("payload") or {}), f"`{key}` is both offered and the screen's own"
    offered = {k for part in brief._payload_keys(acts).split(" ; ") if part.startswith(f"{act}: ")
               for k in part.split(": ", 1)[1].split("·")}
    assert key not in offered


@pytest.mark.parametrize("wid,act,key,spec,acts", CASES, ids=[f"{c[0]}.{c[1]}.{c[2]}" for c in CASES])
def test_the_models_door_refuses_it_and_does_nothing(wid, act, key, spec, acts):
    got = contract.would_refuse(wid, act, {key: "x"})
    assert got and got["error"] == contract.FIELD_UNKNOWN and got["field"] == key and "screen" in got["detail"]
    assert "message" not in got                       # silent: the caller calls again, nothing is said to him


@pytest.mark.parametrize("wid,act,key,spec,acts", CASES, ids=[f"{c[0]}.{c[1]}.{c[2]}" for c in CASES])
def test_the_funnel_every_caller_shares_accepts_it(wid, act, key, spec, acts):
    assert contract.undeclared(wid, act, spec, {key: "x"}) is None
    got = contract.guard(wid, act, {key: "x"})
    assert not (got and got.get("error") == contract.FIELD_UNKNOWN)


def test_brain_action_stops_a_screen_key_before_the_act_runs(monkeypatch):
    ran = []

    async def _dispatch(*a, **k):
        ran.append(a)
        return {"ok": True}
    monkeypatch.setattr(server_api, "_dispatch", _dispatch)
    seen = []
    from voice import observer
    monkeypatch.setattr(observer, "emit", lambda cat, kind, **kw: seen.append((kind, kw.get("extra") or {})))
    got = asyncio.run(server_api.brain_action("mensajeria", "send_draft", {"text": "hola", "contact": "Rowan"}))
    assert got.get("error") == contract.FIELD_UNKNOWN and got.get("field") == "text" and not ran
    assert ("action_refused", "text") in [(k, e.get("field")) for k, e in seen]   # observed at the model's door
