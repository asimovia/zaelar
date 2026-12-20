"""The goal door and worker brief share declarations so a worker can choose a readable goal before acting."""
from __future__ import annotations

import logging

logger = logging.getLogger("zaelar.circuit.spec")

#: The goal door and the first playbook checkpoint share the same row and surface grammar.
SHAPE = ('{"widget": "<w>","collection":"<c>","where":{"<f>~":"<v>"},"count":{"min":<n>}}'
         ' / {"widget":"<w>","field":"report.<f>","is":"<v>"}')


def report_types(man: dict) -> dict[str, str]:
    """Only declared surface identifiers. View data can contain private keys and values."""
    from nucleo.circuit import reported
    from widgets import state_decl
    state = man.get("state")
    fields = state_decl.report_fields(state) if isinstance(state, dict) else {}
    return {reported.PREFIX + k: state_decl.type_of(v)[0] for k, v in fields.items() if state_decl.is_name(k)}


def report_paths(man: dict) -> list[str]:
    return [path for path, kind in report_types(man).items() if kind and kind != "bool"]


def said_of(base: str) -> str:
    """One card's sentence: unknown, declares nothing, or its declared collections or surface fields."""
    from widgets import rows as _rows, runtime as _rt
    if (man := _rt.get(base)) is None:
        return f"«{base}» is not a widget"
    parts = []
    for name, cs in _rows.declared(base).items():
        fields = [str(f) for f in (cs.get("fields") or []) if isinstance(f, str)] if isinstance(cs, dict) else []
        parts.append(f"{name}" + (f" ({','.join(fields[:8])})" if fields else ""))
    names = "; ".join(parts + report_paths(man)[:8])
    return f"«{base}» declares: {names}" if names else f"«{base}» declares no collection a row clause can read"


def said(done_when, sheet: str = "") -> str:
    """Explain a refusal using only the named cards or the worker's own sheet (V2-852 T10)."""
    try:
        from nucleo.circuit import verify as _verify
        said: list[str] = []
        for c in _verify._clauses(done_when)[1]:
            wid = str(c.get("widget") or "").strip().lower()
            base = wid.split("::", 1)[0]
            if not base or any(s.startswith(f"«{base}»") for s in said):
                continue
            said.append(said_of(base))
        if not said and sheet:
            # prose names no card at all: the task's OWN sheet is the card its work fills, so say what it declares
            said.append("your sheet " + said_of("results"))
        return (" — " + " · ".join(said)) if said else ""
    except Exception as e:  # noqa: BLE001
        logger.debug(f"spec: what the named apps declare could not be read: {e!r}")
        return ""
