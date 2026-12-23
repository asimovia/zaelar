"""INI-103-T2: his words bring back a row nothing carries (`sweep.bring_back` → `resume_soon`, the one relauncher).
Until the new session registers, nothing carries the row; with its last sign older than `orphan_after_s` and
`orphans_end` on, the sweep's next pass would end a live task. The relaunch writes the row's sign of life as it is
published, so the row is alive while its session starts. Disarm (seen red): `resume_soon` without that sign → the
next pass ends the row it just relaunched."""
from __future__ import annotations

import time

from nucleo import dispatch, queue
from nucleo.circuit import ledger
from nucleo.workers import task_record

OLD = 1000


def test_a_row_relaunched_for_his_words_is_not_ended_while_its_session_starts(monkeypatch):
    from nucleo.acts import errand
    from nucleo.cli import worker_api_resume
    from nucleo.queue import sweep
    monkeypatch.setattr(dispatch, "unclosed_uids", lambda: set())       # the new session has not registered yet
    monkeypatch.setattr(sweep, "_BORN", 0.0)
    monkeypatch.setattr(sweep, "_brought", {})
    monkeypatch.setattr(sweep, "_said", set())
    real = queue.rule
    monkeypatch.setattr(queue, "rule", lambda k, d, now=None: True if k == sweep.ORPHANS_END else real(k, d, now))
    monkeypatch.setattr(worker_api_resume, "context_for", lambda row, entry, src, mandate=None: {"resume": {}})
    launched = []
    monkeypatch.setattr(errand, "escalate_to_slowbrain", lambda goal, context=None: launched.append(goal) or 77)
    tid = queue.add("worker", "w_flat")
    queue.signal(tid, "start", by="pulse")
    old = int(time.time() - OLD)
    queue._store().queue_patch(tid, started_at=old, created_at=old, heartbeat_at=old)
    task_record.said(tid, "w_and_a_balcony", "operator")
    now = time.time()
    queue.expired(now, set())                                       # brought back for his words: relaunched once
    assert launched == ["w_flat"]
    queue.expired(now + 5, set())                                   # the next pass, its session still starting
    assert ledger.store().task_get(tid)["state"] == "running", "a row relaunched seconds ago is alive, never an orphan"
