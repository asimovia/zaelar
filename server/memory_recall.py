"""The read behind `/api/memory/recall`: three lanes, never fused, each row with its provenance (V2-802 T-06; from
`server/memory_routes.py`, refactor2710-13 T-03). `memory_routes` imports it back."""
from memory import api as memapi

#: Window the default recall reads the conversation record over, in hours. The buffer keeps about this long.
_CONVERSATION_HOURS = 48.0


def _session_at(ts) -> str:
    """The work session open when a conversation line was written — from observability, which owns the event log.
    Unknown is '' and is said so; a broken read is reported, never swallowed into an empty field."""
    try:
        from observability import flows as _flows
        return _flows.session_at(float(ts or 0))
    except Exception as e:  # noqa: BLE001
        from voice.observer import emit
        emit("memory", "session lookup failed", text=str(e)[:160], extra={"module": "server.memory_routes"})
        return "?"


def _line(m: dict) -> str:
    """One digest line a worker can read and CITE: [when · where · who] text."""
    where = {"memory": f"memory/{m.get('kind') or '?'}", "conversation": "conversation",
             "message": "message"}.get(m.get("lane"), m.get("lane") or "?")
    tags = [m.get("created") or "?", where]
    if m.get("lane") == "conversation":
        if m.get("session"):
            tags.append(f"session {m['session'][:8]}")
        tags.append(m.get("who") or "?")
    else:
        if m.get("source"):
            tags.append(str(m["source"]))
        if m.get("entity"):
            tags.append(str(m["entity"]))
    return f"- [{' · '.join(tags)}] {m.get('text', '')}"


def _recall_sync(q: str, k: int, source: str, kind: str, hours: float) -> dict:
    """The workers' recall: the memory's one door (`memory.api.recall`, prompt composer F4), with the work session
    each conversation line was said in — the observability's, so it is added here and memory imports nothing of it.
    `source` is a lane (all · memory · messages · conversation) or a writer's `meta.source` («whatsapp», «voice»…)
    that narrows every lane; `kind` a list of kinds."""
    import time
    is_lane = source in ("all", "memory", "messages", "conversation")
    where, by_source = (source if is_lane else "all"), ("" if is_lane else source)
    since = int((time.time() - (hours or _CONVERSATION_HOURS) * 3600) * 1000) if where == "conversation" or hours \
        else 0
    got = memapi.recall(q, k=k, where=where, since_ms=since)
    kinds = {x.strip() for x in (kind or "").split(",") if x.strip()}
    out, sessions = [], {}
    for x in got["lines"]:
        if (by_source and str(x.get("source") or "") != by_source) or (kinds and x.get("kind") not in kinds):
            continue
        row = {"id": x["id"], "text": x["text"], "kind": x["kind"], "slot": x["slot"], "created": x["created"],
               "source": x["source"], "entity": x["entity"], "lane": x["lane"]}
        if x["lane"] == "conversation":
            sessions.setdefault(x["id"], _session_at(x["ts"]))    # one lookup per turn, not per line
            row.update(who=x["who"], session=sessions[x["id"]])
        out.append(row)
    return {"memories": out, "text": "\n".join(_line(m) for m in out) or "(sin recuerdos relevantes)"}
