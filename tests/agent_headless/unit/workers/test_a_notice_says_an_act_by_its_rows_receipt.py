"""What is said OUT OF TURN says an act the way the turn does: by its row's receipt (CRIT-CT18, INI-083 system 3).

A task matter (a browser task that ended, a send that failed, a step of an errand) used to be composed by a prompt of
its own that listed the verbs a recorded case had used («never say done, bought, paid, sent, booked or cancelled»): a
«subscribe me» or a «renew it» was not on the list. Now the mouth out of turn is handed the SAME sentence the turn's
prefix says acts by (`circuit.verdict.SAID`) and the row's own receipt (`verdict.of_row`): live → `started`, ended →
its verdict; a notice of no row carries no receipt and is said as it stands. Its notice is keyed by the kind its teller
declares, its row and its fact — never by `hash(text)`, which changed at every start; only a teller that declares the
LATEST one stands (a phase) makes a new notice replace the one still owed, so two distinct facts are never dropped.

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
    assert task_event._receipt("") == task_event._receipt("nobody") == "", "no row: no receipt at all"


@pytest.mark.parametrize("matter", ["No se pudo enviar el Telegram a Ana.", "Could not send the WhatsApp to Tony."])
def test_a_notice_of_no_row_is_said_as_it_stands_with_no_receipt(matter):
    system = sd._matter_messages(matter, "")[0]["content"]
    assert "done:" not in system and "unverifiable" not in system, "a connector's own fact is not «unconfirmed»"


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
    key, slot = task_event.identity(a, kind="phase", task_id="r-9", latest=True)
    assert slot == "phase:r-9" and key.startswith("phase:r-9:")
    assert key.endswith(hashlib.sha256(a.encode()).hexdigest()[:12]), "a digest, not the process's own hash()"
    other, slot2 = task_event.identity("Step 1/5: deleting groups", kind="phase", task_id="r-9", latest=True)
    assert other != key and slot2 == slot, "the latest phase of the row: a new notice in the same slot"
    assert task_event.identity("Laura proposes Thursday — yes?", kind="matter", task_id="r-9")[1] == "", \
        "a fact whose teller did not declare «the latest stands» takes no slot"
    assert task_event.identity("Could not send it.", kind="telegram")[1] == "", "no row: no slot"
    assert task_event.identity("x", kind="k", task_id="r", key="nav:1:handover") == ("nav:1:handover", "")


def _owed_world(monkeypatch):
    from voice import proactive

    async def _off(*a, **k):
        return False
    monkeypatch.setattr(proactive, "notify", _off)            # nobody to say it to: everything stays owed
    monkeypatch.setattr(notices, "push", lambda row: 0)


def _notify(text, key, slot, row):
    return asyncio.run(notices.notify("zaelar", text, key=key, task_id=row, kind="info",
                                      detail={"slot": slot} if slot else None))


@pytest.mark.parametrize("facts", [
    ("Laura propone el jueves a las 15:00 — ¿te va?", "La tarea «buscar hotel» murió sin resultado."),
    ("The order for the blue shirt was not placed.", "The page asks to confirm the purchase — yes?"),
])
def test_two_distinct_facts_of_one_row_are_both_owed(db, monkeypatch, facts):
    """Eight tellers with a row declare no kind: two of their facts on one row are two notices — a question and a
    death are never dropped for each other. Disarm: every fact with a row in the slot → the first one is lost."""
    _owed_world(monkeypatch)
    got = [_notify(f, *task_event.identity(f, kind="matter", task_id="e-1"), "e-1") for f in facts]
    assert [notices.get(g["id"])["state"] for g in got] == ["owed", "owed"]


def test_the_latest_phase_replaces_the_one_still_owed_never_silences_it(db, monkeypatch):
    _owed_world(monkeypatch)
    k1, slot = task_event.identity("Step 0/5", kind="phase", task_id="r-1", latest=True)
    k2, _ = task_event.identity("Step 1/5", kind="phase", task_id="r-1", latest=True)
    first, second = _notify("Step 0/5", k1, slot, "r-1"), _notify("Step 1/5", k2, slot, "r-1")
    assert second["duplicate"] is False and second["state"] == "owed", "the second one is not silenced"
    assert notices.get(first["id"])["state"] == "dropped", "the one still owed in the slot is replaced"
    assert _notify("Step 1/5", k2, slot, "r-1")["duplicate"] is True, "the same fact twice: once"
    k3, slot3 = task_event.identity("Other row", kind="phase", task_id="r-2", latest=True)
    _notify("Other row", k3, slot3, "r-2")
    assert notices.get(second["id"])["state"] == "owed", "another row's slot is not touched"


def test_a_build_that_installed_nothing_names_its_shortfall_as_a_fact_for_the_model():
    from nucleo.cli import worker_api_widget
    assert not hasattr(worker_api_widget, "NOT_INSTALLED"), "no fixed line he hears in the core"
