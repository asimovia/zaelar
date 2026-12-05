"""nucleo/pending_work.py — the ONE reader of what is still pending for him, as durable rows (V2-799).

«Termina esas tareas», «sigue con lo de antes», «finish those»: a turn that refers to earlier work names no errand in
its own words, so anything that reads only the words reads a fragment. Measured live (2026-10-26): with an email
held for his «send it» and a table hunt waiting for his pick, «termina esas tareas» had its two model-written
commissions annulled as «a fragment», and a backstop rebuilt ONE errand by gluing an old utterance to the new one —
losing date, time, party size and area — and the worker refused it.

What is pending is not in the words, it is in the STATE. His tasks are the queue's (INI-078: OPEN lists them by
#number); what this module lists is the rows a widget holds for his word, declared by the widget itself:
`pending_rows() -> [{id, title, state}]` in its data module (the mail card's held drafts, V2-800). Nothing here knows
what a draft is, and nothing here acts on a row: OPEN shows it, and acting on it is a task like any other (a held
draft is sent by `send_draft`, through its worker's exit door). Never raises.
"""
from __future__ import annotations

import time

from loguru import logger

#: How many rows reach the verdict — a glance at what is pending, newest first.
MAX_ROWS = 8
#: The rows are read by the prompt block, the tool gate and the tool itself within one turn: one read serves them.
_CACHE_S = 3.0
_cache: dict = {"at": 0.0, "rows": []}
#: Widgets that may hold rows for his word. Read from the catalogue, so a new widget that declares the hook joins.
_HOOK = "pending_rows"


def _widget_rows() -> list[dict]:
    out = []
    try:
        from widgets import hooks, runtime
        ids = [str(w.get("id") or "") for w in (runtime.catalog() or [])]
    except Exception as e:  # noqa: BLE001
        logger.debug(f"pending_work: no widget catalogue ({e})")
        return out
    for wid in ids:
        if not hooks.may_have(wid, _HOOK):     # read off its source: importing every widget held a loop 1.6 s
            continue
        got = hooks.call(wid, _HOOK, wait=hooks.PASSING_S)    # NONE: it holds nothing for him now
        try:
            for r in ([] if got is hooks.NONE else got or []):
                if isinstance(r, dict) and r.get("id"):
                    out.append({**r, "source": "widget", "widget": wid, "id": f"{wid}:{r['id']}",
                                "title": str(r.get("title") or "")[:80], "at": float(r.get("at") or 0)})
        except Exception as e:  # noqa: BLE001
            logger.info(f"pending_work: {wid}.{_HOOK} failed ({e}) — its rows are not offered")
    return out


def rows(now: float | None = None) -> list[dict]:
    """Every pending row, newest first, at most `MAX_ROWS`. `[]` when nothing is pending."""
    now = float(now if now is not None else time.time())
    if now - float(_cache["at"]) < _CACHE_S:
        return list(_cache["rows"])
    # his TASKS are the queue's (INI-078 S3, OPEN by #number): what is pending here is only what a widget holds
    found: list[dict] = list(_widget_rows())
    out = sorted(found, key=lambda r: -float(r.get("at") or 0))[:MAX_ROWS]
    _cache.update(at=now, rows=list(out))
    return out


def forget_cache() -> None:
    _cache.update(at=0.0, rows=[])


#: V2-807 T-12 — the hook a widget declares for what it JUST did that the agent must read as a record, whichever
#: cards are open (the mail card: what left, body as sent). Not pending, not resumable: lines, read every turn.
_FACTS_HOOK = "recent_facts"
#: A widget's facts are a glance: at most this many lines, each bounded.
MAX_FACT_LINES, MAX_FACT_CHARS = 5, 600


def fact_lines() -> list[str]:
    """Every widget's `recent_facts()` lines, bounded. `[]` when none. Never raises."""
    out: list[str] = []
    try:
        from widgets import hooks, runtime
        ids = [str(w.get("id") or "") for w in (runtime.catalog() or [])]
    except Exception as e:  # noqa: BLE001
        logger.debug(f"pending_work: no widget catalogue for facts ({e})")
        return out
    for wid in ids:
        got = hooks.call(wid, _FACTS_HOOK, wait=hooks.PASSING_S)    # NONE: it cannot say what it did, adds nothing
        if got is hooks.NONE:
            continue
        out += [str(x)[:MAX_FACT_CHARS] for x in (got or [])[:MAX_FACT_LINES] if str(x).strip()]
    return out
