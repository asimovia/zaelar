"""V2-706 · the party who agreed to a meeting may call it off, and the conversation remembers the gestión.

Measured 2026-09-15, at the end of the run that finally closed the Thursday meeting end to end. The meeting
was booked, the Meet link sent, the errand closed «hecha y verificada» — and forty seconds later the
operator wrote, from the other side of the conversation:

    «Now cancel the meet and appointment. I'll let you know when i am available»

and got SILENCE. Three things had to be true at once for that, and all three were:
  · `close()` DELETED the conversation↔errand binding, so the thread no longer knew a gestión had existed;
  · `for_thread` is the only lookup the inbound path had, and it hides finished errands on purpose;
  · the message therefore fell through to the ordinary inbox, whose notify policy is `never` (his own
    setting since 2026-09-07), so nobody was even told.

In his words: «no es capaz de conectar una tarea con otra». It was not interpretation — we had deleted the
link that connects them.

His direction on what should happen, verbatim: «no depende de mí que personas de un grupo, de una llamada o
de una cita quieran cancelar las cosas, con lo cual no hay que autorizar nada… depende únicamente de nuestro
interlocutor, que tiene potestad suficiente como para unilateralmente cancelar eso. Entonces lo cancelas y
lo borras de la agenda. Como mucho a veces se tiene que notificar al usuario para que te dé una siguiente
instrucción». And on how long the link should last: «mientras el compromiso esté por llegar».
"""
from __future__ import annotations

import time

import pytest


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    import memory.db as _db
    _db.reset_db()
    from widgets import store as wstore
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path / "widgets"))
    monkeypatch.setattr(wstore, "_last_hash", {})
    from nucleo import workspace
    from nucleo.errands import playbooks
    monkeypatch.setattr(workspace, "root", lambda: tmp_path)
    playbooks._override_cache = (None, {})
    # His real Google Calendar is never touched by a test (V2-673 / V2-684 / V2-689b).
    from widgets.agenda import gcal
    monkeypatch.setattr(gcal, "svc", lambda: None)
    from nucleo import errands
    yield errands
    _db.reset_db()


def _order(env, objective="quedar con Cryptonite esta semana"):
    return env.start(objective, kind="meeting",
                     mandate={"parties": ["c1"], "channels": ["telegram"], "may": ["message", "schedule"]})


def _tomorrow(hh="17:00", days=2):
    return time.strftime("%Y-%m-%d", time.localtime(time.time() + days * 86400)) + " " + hh


# ── 1 · the meeting an errand wrote is the only one it can unwrite ──────────────────────────────────────


def test_an_errand_that_wrote_NOTHING_removes_nothing(env):
    from nucleo.errands import book
    out = book.unbook(_order(env), "telegram")
    assert out["ok"] is False and "cita" in out["why"]


def test_it_leaves_through_the_agendas_OWN_door_with_the_selector_filled():
    """The V2-705 contract from the inside: `cancel_meeting` is called with its selector, never empty, so
    the incident that started V2-705 cannot be re-entered through the door we built afterwards."""
    import inspect
    from nucleo.errands import book
    src = inspect.getsource(book.unbook)
    assert 'apply_action("cancel_meeting"' in src
    assert '"meetingId": mine.get("meetingId")' in src, "the selector travels (its id, V2-965); an empty one is what deleted 100 events"


# ── 2 · the party may SAY it, and the engine is what does it ────────────────────────────────────────────


# ── 3 · the conversation REMEMBERS the gestión while the commitment is ahead ────────────────────────────


def test_an_errand_that_arranged_NOTHING_releases_its_conversation_at_once(env):
    row = _order(env)
    env.bind("telegram", "777", row["id"], "c1")
    env.close(row["id"], "abandoned", "nadie contestó")
    env.sweep_bindings()
    assert env.last_for_thread("telegram", "777") is None


# ── 4 · a message about something still ahead brings its errand BACK ────────────────────────────────────


