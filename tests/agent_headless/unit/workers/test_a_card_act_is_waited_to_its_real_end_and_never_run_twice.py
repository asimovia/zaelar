"""A card act that outlives the pool's cut is waited to its REAL end, and the same act asked again while it runs is
the same act — never a second one (INI-083 A13, part b).

Measured (2026-10-28): a sweep over 175 calendar rows ran for minutes; the pool answered «timed out after 8s» and the
thread kept deleting. Told to a worker, «timed out» is an act it runs again while the first still runs. Now:
- `_PENDING` is keyed by the act's IDENTITY (widget, hook, arguments): `_run_widget`, the one door every caller goes
  through, answers a repetition with the SAME `pending` while it runs, without launching it;
- the worker's door (`worker_api_exec._card_act`) waits for what the act finally answered; one that outlives even that
  reaches the worker as data — `still_running` and its token — never a sentence telling it what not to do;
- the agenda's three sweeps are work (a task), one appointment stays direct.
Varied: the same act twice, the same act with another payload, an act that ends late, one that never ends.
Disarms: the token by future again (`id(fut)`) → the repetition runs twice (red); `_card_act` returning the pool's cut
→ red.

Limits:
(a) only a repetition AFTER the pool's 8 s cut is covered: two calls inside the first 8 s are not joined here;
(b) the same act with the same arguments while it runs is ONE act: the second caller gets the first one's result,
    even when it meant to run it again;
(c) the tiny window where an end is collected between `still_running` and the wait is not covered;
(d) arguments that do not serialise to JSON give an unstable identity, so their repetition is not recognised.
"""
from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path

from nucleo.cli import worker_api_exec
from widgets import actions as wactions, server_api

ROOT = Path(__file__).resolve().parents[4]


def _slow_hook(monkeypatch, release: threading.Event, runs: list):
    def _call(wid, fn, args, kwargs, again):
        runs.append(args)
        release.wait(5)
        return {"ok": True, "removed": 175}
    monkeypatch.setattr(server_api, "_call_widget", _call)
    monkeypatch.setattr(server_api, "_TIMEOUT", 0.05)


def test_the_same_act_asked_again_while_it_runs_is_the_same_act(monkeypatch):
    release, runs = threading.Event(), []
    _slow_hook(monkeypatch, release, runs)

    async def scenario():
        first = await server_api._run_widget("agenda", "apply_action", "clear_all", {"day": "2026-12-07"})
        again = await server_api._run_widget("agenda", "apply_action", "clear_all", {"day": "2026-12-07"})
        other = await server_api._run_widget("agenda", "apply_action", "clear_all", {"day": "2026-12-08"})
        release.set()
        real = await server_api.wait_pending(first["pending"])
        await server_api.wait_pending(other["pending"])
        return first, again, other, real
    first, again, other, real = asyncio.run(scenario())
    assert first["pending"] == again["pending"] and again["still_running"] is True
    assert other["pending"] != first["pending"]
    assert len(runs) == 2, runs                       # the repetition was never launched; another payload was
    assert real == {"ok": True, "removed": 175} and first["pending"] not in server_api._PENDING


def test_the_workers_door_hands_back_what_the_act_finally_answered(monkeypatch):
    release, runs = threading.Event(), []
    _slow_hook(monkeypatch, release, runs)

    async def _brain(wid, act, payload):
        return await server_api._run_widget(wid, "apply_action", act, payload)
    monkeypatch.setattr(server_api, "brain_action", _brain)

    async def scenario():
        task = asyncio.create_task(worker_api_exec._card_act(None, "agenda", "clear_all", {}))
        await asyncio.sleep(0.2)
        assert not task.done(), "the door is still waiting: nothing is told while the act runs"
        release.set()
        return await task
    assert asyncio.run(scenario()) == {"ok": True, "removed": 175}


def test_an_act_that_outlives_the_wait_reaches_the_worker_as_data(monkeypatch):
    async def _cut(wid, act, payload):
        return {"error": "timed out", "pending": "agenda:apply_action:ab12"}

    async def _never(token, timeout=None):
        return None
    monkeypatch.setattr(server_api, "brain_action", _cut)
    monkeypatch.setattr(server_api, "wait_pending", _never)
    res = asyncio.run(worker_api_exec._card_act(None, "agenda", "clear_all", {}))
    assert res["still_running"] is True and res["pending"] == "agenda:apply_action:ab12", res


def test_the_agendas_sweeps_are_work_and_one_appointment_stays_direct():
    acts = json.loads((ROOT / "widgets/agenda/manifest.json").read_text())["actions"]
    for name in ("clear_all", "clear_range", "dedupe_meetings"):
        assert not wactions.direct(acts[name], name, acts), f"{name} reaches one remote call per row: a task"
    assert wactions.direct(acts["add_meeting"], "add_meeting", acts)
