"""How an action's declared payload is read (V2-778 F1): its manifest spec (`_payload_spec`), the base a card instance
belongs to (`_base_of`), and whether a field is declared optional (`declared_optional`) — read by the workers.
"""
from __future__ import annotations


#: The declared marker for «this payload key may be left out». Both spellings, because the manifests
#: are product data and carry the operator's language as well as the engine's.
_OPTIONAL_MARKS = ("(opcional)", "(optional)")


def _optional(desc) -> bool:
    d = str(desc or "").lower()
    return any(m in d for m in _OPTIONAL_MARKS)


def declared_optional(desc) -> bool:
    """Does this payload description declare its field optional — the mark anywhere, «(opcional)», or the description
    LEADING with it, «opcional: …»? The one reading of «may be left out» for whoever decides what a call lacks."""
    return _optional(desc) or str(desc or "").lower().lstrip().startswith(tuple(m.strip("()") for m in _OPTIONAL_MARKS))


def _base_of(widget_id: str) -> str:
    """`results::t7` → `results`: the manifest belongs to the base."""
    from widgets import instances as _inst
    return _inst.base_of(widget_id) or widget_id


def _payload_spec(widget_id: str, action: str) -> dict:
    try:
        from nucleo.acts import frontend as _fe
        spec = (_fe.declared_actions(_base_of(widget_id)) or {}).get(action) or {}
        payload = spec.get("payload") if isinstance(spec, dict) else None
        return payload if isinstance(payload, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


