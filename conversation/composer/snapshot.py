"""The composer's snapshot: the stable layers as they were sent, kept in the manager's store (table `composer`), so they
are sent again byte for byte — after a restart too — and rewritten only when what they hold changed, with the reason
said (`first`: no row yet; `changed`: the read differs). The prompt's cache is a prefix match: a stable layer that
moved without cause would cost every call after it. It keeps HIM, and TIMELINE's fold (`timeline.plan`: what is
folded and the point it reaches; `session`, `fold`, `reopened`).

`measure` is what the run's `composed` event says of the prompt: tokens per layer, ESTIMATED from their characters,
and the catalogue of tools the call carries beside them.
"""
from __future__ import annotations

import json

from conversation.composer import timeline as T
from conversation.ports import PromptParts

COMPOSER, HIM, TIMELINE = "composer", "him", "timeline"
#: characters per token, for an estimate only (the provider's own count comes with its answer)
CHARS_PER_TOKEN = 4


def him(store, lease, account: str, read: str | None, now_ms: int) -> tuple[str, str | None]:
    """HIM as it is sent, and why it was rewritten (None: kept). A read that failed (None) sends what was kept."""
    row = store.view(account).get(COMPOSER, HIM)
    if read is None or (row is not None and row.get("text") == read):
        return (row or {}).get("text", "") if read is None else read, None
    reason = "changed" if row is not None else "first"
    with store.tx(lease) as tx:
        tx.put(COMPOSER, HIM, {"text": read, "built_ms": now_ms, "reason": reason})
    return read, reason


def timeline(store, lease, account: str, view, ended: list[dict] | None, batch_ms: int,
             cfg) -> tuple[list[dict], int, str | None]:
    """TIMELINE's fold as it is sent this run (entries, its point) and why it was rewritten (None: kept)."""
    row = store.view(account).get(COMPOSER, TIMELINE) or {}
    entries, until, reason = T.plan(list(row.get("entries") or ()), int(row.get("until_ms") or 0), list(view.turns),
                                    ended, now_ms=view.now_ms, batch_ms=batch_ms, cfg=cfg,
                                    tz_offset_min=view.tz_offset_min)
    if reason:
        with store.tx(lease) as tx:
            tx.put(COMPOSER, TIMELINE, {"entries": entries, "until_ms": until, "built_ms": view.now_ms,
                                        "reason": reason})
    return entries, until, reason


def measure(prompt: PromptParts, tools=()) -> dict[str, int]:
    """Each layer's tokens, estimated: {name: tokens}, and TOOLS — the declared catalogue the call carries."""
    size = lambda c: sum(len(t.text) for t in c) if isinstance(c, tuple) else len(c or "")
    out = {layer.name: size(layer.content) // CHARS_PER_TOKEN for layer in prompt.layers()}
    catalogue = [{"name": t.name, "about": t.about, "schema": t.schema} for t in tools]
    return {**out, "TOOLS": len(json.dumps(catalogue, ensure_ascii=False)) // CHARS_PER_TOKEN} if tools else out
