"""query → reply | denied, for any declared item and projection. What leaves is decided by the item's projection;
the row logs field NAMES and counts, never values."""
from __future__ import annotations

from ..envelope import Envelope, EnvelopeError
from ..transport.base import TransportError
from ..items import UnknownItem


def _shape(data) -> tuple[int, list[str]]:
    if isinstance(data, list):
        return len(data), sorted({k for x in data if isinstance(x, dict) for k in x})[:12]
    if isinstance(data, dict):
        return len(data), sorted(data)[:12]
    return (0 if data is None else 1), []


def _return(agent, env, kind, body):
    """Retry a read reply under its original sealed id, only while the same grant still allows it."""
    saved = agent.state.get("return") or {}
    wire = saved.get("wire", {})
    if saved.get("cause") != env.id or wire.get("kind") != kind or wire.get("to") != env.frm:
        wire = Envelope(kind, agent.me.did, env.frm, body, ts=int(agent.clock())).seal(agent.me)
        agent.state["return"] = {"cause": env.id, "wire": wire}
        agent._save()
    if kind == "reply":
        r = agent.rels.get(env.frm)
        grant = agent.grants.allowed(r.contact_id, body["item"], "see")
        if not grant.allowed:
            _return(agent, env, "denied", {"qid": body["qid"], "item": body["item"], "reason": grant.reason})
            agent.emit("denied", r=r, dir="out", ok=False, item=body["item"], reason=grant.reason)
            return False
    try:
        agent.mailbox.post(env.frm, wire)
    except TransportError as exc:
        if exc.status != 413 or kind != "reply":
            raise
        raise EnvelopeError("oversize") from exc
    agent.rels.touch_out(env.frm)


def on_query(agent, env) -> None:
    r = agent.rels.get(env.frm)
    b = env.body
    qid, item, proj = str(b.get("qid", ""))[:16], str(b.get("item", ""))[:64], str(b.get("projection") or "default")
    args = b.get("args") if isinstance(b.get("args"), dict) else {}
    agent.emit("query", r=r, dir="in", item=item, projection=proj, args=sorted(args)[:8])
    d = agent.grants.allowed(r.contact_id, item, "see")
    if not d.allowed:
        agent.emit("denied", r=r, dir="out", ok=False, item=item, reason=d.reason)
        _return(agent, env, "denied", {"qid": qid, "item": item, "reason": d.reason})
        return
    try:
        data = agent.items.get(item).read(proj, args)
    except UnknownItem:
        agent.emit("denied", r=r, dir="out", ok=False, item=item, reason="unknown_item")
        _return(agent, env, "denied", {"qid": qid, "item": item, "reason": "unknown_item"})
        return
    n, fields = _shape(data)
    try:
        if _return(agent, env, "reply", {"qid": qid, "item": item, "projection": proj, "data": data}) is False:
            return
    except EnvelopeError as exc:
        if exc.reason != "oversize":
            raise
        _return(agent, env, "denied", {"qid": qid, "item": item, "reason": "too_big"})
        agent.emit("denied", r=r, dir="out", ok=False, item=item, reason="too_big")
        return
    agent.emit("reply", r=r, dir="out", item=item, projection=proj, n=n, fields=fields)


def _current(agent, r, env):
    b = env.body
    q = agent._query(str(b.get("qid", "")))
    if (q and q["status"] == "pending" and q.get("peer") == r.did and q.get("rel") == r.rel
            and q.get("cid") == r.contact_id and q["item"] == b.get("item") and agent.clock() < q["deadline"]
            and (env.kind == "denied" or b.get("projection") == q["projection"])):
        return q
    return None


def _discard(agent, env):
    q = agent.state["answers"].get(str(env.body.get("qid", ""))) or {}
    why = "expired" if q.get("status") == "expired" else "replay"
    agent.emit("dropped", dir="in", ok=False, reason=why, envelope_kind=env.kind)
    return "dropped:" + why


def on_reply(agent, env):
    r = agent.rels.get(env.frm)
    b = env.body
    q = _current(agent, r, env)
    if not q:
        return _discard(agent, env)
    q.update(status="answered", data=b.get("data"), projection=b.get("projection"))
    agent._save()
    n, fields = _shape(b.get("data"))
    agent.emit("reply", r=r, dir="in", item=q["item"], projection=str(b.get("projection", "")), n=n, fields=fields)


def on_denied(agent, env):
    r = agent.rels.get(env.frm)
    q = _current(agent, r, env)
    if not q:
        return _discard(agent, env)
    q.update(status="denied", reason=str(env.body.get("reason", ""))[:32])
    agent._save()
    agent.emit("denied", r=r, dir="in", ok=False, item=str(env.body.get("item", ""))[:64],
               reason=str(env.body.get("reason", ""))[:32])


__all__ = ["on_query", "on_reply", "on_denied", "EnvelopeError"]
