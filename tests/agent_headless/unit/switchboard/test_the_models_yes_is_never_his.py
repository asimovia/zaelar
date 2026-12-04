"""The model's «yes» is never his: `task_say(is: yes)` decides an inline question only when HIS words in that turn
ARE its declared yes (node 2.1827, CRIT-C13b).

Measured on a sandbox pass (2026-11-27): a list was deleted with no yes of his. `switchboard.act.deliver` REPLACED his
words with the declared answer whenever the manager read them as a yes, so the answer door never saw what he said.
Now `is: yes` counts only when `consent_ask.declared_answer` finds his words to be the row's own yes (its two declared
answers, no word table); anything else runs nothing and closes the question as not confirmed, the held act handed
back to the model (INI-042 E1, node 2.1898: it was «the question stays open», said again turn after turn).

Over every action a manifest declares `confirm` or `fans_out`: words that are not its answer + `is: yes` → nothing
runs; «Sí.» / «Yes.» → it runs; his «no» → it closes without acting.
"""
from __future__ import annotations

import asyncio
import json
import pathlib

import pytest

from tests.agent_headless.unit.heard import heard

from nucleo.cli import worker_api
from nucleo.switchboard import board
from tests.agent_headless.unit.switchboard.test_his_words_reach_a_task_unread_and_its_answer_door_decides import (  # noqa: F401
    _lang, _say_to, door)

ENGINE = pathlib.Path(__file__).resolve().parents[4]
ASKED = sorted((p.parent.name, name) for p in ENGINE.glob("widgets/*/manifest.json")
               for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items()
               if isinstance(spec, dict) and (spec.get("confirm") is True or spec.get("fans_out") is True))
NOT_IT = {"es": "¿cuál era esa?", "en": "which one was that?"}
YES, NO = {"es": "Sí.", "en": "Yes."}, {"es": "no", "en": "no"}


def test_there_are_actions_to_ask_about():
    assert len(ASKED) >= 10, ASKED


@pytest.fixture
def ran(door, monkeypatch):
    got = []

    async def _rerun(uid, entry, text, choice=None):
        got.append(text)
        from nucleo.cli.worker_api_answer import decision    # the door's one read, on its entry, as the real re-run's
        from nucleo.request import inline_answer
        inline_answer._decided(uid, entry, decision(str(entry.get("question") or ""), text, choice, entry.get("options")))
        from nucleo import circuit                 # the door's echo ends the row, as the real re-run's does
        circuit.settle(row=uid, state="done", outcome="ran")
        return {"ok": True}
    from nucleo.request import inline_ask
    monkeypatch.setattr(inline_ask, "rerun", _rerun)
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    return got


def _question(wid: str, action: str) -> dict:
    from nucleo.request import consent_ask
    row, ask = consent_ask.ask_consent(wid, action, {}, f"Shall I {action}?")
    assert row and ask, (wid, action)
    heard(ask)                                              # the gate said it and he spoke after
    return {"key": row, "dispatch": "", "title": action, "state": board.WAITING, "question": f"Shall I {action}?",
            "ask_id": ask, "since": 1}


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_words_that_are_not_its_answer_and_the_models_yes_run_nothing(ran, monkeypatch, wid, action, lang):
    _lang(monkeypatch, lang)
    p = _question(wid, action)
    r = _say_to(p, NOT_IT[lang], monkeypatch, **{"is": "yes"})
    from nucleo.circuit import asker
    assert asker.artefact(p["key"])["decision"] == "no", "the model's yes decided it"       # the door read a no
    assert r.status == "ok" and r.data["done"] == "cancelled" and r.data["not_done"]["action"] == action, r.data
    assert "asked" not in r.data and "says" not in r.data, "the question is never handed back to be said again"


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid, action", ASKED)
def test_his_declared_yes_runs_it_and_a_no_closes_it(ran, monkeypatch, wid, action, lang):
    _lang(monkeypatch, lang)
    p = _question(wid, action)
    assert _say_to(p, YES[lang], monkeypatch).status == "ok"
    assert ran == [YES[lang]], (wid, action, ran)                     # his words, as he said them (P4: no pick)
    q = _question(wid, action)
    assert _say_to(q, NO[lang], monkeypatch).status == "ok"
    assert ran[1:] == [NO[lang]], "his no, as he said it: nothing it held runs"
