"""nucleo/circuit/card_call.py — the call as the card will STORE it, read before an end state is rendered (V2-886).

Split from `spec.py` (its file ceiling): one reader of the cards' `spec_call` seam.
"""
from __future__ import annotations

from loguru import logger


def card_call(wid: str, action: str, payload: dict | None) -> tuple[str, dict | list[dict]]:
    """The call as the CARD will store it (V2-886 fila 5): its data module may declare `spec_call(action, payload) →
    (action, payload)` — the action whose end state this call owes (a routed act) and its values normalised the way
    the row keeps them («jueves» → the date, «8 pm» → 20:00). Measured 2026-11-11: an end state rendered from his raw
    words was compared with the normalised row, so a move that landed was judged unmet and said back as a failure.
    A batch may return one mapping per row for a single clause. Without a readable hook use the call as given."""
    try:   # the door's own reader first (`server_api._dispatch`): aliases folded, typed fields converted — a coded
        from widgets import contract, field_types   # day is the bare date the row keeps (INI-083 #571)
        payload = field_types.coerce(wid, action, contract.fold_aliases(wid, action, dict(payload or {})))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"spec: {wid}.{action} not read through the door's types ({e!r}) — the call's own values stand")
    try:
        from widgets import hooks
        base = str(wid or "").split("::", 1)[0].strip().lower()
        got = hooks.call(base, "spec_call", str(action or ""), dict(payload or {}), wait=hooks.PASSING_S)
        if got is not hooks.NONE:                    # no answer: the call as given
            a, p = got
            return str(a or action), p if isinstance(p, list) else dict(p or {})
    except Exception as e:  # noqa: BLE001
        logger.debug(f"spec: {wid}.spec_call unreadable ({e!r}) — the call's own values stand")
    return str(action or ""), dict(payload or {})
