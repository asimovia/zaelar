"""When he comes back, one digest: what ended since he left, what still runs, what waits on him
(T-pulse-tells-him §3 G3 + §5, operator 2026-12-11; node 4.849).

Measured on a cloud session: on reconnect he got the owed rows one by one, never «done X · still running Y · waits on
you Z», and nothing on a typed return. Now `voice/screens` says when a surface comes back after EVERY surface was
gone longer than `GONE_AFTER_S` (its stream attaches, or he types or speaks from it), and `pulse/notice_return`
tells ONE digest read from the rows — the questions waiting on him newest last, so the last told is the newest (C13);
nothing to tell, nothing said. A surface already open, or a second one joining, is no return.
The digest's identity is the last asked question it names (`ask:<id>:back<since>`), so it IS that question told and
his bare yes right after it answers it (C13c), on a typed return as on a stream.
Disarm: compute the return after the surface is marked → never a return (red); key the digest `return:…` → his yes
after it answers nothing (red).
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


def test_the_digest_reads_the_rows_since_he_left_the_newest_question_last(rows):
    p = notice_return.parts(rows - 3600)
    refs = p.pop("asks")
    assert [ref[:2] for ref in refs] == [["w1", "a-1"], ["w2", "a-2"]]
    assert p == {"done": ["w_d1"], "running": ["w_r1"], "waiting": ["w_send it?", "w_archive them?"]}, p
    assert notice_return.line(p, _L) == "Away: done «w_d1». running «w_r1». waits w_send it? · w_archive them?"


def test_nothing_to_tell_says_nothing():
    assert notice_return.line({"done": [], "running": [], "waiting": []}, _L) == ""


@pytest.mark.parametrize("told_before", [False, True], ids=["asked_while_away", "told_before_he_left"])
def test_after_the_digest_his_bare_yes_answers_the_last_question_it_names(rows, monkeypatch, told_before):
    """Auditor on #759: a digest keyed `return:…` was a line of ours that named a question and told none, so his
    «yes» right after it was refused (C13c). Its identity is now the last asked question it names, told."""
    import asyncio
    from nucleo.circuit import asked_last
    from nucleo.conversation_host.mouth import ask_of
    from voice import proactive
    asked_last.reset()
    if told_before:
        asked_last.ours(time.monotonic(), time.monotonic(), True, "a-2")
        asked_last.ours(time.monotonic(), time.monotonic(), True, "")       # then another line of ours displaced it
    monkeypatch.setattr(proactive, "has_voice", lambda: False)
    got = asyncio.run(notice_return.tell("phone-1", rows - 3600))
    assert got and got.get("state") != "", got
    from nucleo.pulse import notices
    row = notices.get(got["id"])
    assert ask_of(row["dedupe_key"]) == "a-2", row["dedupe_key"]
    asked_last.began(time.time() + 1)                                    # his «yes», after the digest
    assert asked_last.last("a-2"), "the digest told the last question it names: his bare yes answers it"
    asked_last.reset()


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


@pytest.mark.parametrize("change", ["first", "last", "cancel", "reserved", "expired", "unreadable", "unchanged"])
def test_a_deferred_digest_requires_every_original_question(rows, monkeypatch, change):
    import asyncio
    from nucleo.circuit import answer_claim, asker, ledger
    from nucleo.pulse import notice_ask, notice_claim, notices
    from voice import proactive

    for n in (1, 2):
        assert asker.ask(f"w{n}", {"ask_id": f"a-{n}", "question": f"Original {n}?"})
        ledger.store().task_patch(f"w{n}", waiting_since=rows - 10 + n)
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: True)
    got = asyncio.run(notice_return.tell("phone", rows - 3600))
    assert got["state"] == "claimed"
    row = notices.get(got["id"])
    key = row["dedupe_key"]
    assert key.startswith("ask:a-2:back") and "Original 1?" in row["body"]
    if change in ("first", "last"):
        n = 1 if change == "first" else 2
        assert asker.ask(f"w{n}", {"ask_id": f"a-{n}", "question": "Replacement?"})
    elif change == "cancel":
        ledger.resumed("w1")
    elif change == "reserved":
        assert answer_claim.claim("w1", "a-1", channel="screen")[0]
    elif change == "unreadable":
        def unavailable(*a):
            raise OSError("read failed")
        monkeypatch.setattr(ledger.store(), "artifact_read", unavailable)
    elif change == "expired":
        ledger.store().task_patch("w1", deadline=rows - 1)
    else:
        assert asyncio.run(notice_return.tell("phone", rows - 3600))["duplicate"]
    assert proactive._still_asks(key) == (change == "unchanged")
    assert notice_ask.moot(row) == (change != "unchanged")
    assert notices.by_key(key)["state"] == ("claimed" if change == "unchanged" else "answered")


def test_a_long_digest_never_binds_an_answer_to_a_question_cut_from_the_notice(rows, monkeypatch):
    import asyncio
    from nucleo.circuit import ledger
    from nucleo.pulse import notice_claim, notices

    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: True)
    for n in (1, 2):
        ledger.store().task_patch(f"w{n}", ask="A" * 550 + f" End {n}?")
    result = asyncio.run(notice_return.tell("phone", rows - 3600))
    row = notices.get(result["id"])
    assert "End 2?" in row["body"] and row["detail"]["ask_id"] == "a-2"
    assert len(row["body"]) <= 1000 and not notices._ask.moot(row)


def test_a_digest_without_a_complete_question_does_not_bind_a_reply(rows, monkeypatch):
    import asyncio
    from nucleo.circuit import ledger
    from nucleo.pulse import notice_claim, notices

    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: True)
    ledger.resumed("w1")
    ledger.store().task_patch("w2", ask="A" * 1100 + "?")
    result = asyncio.run(notice_return.tell("phone", rows - 3600))
    row = notices.get(result["id"])
    assert row["dedupe_key"].startswith("return:") and "ask_id" not in row["detail"]
    assert "w_d1" in row["body"] and "AAAA" not in row["body"]
