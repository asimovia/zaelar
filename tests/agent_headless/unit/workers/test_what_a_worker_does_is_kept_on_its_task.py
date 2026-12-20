"""What a worker does is kept on its task, at the door; it asks to verify and never closes (V2-851 F2, §3 P1-2/§3b).

«Todo siempre está ahí disponible»: every act through the bridge leaves its artefact on the task row (`acts` slot,
including the act his yes ran), the worker's own files are slots of that row (`file_put` / `files`), and `verify`
reads the circuit's verdict against the end state the task declared without touching its state.
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from types import SimpleNamespace

import pytest

from nucleo.circuit import ledger, spec


@pytest.fixture
def door(monkeypatch):
    from nucleo.cli import worker_api
    uid = ledger.born(f"kept-{uuid.uuid4().hex[:8]}", "busca tres hoteles en Lisboa", {})
    rec = SimpleNamespace(task_id="k1", uid=uid, started=time.time(), depth=0, trace_id="", surface="", sheet="",
                          native_sid="", waiting_on="", ask="", ask_corr="", parked=False, mandate={})
    monkeypatch.setattr(worker_api, "_verify", lambda *_a: rec)
    monkeypatch.setattr(worker_api, "_piggyback", lambda *_a: [])
    return SimpleNamespace(api=worker_api, rec=rec, uid=uid)


def _act(d, action, payload=None):
    return json.loads(asyncio.run(d.api.worker_act(task_id="k1", token="t", action=action,
                                                   payload=payload or {})).body)


def test_every_act_through_the_door_is_recorded_on_its_task(door):
    _act(door, "file_put", {"name": "shortlist.md", "text": "1. Hotel A\n2. Hotel B"})
    _act(door, "no_such_act")                                            # a denied act leaves its trace too
    acts = ledger.artifact(door.uid, "acts")
    assert [a["act"] for a in acts] == ["file_put", "no_such_act"]
    assert acts[0]["ok"] and acts[0]["ref"].endswith("shortlist.md") and not acts[1]["ok"]


def test_a_task_file_is_a_slot_of_its_row(door):
    assert _act(door, "file_put", {"name": "notes.txt", "text": "Lisbon, 2 nights"})["ok"]
    assert ledger.artifact(door.uid, "file:notes.txt")["text"] == "Lisbon, 2 nights"
    assert _act(door, "files")["result"]["files"] == [{"name": "notes.txt", "chars": 16}]


def test_verify_reads_the_end_state_and_never_closes(door, monkeypatch):
    from nucleo.circuit import verify
    assert _act(door, "verify")["result"]["met"] is None                 # no end state declared: unreadable
    spec.persist(door.uid, {"done_when": {"widget": "results", "collection": "items", "expect": "present"}})
    monkeypatch.setattr(verify, "check", lambda dw, now=None: False)
    monkeypatch.setattr(verify, "missing", lambda dw, now=None: ["results: items present"])
    before = (ledger.get(door.uid) or {}).get("state")
    got = _act(door, "verify")["result"]
    assert got["met"] is False and got["missing"] == ["results: items present"]
    assert (ledger.get(door.uid) or {}).get("state") == before          # the circuit closes; verify writes nothing


def test_two_completed_acts_append_to_one_task_without_blocking_its_loop(door, monkeypatch):
    """Both summaries are ready together. Reading then replacing the list loses a receipt."""
    import threading
    from nucleo.workers import task_files

    owner = threading.get_ident()
    ready = threading.Barrier(2, timeout=3)
    summary, put = task_files._summary, task_files.put
    threads = []

    def overlap(*args):
        threads.append(threading.get_ident())
        if threading.get_ident() != owner:
            ready.wait()
        return summary(*args)

    def save(*args):
        threads.append(threading.get_ident())
        return put(*args)

    monkeypatch.setattr(task_files, "_summary", overlap)
    monkeypatch.setattr(task_files, "put", save)

    async def write(name):
        response = await door.api.worker_act("k1", "t", "file_put", {"name": name, "text": name})
        assert json.loads(response.body)["ok"]
        assert ledger.artifact(door.uid, "file:" + name)["text"] == name
        assert any(row["name"] == name for row in ledger.artifact(door.uid, "acts"))

    async def both():
        await asyncio.gather(write("a"), write("b"))

    asyncio.run(both())
    assert len(threads) == 4 and owner not in threads
    assert sorted(row["name"] for row in ledger.artifact(door.uid, "acts")) == ["a", "b"]


@pytest.mark.parametrize("stage", ["put", "record"])
def test_cancellation_waits_for_the_local_write_and_its_receipt(door, monkeypatch, stage):
    import threading
    from nucleo.workers import task_files

    seen = []
    release = threading.Event()
    entered = threading.Event()
    real = getattr(task_files, stage)

    def hold(*args):
        entered.set()
        assert release.wait(3)
        return real(*args)

    monkeypatch.setattr(task_files, stage, hold)
    monkeypatch.setattr(task_files, "said", lambda rec, action, payload, res: seen.append((action, res["ok"])))

    async def cancel():
        task = asyncio.create_task(door.api.worker_act("k1", "t", "file_put", {"name": "a", "text": "a"}))
        try:
            assert await asyncio.to_thread(entered.wait, 2)
            for _ in range(2):
                task.cancel()
                await asyncio.sleep(0)
                assert not task.done()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert seen == [("file_put", True)]
        assert ledger.artifact(door.uid, "file:a")["text"] == "a"
        assert [row["name"] for row in ledger.artifact(door.uid, "acts")] == ["a"]

    asyncio.run(cancel())


def test_the_priority_boundary_excludes_acts_until_their_record_is_durable(door, monkeypatch):
    from nucleo.workers import task_files

    seen = []
    write = task_files.write

    async def record(*args):
        seen.append(door.rec.active_calls)
        await write(*args)
        seen.append(door.rec.active_calls)

    monkeypatch.setattr(task_files, "write", record)
    assert _act(door, "files")["ok"]
    assert seen == [1, 1] and door.rec.active_calls == 0
    door.rec.yielding = True
    assert not _act(door, "file_put", {"name": "late", "text": "old"})["ok"]
    assert not ledger.artifact(door.uid, "file:late")
