"""Read report.<field> from a live surface, never from the order that requested it (V2-884).
Pin the target screen at birth so later turns cannot move an outstanding check.
Known values are judged normally. Pending revisions wait for the surface acknowledgement.
A missing or expired report is unknown, never success. A stale contrary reading waits within grace.
For changed clauses only, the previous order can supply a missing baseline.
"""
from __future__ import annotations

from loguru import logger

PREFIX = "report."
KNOWN, PENDING, UNKNOWN, UNDECLARED = "known", "pending", "unknown", "undeclared"
#: The reason an act whose app never confirmed it settles with (`verdict.REASONS`).
NO_ACK = "no_ack"


def field_of(clause) -> str:
    """The reported field a clause names, "" when it names a store field (or nothing)."""
    f = str((clause or {}).get("field") or "") if isinstance(clause, dict) else ""
    return f[len(PREFIX):] if f.startswith(PREFIX) else ""


def device(clause):
    """Keep the original screen across delayed verification. Single-screen players have their own route."""
    from voice import screens
    return clause.get("dev") or screens.playing_on(clause.get("widget")) or screens.current() or None


def read(clause: dict) -> tuple[str, object]:
    """`(mark, value)` of a reported field on the screen the app lives on; the value only when `known`."""
    name = field_of(clause)
    try:
        from widgets import state_decl, state_render
        wid = str(clause.get("widget") or "").strip().lower()
        if name not in state_decl.report_fields(state_decl.of(wid)):
            return UNDECLARED, None
        got = state_render.read(wid, wid if "::" in wid else None, device(clause))
    except Exception as e:  # noqa: BLE001 — a report that cannot be read is not one the app made
        logger.debug(f"reported: {clause.get('widget')}.{name} unreadable ({e!r})")
        return UNDECLARED, None
    surfaces = got.get("surfaces") or []
    if not surfaces:
        return UNKNOWN, None                 # no screen reports the app: nothing confirms the order
    s = surfaces[0]                          # where it lives (a single app), this turn's screen first
    if name in s.get("pending", []):
        return PENDING, None
    if name in (s.get("fields") or {}):
        return KNOWN, s["fields"][name]
    return UNKNOWN, None


def value(clause: dict):
    """The known value, or None — the scalar `verify` judges."""
    mark, v = read(clause)
    return v if mark == KNOWN else None


def baseline(clause: dict):
    """What a `changed` clause compares against: the report at birth, else the order key the field follows."""
    mark, v = read(clause)
    if mark == KNOWN:
        return v
    try:
        from widgets import state_decl, store
        wid = str(clause.get("widget") or "").strip().lower()
        st = state_decl.of(wid)
        key, inverted = state_decl.follows(state_decl.report_fields(st).get(field_of(clause)))
        path = state_decl.declared_order(wid).get(key) if key else None
        if not path:
            return None
        got = state_decl.order_value(store.load(wid, {}) or {}, path)
        return (not got) if inverted else got
    except Exception as e:  # noqa: BLE001
        logger.debug(f"reported: no baseline for {clause.get('widget')} ({e!r})")
        return None


def awaiting(done_when) -> str:
    """`wait` over a whole condition."""
    from nucleo.circuit import verify
    return wait(verify._clauses(done_when)[1])


def mark(e: dict, out, why: str = "") -> str:
    """Mark an open spec `awaiting` when its condition reads None for want of the app's ack (said once on its
    timeline): `circuit.tick` settles a `no_ack` and the op's own ending leaves both to the pulse. `why` when the
    caller already knows it (`unheard`: a contrary report older than the act)."""
    e["awaiting"] = "" if out is not None or e.get("met_at_birth") else why or awaiting(e.get("done_when"))
    if e["awaiting"] and e.get("last_seen") != e["awaiting"]:
        from nucleo.circuit import spec
        spec._emit("⏳ spec: ordered — the app has not confirmed it yet", e, awaiting=e["awaiting"])
    return e["awaiting"]


def wait(clauses: list) -> str:
    """Why an end state that reads None is not unreadable: `pending` (wait for the ack) or `no_ack` (none came), ""
    when no clause names a report or every reported one is known."""
    marks = [read(c)[0] for c in clauses if field_of(c)]
    if PENDING in marks:
        return PENDING
    return NO_ACK if UNKNOWN in marks else ""


def spoke_since(done_when, t: float) -> bool:
    """Only a live report from the target can end its grace period."""
    from nucleo.circuit import verify
    from widgets import state_render
    for c in verify._clauses(done_when)[1]:
        if field_of(c) and (wid := c.get("widget")):
            got = state_render.read(wid, wid if "::" in wid else None, device(c))
            if any(s["at"] >= float(t or 0) for s in got["surfaces"]):
                return True
    return False


def unheard(e: dict, now: float | None = None) -> bool:
    """A contrary report predating the act leaves it pending within the inline grace period."""
    import time
    from nucleo.circuit import INLINE_GRACE_S, verify
    born, dw = float(e.get("born") or 0), e.get("done_when")
    if not born or (time.time() if now is None else now) - born >= INLINE_GRACE_S:
        return False
    return any(field_of(c) for c in verify._clauses(dw)[1]) and not spoke_since(dw, born)
