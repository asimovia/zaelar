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


def address(platform: str) -> tuple[str, bool]:
    """`(pattern, by_hand_only)` of the address a platform declares (`abilities.address`): the shape of a complete
    way to reach somebody there, and whether it is offered only to his HAND choosing it on the screen — never enough
    for a send ordered by voice or by a worker. ("", False) when it declares none. A plain string is a shape that is
    enough by itself (a mail address)."""
    a = of(platform).get("address")
    if isinstance(a, dict):
        return str(a.get("pattern") or ""), bool(a.get("by_hand_only"))
    return (str(a), False) if a else ("", False)
