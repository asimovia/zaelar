"""The receipt of a question is its gate's line, tied to its row (node 2.1881, V2-950 P2; tests 30 and 32).

Test 30 — over every action a manifest declares `confirm` or `fans_out`, plus the three questions that are not a
card's data-op (delete a card, restore it, join a cluster), in Spanish and English: the manager's one receipt of an act
that waits (`acts._asked`), as the host hands it over (`_with_done`, `_unsaid`), carries the question asked on the row
as its gate's line (`says: door`, `asked`) and that row's `ask_id` — the same act asked again, the same question and
label. The manager says it as is (`tests/conversation/unit/test_the_gate_says_the_question.py`).

There is no start question (INI-098 N2): `ask` is no field of `start_task`, and a call that still carries one parks
no question and starts nothing on its own — his words decide, like any start.
"""
from __future__ import annotations

import asyncio
import json
import pathlib

import pytest

from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.conversation_host import acts, acts_tasks
from nucleo.request import consent_ask

ENGINE = pathlib.Path(__file__).resolve().parents[4]
ASKED = sorted((p.parent.name, name) for p in ENGINE.glob("widgets/*/manifest.json")
               for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items()
               if isinstance(spec, dict) and (spec.get("confirm") is True or spec.get("fans_out") is True))
OTHERS = [("meteo", "delete", None), ("meteo", "restore", None),
          ("clusters", "cluster", {"action": "connect_cluster", "payload": {"name": "arena"}})]
ANSWERS = {"es": ["Sí", "No"], "en": ["Yes", "No"]}
OFFER = {"es": ("repasa el informe trimestral y deja las cifras cuadradas", "¿Repaso el informe y cuadro las cifras?"),
         "en": ("go over the quarterly report and square the figures", "Shall I go over the report and square the figures?")}


@pytest.fixture(params=sorted(ANSWERS))
def lang(request, monkeypatch):
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS[request.param]))
    return request.param


def _receipt(wid, action, question, **kw):
    """The receipt the manager receives for an act that waits: the one receipt, as the host hands it over."""
    return acts._unsaid(acts._with_done("widget_action", acts._asked(wid, action, {}, question, **kw)))


def _open_ask(ask_id: str) -> dict:
    return next(a for a in worker_api.open_asks() if a["ask_id"] == ask_id)


def test_there_are_acts_that_ask():
    assert len(ASKED) >= 10, ASKED


@pytest.mark.parametrize("wid,action", ASKED + [(w, k) for w, k, _o in OTHERS],
                         ids=[f"{w}.{a}" for w, a in ASKED] + [k for _w, k, _o in OTHERS])
def test_the_receipt_is_the_rows_question_as_its_gates_line(lang, wid, action):
    op = next((o for w, k, o in OTHERS if (w, k) == (wid, action)), None)
    kw = {"kind": action, "op": op} if any((w, k) == (wid, action) for w, k, _o in OTHERS) else {}
    question = f"¿{action}? / {action}?"
    got = _receipt(wid, action, question, **kw)
    assert got.status == "ok" and got.data["says"] == "door" and got.data["asked"] == question, got.data
    a = _open_ask(got.data["ask_id"])
    assert a["question"] == question, "the line said is the row's own question"
    again = _receipt(wid, action, question, **kw)
    assert again.data["ask_id"] == got.data["ask_id"] and again.data["says"] == "door", "asked again: the same row"


@pytest.fixture
def launched(monkeypatch):
    got: list = []
    monkeypatch.setattr("nucleo.acts.errand.escalate_to_slowbrain",
                        lambda req, context=None: got.append((req, context)) or 1)
    return got


@pytest.mark.parametrize("typed", [{}, {"kind": "generic", "class": "none"}], ids=["bare", "typed"])
def test_a_stale_offer_field_parks_no_question_and_starts_nothing(lang, launched, monkeypatch, typed):
    """Disarm: the typed-offer branch back in `acts_tasks._start` (an `ask` parked through `confirm`) → an open ask
    with our question → red."""
    from nucleo.request import asked
    monkeypatch.setattr(asked, "read", lambda *a, **k: asked.NOT_REQUESTED)     # a remark of his: no order
    request, question = OFFER[lang]
    got = acts_tasks._start({"request": request, "ask": question, **typed})
    from nucleo.request import kind as _kind
    if _kind.judged({_kind.KEY: {"choice": typed.get("kind"), "confidence": 1.0}} if typed.get("kind") else {}):
        assert got.status == "refused" and not launched, got.data
    # INI-103-T2: elsewhere the model's call is the order — but the offer field still parks nothing
    assert not any(a["question"] == question for a in worker_api.open_asks()), "our question parked on a row"


def test_the_start_call_declares_no_offer_field():
    spec = json.loads((ENGINE / "nucleo/conversation_host/declared.json").read_text("utf-8"))
    start = next(v for k, v in _walk(spec) if k == "start_task")
    assert "ask" not in (start.get("schema") or {}).get("properties", {}), "the offer field is declared again"


def _walk(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k, v
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)
