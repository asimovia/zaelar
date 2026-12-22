"""INI-103-T2: a scheduled notice's question opened before a restart, whose answer runs nothing (no act, no worker,
no resume), stayed open for its whole wait: put back on screen at every boot, it took every word he said
(`task_say` → `uncertain_answer` / `not_an_answer`) and was said again. A question nothing would receive closes when
it is read after the boot that outlived it; one born in this process, or one that holds an act, stays open.
Disarm (seen red): `notice_ask.outlived` always False → the outlived question is still read as open."""
from __future__ import annotations

import pytest


@pytest.fixture
def db(tmp_path, monkeypatch):
    from memory import db as memdb, embeddings as mememb
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    mememb.reset(), memdb.reset_db(), memdb.get_db()
    yield
    memdb.reset_db(), mememb.reset()


def _seed(uid, ask_id, created, retained):
    """A notice's question on its own row, as `notice_ask.open_question` leaves it, with its creation clock."""
    import time
    from memory import tasks_store as ts
    from nucleo.circuit import asker
    now = int(time.time())
    ts.task_put({"id": uid, "goal": "w_notice", "state": "running", "created_at": now - 7 * 86400, "started_at": now - 7 * 86400})
    asker.ask(uid, {"ask_id": ask_id, "corr_id": ask_id, "uid": uid, "task_id": "", "inline": True,
                    "question": "w_sorry, could you say it again?", "title": "w_notice", "said": True,
                    "created": created, "retained": retained})


def test_an_outlived_notice_question_closes_and_others_stay(db, monkeypatch):
    from nucleo import runtime_ids
    from nucleo.cli import worker_api
    from nucleo.circuit import ledger
    boot = 1_000_000.0
    monkeypatch.setattr(runtime_ids, "boot_wall", lambda: boot)
    _seed("w_old-a1", "w_old-a1-n1", boot - 7 * 86400, {"kind": "notice"})              # before this boot: nothing receives it
    _seed("w_new-a2", "w_new-a2-n2", boot + 5, {"kind": "notice"})                      # said by this process
    _seed("w_res-a3", "w_res-a3-n3", boot - 600, {"kind": "notice", "resumes": "w_k"})  # its yes resumes something
    assert {a["ask_id"] for a in worker_api.open_asks()} == {"w_new-a2-n2", "w_res-a3-n3"}
    row = ledger.store().task_get("w_old-a1") or {}
    assert row.get("state") == "cancelled", row
    assert {a["ask_id"] for a in worker_api.open_asks()} == {"w_new-a2-n2", "w_res-a3-n3"}   # read again: still closed


# ── every open row has an owner that can close it: the reconciler reads it on each class (INI-103-T2) ─────────────────
# Disarm (seen red): the reconciler skipping every row that waits for his answer (its old `waiting_for` skip) → the
# question of a gone process stays open; genesis `orphans_end` false → a worker row nobody carries is only said.

def _stamped(uid, ask_id, process, retained, inline=True):
    """A standalone question row as `asker.open_row` leaves it now: its owner process stamped on it."""
    import time
    from memory import tasks_store as ts
    from nucleo.circuit import asker
    now = int(time.time())
    ts.task_put({"id": uid, "goal": "w_q", "state": "running", "created_at": now - 3600, "started_at": now - 3600,
                 "progress": {asker.PROCESS: process}})
    asker.ask(uid, {"ask_id": ask_id, "corr_id": ask_id, "uid": uid, "task_id": "", "inline": inline,
                    "question": "w_shall I?", "title": "w_q", "said": True, "retained": retained})


def test_the_reconciler_closes_each_question_whose_owner_process_is_gone_and_only_those(db, monkeypatch):
    import time
    from nucleo import runtime_ids
    from nucleo.circuit import ledger
    monkeypatch.setattr(runtime_ids, "boot_id", lambda: "bbbbbb")
    monkeypatch.setattr(ledger, "_boot_id", lambda: "bbbbbb", raising=False)
    _stamped("w_gone", "w_gone-n1", "aaaaaa", {"kind": "notice"})                         # its owner died: closes
    _stamped("w_mine", "w_mine-n1", "bbbbbb", {"kind": "notice"})                         # this process owns it
    _stamped("w_res", "w_res-n1", "aaaaaa", {"kind": "notice", "resumes": "w_k"})         # its yes resumes something
    _stamped("w_act", "w_act-q1", "aaaaaa", {"kind": "delete", "widget": "w_x"})          # a held act: its yes still runs
    ledger.reconciled(set(), now=time.time())
    state = {u: (ledger.store().task_get(u) or {}).get("state") for u in ("w_gone", "w_mine", "w_res", "w_act")}
    assert state == {"w_gone": "cancelled", "w_mine": "waiting", "w_res": "waiting", "w_act": "waiting"}, state


def test_a_legacy_row_without_the_stamp_is_owned_by_the_boot_its_id_names(db, monkeypatch):
    from nucleo import runtime_ids
    from nucleo.pulse import notice_ask
    monkeypatch.setattr(runtime_ids, "boot_id", lambda: "bbbbbb")
    assert notice_ask.owner_process({"id": "a840fe-a1"}) == "a840fe"
    assert notice_ask.owner_process({"id": "x", "progress": {"process": "cccccc"}}) == "cccccc"
    assert notice_ask.owner_process({"id": "0f1e2d3c"}) == ""


def test_a_worker_row_nobody_carries_ends_by_default():
    """`orphans_end` is on in genesis: what has no live owner ends (through `ledger.settle_unclaimed`, its end state
    judged first), never only said."""
    from nucleo import queue as _q
    from nucleo.queue import sweep
    assert _q.rule(sweep.ORPHANS_END, False) in (True, 1, "true")
