"""Measure the loop's write paths while an independent transaction holds the writer."""
import asyncio
import threading
import time
from types import SimpleNamespace

import psutil
import pytest

from memory import api, db, lock_watch, tasks_store
from nucleo.cli import worker_api
from nucleo.energy import lease, meter
from nucleo.workers.session_finish import _closing
from tests.agent_headless.unit.workers import session_door
from nucleo.workers import task_files


@pytest.mark.parametrize("first,delay", [("lease", 0), ("lease", 1.25), ("artifact", 1.25)])
def test_loop_progress_during_write_contention(tmp_path, monkeypatch, first, delay):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "probe.db"))
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    db.reset_db()
    store = db.get_db()
    monkeypatch.setattr(lease, "_loaded", True)
    monkeypatch.setattr(lease, "enabled", lambda: True)
    monkeypatch.setattr(lease, "_tell_gauge", lambda: None)
    monkeypatch.setattr(lease, "_state", dict(lease._state, spent=0, granted=100, expires_at=0))
    monkeypatch.setattr(lock_watch, "SLOW_S", 0.1)
    ready = threading.Event()
    process = psutil.Process()
    rss = process.memory_info().rss
    elapsed = {}

    def writer():
        with store.cursor() as cur:
            cur.execute("INSERT INTO sys_kv (key,value) VALUES ('probe','1')")
            ready.set()
            time.sleep(delay)

    rec = SimpleNamespace(uid="probe")
    monkeypatch.setattr(worker_api, "_verify", lambda *args: rec)
    monkeypatch.setattr(worker_api, "_piggyback", lambda task: [])
    monkeypatch.setattr(task_files, "said", lambda *args: None)

    async def outcome(*args):
        return {"ok": True}

    monkeypatch.setattr(worker_api, "_one_act", outcome)

    worker = session_door.session(monkeypatch, status="cancelled", ok=False)
    worker._usage_partial = {"input_tokens": 100, "output_tokens": 1}
    monkeypatch.setattr(meter, "enabled", lambda: True)
    monkeypatch.setattr(meter, "llm_cost_to_energy", lambda **kw: 1)
    monkeypatch.setattr(meter, "_post_usage", outcome)
    monkeypatch.setattr(meter, "_observe_charge", lambda *args: None)

    async def invoke(kind):
        t = time.monotonic()
        if kind == "lease":
            await _closing(worker, worker._rec)
            assert lease.remaining() == 99
        else:
            result = await worker_api.worker_act("probe", "token", "observe", {})
            assert result.status_code == 200
        elapsed[kind] = round(time.monotonic() - t, 3)

    async def probe():
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(meter, "_loop", loop)
        done = loop.create_future()
        start = time.monotonic()
        loop.call_later(.01, lambda: done.set_result(time.monotonic() - start - .01))
        second = "artifact" if first == "lease" else "lease"
        await asyncio.gather(invoke(first), invoke(second))
        return await done

    thread = threading.Thread(target=writer, name="controlled-writer")
    start_events = time.time()
    try:
        if delay:
            thread.start()
            assert ready.wait(2)
        lag = asyncio.run(probe())
        if delay:
            thread.join(3)
        events = [{k: e[k] for k in ("what", "holder", "waiter", "s")}
                  for e in lock_watch.status()["recent"] if e["at"] >= start_events]
        db.reset_db()  # A fresh connection must see the debit and the completed action exactly once.
        assert api.kv_get(lease._KV_KEY)["spent"] == 1
        assert len(tasks_store.artifact_read("probe", task_files.ACTS_SLOT)) == 1
        print("probe", first, delay, elapsed, events, "rss_mb", rss // 2**20, process.memory_info().rss // 2**20,
              "lag_s", round(lag, 3))
        assert lag < 1, (first, elapsed, lag, events, rss, process.memory_info().rss)
    finally:
        if thread.is_alive():
            thread.join(3)
        db.reset_db()
