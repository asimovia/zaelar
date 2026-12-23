"""When he comes back, one digest: what ended since he left, what still runs, what waits on him
(T-pulse-tells-him §3 G3 + §5, operator 2026-12-11; node 4.849).

`voice/screens` says when a surface comes back after EVERY surface was gone longer than `GONE_AFTER_S`, and
`pulse/notice_return` tells ONE digest read from the rows; nothing to tell, nothing said. A surface already open, or a
second one joining, is no return.
INI-103-T2: the digest INFORMS — it names the tasks that wait on him and never presents their questions again under an
identity of its own (`return:<since>`, no `ask_id`): each question keeps its id, its own presentation and its own
reminder (the same question), so a yes is bound to a question he heard, never to a digest.
Disarm: compute the return after the surface is marked → never a return (red); key the digest by a question
(`ask:<id>:back…`) → it presents that question again under a new identity (red).
"""
from __future__ import annotations

import time

import pytest

from memory import db as memdb
from nucleo.pulse import notice_return
from voice import screens


class _L:
    return_head, return_done, return_running, return_waiting, return_more = (
        "Away:", "done {what}.", "running {what}.", "waits {what}", " +{n}")


@pytest.fixture
def rows(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    from nucleo.circuit import ledger
    ts, now = ledger.store(), int(time.time())
    put = [("d1", "done", {"finished_at": now - 60}), ("d0", "done", {"finished_at": now - 9000}),
           ("r1", "running", {}), ("w1", "waiting", {"waiting_for": "user_answer", "ask": "w_send it?", "ask_id": "a-1", "waiting_since": now - 50}),
           ("w2", "waiting", {"waiting_for": "user_answer", "ask": "w_archive them?", "ask_id": "a-2",
                              "waiting_since": now - 10})]
    for uid, state, extra in put:
        ts.task_put({"id": uid, "title": f"w_{uid}", "goal": f"w_{uid}", "state": state, "mode": "now", "visible": True,
                     "created_at": now - 9500, "finished_at": extra.pop("finished_at", None)})
        if extra:
            ts.task_patch(uid, **extra)
    yield now
    memdb.reset_db()


def test_the_digest_reads_the_rows_since_he_left_and_names_what_waits(rows):
    p = notice_return.parts(rows - 3600)
    assert p == {"done": ["w_d1"], "running": ["w_r1"], "waiting": ["w_w1", "w_w2"]}, p
    assert notice_return.line(p, _L) == "Away: done «w_d1». running «w_r1». waits «w_w1», «w_w2»"


def test_nothing_to_tell_says_nothing():
    assert notice_return.line({"done": [], "running": [], "waiting": []}, _L) == ""


def test_the_digest_informs_and_never_presents_a_question_again(rows, monkeypatch):
    """Its key is the return's, it carries no question's id, and each question waiting keeps its id and stays asked."""
    import asyncio
    from nucleo.circuit import asker, ledger
    from nucleo.pulse import notice_claim, notices
    for n in (1, 2):
        assert asker.ask(f"w{n}", {"ask_id": f"a-{n}", "question": f"Original {n}?"})
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: True)
    got = asyncio.run(notice_return.tell("phone", rows - 3600))
    row = notices.get(got["id"])
    assert row["dedupe_key"] == f"return:{int(rows - 3600)}" and "ask_id" not in (row.get("detail") or {}), row
    assert "Original" not in row["body"] and "w_w1" in row["body"], row["body"]
    for n in (1, 2):
        art = ledger.store().artifact_read(f"w{n}", asker.ASK_SLOT) or {}
        assert art.get("ask_id") == f"a-{n}" and art.get("state") == "pending", art


def test_a_part_names_three_then_counts():
    p = {"done": ["a", "b", "c", "d", "e"], "running": [], "waiting": []}
    assert notice_return.line(p, _L) == "Away: done «a», «b», «c» +2."


def test_a_surface_back_after_every_one_was_gone_is_a_return_once(monkeypatch):
    screens._reset_for_tests()
    back = []
    monkeypatch.setattr(screens, "_back_listeners", [])   # only this test's: the server's own starts a digest thread
    screens.on_back(lambda dev, since: back.append((dev, since)))
    t = [10_000.0]
    monkeypatch.setattr(screens.time, "time", lambda: t[0])
    screens.attach("tab-1")
    assert back == [], "nothing known before: no absence to tell"
    screens.detach("tab-1")
    t[0] += screens.GONE_AFTER_S / 2
    screens.touched("phone-1")
    assert back == [], "gone less than GONE_AFTER_S: no return"
    t[0] += screens.GONE_AFTER_S + 5
    screens.touched("phone-1")
    assert back == [("phone-1", 10_000.0 + screens.GONE_AFTER_S / 2)], back
    screens.attach("tab-2")
    assert len(back) == 1, "one surface open: another joining is no return"
