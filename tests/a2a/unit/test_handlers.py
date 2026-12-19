"""T572/T574 · inbound gate and handlers: strangers dropped unread, unknown kinds dropped, queries by grant."""
from __future__ import annotations

from a2a.envelope import Envelope
from a2a.handlers import dispatch
from a2a.identity import Identity
from a2a.transport.base import Mail
from tests.a2a.conftest import connected


def test_a_stranger_produces_no_card_and_is_not_decrypted(pair, rows):
    a, b = pair()
    stranger = Identity.generate()
    wire = Envelope("msg.text", stranger.did, b.me.did, {"text": "buy now"}).seal(stranger)
    assert dispatch(b, Mail(1, stranger.did, 0, wire)) == "dropped:stranger"
    assert b.cards == [] and b.inbox() == []
    drop = [r for r in rows if r["op"] == "dropped"][-1]
    assert drop["reason"] == "stranger" and "buy" not in str(drop)


def test_unknown_kind_and_forged_sender_are_dropped(pair, rows):
    a, b = connected(*pair())
    w = Envelope("msg.text", a.me.did, b.me.did, {"text": "hi"}, ts=int(a.clock())).seal(a.me)
    assert dispatch(b, Mail(9, a.me.did, 0, dict(w, kind="evil.kind"))) == "dropped:unknown_kind"
    other = Identity.generate()
    b.rels.ensure(other.did, status="accepted")
    assert dispatch(b, Mail(10, other.did, 0, w)) == "dropped:bad_sig"
    assert dispatch(b, Mail(11, a.me.did, 0, w)) == "msg.text"
    assert dispatch(b, Mail(12, a.me.did, 0, w)) == "dropped:replay"


def test_a_query_without_grant_is_denied_and_with_grant_carries_no_titles(pair, clock):
    busy = lambda f, t: [{"start": "2026-11-15T10:00", "end": "2026-11-15T11:00", "title": "Dentist Dr. X"}]
    a, b = connected(*pair(busy=busy))
    q = a.ask("marta", "calendar", "freebusy", {"from": "2026-11-15", "to": "2026-11-16"})
    b.pull(); a.pull()
    assert a.answer(q)["status"] == "denied" and a.answer(q)["reason"] == "no_row"
    b.grant("ana", "calendar", ["see"])
    q = a.ask("marta", "calendar", "freebusy", {"from": "2026-11-15", "to": "2026-11-16"})
    b.pull(); a.pull()
    ans = a.answer(q)
    assert ans["status"] == "answered" and ans["data"] == [{"start": "2026-11-15T10:00", "end": "2026-11-15T11:00"}]
    assert "Dentist" not in str(a.state)


def test_profile_reply_carries_only_the_public_set(pair):
    a, b = connected(*pair(profile=lambda: {"name": "Marta", "city": "Bilbao"}))
    b.grant("ana", "profile", ["see"])
    q = a.ask("marta", "profile")
    b.pull(); a.pull()
    assert a.answer(q)["data"] == {"name": "Marta", "city": "Bilbao"}


def test_messages_need_the_relationship_on_the_network_too(pair):
    a, b = pair()
    import pytest
    from a2a.relationships import IllegalTransition
    a.connect(b.me.did, contact_id="marta")
    with pytest.raises(IllegalTransition):
        a.send("marta", "hola")


def test_an_outbound_text_the_scanner_blocks_never_leaves(pair, net, rows):
    a, b = connected(*pair())
    a.scan_outbound = lambda text: "secret" if "sk-" in text else None
    before = len(net.boxes[b.me.did])
    assert a.send("marta", "my key is sk-123") is False
    assert len(net.boxes[b.me.did]) == before
    assert rows[-1]["op"] == "msg_blocked" and "sk-" not in str(rows[-1])


def test_remote_receipt_a_cut_before_storage_or_after_commit_recovers_once(pair, monkeypatch, rows, net):
    from a2a import A2AAgent
    from a2a.transport.base import TransportError
    a, b = connected(*pair())
    before = b.rels.cursor
    assert a.send("marta", "private-body")
    with monkeypatch.context() as mp:
        mp.setattr(b._doc, "save", lambda: (_ for _ in ()).throw(OSError("offline")))
        assert b.pull() == 0 and b.rels.cursor == before
    def restart():
        return A2AAgent(b.me, b.mailbox, state_dir=b.state_dir, clock=b.clock)
    b = restart()
    with monkeypatch.context() as mp:
        mp.setattr(b.rels, "set_cursor", lambda seq: (_ for _ in ()).throw(OSError("offline")))
        assert b.pull() == 0
    assert len(b.inbox()) == 1
    b = restart()
    with monkeypatch.context() as mp:
        mp.setattr(b.mailbox, "ack", lambda seq: (_ for _ in ()).throw(TransportError(503)))
        assert b.pull() == 1
    b = restart()
    assert b.pull() == 0 and len(b.inbox()) == 1 and net.acked[b.me.did] == b.rels.cursor
    trace = [r for p in rows if p["op"] == "pull" for r in p["status"] if r["seq"] == b.rels.cursor and p["agent"] == b.me.did[8:16]]
    assert len({r["trace"] for r in trace}) == 1 and "private-body" not in str(trace)


def test_remote_receipt_return_matches_scope_and_only_once(pair, clock):
    a, b = connected(*pair())
    q = a.ask("marta", "profile")
    def reply(item, value):
        body = {"qid": q, "item": item, "projection": "default", "data": value}
        wire = Envelope("reply", b.me.did, a.me.did, body, ts=int(clock())).seal(b.me)
        dispatch(a, Mail(20, b.me.did, 0, wire))
    reply("other", "foreign")
    assert a.answer(q)["status"] == "pending"
    reply("profile", "first")
    reply("profile", "second")
    assert a.answer(q)["data"] == "first"
    q = a.ask("marta", "profile")
    clock.advance(31 * 86400)
    reply("profile", "late")
    assert "data" not in a.answer(q)


def test_remote_receipt_query_retries_the_same_envelope_and_rechecks_grants(pair, monkeypatch, clock, rows):
    from a2a.transport.base import TransportError
    a, b = connected(*pair(profile=lambda: {"name": "private"}))
    b.grant("ana", "profile", ["see"], ttl_s=10)
    a.pull()
    sent = []
    post = b.mailbox.post
    def cut(to, wire):
        sent.append((wire["kind"], wire["id"]))
        raise TransportError(503)
    monkeypatch.setattr(b.mailbox, "post", cut)
    q = a.ask("marta", "profile")
    assert b.pull() == b.pull() == 0
    assert sent[0] == sent[1] and sent[0][0] == "reply"
    clock.advance(11)
    assert b.pull() == 0 and sent[-1][0] == "denied"
    monkeypatch.setattr(b.mailbox, "post", post)
    assert b.pull() == 1
    a.pull()
    assert a.answer(q)["status"] == "denied"
    q = a.ask("marta", "profile")
    clock.advance(31 * 86400)
    b._send(b._rel_for("ana"), "reply", {"qid": q, "item": "profile", "projection": "default"})
    a.pull()
    assert any(r["verdict"] == "dropped:expired" and not r["ok"] for p in rows if p["op"] == "pull" for r in p["status"])


def test_remote_receipt_invalid_frame_never_stalls_the_next_message(pair):
    a, b = connected(*pair())
    a._send(a._rel_for("marta"), "live.offer", {"share_id": "invalid", "expires_at": "bad"})
    a.send("marta", "next")
    assert b.pull() == 2 and b.inbox()[-1]["text"] == "next"


def test_outbox_grant_expires_during_projection(pair, clock):
    def delayed():
        clock.advance(11)
        return {"name": "private"}
    a, b = connected(*pair(profile=delayed))
    b.grant("ana", "profile", ["see"], ttl_s=10)
    a.pull()
    q = a.ask("marta", "profile")
    b.pull()
    a.pull()
    assert a.answer(q)["status"] == "denied"



def test_outbox_legacy_queries_are_retired_without_inventing_a_grant(pair):
    a, b = connected(*pair())
    q = a.ask("marta", "profile")
    for key in ("peer", "rel", "deadline"):
        a.state["answers"][q].pop(key)
    from a2a import A2AAgent
    a._save()
    a = A2AAgent(a.me, a.mailbox, state_dir=a.state_dir, clock=a.clock)
    assert a.state["answers"][q]["status"] == "expired"
    assert a.answer(q)["status"] == "expired"
    b.pull()
    a.pull()
    assert a.answer(q)["status"] == "expired" and "data" not in a.answer(q)
