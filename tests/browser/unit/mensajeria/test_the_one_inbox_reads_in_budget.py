"""The one inbox is read within a budget at a real account's size (V2-955 M3).

The fold by person runs on EVERY reading of the card, so it costs one pass over his contacts per reading, never a
lookup per chat: 500 chats over two platforms and 2 000 contacts read in under BUDGET_S (measured 2026-11-28 on the
operator's Mac: see V2-955 §M6). A per-chat lookup of the directory blows it by an order of magnitude.
"""
from __future__ import annotations

import statistics
import time

BUDGET_S = 0.15


def _seed(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    from widgets.contactos import data as people
    from widgets.mensajeria import data as msgs
    now = time.time()
    db = people.load_db()
    db["contacts"] = [{"id": f"k{i}", "kind": "person", "name": f"Persona {i}", "aliases": [],
                       "channels": [{"platform": "whatsapp" if i % 2 else "telegram", "chatId": f"c{i % 600}"}]}
                      for i in range(2000)]
    people.store.save(people.WIDGET_ID, db)
    m = msgs.load_db()
    m["platforms"] = {p: {"status": "connected", "reported": True} for p in ("whatsapp", "telegram")}
    m["chat_index"] = {p: {"rows": {f"c{i}": {"chatId": f"c{i}", "name": f"Chat {i}", "kind": "group" if i % 7 == 0 else "person",
                                              "ts": now - i * 60, "unread": i % 3, "preview": "hola"} for i in range(250)},
                           "complete": True} for p in ("whatsapp", "telegram")}
    msgs.store.save(msgs.WIDGET_ID, m)
    return msgs


def test_500_chats_and_2000_contacts_read_within_budget(tmp_path, monkeypatch):
    msgs = _seed(tmp_path, monkeypatch)
    assert len(msgs.view_data()["inbox"]) > 300
    took = []
    for _ in range(3):
        t = time.perf_counter()
        msgs.view_data()
        took.append(time.perf_counter() - t)
    assert statistics.median(took) < BUDGET_S, f"view_data took {statistics.median(took):.3f} s (budget {BUDGET_S} s)"


def test_one_reading_folds_once(tmp_path, monkeypatch):
    """The list and the open conversation come from ONE fold per reading of the card, never one per question."""
    msgs = _seed(tmp_path, monkeypatch)
    from widgets.mensajeria.views import inbox
    real, calls = inbox.conversations, []
    monkeypatch.setattr(inbox, "conversations", lambda *a, **k: calls.append(1) or real(*a, **k))
    msgs.apply_action("open", {"platform": "whatsapp", "chatId": "c1"})
    calls.clear()
    msgs.view_data()
    assert len(calls) == 1, f"one reading of the card folded {len(calls)} times"
