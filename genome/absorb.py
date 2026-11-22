"""genome/absorb.py — the generation this install last booted (V2-859 T566).

On the first boot of a new generation (its identity differs from the one this install last booted) the identity is
recorded, so the next boot of the same generation is a no-op. Nothing learned has a factory layer to fold into today:
a route is only ever learned, and the personal layer (rules, config, memory, contacts, an operator-pinned route) is not
read here at all. The day a generation ships a learned layer of its own, its absorption is written here.
"""
from __future__ import annotations

from loguru import logger

_KEY = "genome.identity"


def on_boot(ident: dict, genesis: dict | None = None) -> int:
    """Remember the identity this install booted, once per generation change. Returns 0. Never raises."""
    try:
        from memory import api as memory
        last = memory.kv_get(_KEY, None)
        if isinstance(last, dict) and last.get("hash") == ident.get("hash"):
            return 0
        memory.kv_set(_KEY, ident)
        logger.info(f"genome: generation {(last or {}).get('generation') if isinstance(last, dict) else None} → "
                    f"{ident.get('generation')}")
        return 0
    except Exception as e:  # noqa: BLE001 — an unrecorded identity is recorded on the next boot
        logger.warning(f"genome: identity not recorded ({e!r})")
        return 0
