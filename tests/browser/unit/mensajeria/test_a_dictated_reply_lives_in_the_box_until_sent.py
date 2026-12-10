"""V2-611 — the review-first reply: `draft` writes into a visible box, `send_draft` is the separate,
deliberate act that actually sends. Built after diagnosing that the previous target resolution for a
NO-active-chat reply (`reply`'s own fallback, unchanged here) addressed CHAT numbering, which the flat
EMAIL list never has — the exact ambiguity `outbound.resolve_reply_target` closes by accepting `messageId` too.
"""
from __future__ import annotations

import pytest

from widgets import store
from widgets.mensajeria import data as msg


def _outbound():
    """V2-683 moved the SENDING side out of data.py (the ratchet, paid by extraction along a real seam).
    The claims below are unchanged; they are measured where the code now lives, because a test anchored on
    a name that has moved measures nothing at all (V2-555)."""
    from widgets.messages import outbound
    return outbound

_EMAIL = {"n": 1, "platform": "email", "chatId": "ana@x.com", "messageId": "uid-1", "senderId": "ana@x.com",
          "from": "Ana", "subject": "Reunión", "msgid": "<m1>", "dir": "in", "body": "¿Confirmamos?", "ts": 1}
_EMAIL2 = {"n": 2, "platform": "email", "chatId": "banco@x.com", "messageId": "uid-2", "senderId": "banco@x.com",
           "from": "Banco", "subject": "Extracto", "msgid": "<m2>", "dir": "in", "body": "Adjunto", "ts": 2}
_WA = {"n": 3, "platform": "whatsapp", "chatId": "34600", "messageId": "wa-1", "senderId": "34600",
       "from": "Marta", "dir": "in", "body": "¿Vienes?", "ts": 3}


@pytest.fixture
def sandbox(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})


def _seed(items):
    db = msg.load_db()
    db["items"] = list(items)
    store.save(msg.WIDGET_ID, db)


# ── outbound.resolve_reply_target: the identity bug this closes ────────────────────────────────────────────────────────

def test_a_message_is_answered_by_its_stable_id_never_by_a_place(sandbox):
    """V2-965: a reply names its message by the id `read` and the list return — bare, or composite
    (`platform|chatId|messageId`) — and nothing answers to a place in a list."""
    _seed([_EMAIL, _EMAIL2])
    db = msg.load_db()
    assert _outbound().resolve_reply_target(db, "uid-2")["chatId"] == "banco@x.com"
    assert _outbound().resolve_reply_target(db, "email|banco@x.com|uid-2")["messageId"] == "uid-2"
    assert _outbound().resolve_reply_target(db, "2") is None


def test_a_bare_id_two_chats_share_is_refused_as_ambiguous(sandbox):
    """Telegram numbers per chat: the same bare id in two chats is never guessed — the composite one names it."""
    a = {**_WA, "platform": "telegram", "chatId": "1", "messageId": "7"}
    b = {**_WA, "platform": "telegram", "chatId": "2", "messageId": "7", "from": "Luis"}
    _seed([a, b])
    db = msg.load_db()
    assert _outbound().resolve_reply_target(db, "7") is None
    from widgets.messages import rowid
    assert rowid.find(db, "7")[1]["error"] == "ambiguous_id"
    assert _outbound().resolve_reply_target(db, "telegram|2|7")["from"] == "Luis"


def test_messageId_resolves_to_the_live_row(sandbox):
    _seed([_EMAIL, _EMAIL2])
    db = msg.load_db()
    t = _outbound().resolve_reply_target(db, mid="uid-2")
    assert t is not None and t["subject"] == "Extracto"


def test_an_open_thread_with_no_n_targets_its_last_message(sandbox):
    _seed([_WA])
    db = msg.load_db()
    db["active_chat"] = {"platform": "whatsapp", "chatId": "34600"}
    store.save(msg.WIDGET_ID, db)
    db = msg.load_db()
    t = _outbound().resolve_reply_target(db)
    assert t is not None and t["messageId"] == "wa-1"


def test_an_open_thread_already_fully_answered_still_has_an_identity(sandbox):
    """V2-546: replying must not require an unread message to exist. With nothing left in `items` for this
    chat, the conversation's own platform/chatId are still enough to address a reply to."""
    _seed([])
    db = msg.load_db()
    db["active_chat"] = {"platform": "whatsapp", "chatId": "34600"}
    store.save(msg.WIDGET_ID, db)
    db = msg.load_db()
    t = _outbound().resolve_reply_target(db)
    assert t == {"platform": "whatsapp", "chatId": "34600"}


def test_no_target_and_no_open_thread_resolves_to_nothing(sandbox):
    _seed([])
    assert _outbound().resolve_reply_target(msg.load_db()) is None


# ── draft / send_draft ───────────────────────────────────────────────────────────────────────────────────

def test_a_draft_is_visible_before_anything_sends(sandbox):
    _seed([_EMAIL])
    r = msg.apply_action("draft", {"messageId": "uid-1", "text": "Sí, a las 10 nos va bien"})
    assert r["ok"] and r["text"] == "Sí, a las 10 nos va bien"
    d = msg.view_data()
    assert d["draft"]["text"] == "Sí, a las 10 nos va bien"
    assert d["draft"]["target"]["messageId"] == "uid-1"
    assert d["items"], "un draft NUNCA envía por sí solo — el mensaje sigue pendiente"


def test_send_draft_sends_exactly_the_boxs_current_text(sandbox):
    _seed([_EMAIL])
    msg.apply_action("draft", {"messageId": "uid-1", "text": "borrador a medias"})
    msg.apply_action("draft", {"messageId": "uid-1", "text": "Sí, a las 10 nos va bien"})   # edited before sending
    r = msg.apply_action("send_draft", {})
    assert r["ok"] and r["text"] == "Sí, a las 10 nos va bien" and r["to"] == "ana@x.com"
    d = msg.load_db()
    assert d["pending_reply"][0]["text"] == "Sí, a las 10 nos va bien"
    assert d["draft"] is None
    assert d["items"] == [], "responder marca leído y quita el pendiente, como reply"


def test_send_draft_with_nothing_dictated_says_so(sandbox):
    _seed([_EMAIL])
    r = msg.apply_action("send_draft", {})
    assert r["ok"] is False and r["error"] == "no_draft"


def test_an_empty_draft_clears_it_instead_of_storing_blank_text(sandbox):
    _seed([_EMAIL])
    msg.apply_action("draft", {"messageId": "uid-1", "text": "algo"})
    r = msg.apply_action("draft", {"messageId": "uid-1", "text": "   "})
    assert r["ok"] and r.get("cleared") is True
    assert msg.view_data()["draft"] is None


def test_a_draft_with_no_resolvable_target_is_refused(sandbox):
    _seed([])
    r = msg.apply_action("draft", {"messageId": "uid-99", "text": "hola"})
    assert r["ok"] is False and r["error"] == "no_target"


def test_send_draft_re_resolves_against_the_live_item_not_a_stale_copy(sandbox):
    """If the item is dismissed elsewhere between drafting and sending, `send_draft` must not blindly reuse
    the identity captured at draft time — it re-resolves, exactly like the fallback `reply` already trusts."""
    _seed([_EMAIL])
    msg.apply_action("draft", {"messageId": "uid-1", "text": "Confirmado"})
    msg.apply_action("dismiss", {"messageId": "uid-1"})                          # item leaves `items` before sending
    r = msg.apply_action("send_draft", {})
    # No live item left: falls back to the STORED target identity (still enough to address a real send to).
    assert r["ok"] and r["to"] == "ana@x.com"


def test_composing_a_thread_reply_needs_no_n_and_targets_the_open_chat(sandbox):
    _seed([_WA])
    db = msg.load_db()
    db["active_chat"] = {"platform": "whatsapp", "chatId": "34600"}
    store.save(msg.WIDGET_ID, db)
    r = msg.apply_action("draft", {"text": "Perfecto, nos vemos"})
    assert r["ok"]
    r2 = msg.apply_action("send_draft", {})
    assert r2["ok"] and r2["to"] == "34600"


def test_the_manifest_declares_every_new_action(sandbox):
    """V2-540: an undeclared capability is one the model NARRATES rather than uses."""
    import json
    import pathlib
    man = json.loads((pathlib.Path(msg.__file__).parent / "manifest.json").read_text(encoding="utf-8"))
    for name in ("draft", "send_draft", "set_signature", "set_signature_line", "clear_signature"):
        assert name in man["actions"], f"{name} no está declarada"


# ── signature ────────────────────────────────────────────────────────────────────────────────────────────

def test_view_data_publishes_the_signature(sandbox, monkeypatch):
    from connectors.email import config as email_cfg
    monkeypatch.setattr(email_cfg, "signature_lines", lambda: ["Ricardo", "CEO"])
    _seed([])
    assert msg.view_data()["email_signature"] == ["Ricardo", "CEO"]


def test_mensajeria_is_deliberately_exempt_from_the_stdlib_only_gate():
    """data.py:apply_action now reaches `config/connectors.py` for the signature — the SAME store the
    connect wizard already writes account credentials to, read lazily inside a function body exactly like
    `youtube`'s own `_svc()`. `make test-widgets` enforces stdlib-only for every data.py: a shipped widget imports
    only the engine packages its manifest declares (`engine:<module>`), and its data.py declares none."""
    import os
    from widgets import paths, validator
    folder = os.path.join(paths.BUILTIN_ROOT, "mensajeria")
    src = open(os.path.join(folder, "data.py"), encoding="utf-8").read()
    assert validator._scan_data_py(src, validator._imports_allowed(paths.shipped()["mensajeria"], folder)) is None
