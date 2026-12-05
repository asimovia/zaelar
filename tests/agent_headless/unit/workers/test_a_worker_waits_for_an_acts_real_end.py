"""INI-083 A13 — a card's act that outlives the pool's cut is waited to its REAL end at the worker's door.

Measured (2026-10-28): a sweep over 175 calendar rows ran for minutes; the pool answered «timed out after 8s» and the
thread kept deleting. Told to a worker, «timed out» is an act it runs again while the first still runs. So the worker's
door waits for what the act finally answered, and the sweeps themselves are work: the manager opens them as a task.
"""
import asyncio
import json
import threading
from pathlib import Path

from nucleo.cli import worker_api_exec
from widgets import actions as wactions, server_api

ROOT = Path(__file__).resolve().parents[4]


def test_the_workers_door_hands_back_what_the_act_finally_answered(monkeypatch):
    release = threading.Event()

    async def scenario():
        loop = asyncio.get_running_loop()
        fut = loop.run_in_executor(None, lambda: (release.wait(5), {"ok": True, "removed": 175})[1])
        server_api._PENDING["agenda:apply_action:1"] = fut

        async def _cut(wid, act, payload):
            return {"error": "widget 'agenda' timed out after 8s", "pending": "agenda:apply_action:1"}
        monkeypatch.setattr(server_api, "brain_action", _cut)
        task = asyncio.create_task(worker_api_exec._card_act(None, "agenda", "clear_all", {}))
        await asyncio.sleep(0.05)
        assert not task.done(), "the door is still waiting: nothing is told while the act runs"
        release.set()
        return await task
    assert asyncio.run(scenario()) == {"ok": True, "removed": 175}


def test_an_act_that_never_answers_is_told_as_running_and_never_to_be_repeated(monkeypatch):
    async def scenario():
        async def _cut(wid, act, payload):
            return {"error": "timed out", "pending": "agenda:apply_action:2"}

        async def _never(token, timeout=None):
            return None
        monkeypatch.setattr(server_api, "brain_action", _cut)
        monkeypatch.setattr(server_api, "wait_pending", _never)
        return await worker_api_exec._card_act(None, "agenda", "clear_all", {})
    res = asyncio.run(scenario())
    assert res["ok"] is False and res["still_running"] is True and "Do NOT run it again" in res["error"]


def test_the_agendas_sweeps_are_work_and_one_appointment_stays_direct():
    acts = json.loads((ROOT / "widgets/agenda/manifest.json").read_text())["actions"]
    for name in ("clear_all", "clear_range", "dedupe_meetings"):
        assert not wactions.direct(acts[name], name, acts), f"{name} reaches one remote call per row: a task"
    assert wactions.direct(acts["add_meeting"], "add_meeting", acts)


def test_the_bridge_gives_a_cards_act_the_time_its_real_end_takes():
    from nucleo.cli import bridge
    assert bridge.wait_for("widget_data", 30) > server_api._PENDING_WAIT and bridge.wait_for("read_widget", 30) == 30
