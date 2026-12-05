"""A task that takes a second round is still ONE task: same name, same working folder.

A relay continues a row in a NEW session with a new session id. The worker's scratch folder was named after the
session id, so the second round started in an empty folder and redid what the first had already written there; and
the errand was named again from the relay's rewritten brief, so one request read as two differently named ones.
Both belong to the ROW: the folder is keyed by the row's id, and a row that already has a name is not named again.
"""
from __future__ import annotations

import asyncio
import inspect
import os
import types

import pytest

from nucleo import runtime_ids
from nucleo.circuit import ledger
from nucleo.dispatch import prepare, session_steps
from nucleo.request import title as et
from nucleo.workers import workdir


@pytest.fixture(autouse=True)
def _own_root(tmp_path, monkeypatch):
    monkeypatch.setattr(workdir, "_ROOT", str(tmp_path / "workers"))
    yield


# ── the folder ────────────────────────────────────────────────────────────────────────────────────────────

def test_a_relayed_row_finds_the_folder_its_first_round_wrote():
    row = ledger.task_uid("1")                       # round 1: session `1`, its row named after it
    first = workdir.for_task(row)
    with open(os.path.join(first, "progreso.json"), "w", encoding="utf-8") as f:
        f.write("{}")
    again = workdir.for_task(row)                    # round 2: session `2`, the SAME row
    assert again == first and os.path.exists(os.path.join(again, "progreso.json"))


def test_the_first_round_folder_is_the_one_the_session_id_named():
    """Nothing moves for a task that never relays: the row's id IS boot stamp + session id, stamped once."""
    assert workdir.for_task(ledger.task_uid("1")) == workdir.for_task("1")
    assert os.path.basename(workdir.for_task(ledger.task_uid("1"))).count(runtime_ids.boot_id()) == 1


def test_two_rows_never_share_a_folder():
    a, b = workdir.for_task(ledger.task_uid("1")), workdir.for_task(ledger.task_uid("2"))
    assert a != b
    # a relay of row 1 runs as session `3`; a new task that is session `3`… cannot exist, and a session with no
    # row falls back to its own id — which no row of another session carries
    assert workdir.for_task("3") not in (a, b)


def test_a_row_of_another_boot_is_stamped_with_this_one():
    """The restart protection is untouched: an id from a previous boot never opens that boot's folder."""
    old = workdir.for_task(ledger.task_uid("1"))
    old_uid = ledger.task_uid("1")
    runtime_ids.reset_seq("escalate")                # rolls the boot stamp
    assert workdir.for_task(old_uid) != old


def test_the_session_asks_for_its_rows_folder():
    """The call site: the worker's cwd is asked by the row's id, the session id only when there is no row."""
    src = inspect.getsource(session_steps)
    assert 'workdir.for_task(getattr(rec, "uid", "") or key)' in src
    # a row that comes back (his answer, a restart, the quota back) runs where it ran — its row's stored cwd — and
    # asks for no folder: none is left empty beside it
    assert src.index('resume.get("cwd")') < src.index("if not (_wd and") < src.index("workdir.for_task(")


# ── the name ──────────────────────────────────────────────────────────────────────────────────────────────

def _named(monkeypatch, row: dict | None, goal: str):
    """Run `_name_errand` on a record whose row is `row`; returns (record, the goals the composer was asked)."""
    asked: list[str] = []

    async def _compose(g):
        asked.append(g)
        return "A second name"

    monkeypatch.setattr(et, "enabled", lambda: True)
    monkeypatch.setattr(et, "compose", _compose)
    monkeypatch.setattr(ledger, "get", lambda uid: row)
    monkeypatch.setattr(ledger, "retitled", lambda rec: None)
    monkeypatch.setattr(prepare._d, "sync_state", lambda *a, **k: None)
    rec = types.SimpleNamespace(task_id="2", uid="boot-1", goal=goal, title="", nav_task="", surface="")

    async def _run():
        prepare._name_errand(rec)
        for t in list(prepare._d._TITLE_BG_TASKS):
            await t
    asyncio.run(_run())
    return rec, asked


def test_a_relayed_row_keeps_its_name(monkeypatch):
    row = {"id": "boot-1", "title": "ITV appointment in Girona", "goal": "pídeme cita para la ITV en Girona"}
    rec, asked = _named(monkeypatch, row, "[HARNESS] this was left unmet: the appointment is not booked…")
    assert asked == [], "a row that has a name is not named again from the relay's brief"
    assert rec.title == "ITV appointment in Girona"


def test_a_new_row_is_still_named(monkeypatch):
    """A row is born wearing its goal as its title; that is not a name yet, so the composer still runs."""
    goal = "pídeme cita para la ITV en Girona"
    rec, asked = _named(monkeypatch, {"id": "boot-1", "title": goal, "goal": goal}, goal)
    assert asked == [goal] and rec.title == "A second name"


def test_a_row_resumed_after_a_restart_carries_its_own_folder(tmp_path, monkeypatch):
    """Measured (INI-083 A19, a real restart): the row resumed with its id and its folder, and an EMPTY folder was
    made beside it — the row's id stamped again with the new boot. A fresh resume carries the row's stored cwd."""
    import time
    from memory import db as memdb, tasks_store as ts
    from nucleo.acts import errand
    from nucleo.cli import worker_api_resume
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    try:
        ts.task_put({"id": "a08bbc-1", "goal": "g", "state": "pending", "created_at": int(time.time())})
        ts.task_patch("a08bbc-1", cwd=str(tmp_path))
        sent = []
        monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda req, context=None: sent.append(context) or 7)
        assert worker_api_resume.resume_soon("a08bbc-1", {}, src="boot", fresh=True) == 7
        assert sent[0]["resume"] == {"brief_task": "a08bbc-1", "cwd": str(tmp_path)}
    finally:
        memdb.reset_db()
