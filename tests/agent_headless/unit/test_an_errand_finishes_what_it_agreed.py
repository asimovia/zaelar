"""V2-692 — the errand BOOKS what it agreed, and a live incumbent yields the conversation.

The second live run (2026-09-14). The operator gave ONE order — organise a meeting with his test contact —
and then had to drive every step of it by hand: authorise the send four times, tell the agent the reply had
arrived, tell it to accept, and in the end no meeting existed, in our agenda or in his Google Calendar, and
no Meet link was ever created. His verdict: «asegúrate de que es el propio agente Zaelar el que se encarga
de todo sin que tú le digas más que el disparo de salida».

**Four defects were stacked under that one sentence**, and three of them are silent by construction:

  1. the errand born from his order got ZERO conversations — `bind()` refuses a thread another errand
     already holds, and NOBODY read that refusal. Yesterday's errand was still live (it had reached
     `agreed` and could never verify, see 3), so it kept the binding with a deadline sixteen hours past;
  2. so the answer that DID arrive woke the STALE errand, against yesterday's objective;
  3. `party.parse` returns an `agreed` block and nothing has ever read it — the errand reached «hora
     acordada» and wrote nothing anywhere;
  4. and `verify.meeting_exists` filters on a `created` stamp the agenda has never written, so NO errand in
     this house could close by being achieved — only by running out of time.

The cases below are ordered by that chain, because that is how they were found.
"""
from __future__ import annotations

from nucleo.events import task_event  # noqa: E402 — the matters a task was told (V2-851 F4)


import asyncio

import pytest

pytestmark = pytest.mark.usefixtures("fixed_dates_to_come")   # its 2026 dates are to come


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Isolated ledger AND isolated widget stores — these cases drive the real agenda."""
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    import memory.db as _db
    _db.reset_db()
    from widgets import store as wstore
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path / "widgets"))
    monkeypatch.setattr(wstore, "_last_hash", {})
    # The operator's own `config/playbooks.json` must not decide what green means here (it holds `shadow`).
    from nucleo import workspace
    from nucleo.errands import playbooks
    monkeypatch.setattr(workspace, "root", lambda: tmp_path)
    playbooks._override_cache = (None, {})
    # ⚠️ AND his real Google Calendar must not either. `gcal.commit_meeting` pushes to Google whenever the
    # connector says connected — this suite writes meetings, so a connected operator would get test rows in
    # a calendar only he can clean out. Third payment of that class (V2-673, V2-684, V2-689b).
    from widgets.agenda import gcal
    monkeypatch.setattr(gcal, "svc", lambda: None)
    from nucleo import errands
    yield errands
    _db.reset_db()


def _order(env, objective="organizar una reunión con Iván esta tarde"):
    """An errand as `watch._born_from_echo` builds it: the operator's objective and his mandate."""
    return env.start(objective, kind="meeting",
                     mandate={"parties": ["c1"], "channels": ["telegram"], "may": ["message", "schedule"]})


# ── 1 · the conversation is CLAIMED, never left to a row that is over ────────────────────────────────────
def test_a_new_order_TAKES_the_conversation_from_a_stale_errand(env):
    """The operator's newest word about this person is the current one.

    `bind()` is still right to refuse — two objectives answering one person is how they get two different
    replies to one message. What was wrong is that the refusal went nowhere.
    """
    old = _order(env, "organizar una reunión de prueba en las próximas 4 horas")
    assert env.bind("telegram", "1000000017", old["id"], "c1")
    env.update(old["id"], state="agreed")

    new = _order(env, "acordar una hora para mañana por la tarde y mandar un enlace de Meet")
    assert env.claim("telegram", "1000000017", new["id"], "c1") is True

    assert [(t["platform"], t["chat_id"]) for t in env.threads(new["id"])] == [("telegram", "1000000017")]
    assert env.threads(old["id"]) == [], "the incumbent released it"
    assert env.get(old["id"])["state"] in env.DONE, "and it is over, not merely unbound"
    assert env.for_thread("telegram", "1000000017")["id"] == new["id"]


def test_the_superseded_errand_is_TOLD_and_never_ends_in_silence(env, monkeypatch):
    """An errand he believes is in flight may not disappear quietly — `watch._report_expired`'s own rule."""
    said = []
    monkeypatch.setattr(task_event, "told", lambda t, **_k: said.append(t))

    old = _order(env, "reservar mesa el jueves")
    env.bind("telegram", "55", old["id"], "c1")
    new = _order(env, "organizar una reunión mañana")
    env.claim("telegram", "55", new["id"], "c1")

    assert any("reservar mesa el jueves" in t for t in said), \
        "he has to hear WHICH gestión was ended, not that one was"


# ── 2 · the agreement is WRITTEN ────────────────────────────────────────────────────────────────────────


def test_the_title_comes_from_the_LANGUAGE_TABLE_and_names_the_party(env, monkeypatch):
    """It lands in his agenda and, through the connector, in his real Google Calendar — a row only he can
    delete. So it is a text he READS, and V2-676's rule applies: one table, translated at onboarding, never
    an f-string in Castilian inside the errand."""
    from i18n import langs as _langs
    from nucleo.errands import book
    monkeypatch.setattr(_langs, "spec", lambda: type("S", (), {"errand_meeting_title": "Meeting with {name}"})())

    assert book._title("Pruebas Zaelar") == "Meeting with Pruebas Zaelar"
    del env


# ── 3 · the link the engine minted travels in the SAME message ──────────────────────────────────────────


# ── 3b · what it may PROMISE is read from the world, and it writes ONE meeting ───────────────────────────


def test_an_unreadable_connector_means_DO_NOT_PROMISE(env, monkeypatch):
    """Fails closed, like every other reader of a capability: the cost of staying quiet is one message the
    operator sends by hand; the cost of the other direction is a person waiting for a link forever."""
    from nucleo.errands import book
    from widgets.agenda import gcal

    def _boom():
        raise RuntimeError("el conector no responde")
    monkeypatch.setattr(gcal, "connected", _boom)
    assert book.can_mint_link() is False
    del env


def test_the_verifier_reads_the_errands_OWN_slot_and_not_a_neighbour(env, monkeypatch):
    """The other half of the same live defect: with nothing written at the agreed hour, `verify` closed the
    errand as achieved against a DIFFERENT meeting in the window. A verifier that accepts a neighbouring
    fact is how «done» stops meaning done."""
    from nucleo.errands import verify
    from widgets.agenda import data as agenda
    agenda.apply_action("add_meeting", {"title": "Meeting with alguien", "date": "2026-09-15",
                                        "startTime": "16:00"})
    row = _order(env)
    env.update(row["id"], done_when={"widget": "agenda", "has": "meeting", "at": "2026-09-15 17:00"})

    assert verify.check(env.get(row["id"])) is False, "nothing at 17:00 — it is NOT done"

    agenda.apply_action("add_meeting", {"title": "Meeting with Iván", "date": "2026-09-15",
                                        "startTime": "17:00"})
    assert verify.check(env.get(row["id"])) is True


# ── 3c · the link that arrives LATE is still delivered ───────────────────────────────────────────────────


def test_the_beat_WAKES_it_the_moment_the_link_exists(env, monkeypatch):
    """Queued as a WAKE and never sent as a bare URL: the message has to be written in the PARTY's
    language, and the only thing here that knows it is the turn that reads their words."""
    from nucleo.errands import watch
    from widgets.agenda import data as agenda
    from widgets import store
    row = _order(env)
    env.bind("telegram", "987", row["id"], "c1")
    env.update(row["id"], state="agreed",
               done_when={"widget": "agenda", "has": "meeting", "at": "2026-09-15 19:00",
                          "link_owed": True})
    watch._pending_wakes.clear()
    watch._wake_for_owed_links(0.0)
    assert not watch._pending_wakes, "nothing to deliver while Google has minted nothing"

    db = agenda.load_db()
    db.setdefault("meetings", []).append(
        {"title": "Reunión", "date": "2026-09-15", "startTime": "19:00",
         "meetLink": "https://meet.google.com/late-link"})
    store.save(agenda.WIDGET_ID, db)

    watch._wake_for_owed_links(0.0)
    assert row["id"] in watch._pending_wakes
    watch._pending_wakes.clear()


def test_an_errand_that_still_OWES_the_link_is_not_done(env, monkeypatch):
    """⚠️ Measured live three minutes after the previous fix (2026-09-14, 20:32), and it is the THIRD time a
    verifier has closed an errand it should not have.

    The meeting moved to the agreed 17:00, the verifier saw a meeting at 17:00, and closed the errand as
    «la gestión está hecha y verificada» — with the link debt still outstanding. Closing releases the
    conversation, so the link can then never be delivered and the person is left waiting for something
    nobody is going to send.

    «Acordar la videollamada Y MANDARLE el enlace» is one errand with two halves. The operator's condition
    reads literally: «la tarea no termina hasta que no está correctamente programada esa reunión» —
    and programada includes what was promised about it.
    """
    from nucleo.errands import verify
    from widgets.agenda import data as agenda
    agenda.apply_action("add_meeting", {"title": "Meeting with Iván", "date": "2026-09-15",
                                        "startTime": "17:00"})
    row = _order(env)
    env.update(row["id"], done_when={"widget": "agenda", "has": "meeting",
                                     "at": "2026-09-15 17:00", "link_owed": True})
    assert verify.check(env.get(row["id"])) is False, "the meeting exists and the errand is NOT done"

    from nucleo.errands import book
    env.update(row["id"], done_when=book.clear_owed(env.get(row["id"])))
    assert verify.check(env.get(row["id"])) is True, "debt paid — now it is"


def test_the_sweep_leaves_an_indebted_errand_OPEN(env, monkeypatch):
    """End to end over the sweep that actually closes things, because that is the caller that did it."""
    from nucleo.errands import verify
    from widgets.agenda import data as agenda
    agenda.apply_action("add_meeting", {"title": "Meeting with Iván", "date": "2026-09-15",
                                        "startTime": "17:00"})
    row = _order(env)
    env.bind("telegram", "987", row["id"], "c1")
    env.update(row["id"], state="agreed",
               done_when={"widget": "agenda", "has": "meeting", "at": "2026-09-15 17:00",
                          "link_owed": True})

    assert verify.sweep_met() == []
    assert env.get(row["id"])["state"] == "agreed"
    assert env.threads(row["id"]), "and it still owns the conversation it has to answer on"


# ── 4 · and now it can CLOSE by being achieved ──────────────────────────────────────────────────────────
def test_the_agenda_STAMPS_the_day_a_meeting_was_written(env):
    """Without it `verify.meeting_exists` — «a row the errand itself could have produced has to SAY SO» —
    could only ever return False, so no errand in this house could close by being ACHIEVED. Its own note
    records that the unit test missed this by writing `created` BY HAND, measuring a shape the real data
    has never had. This case asks the PRODUCT to write it."""
    import time
    from widgets.agenda import data as agenda
    agenda.apply_action("add_meeting", {"title": "Reunión con Iván", "date": "2026-09-15",
                                        "startTime": "19:00"})
    m = agenda.load_db()["meetings"][0]
    assert m.get("created") == time.strftime("%Y-%m-%d")
    del env


def test_a_meeting_he_ALREADY_HAD_closes_nothing(env):
    """The «not already there» half is what makes it a verification instead of a coincidence — an errand
    about seeing somebody this afternoon must not be closed by last week's dentist."""
    import time
    from nucleo.errands import verify
    from widgets.agenda import data as agenda
    day = time.strftime("%Y-%m-%d", time.localtime(time.time() + 3600))
    db = agenda.load_db()
    db.setdefault("meetings", []).append(
        {"title": "Cine con María", "date": day, "startTime": "19:00", "created": "2020-01-01"})
    from widgets import store
    store.save(agenda.WIDGET_ID, db)

    row = _order(env)
    assert verify.check(row) is False


# ── 5 · his permission travels with his ORDER ───────────────────────────────────────────────────────────
def test_writing_to_a_person_no_longer_asks_him_for_permission(env):
    """His words: «si yo específicamente digo que se haga una acción y eso requiere mandar un mensaje,
    obviamente ese permiso pasa ya por hecho». Measured live: the worker was gated FOUR times on one order
    and he had to answer «I don't want you to ask» to get his own errand moving.

    `send_to` is only ever reached while executing something he just asked for — a voice turn, or a worker
    his turn spawned. The gate it carried made him give the same permission twice.
    """
    from nucleo.acts.frontend import declared_actions
    from widgets import actions as wa
    assert wa.friction(declared_actions("mensajeria")["send_to"], "send_to") == wa.FAST   # whoever runs it
    del env


def test_ANSWERING_something_that_arrived_is_still_gated(env):
    """The counterweight, and it is his own rule: «hay una regla de que no se contestan a mensajes». A
    reply is nobody's order — it is the engine deciding to speak for him about something he has not seen."""
    from nucleo.acts.frontend import declared_actions
    from widgets import actions as wa
    from nucleo.workers import exit_risk     # one door: its exit asks by its type, whoever runs it (CRIT-T2e)
    assert wa.friction(declared_actions("mensajeria")["reply"], "reply") == wa.FAST
    assert exit_risk.asks_by_itself("mensajeria", "reply", {"n": 1, "text": "w_x"})
    del env


def test_the_errands_worker_books_and_calls_off_its_own_meeting_through_the_agendas_acts(env, monkeypatch):
    """An errand's answer is a worker task (2026-11-23): its worker books the agreed hour and calls it off with the
    agenda's own `add_meeting` / `cancel_meeting`, which become the errand's when the task IS an errand (read off the
    task's row, never a payload field): written inside the mandate, proposed to him without `schedule`. Any other
    worker's call is the plain agenda write. Disarmed (`errand_now` ignored), the errand records nothing."""
    from types import SimpleNamespace
    from nucleo.cli import worker_api_exec
    from widgets import runtime
    from widgets.agenda import data as agenda
    _man, _get = runtime.get("agenda"), runtime.get     # the test's store dir is no widget root: keep the card found
    monkeypatch.setattr(runtime, "get", lambda w, *a, **k: _man if w == "agenda" else _get(w, *a, **k))
    row = _order(env)
    rec = SimpleNamespace(uid=row["id"], task_id="t-1", trace_id="")

    def _card(act, p, r=rec):
        return asyncio.run(worker_api_exec._exec_allow("widget_data", {"widget_id": "agenda", "action": act,
                                                                        "payload": p}, r))

    def _on(day):
        return [m for m in agenda.view_data()["meetings"] if m.get("date") == day]
    named = _card("add_meeting", {"date": "tue 2031-03-04", "startTime": "17:00", "title": "w_call", "errand": "w_other"})
    assert named.get("error") == "field_unknown" and not _on("2031-03-04"), "a payload never names the errand"
    got = _card("add_meeting", {"date": "tue 2031-03-04", "startTime": "17:00", "attendees": ["Iván"], "title": "w_call"})
    assert got["ok"], got
    assert [m["startTime"] for m in _on("2031-03-04")] == ["17:00"]
    assert env.get(row["id"])["state"] == "agreed" and env.get(row["id"])["done_when"]["at"] == "2031-03-04 17:00"
    mid = _on("2031-03-04")[0]["meetingId"]             # the worker names the row by its id (V2-965)
    off = _card("cancel_meeting", {"meetingId": mid, "date": "tue 2031-03-04", "reason": "w_no"})
    assert off["ok"] and not _on("2031-03-04"), off
    bare = env.start("tomar un café con Iván", kind="meeting", mandate={"channels": ["telegram"], "may": ["message"]})
    rec.uid = bare["id"]
    got = _card("add_meeting", {"date": "wed 2031-03-05", "startTime": "10:00", "attendees": ["Iván"], "title": "w_coffee"})
    assert not got["ok"] and "NOT written" in got["error"] and not _on("2031-03-05"), got
    from nucleo.errands import proposals
    assert [p["errand_id"] for p in proposals.pending()] == [bare["id"]], "proposed to him for his yes"
    assert not _card("cancel_meeting", {"meetingId": "w_coffee", "date": "wed 2031-03-05"})["ok"] \
        and env.get(bare["id"])["state"] != "closed", \
        "a cancel it could not carry out leaves the errand (and its proposal) as they were"
    plain = SimpleNamespace(uid="w_not_an_errand", task_id="t-2", trace_id="")
    assert _card("add_meeting", {"date": "thu 2031-03-06", "startTime": "09:00", "title": "w_dentist"}, plain)["ok"]
    assert [m["title"] for m in _on("2031-03-06")] == ["w_dentist"], "any other worker: the plain agenda write"
