"""FOCUS (prompt composer F5): what his own memory holds about his last exchange, read by the engine — no model —
through the memory's one door (the `Memory.recall` port), and put last in the tail, where the model reads it last.

  · The query is ALWAYS the last exchange: his entry before, what he heard of our last line, and his words now (the
    whole batch's), cut from the end to `QUERY_CHARS`. Nothing reads his sentence to decide what goes in; a topic he
    left weighs one turn and goes. No topic is kept: dogs → Paris → dogs brings dogs, then Paris, then dogs.
  · While he speaks: when the provider judges his voice about to end (`EotHint(eager)`, the ear's TENTATIVE) the
    lexical channel alone is read — it is local: nothing leaves the machine before the guards admit the turn — with at
    most one read in flight per device (cancelling a task never stops its thread). At his close the lexical read and
    the whole one (vector ∥ lexical) start beside the run's other reads; when those are done FOCUS takes what it has —
    the whole read if it arrived, else the lexical one — and adds no wait (`focus_ms`, 0 from the factory). A whole
    read that arrives later goes into the NEXT turn, joined with its own lines. A voice discarded, or a close over
    other words, drops what was read early.
  · A line goes in at `focus_floor_pct` of relevance (similarity or lexical share — never recency or importance); never
    one HIM carries (by its id), one of the dialogue TIMELINE holds (written since TIMELINE begins), nor one whose text
    HIM or TIMELINE already says. Within `focus_tokens`. Nothing left: no block.
  · What it brings of HIS (his memory, his words) is evidence like HIM's; what we said is read, never evidence.
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from conversation.composer import view_from
from conversation.composer.blocks import Title
from conversation.composer.timeline import _said

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation

#: the lines a read asks for, and each line's length
K, LINE_CHARS = 6, 160
#: the query: at most this many characters, counted from its end (his words now are its end)
QUERY_CHARS = 600
#: …of which what he heard of our last line, at most
HEARD_CHARS = 200
#: the newest rows of each table read to find the last exchange: a bounded read
EXCHANGE_ROWS = 8


def query(turns: list[dict], words: str) -> str:
    """The last exchange and his words now, as one query cut from its end."""
    his = next((t for t in reversed(turns) if t["role"] == "user"), None)
    ours = next((t for t in reversed(turns) if t["role"] == "agent"), None)
    parts = [his["text"] if his else "", _said(ours)[:HEARD_CHARS] if ours else "", words]
    return " ".join(" ".join(str(p).split()) for p in parts if p)[-QUERY_CHARS:]


def exchange(conv: "Conversation", now: int) -> list[dict]:
    """Today's newest turns, a bounded read: where the last exchange is."""
    since = now - conv.cfg.timeline_hours * 3_600_000
    return list(view_from(conv.store.view(conv.account), prefix="", now_ms=now, rows=EXCHANGE_ROWS,
                          since_ms=since).turns)


_LOG = logging.getLogger("zaelar.conversation.focus")


def on(conv: "Conversation") -> bool:
    """FOCUS runs only with the `focus` preference on (genesis `conversation.prefs`, off from the factory): off, it reads
    nothing — early or at the close — and the prompt is the one without it."""
    return bool(conv.memory is not None and conv.prefs("focus", False))


def early(conv: "Conversation", endpoint: str) -> None:
    """His voice judged about to end: its words so far start the lexical read, one in flight per device. It runs on the
    ear's path at every eager end: whatever fails in it is said and stays here — it never reaches `hear`."""
    try:
        _early(conv, endpoint)
    except Exception as e:  # noqa: BLE001 — FOCUS never takes the ear down
        _LOG.debug("focus: no early read on %s (%s: %s)", endpoint, type(e).__name__, e)


def _early(conv: "Conversation", endpoint: str) -> None:
    got = conv.ear.tentative(endpoint) if on(conv) else None
    held = conv.focus.get(endpoint)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:                     # fed with no loop (a replay, by hand): FOCUS reads at the close alone
        loop = None
    if loop is None or not got or not got[1].strip() or (held and not held["task"].done()):
        return
    q = query(exchange(conv, conv.clock.now_ms()), got[1])
    task = loop.create_task(conv.memory.recall(conv.account, q, k=K, lexical_only=True, line_chars=LINE_CHARS,
                                               score_with=got[1]))
    task.add_done_callback(lambda t: t.cancelled() or t.exception())       # read at the close, or dropped: never lost
    conv.focus[endpoint] = {"iv": got[0], "query": q, "task": task}


def drop(conv: "Conversation", endpoint: str) -> dict | None:
    """What was read early on that device leaves; a read still in flight is cancelled."""
    held = conv.focus.pop(endpoint, None)
    if held and not held["task"].done():
        held["task"].cancel()
    return held


def ask(conv: "Conversation", batch: tuple, turns: list[dict]) -> dict | None:
    """At his close, as the run starts, beside the run's other reads: the lexical read (milliseconds; in voice it came
    already from the eager end) and the whole one (`take` takes what has arrived)."""
    if not on(conv):
        return None                                         # off: nothing read, no block, nothing said of it
    words = " ".join(str(getattr(e.body, "text", "") or "").strip() for e in batch if e.is_user).strip()
    asked = {"task": None, "lexical": None, "t0": conv.clock.mono_ms(),
             "meta": {"early": False, "reused": False, "late": False, "carried": False}}
    if conv.memory is None or not words:
        return asked
    q = query(turns, words)
    ivs = {e.refs.intervention_id for e in batch if e.is_user}
    for endpoint in {e.endpoint for e in batch if e.is_user and e.endpoint}:
        held = conv.focus.pop(endpoint, None)              # sealed: what was read early is used now or never
        if held and held["iv"] in ivs and held["query"] == q:
            asked["lexical"] = held["task"]
        elif held and not held["task"].done():
            held["task"].cancel()
    asked["meta"]["early"] = asked["lexical"] is not None
    asked["lexical"] = asked["lexical"] or asyncio.ensure_future(_read(conv, q, words, lexical_only=True))
    asked["task"] = asyncio.ensure_future(_read(conv, q, words))
    for t in (asked["lexical"], asked["task"]):
        t.add_done_callback(lambda t: t.cancelled() or t.exception())   # taken, carried or dropped: never lost
    return asked


async def _read(conv: "Conversation", q: str, words: str, lexical_only: bool = False) -> list[dict]:
    """A read: what fails, fails inside its task — `take` says it, the run never sees it."""
    return await conv.memory.recall(conv.account, q, k=K, budget_ms=conv.cfg.recall_embed_ms, line_chars=LINE_CHARS,
                                    score_with=words, lexical_only=lexical_only)


def _got(task) -> list[dict] | None:
    return list(task.result()) if task is not None and task.done() and not task.cancelled() and not task.exception() \
        else None


async def take(conv: "Conversation", asked: dict | None) -> tuple[list[dict], dict | None]:
    """When the run's other reads are done — the time the turn already pays —: what FOCUS has right then, never a wait
    more than `focus_ms` (0 from the factory: none). The whole read if it arrived, else the lexical one; the whole one
    arriving late goes to the NEXT turn (one slot per conversation, used once), joined with that turn's own lines."""
    if asked is None:
        return [], None
    meta, task = asked["meta"], asked["task"]
    carried, conv.focus_late = _got(conv.focus_late), None
    if task is None:
        return [], meta
    left = conv.cfg.focus_ms - (conv.clock.mono_ms() - asked["t0"])
    if left > 0:
        await asyncio.wait({task}, timeout=left / 1000)
    lines = _got(task)
    if lines is None:
        lines = _got(asked["lexical"]) or []
        meta["reused"] = meta["early"] and bool(lines)
        if task.done():
            meta["failed"] = "cancelled" if task.cancelled() else type(task.exception()).__name__
        else:
            meta["late"], conv.focus_late = True, task      # its turn is the next one: the exchange is still in it
    if carried:
        meta["carried"] = True
        lines = lines + [x for x in carried if x["id"] not in {y["id"] for y in lines}]
    meta["ms"] = conv.clock.mono_ms() - asked["t0"]
    return sorted(lines, key=lambda x: -float(x.get("relevance") or 0.0))[:K], meta


def _norm(text: str) -> str:
    return " ".join(str(text or "").replace("…", " ").lower().split())


def block(lines: list[dict], cfg, him_ids: set[str], known: dict, since_ms: int) -> tuple[str, dict | None, dict]:
    """The FOCUS block, its evidence ({text: his, clocks, ours}) and what it did — the ids it carries, the highest
    relevance read and how many lines stayed under the floor, said even with no block — or ("", None, what it did)."""
    said = _norm("\n".join(v.get(k, "") for v in known.values() for k in ("text", "his", "ours")))
    keep, left = [], cfg.focus_tokens * 4
    rel = [float(x.get("relevance") or 0.0) for x in lines]
    did = {"top": round(max(rel, default=0.0), 3), "under": sum(r < cfg.focus_floor_pct / 100 for r in rel)}
    for x in lines:
        if float(x.get("relevance") or 0.0) < cfg.focus_floor_pct / 100 or str(x.get("id")) in him_ids:
            continue
        if x["lane"] == "conversation" and float(x.get("ts") or 0) * 1000 >= since_ms:
            continue                                            # TIMELINE holds today's dialogue
        if _norm(x["text"]) in said or len(x["line"]) + 1 > left:
            continue
        keep.append(x)
        left -= len(x["line"]) + 1
    did["ids"] = [x["id"] for x in keep]
    if not keep:
        return "", None, did
    his = [x.get("his", x["text"]) for x in keep if x["lane"] != "conversation" or x["who"] in ("operator", "episode")]
    ours = [x.get("ours", x["text"]) for x in keep if x["lane"] == "conversation" and x["who"] in ("assistant", "episode")]
    text = f"{Title.FOCUS.value}\n" + "\n".join(x["line"] for x in keep)
    return text, {"text": "\n".join(his), "clocks": (), "ours": "\n".join(ours)}, did
