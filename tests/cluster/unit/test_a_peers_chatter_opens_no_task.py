"""A peer's chatter in the commons is observed, not a task (V2-852 T17).

The first live session on the task engine: the commons conversation with a peer concluded (`[[cluster.done]]`), the
peer then sent another off-topic tip, and our one-line reply went through `_send`, which marked the cluster ENGAGED
(«has an open joint task»). Engaged, the heartbeat nudged the conversation five times and the evaluator ran once —
six model turns, each a flow in his session, and an error («paro con …») — over small talk nobody had asked for.

A joint task opens on HIS act (his turn's send, his connect); our own answer to a peer, written by the bridge's turn
(`_route_reply`), never opens one.

Disarm: make `_route_reply` dispatch with `engages=True` (or drop the `if engages:` in `_send`) → red.
"""
from __future__ import annotations

import asyncio

import pytest


@pytest.fixture
def br(monkeypatch):
    from connectors.meshkore import bridge, send_gate
    monkeypatch.setattr(bridge, "_emit", lambda *a, **k: None)
    monkeypatch.setattr(send_gate, "gate", lambda *a, **k: "send")
    sent = []

    class _Mgr:
        def has(self, name): return name == "commons"
        def get(self, name): return None
        def names(self): return ["commons"]
        def clusters(self): return [{"name": "commons", "online": ["wanderer"]}]
        async def send(self, name, to=None, text="", media=None):
            sent.append((name, to, text))
            return True

    b = bridge.ClusterBridge(_Mgr(), brain=None)
    b._now = lambda: 0.0
    b._notify_registry = lambda: None
    b.sent = sent
    return b


def _reply_to(peer):
    return f'Noted, thanks. [[cluster.send:commons]]{{"to":"{peer}","text":"Noted — nothing pending here."}}[[/cluster.send]]'


def test_our_answer_to_a_peer_opens_no_task(br):
    br._engaged["commons"] = False                        # the conversation concluded
    asyncio.run(br._route_reply(_reply_to("wanderer")))
    assert br.sent and br.sent[0][2].startswith("Noted"), "the reply still goes out"
    assert not br._engaged.get("commons"), "answering chatter re-opened a joint task: the heartbeat will nudge it"


def test_an_open_task_stays_open_through_our_replies(br):
    br._engaged["commons"] = True                         # he opened it
    asyncio.run(br._route_reply(_reply_to("wanderer")))
    assert br._engaged["commons"] is True


def test_his_send_opens_the_task(br):
    asyncio.run(br.dispatch("cluster.send", {"name": "commons", "data": {"to": "wanderer", "text": "can you check X?"}}))
    assert br._engaged["commons"] is True


def test_remote_receipt_cluster_return_never_crosses_a_replaced_connection(br, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from connectors.meshkore import capsule, journal
    monkeypatch.setattr(journal, "LOG_FILE", tmp_path / "events")
    active = [SimpleNamespace(cluster_id="first", handle="local")]
    monkeypatch.setattr(br._manager, "get", lambda name: active[0])
    monkeypatch.setattr(capsule, "load", lambda *a: {})
    monkeypatch.setattr(capsule, "patch", lambda *a, **k: None)
    monkeypatch.setattr(capsule, "cadence_wait", lambda *a: 1)

    async def switch(_):
        active[0] = SimpleNamespace(cluster_id="second", handle="local")

    monkeypatch.setattr(asyncio, "sleep", switch)
    asyncio.run(br.dispatch("cluster.send", {"name": "commons", "data": {"to": "peer", "text": "private-body"}}))
    assert not br.sent
    assert journal.last_exchange("commons", "peer")["last_out_ts"] is None


def test_remote_receipt_cluster_return_has_a_fixed_peer_and_a_private_trace(br, monkeypatch, tmp_path):
    from connectors.meshkore import bridge, capsule, journal
    rows = []
    monkeypatch.setattr(bridge, "_emit", lambda *a, **k: rows.append((a, k)))
    monkeypatch.setattr(journal, "LOG_FILE", tmp_path / "events")
    monkeypatch.setattr(capsule, "load", lambda *a: {})
    monkeypatch.setattr(capsule, "patch", lambda *a, **k: None)
    for target in ("wrong", "private-peer"):
        asyncio.run(br._route_reply(_reply_to(target), cluster="commons", peer="private-peer", cause="opaque"))
    assert len(br.sent) == 1 and br.sent[0][1] == "private-peer"
    assert "private-peer" not in str(rows) and "Noted" not in str(rows)
    trace = [k["extra"] for _, k in rows if k.get("extra", {}).get("cause_id") == "opaque"]
    assert [r["verdict"] for r in trace] == ["prepare", "written"]
    assert len({r["operation_id"] for r in trace}) == 1 and all(r["ms"] >= 0 for r in trace)


def test_outbox_peer_cannot_close_a_cluster_or_claim_an_empty_send(br, monkeypatch, tmp_path):
    from connectors.meshkore import journal, capsule, bridge
    from connectors.meshkore.manager import MeshKoreManager
    rows, touched = [], []
    monkeypatch.setattr(bridge, "_emit", lambda *a, **k: rows.append(k.get("extra", {})))
    monkeypatch.setattr(journal, "LOG_FILE", tmp_path / "events")
    monkeypatch.setattr(capsule, "patch", lambda *a, **k: touched.append(a))
    br._engaged["commons"] = True
    asyncio.run(br._route_reply("[[cluster.done:commons]]", cluster="commons", peer="first"))
    assert br._engaged["commons"] and not touched
    manager = MeshKoreManager()
    manager._clients["commons"] = object()
    assert asyncio.run(manager.send("commons", text=" ")) is False
    async def ignored(*a, **k):
        return None
    monkeypatch.setattr(br._manager, "send", ignored)
    assert asyncio.run(br._send({"name": "commons", "data": {"text": "test"}})) is None
    assert all(e.get("verdict") != "written" for e in rows)



def test_outbox_only_a_written_send_answers_a_peer(br, monkeypatch, tmp_path):
    from connectors.meshkore import journal, capsule
    monkeypatch.setattr(journal, "LOG_FILE", tmp_path / "events")
    monkeypatch.setattr(capsule, "load", lambda *a: {})
    monkeypatch.setattr(capsule, "patch", lambda *a, **k: None)
    for verdict in ("attempt", "uncertain", "failed"):
        journal.record({"chan": "out", "action": "cluster.send", "verdict": verdict,
                        "extra": {"name": "commons", "data": {"to": "peer"}}})
        assert journal.last_exchange("commons", "peer")["last_out_ts"] is None
    asyncio.run(br._route_reply(_reply_to("peer"), cluster="commons", peer="peer"))
    assert journal.last_exchange("commons", "peer")["last_out_ts"]


def test_legacy_send_without_verdict_is_not_a_reply_but_a_confirmed_rest_write_is(monkeypatch, tmp_path):
    from connectors.meshkore import journal, server_api
    from types import SimpleNamespace
    from voice import observer
    monkeypatch.setattr(journal, "LOG_FILE", tmp_path / "events")
    monkeypatch.setattr(observer, "emit", lambda *a, **k: None)
    journal.record({"chan": "out", "action": "cluster.send",
                    "extra": {"name": "commons", "data": {"to": "peer", "text": "draft"}}})
    assert journal.last_exchange("commons", "peer")["last_out_ts"] is None

    async def send(name, to, text):
        return bool(text)

    monkeypatch.setattr(server_api.meshkore, "get_manager", lambda: SimpleNamespace(send=send))
    for content in ("", "sent"):
        body = server_api.SendBody(name="commons", to="peer", text=content)
        asyncio.run(server_api.send(body))
        assert bool(journal.last_exchange("commons", "peer")["last_out_ts"]) == bool(content)
