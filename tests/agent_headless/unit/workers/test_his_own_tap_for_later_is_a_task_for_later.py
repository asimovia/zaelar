"""His own tap for LATER is a task for later, the same row as any other (V2-955 «Programar» on V2-953 #6).

The composer's «Programar» used to write the messaging card's own queue (`not_before`): a second registry beside the
task rows, and its strip read a list that never held a reply, so on a real engine the strip never appeared (found
end to end; the client test had fed it rows). Now a card's own act carrying `run_at` is kept at the widget action
door through THE seam (`circuit.later.parks`), approved by his HAND — the only door that writes that approval — and:

  · the row is named by what its act declares (to whom, by which channel, its first words), never by the action id;
  · its time is the instant he meant, with his offset, whatever zone the engine runs in;
  · the card never sees the time and queues nothing now; its data carries the row (`_later`, any card) and the board's
    one cancel ends row and clock;
  · its clock counts in the instant a sleeping host reports for waking; at its time it leaves through the exit door
    with no question (his tap approved it); past `LATE_S` it does not leave late but needs him, and the card says so;
  · no other road can write «hand»: a worker's or the model's call that carries `run_at` is parked as what it is.

Driven through the real routes with no injected rows. Names are invented.
"""
from __future__ import annotations

import asyncio
import pathlib
import re
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nucleo.circuit import later, ledger
from nucleo.pulse import scheduler

CHAT = {"platform": "telegram", "chatId": "777"}


@pytest.fixture
def card(tmp_path, monkeypatch):
    from widgets import server_api, store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    from widgets.mensajeria import data as msgs
    from widgets.messages import thread
    db = msgs.load_db()
    db["platforms"] = {"telegram": {"status": "connected", "reported": True}}
    db["chat_index"] = {"telegram": {"rows": {"777": {"chatId": "777", "name": "Rowan Pike", "kind": "person",
                                                      "ts": time.time()}}, "complete": True}}
    thread._thread(db, "telegram", "777")["msgs"] = [{"id": "t1", "dir": "in", "who": "Rowan Pike", "body": "hola",
                                                      "ts": time.time()}]
    msgs.store.save(msgs.WIDGET_ID, db)
    msgs.apply_action("open", dict(CHAT))
    app = FastAPI()
    app.include_router(server_api.router)
    from server import tasks_api
    app.include_router(tasks_api.router)

    async def _quiet(*a, **k):
        return None
    from nucleo.pulse import notices
    monkeypatch.setattr(notices, "notify", _quiet)
    return TestClient(app), msgs


def _tomorrow_nine(offset_h: int) -> tuple[str, float]:
    tz = timezone(timedelta(hours=offset_h))
    d = (datetime.now(tz) + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    return d.isoformat(timespec="minutes"), d.timestamp()


def _tap(c, run_at, text="feliz cumple, Rowan", ref="cREF1"):
    return c.post("/widgets/mensajeria/action", json={"action": "send_draft", "payload": {
        "chat": dict(CHAT), "ref": ref, "box_key": "c:telegram:777", "text": text, "files": [], "run_at": run_at}}).json()


def test_his_tap_parks_one_row_the_card_shows_and_the_board_cancels(card):
    c, msgs = card
    run_at, instant = _tomorrow_nine(-5)                   # a browser in New York; the engine wherever it is
    got = _tap(c, run_at)
    assert got.get("ok") and got.get("scheduled"), got
    uid = got["result"]["task"]
    row = ledger.store().task_get(uid)
    assert row["mode"] == "scheduled" and row["state"] == "waiting" and int(row["due_at"]) == int(instant)
    assert "feliz cumple" in row["title"] and "send_draft" not in row["title"], row["title"]
    art = ledger.store().artifact_get(uid, later.SLOT)
    assert art["approved"] == "hand" and art["retained"]["payload"]["action"] == "send_draft"
    assert later.RUN_AT not in art["retained"]["payload"]["payload"], "the card never sees a time"
    db = msgs.load_db()
    assert not db.get("pending_reply") and not db.get("pending_send"), "nothing is queued now"
    kept = c.get("/widgets/mensajeria/data").json().get("_later") or []
    assert [k["id"] for k in kept] == [uid] and kept[0]["payload"]["chat"] == CHAT and kept[0]["state"] == "waiting"
    job = str(row["schedule"]["job"])
    assert scheduler.is_pending(job)
    assert c.post(f"/api/tasks/{uid}/cancel").json().get("ok")
    later.on_ended({"task_id": uid})          # `task.ended`, which the boot subscribes it to (`later.subscribe`)
    assert ledger.store().task_get(uid)["state"] == "cancelled" and not scheduler.is_pending(job)
    assert not (c.get("/widgets/mensajeria/data").json().get("_later") or [])


def test_a_time_with_his_offset_is_the_instant_he_meant():
    for offset in (1, -5, 9):                  # Madrid, New York, Tokyo — whatever zone the engine runs in
        raw, instant = _tomorrow_nine(offset)
        assert later.when({later.RUN_AT: raw})[0] == pytest.approx(instant), raw


def test_a_time_it_cannot_keep_is_refused_in_his_words_and_nothing_is_queued(card):
    c, msgs = card
    from i18n import langs
    got = _tap(c, "2020-01-01T09:00+01:00")
    assert got.get("ok") is False and "not a time I can keep" in got["error"], got
    assert got.get("message") == langs.current_language().later_refused_past and got["message"], got
    assert not msgs.load_db().get("pending_reply")


def test_a_card_send_that_still_carries_at_is_refused_never_held(card):
    """The card's own queue for later (`not_before`) has no writer: an older screen's `at` neither leaves now nor waits."""
    c, msgs = card
    got = c.post("/widgets/mensajeria/action", json={"action": "send_draft", "payload": {
        "chat": dict(CHAT), "ref": "cOLD", "box_key": "c:telegram:777", "text": "hola", "files": [],
        "at": _tomorrow_nine(1)[0]}}).json()
    assert got.get("ok") is False and got.get("error") == "stale_screen" and got.get("message"), got
    db = msgs.load_db()
    assert not db.get("pending_reply") and not db.get("pending_send"), "nothing queued, now or for later"


def test_at_its_time_it_takes_its_own_draft_and_never_the_one_he_is_writing(card):
    """The act a row holds is the card's own Send: at its time it drops the conversation's draft only when that draft
    IS the text leaving — what he is typing tomorrow at 9:00 stays in his box."""
    c, msgs = card
    from widgets.messages import drafts
    send = {"chat": dict(CHAT), "box_key": "c:telegram:777", "text": "feliz cumple, Rowan", "files": []}
    act = lambda a, p: c.post("/widgets/mensajeria/action", json={"action": a, "payload": p}).json()
    act("open", dict(CHAT))                      # his tap on the chat, then the box writes into the open one
    act("draft", {"text": "lo que escribo mañana"})
    assert act("send_draft", {**send, "ref": "cA"}).get("ok")
    key = drafts.key({"platform": "telegram", "chatId": "777"})
    assert (msgs.load_db().get("drafts") or {}).get(key, {}).get("text") == "lo que escribo mañana"
    act("draft", {"text": "feliz cumple, Rowan"})
    assert act("send_draft", {**send, "ref": "cB"}).get("ok")
    assert key not in (msgs.load_db().get("drafts") or {}), "the draft that left stayed behind"


def test_its_clock_wakes_a_sleeping_host_in_time(card):
    c, _msgs = card
    run_at, instant = _tomorrow_nine(1)
    _tap(c, run_at)
    from nucleo.pulse import wake
    nxt, why = wake.next_due(time.time())
    assert nxt is not None and nxt <= instant + 1 and why.get("scheduler") == pytest.approx(instant, abs=1), why


@pytest.fixture
def exit_asks(monkeypatch):
    """At its time the act runs as the worker runs acts, and the exit door ASKS — as it would for a send with no words
    of his on the task: his tap is the approval it asks for."""
    from nucleo.cli import worker_api
    from nucleo.workers import exit_gate
    ran = []

    async def _exec(action, payload, rec):
        ran.append((action, payload))
        return {"ok": True}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    monkeypatch.setattr(exit_gate, "leave", lambda rec, a, p: type("X", (), {
        "question": "¿Lo envío?", "refused": "", "on_yes": p, "payload": p})())
    from nucleo.request import consent_ask, send_receipt
    monkeypatch.setattr(consent_ask, "recount", lambda *a, **k: None)
    monkeypatch.setattr(send_receipt, "follow_soon", lambda *a, **k: None)
    return ran


def test_at_its_time_his_tap_leaves_through_the_door_with_no_question(card, exit_asks):
    c, _msgs = card
    uid = _tap(c, _tomorrow_nine(1)[0])["result"]["task"]
    res = asyncio.run(later.fire(uid))
    assert res.get("ok") and not res.get("needs_you"), res
    (action, payload), = exit_asks
    assert action == "widget_data" and payload["payload"]["text"] == "feliz cumple, Rowan"


def test_too_late_it_does_not_leave_and_the_card_says_it_needs_him(card, exit_asks, monkeypatch):
    c, _msgs = card
    uid = _tap(c, _tomorrow_nine(1)[0])["result"]["task"]
    at = float(ledger.store().task_get(uid)["due_at"])
    from nucleo.request import consent_ask
    monkeypatch.setattr(consent_ask, "ask_consent", lambda *a, **k: ({}, "ask-1"))
    res = asyncio.run(later.fire(uid, now=at + later.LATE_S + 60))
    assert res.get("needs_you") and not exit_asks, res
    kept = [k for k in (c.get("/widgets/mensajeria/data").json().get("_later") or []) if k["id"] == uid]
    assert [k["state"] for k in kept] == ["needs_you"], kept
    from i18n import langs
    late = langs.current_language().later_why_late.format(minutes=round((later.LATE_S + 60) / 60))
    assert kept[0]["why"] == late and late, "he reads why, in his words, never an empty «No salió: »"


def test_no_other_road_writes_his_hand():
    """A worker's or the model's call is parked as what it is, whatever its payload says about who approved it."""
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3600))
    call = {"widget_id": "mensajeria", "action": "send_draft", "verdict": "hand", "approved": "hand",
            "payload": {"chat": dict(CHAT), "text": "x", "approved": "hand"}, later.RUN_AT: at}
    got, _ = later.parks(None, "widget_data", call)
    assert ledger.store().artifact_get(got["result"]["task"], later.SLOT)["approved"] == "pass"
    writers = [str(p) for p in pathlib.Path(".").glob("**/*.py")
               if ".venv" not in p.parts and "tests" not in p.parts
               and re.search(r"verdict\s*=\s*[\"']hand[\"']", p.read_text(encoding="utf-8", errors="ignore"))]
    assert writers == ["widgets/server_api.py"], writers


@pytest.fixture
def real_door(monkeypatch):
    """At its time the held act crosses the REAL exit door and the REAL model door (`brain_action`); only the card's
    outbound send is replaced, so nothing leaves this machine."""
    sent = []
    from widgets.mensajeria import card_send
    monkeypatch.setattr(card_send, "send", lambda p: sent.append(dict(p)) or {"ok": True, "queued": True})
    from nucleo.request import consent_ask, send_receipt
    monkeypatch.setattr(consent_ask, "recount", lambda *a, **k: None)
    monkeypatch.setattr(send_receipt, "follow_soon", lambda *a, **k: None)
    return sent


def test_at_its_time_his_tap_crosses_the_real_doors_with_its_screen_keys(card, real_door):
    """His hand wrote the call (`approved: hand`, written only by the screen's route): the model's doors do not refuse
    the keys only his screen writes on THAT call (#650 R1 — they refused every screen-scheduled send as `field_unknown`)."""
    c, _msgs = card
    uid = _tap(c, _tomorrow_nine(1)[0])["result"]["task"]
    res = asyncio.run(later.fire(uid))
    assert res.get("ok") and not res.get("needs_you"), res
    assert [p.get("text") for p in real_door] == ["feliz cumple, Rowan"], real_door


def test_a_worker_call_with_a_screen_key_is_still_refused_at_the_real_door(card, real_door):
    """The inverse: a call his hand did not write (a worker's) carrying `text` on `send_draft` is refused."""
    from nucleo.workers import exit_gate
    rec = type("R", (), {"task_id": "t-w", "uid": "t-w"})()
    ex = exit_gate.gate(rec, {"widget_id": "mensajeria", "action": "send_draft",
                              "payload": {"chat": dict(CHAT), "text": "hola", "box_key": "c:telegram:777", "ref": "cW"}})
    assert ex.refused and "field_unknown" in ex.refused and not real_door, ex.refused


def test_his_yes_after_needs_you_crosses_the_real_doors_with_its_screen_keys(card, real_door):
    """Too late, it needs him; his yes runs the held act through the ANSWER door (`worker_api_answer.answer` →
    `_run_retained(e, _record_for(e))`), not `fire`. The provenance is read where every caller meets (#650 R1b): the
    call his hand wrote keeps its screen keys there too, so his yes is never refused `field_unknown`."""
    from nucleo.circuit import later_fire
    from nucleo.cli.worker_api_asks import _artefact, _record_for
    from nucleo.cli.worker_api_retained import _run_retained
    c, _msgs = card
    uid = _tap(c, _tomorrow_nine(1)[0])["result"]["task"]
    at = float(ledger.store().task_get(uid)["due_at"])
    res = asyncio.run(later_fire.fire(uid, now=at + later.LATE_S + 60))
    assert res.get("needs_you") and not real_door, res
    e = dict(_artefact(uid))
    assert (e.get("retained") or {}).get("action") and not e.get(later.SLOT), "the answer door's entry, as it keeps it"
    got = asyncio.run(_run_retained({**e, "answer": "sí"}, _record_for(e)))
    assert got.get("ok") is not False, got
    assert [p.get("text") for p in real_door] == ["feliz cumple, Rowan"], real_door
