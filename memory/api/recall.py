"""The ONE door a recall reads through (prompt composer F4): his memory, his literal dialogue, the tasks he had and the
messages he received — lanes never fused, every line with its date and where it came from.

`recall(query, where=…, since_ms=…, until_ms=…)`:
  · `where` — `memory` (his facts), `tasks` (what he asked and what was done: the errand kinds and `task`),
    `conversation` (what was said, word for word, each side with who said it), `messages` (what others wrote), or
    `all` (memory and tasks, then the conversation, then the messages: a message never outranks his own row).
  · WHEN filters for real. A row with a slot is never filtered by its date: it is read as it was at `until`
    (`as_of`) — «where did he live last year» finds the value of last year, not nothing — and dropped when there was
    none then. Every other row, and the dialogue, is kept only when it was written in the window. With no window,
    only what holds today: a superseded value never comes back as current.
  · With a query, every lane is searched by the retriever (vector ∥ lexical), the dialogue in its own lane; with no
    query, the conversation is read by its window, in order (`history.conversation`). One way of searching each.
  · A pill distilled from a turn keeps that turn's ref (`meta.turn`): a turn already shown as a pill's source is not
    shown again in the conversation lane.
  · Bounded: each line is cut around what matched (`line_chars`) and each lane to `lane_chars`.

Returns `{lines, text, his, ours}`: `lines` the rows, `text` what the reader reads, `his` the text a figure may rest
on (his memory, his tasks, HIS words — never ours), `ours` what we said (read, never evidence for itself).
"""
from __future__ import annotations

from .. import history as _history
from .._prompt.compose import _ERRAND_KINDS

WHERES = ("all", "memory", "tasks", "conversation", "messages")
#: the kinds of a task he had: what he asked, what was delivered, the task's own pill
TASK_KINDS = frozenset(_ERRAND_KINDS) | {"task"}


def _cut(text: str, query: str, chars: int) -> str:
    """The text around the first word of the query it holds, at most `chars` long."""
    text = " ".join(str(text or "").split())
    if len(text) <= chars:
        return text
    words = [w for w in "".join(c if c.isalnum() else " " for c in (query or "").lower()).split() if len(w) > 2]
    at = min((i for i in (text.lower().find(w) for w in words) if i >= 0), default=0)
    start = max(0, min(at - chars // 3, len(text) - chars))
    return ("…" if start else "") + text[start:start + chars].strip() + ("…" if start + chars < len(text) else "")


def _in_window(ts, since_ms: int, until_ms: int) -> bool:
    t = float(ts or 0) * 1000
    return (not since_ms or t >= since_ms) and (not until_ms or t <= until_ms)


def _pills(query: str, lane: str, k: int, since_ms: int, until_ms: int, embed_budget_ms) -> list[dict]:
    from . import as_of, provenance, query as _query
    got = [m for m in (_query(query, limit=k, lane=lane, reinforce_used=False, embed_budget_ms=embed_budget_ms)
                       .get("memories") or []) if m.get("text")]
    prov = provenance([m["id"] for m in got])
    out = []
    for m in got:
        p = prov.get(int(m["id"])) or {}
        row = {"id": int(m["id"]), "text": m["text"], "kind": p.get("kind") or m.get("kind") or "",
               "slot": p.get("slot") or "", "ts": p.get("created_ts"), "source": p.get("source"),
               "entity": p.get("entity"), "lane": p.get("lane") or "memory", "turn": p.get("turn") or "", "who": ""}
        if row["slot"] and until_ms:                  # a fact that changed: as it was then, or nothing
            then = as_of(row["slot"], int(until_ms // 1000))
            if not then:
                continue
            row.update(id=int(then["id"]), text=then["text"], ts=then["created"])
        elif (since_ms or until_ms) and not _in_window(row["ts"], since_ms, until_ms):
            continue
        out.append(row)
    return out


def _dialogue(query: str, k: int, since_ms: int, until_ms: int, embed_budget_ms) -> list[dict]:
    from ..clock import now as clock_now
    from . import query as _query
    if (query or "").strip():
        ids = [m["id"] for m in _query(query, limit=k, lane="dialogue", reinforce_used=False,
                                       embed_budget_ms=embed_budget_ms).get("memories") or []]
        sides = _history.turn_sides(ids)
    else:                                             # no query: the window, in order
        hours = (clock_now() * 1000 - since_ms) / 3_600_000 if since_ms else 24.0
        sides = [dict(s, turn="") for s in _history.conversation(hours=max(hours, 0.1), limit=4 * k)]
    return [{**s, "lane": "conversation", "kind": "conv", "slot": "", "source": "conv", "entity": None}
            for s in sides if _in_window(s["ts"], since_ms, until_ms)]


def recall(query: str = "", *, k: int = 8, where: str = "all", since_ms: int = 0, until_ms: int = 0,
           embed_budget_ms: float | None = None, line_chars: int = 280, lane_chars: int = 2400) -> dict:
    where = where if where in WHERES else "all"
    rows: list[dict] = []
    if (query or "").strip() and where in ("all", "memory", "tasks"):
        pills = _pills(query, "own", k, since_ms, until_ms, embed_budget_ms)
        rows += [p for p in pills if where != "tasks" and p["kind"] not in TASK_KINDS]
        rows += [p for p in pills if where != "memory" and p["kind"] in TASK_KINDS]
    if where in ("all", "conversation"):
        shown = {r["turn"] for r in rows if r["turn"]}
        rows += [r for r in _dialogue(query, k, since_ms, until_ms, embed_budget_ms) if not r["turn"] or
                 r["turn"] not in shown]
    if (query or "").strip() and where in ("all", "messages"):
        rows += _pills(query, "messages", k, since_ms, until_ms, embed_budget_ms)
    used: dict[str, int] = {}
    lines = []
    for r in rows:
        text = _cut(r["text"], query, line_chars)
        if used.get(r["lane"], 0) + len(text) > lane_chars:
            continue
        used[r["lane"]] = used.get(r["lane"], 0) + len(text)
        lines.append({**r, "text": text, "created": _history.iso(r["ts"])})
    his = [x["text"] for x in lines if x["lane"] != "conversation" or x["who"] == "operator"]
    ours = [x["text"] for x in lines if x["lane"] == "conversation" and x["who"] == "assistant"]
    return {"lines": lines, "text": "\n".join(_line(x) for x in lines), "his": "\n".join(his), "ours": "\n".join(ours)}


def _line(x: dict) -> str:
    """One line a reader can cite: [when · where · who / id] text."""
    where = f"memory/{x['kind'] or '?'}" if x["lane"] == "memory" else x["lane"]
    who = {"operator": "he said", "assistant": "we said"}.get(x.get("who") or "", f"id {x['id']}")
    return f"- [{x['created'] or '?'} · {where} · {who}] {x['text']}"
