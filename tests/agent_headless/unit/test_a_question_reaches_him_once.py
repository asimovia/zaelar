"""V2-852 T09 · A question reaches him once, and never after he answered it (invariant I4).

Measured in his session of 2026-11-05: a browser task's question was painted, its say timed out («SIN CONFIRMAR»),
he answered by text — and the question was still heard and shown again minutes later. A notice's identity for a
QUESTION is its `ask_id` (`ask:<ask_id>`), whatever door words it and however it is worded; and an owed question whose
ask is no longer open is closed `answered` — never pushed to a phone nor painted on the next screen.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo import runstate
from nucleo.pulse import notices


@pytest.fixture
def ledger(monkeypatch):
    from voice import proactive
    said, pushed = [], []

    async def voice(title, text, **kw):
        said.append(text)
        return False                    # the say did not confirm (the measured «SIN CONFIRMAR»)
    monkeypatch.setattr(proactive, "notify", voice)
    monkeypatch.setattr(notices, "push", lambda row: pushed.append(row["dedupe_key"]) or 0)
    monkeypatch.setattr(notices, "_targets", lambda: ["phone"])
    monkeypatch.setattr(notices, "someone_looking", lambda now=None: False)
    monkeypatch.setattr(runstate, "stopped", lambda: False)
    return said, pushed


def _open_asks(monkeypatch, ids):
    from nucleo.cli import worker_api_asks
    monkeypatch.setattr(worker_api_asks, "pending_asks", lambda: [{"ask_id": i, "corr_id": i} for i in ids])


def test_one_question_worded_by_two_doors_is_one_notice(ledger, monkeypatch):
    said, _ = ledger
    first = asyncio.run(notices.notify("zaelar", "The flat search asks: which district, Gràcia or Sants?",
                                       task_id="r1", ask_id="a-flat-1"))
    again = asyncio.run(notices.notify("navegador", "Task r1 needs an answer: Gràcia or Sants?",
                                       task_id="r1", ask_id="a-flat-1"))
    assert again["duplicate"] is True and again["id"] == first["id"]
    assert len(said) == 1, f"the same question went to the voice {len(said)} times"
    other = asyncio.run(notices.notify("zaelar", "Which day suits you for the flight?", task_id="r1", ask_id="a-2"))
    assert other["duplicate"] is False, "a NEW question of the same task is its own notice"


def test_an_owed_question_he_answered_is_never_delivered_later(ledger, monkeypatch):
    _, pushed = ledger
    _open_asks(monkeypatch, ["a-flight-7"])
    row = asyncio.run(notices.notify("zaelar", "Shall I book the 9:40 flight?", task_id="r7", ask_id="a-flight-7"))
    assert row["state"] == "owed"
    _open_asks(monkeypatch, [])                                  # he answered it by text
    notices._last_retry[0] = 0.0
    import time
    notices._store.update(row["id"], next_try_at=int(time.time()) - 1)
    before = len(pushed)
    assert asyncio.run(notices.retry_owed()) == 0 and len(pushed) == before, "an answered question was pushed"
    assert notices.drain_to_screen("desktop:x") == 0, "an answered question was painted on the next screen"
    assert notices.get(row["id"])["state"] == "answered"


def test_an_owed_question_still_open_is_still_delivered(ledger, monkeypatch):
    _, pushed = ledger
    _open_asks(monkeypatch, ["a-open"])
    row = asyncio.run(notices.notify("zaelar", "Which colour do you prefer?", task_id="r8", ask_id="a-open"))
    assert row["state"] == "owed"
    assert notices.drain_to_screen("desktop:x") == 1 and notices.get(row["id"])["state"] == "shown"


def test_the_pulse_relays_a_question_with_its_ask_identity(monkeypatch):
    import time
    from nucleo.pulse import loop as _loop
    from nucleo import dispatch
    from nucleo.cli import worker_api
    seen = []

    async def deliver(title, text, **kw):
        seen.append(kw)
    monkeypatch.setattr(dispatch, "active_sessions", lambda: [])
    monkeypatch.setattr(dispatch, "sync_state", lambda: None)
    monkeypatch.setattr(worker_api, "pending_asks", lambda: [{"corr_id": "q9", "ask_id": "q9", "task_id": "r9",
                                                             "question": "Gràcia or Sants?", "said": False}])
    lp = _loop.OrchestratorLoop(deliver=deliver)
    lp._last_reconcile = time.time()
    lp._reshown = True
    asyncio.run(lp._supervise_workers(time.time()))
    assert seen and seen[0].get("ask_id") == "q9", seen
    assert notices.identity("any wording", key="ask:q9", ask_id="q9") == "ask:q9"


def test_a_relayed_question_is_marked_said_on_its_row_and_never_hides_a_later_one(tmp_path, monkeypatch):
    """Two rows wait for his answer: the older one was said and never answered, the newer one was not said. The pulse
    relays the NEWER one, writes `said` on its durable entry, and a pulse born after a restart relays nothing.
    Disarm: ignore the screen receipt → the restarted pulse says it again → red."""
    import time
    from memory import db as memdb, embeddings as mememb, tasks_store as ts
    from nucleo import dispatch
    from nucleo.circuit import asker
    from nucleo.pulse import loop as _loop
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    mememb.reset(), memdb.reset_db(), memdb.get_db()
    try:
        now = int(time.time())
        for uid, ask_id, question, was_said in (("ab12cd-1", "q-old", "Shall I create the group?", True),
                                                 ("ab12cd-2", "q-new", "Shall I send «On my way» to Quinn?", False)):
            ts.task_put({"id": uid, "goal": question, "state": "running", "created_at": now - 600, "started_at": now - 600})
            asker.ask(uid, {"ask_id": ask_id, "question": question, **({"said": True} if was_said else {})})
        seen = []

        async def deliver(title, text, **kw):
            seen.append(kw.get("ask_id"))
            return {"state": "shown"}
        monkeypatch.setattr(dispatch, "active_sessions", lambda: [])
        monkeypatch.setattr(dispatch, "sync_state", lambda: None)
        for _ in range(2):                                   # the second pulse is the one born after a restart
            lp = _loop.OrchestratorLoop(deliver=deliver)
            lp._last_reconcile, lp._reshown = time.time(), True
            asyncio.run(lp._supervise_workers(time.time()))
            asyncio.run(lp._supervise_workers(time.time()))
        assert seen == ["q-new"], seen
        assert asker.artefact("ab12cd-2").get("said") is True
    finally:
        memdb.reset_db(), mememb.reset()


# ── a question his words already reached is not one to say ─────────────────────────────────────────────────────────
# Measured 2026-11-25: his words reached a task's question at :32.49; the relay's line for that question was claimed
# for the voice at :32.56 and said seven seconds later.

def _answered_row(monkeypatch):
    """A worker's question on its row, cached pending in this process, whose row his words already resumed."""
    from nucleo import queue
    from nucleo.circuit import ledger
    from nucleo.cli import worker_api
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    uid = queue.add("worker", "w_send", goal="w_send")
    queue.signal(uid, "start", by="pulse")
    queue.signal(uid, "wait", by="owner", waiting_for="user_answer", ask_id="w_q1", ask="w_shall I?")
    monkeypatch.setitem(worker_api._ACTS, "w_q1", {"corr_id": "w_q1", "ask_id": "w_q1", "uid": uid, "task_id": "w_t",
                                                   "state": "pending", "question": "w_shall I?", "action": "widget_data",
                                                   "created": 1.0})
    assert "w_q1" in [a["ask_id"] for a in worker_api.pending_asks()]
    ledger.resumed(uid)
    return uid


def test_a_question_whose_row_no_longer_waits_on_it_is_not_relayed(monkeypatch):
    from nucleo.cli import worker_api, worker_api_asks
    _answered_row(monkeypatch)
    assert "w_q1" not in [a["ask_id"] for a in worker_api.pending_asks()]
    monkeypatch.setattr(worker_api_asks, "open_asks", lambda: [worker_api._ACTS["w_q1"]])  # trust stale cache
    assert "w_q1" in [a["ask_id"] for a in worker_api.pending_asks()]


def test_a_question_claimed_for_the_voice_and_answered_before_it_sounds_is_never_said(ledger, monkeypatch):
    from nucleo.conversation_host import owed
    from nucleo.pulse import notice_ask, notice_claim
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: True)
    monkeypatch.setattr(owed, "_handed", set())
    _open_asks(monkeypatch, ["w_a-1", "w_a-2"])
    one = asyncio.run(notices.notify("zaelar", "w_shall I send it?", task_id="w_r1", ask_id="w_a-1"))
    two = asyncio.run(notices.notify("zaelar", "w_and this one?", task_id="w_r2", ask_id="w_a-2"))
    assert one["state"] == two["state"] == "claimed"
    _open_asks(monkeypatch, ["w_a-2"])                                   # his words reached the first one meanwhile
    port = owed.NoticesOwed()
    assert [ln.key for ln in port.arrived("w")] == ["ask:w_a-2"]
    assert port.next("w").key == "ask:w_a-2" and port.next("w") is None
    assert notices.get(one["id"])["state"] == "answered" and notices.get(two["id"])["state"] == "claimed"
    three = asyncio.run(notices.notify("zaelar", "w_a third?", task_id="w_r3", ask_id="w_a-3"))
    monkeypatch.setattr(notice_ask, "closed_answered", lambda row: False)   # disarmed: said after its answer
    assert port.next("w").key == "ask:w_a-3" and three["state"] == "claimed"


@pytest.mark.parametrize("event", ["compose", "claimed", "replaced", "released", "owed", "shown", "screen_push", "push", "spoken", "failed", "reserved"])
def test_the_relay_credits_only_the_delivered_generation(ledger, monkeypatch, event):
    import time
    from nucleo import dispatch
    from nucleo.circuit import answer_claim, asker, ledger as tasks
    from nucleo.conversation_host.mouth import ask_of
    from nucleo.pulse import loop, notice_ask, notice_claim, workers
    from voice import proactive

    uid, aid = "b0-1", "w_relay"
    tasks.store().task_put({"id": uid, "state": "running", "goal": "w_test"})
    assert asker.ask(uid, {"ask_id": aid, "question": "First?"})
    monkeypatch.setattr(dispatch, "active_sessions", lambda: [])
    monkeypatch.setattr(dispatch, "sync_state", lambda: None)
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: event in ("claimed", "replaced", "released"))
    monkeypatch.setattr(notices, "someone_looking", lambda: event in ("shown", "spoken", "screen_push"))
    monkeypatch.setattr(notices, "push", lambda row: int(event in ("screen_push", "push")))
    lines = []

    def replace():
        assert asker.ask(uid, {"ask_id": aid, "question": "Second?"})

    def compose(say, question, goal):
        if event == "compose":
            replace()
        if event == "reserved":
            assert answer_claim.claim(uid, aid, channel="screen")[0]
        return question

    async def voice(title, text, **kw):
        lines.append(text)
        if event in ("shown", "screen_push", "replaced"):
            kw["screen_receipt"].append(True)
        return event == "spoken"

    async def failed(*a, **kw):
        return {"state": "dropped"}

    monkeypatch.setattr(proactive, "notify", voice)
    monkeypatch.setattr(workers, "relay_line", compose)
    lp = loop.OrchestratorLoop(deliver=failed if event == "failed" else None)
    lp._last_reconcile, lp._reshown = time.time(), True
    def beat():
        asyncio.run(lp._supervise_workers(time.time()))
    beat()
    art = asker.artefact(uid)
    if event in ("screen_push", "push"):
        assert notices.recent()[0]["state"] == "pushed"
        if event == "push":
            assert not art.get("said") and not art.get("told_at")
            return
    if event in ("compose", "reserved", "failed"):
        assert not lines and not art.get("said") and not art.get("told_at")
        return
    if event in ("claimed", "replaced", "released", "owed"):
        assert not art.get("said") and not art.get("told_at")
        row = next(r for r in notices.recent() if r["detail"].get("ask_id") == aid)
        key = row["dedupe_key"]
        assert ask_of(key) == aid
        beat()
        if event == "replaced":
            replace()
            assert not proactive._still_asks(key)
            assert notice_ask.closed_answered(row)
            monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: False)
            monkeypatch.setattr(notices, "someone_looking", lambda: True)
            beat()
            assert lines == ["Second?"]
        elif event == "released":
            won, claim = answer_claim.claim(uid, aid, channel="screen")
            assert won and notice_ask.moot(row)
            beat()
            assert notices.by_key(key)["state"] == "answered"
            assert answer_claim.release(uid, aid, by=answer_claim.holder(claim))
            beat()
            assert notices.by_key(key)["state"] == "claimed"
            assert notice_claim.spoken(key)
        elif event == "claimed":
            assert notice_claim.spoken(key)
        else:
            assert lines == ["First?"]
            with monkeypatch.context() as missing:
                missing.setattr("voice.observer.emit", lambda *a, **kw: None)
                missing.setattr("nucleo.conversation_host.wall_notes.notice", lambda *a, **kw: False)
                assert notices.drain_to_screen("test") == 0
                assert not asker.artefact(uid).get("said")
            assert notices.drain_to_screen("test") == 1
    assert asker.artefact(uid)["said"] and asker.artefact(uid)["told_at"]
