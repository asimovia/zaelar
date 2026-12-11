"""A one-shot task for later missed while the agent was down follows its `if_late` — ask (default) | run | drop
(T-later-if-late, operator 2026-12-11; CRIT-T16, node 4.847).

Measured contradiction, pinned first: a one-shot `say`/`goal` row lived until `at + LATE_S`, and `fire` read that
life BEFORE its lateness — so a row missed by more than an hour was settled `done`, «lived out», with nothing told, and
the «too late → it needs him» branch CRIT-T16 states never ran. Now a one-shot's lateness is read first and decided by
its `if_late`, declared once (the `run_at` envelope of `widget_data`, `nucleo/conversation_host/declared.json`):
  · `ask` (default): an act or a goal is not run and the row needs him, one notice saying how late (`needs_you`); a
    `say` row's sentence is told, saying how late — there is nothing to ask about a sentence;
  · `run`: it runs as on time (an act still crosses its exit door: C13 untouched);
  · `drop`: not run, the row ends `cancelled` with why `missed`, and he is told once.
Under `LATE_S` late it runs. Names are invented.

Disarm: read the row's life before its lateness again → the goal row ends `done` silently (red); a goal's question that retains no run → his yes starts nothing (red); no stop on his no → the row runs forever (red).
"""
from __future__ import annotations

import asyncio
import time

import pytest

from nucleo.circuit import later, ledger


class _Lines:
    later_needs_you = "needs you: {what} {when} {why}"
    later_why_late = "late {minutes}"
    later_missed = "missed: {what} {when}"
    later_said_late = "late {minutes}: {say}"


@pytest.fixture
def told(monkeypatch):
    from nucleo.circuit import later_fire, later_goal
    from nucleo.pulse import notices
    from nucleo.request import consent_ask
    seen = {"asked": [], "pushed": [], "notices": [], "goals": []}
    monkeypatch.setattr(later, "_say", lambda: _Lines())
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: (seen["asked"].append(a[3]), ("", "ask-1"))[1])
    monkeypatch.setattr(later_fire, "_push", lambda uid, text: seen["pushed"].append(text))

    async def _notify(title, text, **k):
        seen["notices"].append(text)
        return {"id": 1}
    monkeypatch.setattr(notices, "notify", _notify)
    monkeypatch.setattr(later_goal, "run_goal", lambda uid, row, art, now, **k: seen["goals"].append(uid) or {"ok": True})
    return seen


def _one_shot(does: str, if_late: str = "") -> tuple[str, float]:
    at = time.time() + 120
    spec = time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
    got = later.schedule(does, spec, **{does: f"w_{does} thing"}, **({"if_late": if_late} if if_late else {}))
    assert got.get("ok"), got
    return got["task"], float((ledger.store().artifact_get(got["task"], later.SLOT) or {})["at"])


def test_crit_t16_a_goal_missed_by_hours_needs_him_never_ends_done_in_silence(told):
    uid, at = _one_shot("goal")
    res = asyncio.run(later.fire(uid, now=at + 2 * 3600))
    assert res.get("needs_you"), res
    assert told["goals"] == [] and told["asked"] and "late 120" in told["asked"][0]
    assert ledger.store().task_get(uid)["state"] != "done", "missed while down is never «done»"


def test_the_default_is_declared_once_and_is_ask():
    assert later.if_late("") == "ask" and later.if_late("nonsense") == "ask"
    assert {later.if_late(v) for v in ("ask", "run", "drop")} == {"ask", "run", "drop"}


def test_run_fires_it_as_on_time(told):
    uid, at = _one_shot("goal", "run")
    asyncio.run(later.fire(uid, now=at + 2 * 3600))
    assert told["goals"] == [uid] and told["asked"] == []


def test_drop_ends_it_cancelled_missed_and_tells_him_once(told):
    uid, at = _one_shot("goal", "drop")
    res = asyncio.run(later.fire(uid, now=at + 2 * 3600))
    row = ledger.store().task_get(uid)
    assert res.get("error") == "missed" and told["goals"] == [] and told["asked"] == []
    assert row["state"] == "cancelled" and told["pushed"] == ["missed: w_goal thing " + str(
        (ledger.store().artifact_get(uid, later.SLOT) or {}).get("display") or "")], (row["state"], told["pushed"])


def test_a_say_row_missed_tells_its_sentence_saying_how_late(told):
    uid, at = _one_shot("say")
    asyncio.run(later.fire(uid, now=at + 2 * 3600))
    assert told["notices"] == ["late 120: w_say thing"] and told["asked"] == [], told
    assert ledger.store().task_get(uid)["state"] == "done"


def test_under_an_hour_late_it_runs(told):
    uid, at = _one_shot("goal")
    asyncio.run(later.fire(uid, now=at + 600))
    assert told["goals"] == [uid] and told["asked"] == []


def test_a_one_shot_has_no_life_that_decides_its_lateness():
    uid, _at = _one_shot("goal")
    assert not ledger.store().task_get(uid).get("lives_until"), "its lateness is read at its fire, never a life"


@pytest.fixture
def asked_for_real(monkeypatch):
    """The real question and the real answer door; only the worker's start is watched."""
    from nucleo.circuit import later_fire, later_goal
    started = []
    monkeypatch.setattr(later, "_say", lambda: _Lines())
    monkeypatch.setattr(later_fire, "_push", lambda uid, text: None)
    monkeypatch.setattr(later_goal, "_brief_worker", lambda uid, row, art, failed: started.append(uid) or "w-1")
    return started


def _missed_goal_asked() -> tuple[str, str]:
    uid, at = _one_shot("goal")
    res = asyncio.run(later.fire(uid, now=at + 2 * 3600))
    assert res.get("needs_you") and res.get("ask_id"), res
    return uid, res["ask_id"]


def test_his_yes_to_a_missed_goal_starts_its_worker_once(asked_for_real):
    from nucleo.cli import worker_api
    uid, ask = _missed_goal_asked()
    assert asked_for_real == [], "asked, not run"
    asyncio.run(worker_api.answer(ask, "sí", choice=0))
    assert asked_for_real == [uid], "his yes starts its worker, as on time"
    from nucleo.circuit import later_goal
    assert asyncio.run(later_goal.goal_on_his_yes(uid)).get("error") in ("taken", "not a goal waiting for him")
    assert asked_for_real == [uid], "once"


def test_his_no_to_a_missed_goal_runs_nothing_and_ends_it(asked_for_real):
    from nucleo.cli import worker_api
    uid, ask = _missed_goal_asked()
    asyncio.run(worker_api.answer(ask, "no", choice=1))
    assert asked_for_real == []
    assert ledger.store().task_get(uid)["state"] == "cancelled", "his no ends a timed row: it has no worker to end it"
