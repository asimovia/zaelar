"""The composer's snapshot: the stable layers as they were sent, kept in the manager's store (table `composer`), so they
are sent again byte for byte — after a restart too — and rewritten only when what they hold changed, with the reason
said (`first`: no row yet; `changed`: the read differs). The prompt's cache is a prefix match: a stable layer that
moved without cause would cost every call after it. Today it keeps HIM.

`measure` is what the run's `composed` event says of the prompt: tokens per layer, ESTIMATED from their characters.
"""
from __future__ import annotations

from conversation.ports import PromptParts

COMPOSER, HIM = "composer", "him"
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


def measure(prompt: PromptParts) -> dict[str, int]:
    """Each layer's tokens, estimated: {name: tokens}."""
    size = lambda c: sum(len(t.text) for t in c) if isinstance(c, tuple) else len(c or "")
    return {layer.name: size(layer.content) // CHARS_PER_TOKEN for layer in prompt.layers()}
