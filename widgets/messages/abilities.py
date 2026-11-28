"""abilities.py — what each platform can do, as its connector's catalogue manifest DECLARES it (V2-955).

One reader (`connectors/catalog.abilities`) serves the shared machinery, the cards' data and the voice; this is its
door for the `widgets` side, read lazily. A platform nothing declares has no abilities — never a guess by its name.
"""
from __future__ import annotations

import logging


def of(platform: str) -> dict:
    """`{label, …abilities}` of one platform; {} when the catalogue is unreadable or does not list it."""
    try:
        from connectors.catalog import abilities
        return abilities(str(platform or ""))
    except Exception as e:  # noqa: BLE001 — unreadable catalogue: nothing declared, nothing assumed
        logging.getLogger("zaelar.widgets.messages").debug(f"abilities of {platform!r} unreadable: {e!r}")
        return {}
