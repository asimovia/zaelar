"""What is said OUT OF TURN says an act the way the turn does: by its row's receipt (CRIT-CT18, INI-083 system 3).

A task matter (a browser task that ended, a send that failed, a step of an errand) used to be composed by a prompt of
its own that listed the verbs a recorded case had used («never say done, bought, paid, sent, booked or cancelled»): a
«subscribe me» or a «renew it» was not on the list. Now the mouth out of turn is handed the SAME sentence the turn's
prefix says acts by (`circuit.verdict.SAID`) and the row's own receipt (`verdict.of_row`): live → `started`, ended →
its verdict, no row → `unverifiable`. Its notice is keyed by the kind its teller declares and its row — never by
`hash(text)`, which changed at every start — and a new notice of that kind on that row replaces the one still owed.

Varied: two kinds of task (a purchase in the browser, a message sent), Spanish and English facts, a counter phase.
"""
from __future__ import annotations

import asyncio
import hashlib
import time

import pytest

from memory import db as memdb
from nucleo.circuit import ledger, verdict
from nucleo.events import task_event
from nucleo.pulse import notices
from nucleo.workers import spoken_delivery as sd


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    yield
    memdb.reset_db()


def _row(uid: str, state: str, v: str = "") -> None:
    ledger.store().task_put({"id": uid, "goal": uid, "state": state, "created_at": int(time.time())})
    if v:
        ledger.store().task_patch(uid, verdict=v)


@pytest.mark.parametrize("matter", [
    "La tarea del navegador «Cómprame la camiseta azul» terminó. La página muestra: Camiseta azul — 19,90 €.",
    "The task «subscribe me to the weekly box» ended. Its page shows the plan at $29/month.",
])
def test_the_notice_is_told_with_the_turns_own_sentence_and_its_receipt(matter):
    system = sd._matter_messages(matter, "started")[0]["content"]
    from nucleo.conversation_host import prefix
    assert verdict.SAID in system and verdict.SAID == prefix._said_done(), "one sentence, read by both mouths"
    assert "done: started" in system
    assert "bought" not in system and "booked" not in system, "no list of verbs for a recorded case"
    assert "nothing has finished unless" not in system


def test_the_receipt_is_the_rows(db):
    _row("buy-1", "running")
    _row("send-1", "done", "met")
    _row("buy-2", "failed", "unmet")
    assert task_event._receipt("buy-1") == "started", "a live row: begun, its end not seen"
    assert task_event._receipt("send-1") == "met"
    assert task_event._receipt("buy-2") == "unmet"
    assert task_event._receipt("") == task_event._receipt("nobody") == "unverifiable", "no row: nothing confirmed it"


def test_the_mouth_is_handed_the_rows_receipt(db, monkeypatch):
    _row("send-2", "done", "met")
    got = {}

    async def _matter(text, *, verdict="", timeout=0):
        got.update(verdict=verdict)
        return text

    async def _notify(*a, **k):
        got.update(k)
    monkeypatch.setattr(sd, "matter", _matter)
    monkeypatch.setattr(notices, "notify", _notify)
    asyncio.run(task_event._say("The message to Tony went out.", "send-2", "send:send-2:x", "send:send-2"))
    assert got["verdict"] == "met" and got["key"] == "send:send-2:x" and got["detail"] == {"slot": "send:send-2"}


def test_the_identity_is_its_kind_and_row_and_holds_across_restarts():
    a = "Paso 0/5: borrando grupos"
    key, slot = task_event.identity(a, kind="phase", task_id="r-9")
    assert slot == "phase:r-9" and key.startswith("phase:r-9:")
    assert key.endswith(hashlib.sha256(a.encode()).hexdigest()[:12]), "a digest, not the process's own hash()"
    other, slot2 = task_event.identity("Step 1/5: deleting groups", kind="phase", task_id="r-9")
    assert other != key and slot2 == slot, "a new fact of the same kind on the row: a new notice in the same slot"
    assert task_event.identity("Could not send it.", kind="telegram")[1] == "", "no row: no slot"
    assert task_event.identity("x", kind="k", task_id="r", key="nav:1:handover") == ("nav:1:handover", "")


def test_a_new_notice_replaces_the_one_still_owed_never_silences_it(db, monkeypatch):
    from voice import proactive

    async def _off(*a, **k):
        return False
    monkeypatch.setattr(proactive, "notify", _off)            # nobody to say it to: both stay owed
    monkeypatch.setattr(notices, "push", lambda row: 0)
    k1, slot = task_event.identity("Step 0/5", kind="phase", task_id="r-1")
    k2, _ = task_event.identity("Step 1/5", kind="phase", task_id="r-1")
    first = asyncio.run(notices.notify("zaelar", "Step 0/5", key=k1, detail={"slot": slot}, task_id="r-1", kind="info"))
    second = asyncio.run(notices.notify("zaelar", "Step 1/5", key=k2, detail={"slot": slot}, task_id="r-1", kind="info"))
    assert second["duplicate"] is False and second["state"] == "owed", "the second one is not silenced"
    assert notices.get(first["id"])["state"] == "dropped", "the one still owed in the slot is replaced"
    again = asyncio.run(notices.notify("zaelar", "Step 1/5", key=k2, detail={"slot": slot}, task_id="r-1", kind="info"))
    assert again["duplicate"] is True, "the same fact twice: once"
    k3, slot3 = task_event.identity("Other row", kind="phase", task_id="r-2")
    asyncio.run(notices.notify("zaelar", "Other row", key=k3, detail={"slot": slot3}, task_id="r-2", kind="info"))
    assert notices.get(second["id"])["state"] == "owed", "another row's slot is not touched"


def test_a_build_that_installed_nothing_names_its_shortfall_as_a_fact_for_the_model():
    from nucleo.cli import worker_api_widget
    assert not hasattr(worker_api_widget, "NOT_INSTALLED"), "no fixed line he hears in the core"
