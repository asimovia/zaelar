"""A widget made for a user runs inside budgets, applied at the doors that already exist (`widgets/budget.py`): its
state has a size, a hook that ran past its time has ended and saves nothing, its tick has a minimum period and a
duration, its calls outside are counted, its data container has a size. A shipped widget is not bound."""
from __future__ import annotations

import asyncio
import json
import time
import types

import pytest

from connectors import outcome
from widgets import background, budget, paths, runtime, server_api, store, uploads
from widgets.check import budgets as B

WID = "zzbudget"
_DATA = '''
import time
from widgets import store

WID = "zzbudget"


def view_data(q=""):
    return {"count": len(store.load(WID, {"items": []}).get("items", []))}


def _a_slow(payload):
    time.sleep(float(payload.get("s") or 0))
    store.save(WID, {"items": ["late"]})
    return {"ok": True}


ACTIONS = {"slow": _a_slow}


def apply_action(action, payload):
    return ACTIONS[action](payload or {})


def tick():
    _a_slow({"s": 0.4})
'''


@pytest.fixture
def user_widget(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "widgets" / "_data"))
    folder = tmp_path / "widgets" / WID
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"id": WID, "title": "Budget zz", "uses": ["net:api.example.org", "net:other.example.org"]}), encoding="utf-8")
    (folder / "data.py").write_text(_DATA, encoding="utf-8")
    (folder / "__init__.py").write_text("", encoding="utf-8")
    runtime.invalidate()
    assert budget.binds(WID) and not budget.binds("clock")
    yield folder
    paths.forget_modules(WID)
    runtime.invalidate()


def test_a_state_over_its_size_is_not_saved_and_the_last_one_stands(user_widget, monkeypatch):
    monkeypatch.setattr(B, "STATE_BYTES", 2_000)
    store.save(WID, {"items": ["a"]})
    with pytest.raises(budget.Over):
        store.save(WID, {"items": ["x" * 5_000]})
    assert store.load(WID, {}) == {"items": ["a"]}
    budget.state("clock", json.dumps({"items": ["x" * 5_000]}))        # a shipped widget is not bound


def test_an_action_that_runs_past_its_time_has_ended_and_saves_nothing(user_widget, monkeypatch):
    monkeypatch.setattr(server_api, "_TIMEOUT", 0.15)

    async def go():
        res = await server_api._run_widget(WID, "apply_action", "slow", {"s": 0.4})
        await asyncio.sleep(0.6)                                       # its thread reaches `store.save`, late
        return res
    res = asyncio.run(go())
    assert "ended after" in res["error"] and "pending" not in res
    assert store.load(WID, {"items": []}) == {"items": []}
    quick = asyncio.run(server_api._run_widget(WID, "apply_action", "slow", {"s": 0}))
    assert quick == {"ok": True} and store.load(WID, {}) == {"items": ["late"]}


def test_a_tick_has_a_minimum_period_and_a_duration(user_widget, monkeypatch):
    assert budget.tick_period(WID, 5) == B.TICK_MIN_S and budget.tick_period(WID, 300) == 300
    assert budget.tick_period("clock", 5) == 5 and budget.tick_seconds("clock") is None
    monkeypatch.setattr(B, "TICK_SECONDS", 0.1)
    said = []
    monkeypatch.setattr(background, "_emit", lambda label, wid, text="": said.append(label))

    async def go():
        await background._tick_once_paced(WID, "passive")
        await background._tick_once_paced(WID, "passive")              # its thread is still alive: no second cycle
        await asyncio.sleep(0.6)
    asyncio.run(go())
    assert said == ["over", "skip"] and store.load(WID, {"items": []}) == {"items": []}
    assert not [w for w in background._inflight if w.startswith(WID)]


def test_calls_outside_are_counted_per_provider_inside_a_hook(user_widget, monkeypatch):
    monkeypatch.setattr(B, "CALLS_PER_HOUR", 3)
    made = []
    with budget.running(WID, 5):
        for _ in range(3):
            outcome.call(f"{WID}:api.example.org", "get", lambda: made.append(1))
        with pytest.raises(budget.Over):
            outcome.call(f"{WID}:api.example.org", "get", lambda: made.append(1))
        outcome.call(f"{WID}:other.example.org", "get", lambda: made.append(1))      # another provider: its own count
    assert len(made) == 4
    with budget.running("clock", 5):                                   # a shipped widget is not counted
        for _ in range(5):
            outcome.call("clock:api.example.org", "get", lambda: made.append(1))
    assert len(made) == 9


def test_an_upload_that_does_not_fit_the_data_container_is_refused(user_widget, monkeypatch):
    monkeypatch.setattr(B, "DATA_BYTES", 1_000)
    held = store.data_dir(WID)
    with open(f"{held}/big.bin", "wb") as f:
        f.write(b"x" * 900)
    assert budget.container(WID, held, 50) == "" and "over" in budget.container(WID, held, 200)
    assert budget.container("clock", held, 10**12) == ""
    file = types.SimpleNamespace(content_type="image/png", filename="a.png", size=200)
    status, said = asyncio.run(uploads.save(WID, True, file))
    assert status == 413 and "over" in said["error"]
