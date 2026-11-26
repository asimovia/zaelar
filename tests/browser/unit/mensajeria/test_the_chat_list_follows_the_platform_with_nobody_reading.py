"""The chat lists follow the platforms on the messaging owner's own beat, not only when somebody reads the card.

A message that reaches triage moves its chat's row at once (it joins the thread). A chat whose messages never reach
triage — a group he wrote in from his phone, a muted channel — only moved when the card asked the platform for its
list, so a card nobody had opened kept rows days old. Now the owner's beat asks every connected platform for its first
page, bounded by `chatlist.REFRESH_S`, and both the ask and its answer are stored on the engine's own clock: a list
refreshed every minute must not count as a person and keep an idle engine awake. With nobody reading, the beat asks
at most once an idle period (`background_idle_every_s`, 300 s) and much less after an answer that carried an error (a
flood wait): a list asked every minute all day is a hot method to its platform. A read of the card keeps REFRESH_S.
People and chats are invented.
"""
from __future__ import annotations

import pytest

from connectors.messaging import store as msgstore
from widgets import store as wstore
from widgets.mensajeria import chatlist, data


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    from nucleo import consent
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    consent._reset_for_tests()
    db = data.load_db()
    db.setdefault("platforms", {})["telegram"] = {"status": "connected"}
    db["platforms"]["whatsapp"] = {"status": "connected"}
    wstore.save("mensajeria", db)
    yield
    consent._reset_for_tests()


@pytest.fixture
def owner():
    from widgets.mensajeria.owner import _Owner
    return _Owner()


@pytest.fixture
def activity(monkeypatch):
    """Whether each write of the messaging store ran on the engine's own clock. A changed save emits `widget/data`,
    and that event outside `identity.paced` is what the idle stop reads as a person being here."""
    from observability import identity
    seen = []
    real = wstore.save

    def _save(wid, payload):
        if str(wid).startswith("mensajeria"):
            seen.append(identity.is_paced())
        return real(wid, payload)
    monkeypatch.setattr(wstore, "save", _save)
    return seen


def _asks():
    return sorted(o["platform"] for o in data.load_db().get("pending_chats") or [] if o.get("before") is None)


def test_the_beat_asks_each_connected_platform_without_anybody_reading(owner):
    owner._follow_lists()
    assert _asks() == ["telegram", "whatsapp"], "the beat asks for each first page, no read of the card needed"
    owner._follow_lists()
    assert _asks() == ["telegram", "whatsapp"], "inside REFRESH_S the beat does not even look again"


def test_a_platform_not_connected_is_not_asked(owner):
    db = data.load_db()
    db["platforms"]["telegram"] = {"status": "connecting"}
    wstore.save("mensajeria", db)
    owner._follow_lists()
    assert _asks() == ["whatsapp"]


def test_the_owner_beat_runs_the_follow(owner, monkeypatch):
    import asyncio
    from widgets.mensajeria import owner as _o

    async def _quiet(self):
        return None
    monkeypatch.setattr(_o, "_BATCH", 0.01)
    monkeypatch.setattr(_o._Owner, "_triage_quietly", _quiet)

    import bus
    from connectors.messaging import ingest
    sub = bus.subscribe(ingest.TOPIC_CHATS_ASK)

    async def _run():
        task = asyncio.create_task(owner._consume())
        await asyncio.sleep(0.1)
        task.cancel()
    try:
        asyncio.run(_run())
        asked = []
        while not sub.queue.empty():
            asked.append(sub.queue.get_nowait().get("platform"))
    finally:
        sub.close()
    assert sorted(asked) == ["telegram", "whatsapp"], "the beat itself asks the connectors; nobody opened the card"


def test_the_beat_answer_moves_the_row_and_is_not_a_person(owner, activity):
    owner._follow_lists()
    assert activity and all(activity), "the beat's own ask is stored on the engine's clock"
    activity.clear()
    assert data.load_db()["chat_index"]["whatsapp"].get("asked_by") == "beat"
    import bus
    from connectors.messaging import ingest
    owner._chats_sub = bus.subscribe(ingest.TOPIC_CHATS)
    try:
        ingest.publish_chats("whatsapp", [{"chatId": "lumen@g.us", "name": "Lumen choir", "kind": "group",
                                           "ts": 1_900_000_000, "preview": "see you at eight", "unread": 3}],
                             before=None)
        owner._apply_chats()
    finally:
        owner._chats_sub.close()
    row = chatlist.row(data.load_db(), "whatsapp", "lumen@g.us")
    assert row and row["preview"] == "see you at eight" and row["unread"] == 3, row
    assert activity and all(activity), "the answer to an ask nobody waits on never counts as a person"


def test_an_answer_he_is_waiting_on_is_stored_as_usual():
    db = data.load_db()
    assert chatlist.refresh(db) is True
    assert chatlist.paced_answer(db, "whatsapp") is False, "a read of the card is his own ask"
    msgstore.add_chats("whatsapp", {"chats": [], "before": None, "complete": True})


def _answered(ago_s: float, error: str = "") -> dict:
    """A store whose telegram first page was answered `ago_s` seconds ago, with nothing in flight."""
    import time
    db = data.load_db()
    db["pending_chats"] = []
    db.setdefault("chat_index", {})["telegram"] = {"answered_at": time.time() - ago_s, "error": error, "rows": {}}
    return db


def test_with_nobody_reading_the_beat_asks_once_an_idle_period():
    from widgets import background
    idle = background._idle_every_s()
    assert idle > chatlist.REFRESH_S, "the idle period is the passive widgets' own, longer than a read's window"
    assert chatlist.ask(_answered(chatlist.REFRESH_S + 1), "telegram", by="beat") is False, \
        "a minute after the last answer the beat does not ask the platform again"
    assert chatlist.ask(_answered(idle - 1), "telegram", by="beat") is False
    assert chatlist.ask(_answered(idle + 1), "telegram", by="beat") is True
    assert chatlist.ask(_answered(chatlist.REFRESH_S + 1), "telegram") is True, "reading the card keeps REFRESH_S"


def test_after_an_answer_with_an_error_the_beat_waits_much_longer():
    from widgets import background
    flood = "A wait of 412 seconds is required (caused by messages.GetDialogsRequest)"
    assert chatlist.BEAT_AFTER_ERROR_S > background._idle_every_s()
    assert chatlist.ask(_answered(background._idle_every_s() + 1, flood), "telegram", by="beat") is False, \
        "a platform that just refused is not asked again by a beat nobody reads"
    assert chatlist.ask(_answered(chatlist.BEAT_AFTER_ERROR_S + 1, flood), "telegram", by="beat") is True
    assert chatlist.ask(_answered(chatlist.REFRESH_S + 1, flood), "telegram") is True, "his read still asks"
