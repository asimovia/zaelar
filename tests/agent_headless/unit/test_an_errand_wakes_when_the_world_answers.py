"""V2-683 row 4 — the errand moves on its own, and a stranger's words can move NOTHING.

This is the highest-consequence mouth in the engine: it writes to real people, in the operator's name, on
his own accounts. Every other guard here protects his screen or his wallet; this one protects his
reputation. So the weight is on what CANNOT happen:

  · the party's text reaches a model that holds NO TOOLS — there is nothing for an injected instruction to
    call, structurally, not by prompt wording;
  · a reply goes ONLY to the conversation the errand already owns, because the address is the BINDING and
    never something the model chose;
  · the dossier carries three facts about the operator (his name, his language, what he asked for) and
    nothing else — no address, no agenda of other people, no second contact;
  · and in SHADOW (the shipped default) nothing is sent at all: it decides, and the decision is logged for
    him to read before he hands over the authority.
"""
from __future__ import annotations

import asyncio

import pytest


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Isolated ledger AND isolated widget stores — this test drives the real queue."""
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    import memory.db as _db
    _db.reset_db()
    from widgets import store as wstore
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path / "widgets"))
    monkeypatch.setattr(wstore, "_last_hash", {})
    # The operator's OWN `config/playbooks.json` must not decide what green means — it holds `shadow`, and
    # the live node (V2-684) writes `shadow: false` into it while it runs. These cases were green only
    # because that file had never existed on this machine; the first live run created it and two of them
    # went red, correctly.
    from nucleo import workspace
    from nucleo.errands import playbooks
    monkeypatch.setattr(workspace, "root", lambda: tmp_path)
    playbooks._override_cache = (None, {})
    from nucleo import errands
    yield errands
    _db.reset_db()


def _errand(env, objective="organizar una reunión con Iván esta tarde"):
    # The mandate its ONLY production birth gives (`watch._born_from_echo`): a reply leaves only inside it (V2-805).
    row = env.start(objective, kind="meeting",
                    mandate={"parties": ["c1"], "channels": ["telegram"], "may": ["message", "schedule"]})
    env.bind("telegram", "987", row["id"], "c1")
    return row


# ── shadow: the shipped default ──────────────────────────────────────────────────────────────────────────


# ── what a stranger cannot do ────────────────────────────────────────────────────────────────────────────


# ── the operator stays in charge ─────────────────────────────────────────────────────────────────────────


# ── it does not talk over itself ─────────────────────────────────────────────────────────────────────────


# ── the playbook is a briefing, never a gate ─────────────────────────────────────────────────────────────


# ── it closes itself when the thing really exists ────────────────────────────────────────────────────────

def test_an_unreadable_condition_NEVER_closes_an_errand(env, monkeypatch):
    from nucleo.errands import verify
    from widgets.agenda import data as agenda
    monkeypatch.setattr(agenda, "view_data", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no")))
    row = _errand(env)
    assert verify.check(row) is None
    assert verify.sweep_met() == []
    assert env.get(row["id"])["state"] not in ("closed",)


def test_a_meeting_the_operator_ALREADY_had_does_not_close_the_errand(env, monkeypatch):
    """Otherwise last week's dentist appointment closes today's errand about seeing Iván."""
    import time
    from nucleo.errands import verify
    from widgets.agenda import data as agenda
    row = _errand(env)
    old = time.strftime("%Y-%m-%d", time.localtime(row["created_at"] - 86400 * 3))
    today = time.strftime("%Y-%m-%d", time.localtime(row["created_at"]))
    monkeypatch.setattr(agenda, "view_data",
                        lambda *a, **k: {"meetings": [{"date": today, "title": "Dentista", "created": old}]})
    assert verify.check(row) is False


def test_a_meeting_created_FOR_this_errand_closes_it(env, monkeypatch):
    import time
    from nucleo.errands import verify
    from widgets.agenda import data as agenda
    row = _errand(env)
    today = time.strftime("%Y-%m-%d", time.localtime(row["created_at"]))
    monkeypatch.setattr(agenda, "view_data",
                        lambda *a, **k: {"meetings": [{"date": today, "title": "Iván", "created": today}]})
    assert verify.check(row) is True
    closed = verify.sweep_met()
    assert [c["id"] for c in closed] == [row["id"]]
    assert env.get(row["id"])["state"] == "closed"


# ── the whole chain, from the bus ────────────────────────────────────────────────────────────────────────

class _Beat:
    """The pulse's two beats an inbound answer crosses: the event router (V2-851 F4), then the errand's own."""

    def __init__(self, watch):
        self.w = watch
        self.COALESCE_S = watch.COALESCE_S

    async def tick(self, now=None):
        from nucleo.events import pump
        await pump.tick(now)
        await self.w.tick(now)

    def __getattr__(self, name):
        return getattr(self.w, name)


@pytest.fixture
def watcher(env, monkeypatch):
    from nucleo.conversation_host import events_in
    from nucleo.errands import watch
    from nucleo.events import pump
    monkeypatch.setattr(events_in, "_on", lambda: False)     # the pump obeys the route itself: that is what is measured
    watch.stop()
    pump.stop()
    watch._pending_births.clear()
    watch._pending_wakes.clear()
    yield _Beat(watch)
    pump.stop()
    watch.stop()
    watch._pending_births.clear()
    watch._pending_wakes.clear()


def _emit(topic, payload):
    import bus
    bus.emit_sync(topic, payload)


def _resumed(monkeypatch) -> list:
    """What the beat hands the worker: the errand's own task resumed, the inbound as its re-brief, its mandate on."""
    from nucleo.cli import worker_api_resume
    got = []
    monkeypatch.setattr(worker_api_resume, "resume_soon",
                        lambda uid, entry, src="answer", mandate=None: got.append((uid, entry, src, mandate)) or 1)
    return got


def test_an_answer_on_a_BOUND_conversation_resumes_its_task_as_a_worker_after_the_coalesce(watcher, env, monkeypatch):
    """The errand's answer is a WORKER task (operator, 2026-11-23): no turn of its own writes to the party any more."""
    from connectors.messaging import ingest
    woke = _resumed(monkeypatch)

    row = _errand(env)
    asyncio.run(watcher.tick())
    _emit(ingest.TOPIC_MSG, {"platform": "telegram", "chatId": "987", "messageId": "m1",
                             "body": "¿a las seis?"})
    now = __import__("time").time()
    asyncio.run(watcher.tick(now))
    assert woke == [], "the thread store has not caught up yet — waking now reads a conversation without it"
    asyncio.run(watcher.tick(now + watcher.COALESCE_S + 1))
    assert [(u, src) for u, _e, src, _m in woke] == [(row["id"], "event")]
    assert "¿a las seis?" in woke[0][1]["answer"] and woke[0][3]["may"] == ["message", "schedule"]
    assert woke[0][3]["chats"] == ["telegram:987"], "the mandate is bound to the errand's own conversation"
    assert env.get(row["id"])["last_inbound"] == "m1", "marked before the worker runs: never answered twice"


def test_an_answer_in_a_conversation_NOBODY_owns_wakes_nothing(watcher, env, monkeypatch):
    from connectors.messaging import ingest
    woke = _resumed(monkeypatch)
    _errand(env)
    asyncio.run(watcher.tick())
    now = __import__("time").time()
    _emit(ingest.TOPIC_MSG, {"platform": "whatsapp", "chatId": "otra", "messageId": "m9", "body": "hola"})
    asyncio.run(watcher.tick(now + 1))
    asyncio.run(watcher.tick(now + watcher.COALESCE_S + 2))     # past the coalesce: it WOULD have fired
    assert woke == []


def test_an_expired_errand_is_TOLD_once(watcher, env, monkeypatch):
    """Closing it in silence leaves him believing a gestión is still in flight. Its life is its task's, so the
    pulse's one expiry (`workers.lives_over` over `queue.expired`) ends it and tells it, with the errand's own line."""
    notes = []
    from nucleo.events import task_event
    from nucleo.pulse import workers
    monkeypatch.setattr(task_event, "told", lambda t, **k: notes.append(t))
    _errand(env)
    asyncio.run(workers.lives_over(__import__("time").time() + env.MAX_S + 10, lambda g: g))
    assert len(notes) == 1 and "The time for" in notes[0] and "nadie contestó" in notes[0]
    asyncio.run(workers.lives_over(__import__("time").time() + env.MAX_S + 20, lambda g: g))
    assert len(notes) == 1, "an ending is news once, not on every beat"


# ── V2-693 · A DEBT DUE NOW IS DUE NOW ───────────────────────────────────────────────────────────────────
def test_a_wake_queued_as_DUE_NOW_actually_fires(watcher, env, monkeypatch):
    """The owed-link waker queues `at: 0.0` to mean «no coalesce window, send it now».

    ⚠️ This is the bug that made V2-692e's whole capability dead on arrival, measured live the first time
    there was a debt to pay (2026-09-14, 20:47): the due test read `float(row.get("at") or now)`, `0.0` is
    falsy, so `or` swapped the sentinel for `now` and `now - now >= COALESCE_S` was False on every beat
    after. The wake sat in the queue forever — and since the queue is also what stops the waker from
    re-queueing, nothing logged again either. The operator saw a Meet link that existed in his calendar and
    never reached the person waiting for it.
    """
    got = _resumed(monkeypatch)

    row = _errand(env)
    watcher._pending_wakes[row["id"]] = {"at": 0.0, "inbound": ""}
    asyncio.run(watcher.tick(__import__("time").time()))
    assert [g[0] for g in got] == [row["id"]], "a wake queued as «due now» must fire on the very next beat"
    assert row["id"] not in watcher._pending_wakes


def test_a_wake_queued_JUST_NOW_still_waits_its_coalesce(watcher, env, monkeypatch):
    """The other side of the same read: the sentinel must not become «everything fires immediately».

    The window exists because a burst of messages is ONE answer, and a fix that made 0.0 work by dropping
    the arithmetic would have paid for the link by breaking that.
    """
    got = _resumed(monkeypatch)

    row = _errand(env)
    now = __import__("time").time()
    watcher._pending_wakes[row["id"]] = {"at": now, "inbound": "m1"}
    asyncio.run(watcher.tick(now + 1))
    assert got == []
    asyncio.run(watcher.tick(now + watcher.COALESCE_S + 1))
    assert [g[0] for g in got] == [row["id"]]


# ── V2-693 · WHAT THE DOSSIER CLAIMS IS STILL OPEN ───────────────────────────────────────────────────────


