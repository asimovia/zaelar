"""nucleo/circuit/verify.py — ONE verifier: did the end state the task promised actually happen? (V2-707 F2)

**The model writes the condition; the engine checks it against the product's own truth** — one grammar, one checker,
every caller. Closed in OPERATORS, open in CONTENT.

## The grammar

    {"all": [clause, …]}          every clause must hold   (also the bare form: a list, or one clause)
    {"any": [clause, …]}          at least one

    clause = {"widget": "agenda", "collection": "meetings",
              "where": {"title~": "Cryptonite", "date": "2026-09-17"},
              "with": {"email": "rowan@example.com"},  # optional: data the order gave THAT row, in any field
              "expect": "present" | "absent" | "added", # default: present; added = NEW since birth (baseline.py)
              "count": 3 | {"min": 1, "max": 5},       # optional, exact or bounded
              "acted": "report.playing_id"}            # optional: only the row the card reports it acts on (S5)

`where` is `widgets/rows.py`'s expression (`field`, `field~`, `>=` `<=` `>` `<`, `field!`, a list = any; folded).

V2-776 L1 — clause kinds beyond rows (the row grammar alone reached 3 of ~18 widgets):

    {"widget": "results", "field": "layout", "is": "compare"}          a scalar of the widget's view_data
    {"widget": "documento", "field": "focus", "has": "proof of work"}  …contains (folded)
    {"widget": "youtube", "field": "videoId", "expect": "changed"}     …differs from `baseline` (taken at birth)
    {"widget": "results", "field": "view", "is": "detail", "absent_is": "list"}   a key the view omits until set
    {"widget": "youtube", "field": "report.playing", "is": "true"}    what the app REPORTS it shows (`reported.py`)
    {"desktop": "wallpaper", "has": "orion"} / {"desktop": "wallpaper", "expect": "changed"}
    {"canvas": "results", "expect": "visible" | "minimized" | "maximized" | "closed"}

`expect` on a field/desktop clause may also be `present`/`absent`; `changed` carries the `baseline` `spec.py` wrote.

## The three answers, and why the third is not False

`True` met · `False` not met · **`None` = could not be read**, never treated as failure (V2-660): a wrong «you did
not deliver» over a delivered card is worse than silence, and unreadable must not start a retry loop.
"""
from __future__ import annotations

from loguru import logger
from nucleo.circuit import baseline as _baseline
from nucleo.circuit import reported as _reported

#: Operators a clause may use. Anything else is a condition this engine cannot check, and a condition it
#: cannot check must READ as unverifiable (None), never as failure.
EXPECTS = {"rows": ("present", "absent", "added"), "scalar": ("present", "absent", "changed")}   # by clause kind


def _clauses(done_when) -> tuple[str, list]:
    """(mode, clauses) from any of the accepted shapes, or ("", []) when there is nothing to check."""
    if isinstance(done_when, dict):
        for mode in ("all", "any"):
            got = done_when.get(mode)
            if isinstance(got, list):
                return mode, [c for c in got if isinstance(c, dict)]
        if done_when.get("widget") or done_when.get("desktop") or done_when.get("canvas"):
            return "all", [done_when]
        return "", []
    if isinstance(done_when, list):
        return "all", [c for c in done_when if isinstance(c, dict)]
    return "", []


def _count_ok(n: int, want) -> bool:
    if isinstance(want, dict):
        lo, hi = want.get("min"), want.get("max")
        if lo is not None and n < int(lo):
            return False
        return not (hi is not None and n > int(hi))
    try:
        return n == int(want)
    except Exception:  # noqa: BLE001
        return False


def kind_of(clause: dict) -> str:
    """rows · field · desktop · canvas · "" (unreadable shape)."""
    if not isinstance(clause, dict):
        return ""
    if clause.get("canvas"):
        return "canvas"
    if clause.get("desktop"):
        return "desktop"
    if clause.get("widget") and clause.get("field"):
        return "field"
    if clause.get("widget"):
        return "rows"
    return ""


def current_value(clause: dict):
    """What the product says NOW for a scalar clause (field or desktop) — the baseline of a `changed` clause,
    and the value `_scalar` judges. None when unreadable."""
    from nucleo import truth as _truth
    k = kind_of(clause)
    if k == "field":
        if _reported.field_of(clause):
            return _reported.value(clause)    # V2-884: the surface's report, never the order the store holds
        wid, path = str(clause.get("widget") or ""), str(clause.get("field") or "")
        cur = _truth.widget_field(wid, path)
        if cur is None and "absent_is" in clause and _truth.widget_view(wid) is not None:
            # A key the view only writes once it is set (`results.view`, `results.layout`): absent is a VALUE, and
            # the manifest says which. Audit 2026-09-30, S3: a refused `detail` read «unverifiable», never «unmet».
            return clause["absent_is"]
        return cur
    if k == "desktop":
        if str(clause.get("desktop") or "").strip().lower() != "wallpaper":
            return None
        return _truth.desktop_wallpaper()
    return None


def _scalar(clause: dict) -> bool | None:
    from nucleo import truth as _truth
    cur = current_value(clause)
    if cur is None:
        return None
    if "is" in clause:
        return _truth.fold(_truth.scalar_text(cur)) == _truth.fold(clause["is"])
    if "has" in clause:
        want = _truth.fold(clause["has"])
        return bool(want) and want in _truth.fold(_truth.scalar_text(cur))
    expect = str(clause.get("expect") or "present").strip().lower()
    if expect == "changed":
        if "baseline" not in clause:
            return None                       # a `changed` with nothing to compare against is unreadable
        return (not _truth.is_empty(cur)) and _truth.fold(_truth.scalar_text(cur)) != _truth.fold(
            _truth.scalar_text(clause["baseline"]))
    if expect not in EXPECTS["scalar"]:
        return None
    return (not _truth.is_empty(cur)) if expect == "present" else _truth.is_empty(cur)


def _read(what: str, wid: str):
    try:
        from nucleo import truth as _truth
        return getattr(_truth, what)(wid)
    except Exception as e:  # noqa: BLE001 — unreadable is None, never a failure
        logger.debug(f"verify: {what} of {wid} unreadable: {e}")
        return None


def card_view(wid: str) -> dict | None:
    """A card's view as the product declares it (`truth.widget_view`); None when unreadable (an `error` VALUE)."""
    return _read("widget_view", wid)


def card_on_screen(wid: str) -> bool | None:
    """On screen = open minus minimized (a docked sheet is not in front of him); None when the canvas is unreadable."""
    state = _read("canvas_state", wid)
    return None if state is None else state in ("visible", "maximized")


def _canvas(clause: dict) -> bool | None:
    from nucleo import truth as _truth
    state = _truth.canvas_state(str(clause.get("canvas") or ""))
    want = str(clause.get("expect") or "visible").strip().lower()
    if state is None or want not in _truth.CANVAS_STATES:
        return None
    return state in ("visible", "maximized") if want == "visible" else state == want


def check_clause(clause: dict, now: float | None = None) -> bool | None:
    """One clause against the product's own truth. None when it cannot be read — never a guess."""
    try:
        k = kind_of(clause)
        if k in ("field", "desktop"):
            return _scalar(clause)
        if k == "canvas":
            return _canvas(clause)
        wid = str(clause.get("widget") or "").strip().lower()   # the INSTANCE: a sheet's rows live there, its card declares
        if not wid:
            return None
        from widgets import rows
        coll = str(clause.get("collection") or "").strip()
        if not coll:
            declared = rows.declared(wid)
            if len(declared) != 1:
                # Two collections and no name is ambiguous, and guessing which one he meant is exactly the
                # class of error this file exists to stop.
                return None
            coll = next(iter(declared))
        if coll not in rows.declared(wid):
            return None
        if (found := _baseline.hits(clause, wid, coll)) is None or "count" in clause:      # None: `acted` unread
            return None if found is None else _count_ok(len(found), clause["count"])
        expect = str(clause.get("expect") or "present").strip().lower()
        if expect not in EXPECTS["rows"]:
            return None
        if expect == "added":
            return _baseline.added(clause, found)
        return bool(found) if expect == "present" else not found
    except Exception as e:  # noqa: BLE001
        logger.debug(f"verify: unreadable clause ({e!r}) → None, which is NOT a failure")
        return None


def check(done_when, now: float | None = None) -> bool | None:
    """The whole condition. `None` — unreadable, or nothing to check — is never failure."""
    mode, clauses = _clauses(done_when)
    if not clauses:
        return None
    results = [check_clause(c, now) for c in clauses]
    if mode == "any":
        if any(r is True for r in results):
            return True
        return None if any(r is None for r in results) else False
    # all: one False sinks it; otherwise an unreadable clause makes the whole thing unverifiable.
    if any(r is False for r in results):
        return False
    return None if any(r is None for r in results) else True


def _name(c: dict) -> str:
    k = kind_of(c)
    if k == "desktop":
        return "the desktop wallpaper"
    if k == "canvas":
        return f"widget «{c.get('canvas')}»"
    if k == "field":
        return f"«{str(c.get('widget')).split('::', 1)[0]}.{c.get('field')}»"
    return f"«{c.get('widget', '?')}.{c.get('collection', '')}»"


#: How a clause of an end state stands when it is not met: it read false, or it could not be read.
UNMET, UNREAD = "unmet", "unread"


def _observed(c: dict):
    """What the product shows NOW for a clause: a scalar's value, a canvas on screen or not, how many rows match."""
    try:
        k = kind_of(c)
        if k in ("field", "desktop"):
            return current_value(c)
        if k == "canvas":
            return card_on_screen(str(c.get("canvas") or ""))
        from widgets import rows
        wid = str(c.get("widget") or "").strip().lower()
        coll = str(c.get("collection") or "").strip() or next(iter(rows.declared(wid)), "")
        return len(_baseline.hits(c, wid, coll)) if coll in rows.declared(wid) else None
    except Exception as e:  # noqa: BLE001 — unread is said as unread, never a guess
        logger.debug(f"verify: observed unread ({e!r})")
        return None


def unmet(done_when, now: float | None = None) -> list[dict]:
    """The clauses of an end state that do NOT hold now, as data — each with how it stands (`unmet`: read false;
    `unread`: could not be read) and what was OBSERVED — what a relaunch is handed and the row's ending keeps («it had
    to have 3 and has 1»: a retry that knows what to fix). An `any` end state with one clause met has none."""
    mode, clauses = _clauses(done_when)
    got = [(c, check_clause(c, now)) for c in clauses]
    if mode == "any" and any(r is True for _c, r in got):
        return []
    return [{"clause": c, "state": UNMET if r is False else UNREAD, "observed": _observed(c)} for c, r in got if r is not True]


def said(items: list[dict]) -> list[str]:
    """Each clause not met, one line in English for a MODEL (the manager, a relaunched worker) — what it asked for and
    what is there. `verify` owns the grammar of clauses; what HE reads is worded in his language by its own reader."""
    import json
    return [f"{describe(i.get('clause'))} — " + ("could not be read" if i.get("state") == UNREAD else
                                                  f"observed {json.dumps(i.get('observed'), ensure_ascii=False, default=str)}")
            for i in items or [] if isinstance(i, dict)]


def missing(done_when, now: float | None = None) -> list[str]:
    """The clauses that read FALSE, in a line each (`said`) — the shortfall a relaunch is handed."""
    return said([i for i in unmet(done_when, now) if i["state"] == UNMET])


def describe(done_when) -> str:
    """The condition in one readable line, for observability and for the record's own row."""
    mode, clauses = _clauses(done_when)
    if not clauses:
        return ""
    bits = []
    for c in clauses:
        k = kind_of(c)
        if k in ("field", "desktop", "canvas"):
            if "is" in c:
                bits.append(f"{_name(c)} = {c['is']}")
            elif "has" in c:
                bits.append(f"{_name(c)} ∋ {c['has']}")
            else:
                bits.append(f"{_name(c)} {str(c.get('expect') or ('visible' if k == 'canvas' else 'present')).upper()}")
            continue
        where = c.get("where") if isinstance(c.get("where"), dict) else {}
        said = ", ".join(f"{k2}={v}" for k2, v in {**where, **(c.get("with") or {})}.items())
        bits.append(f"{c.get('widget', '?')}.{c.get('collection', '')}"
                    f"[{said}]{'' if (x := str(c.get('expect', 'present')).lower()) == 'present' else ' NEW' if x == 'added' else ' ABSENT'}")
    return " AND ".join(bits) if mode == "all" else " OR ".join(bits)


def only_unchanged(done_when, now: float | None = None) -> bool:
    """Every clause that fails is a `changed` one, and at least one fails: the op left a value as it was — with the
    widget's `ok`, a replay of the same thing (demo pass 71, V3), never a failure (V2-660)."""
    _mode, clauses = _clauses(done_when)
    failing = [c for c in clauses if check_clause(c, now) is False]
    return bool(failing) and all(str(c.get("expect") or "").lower() == "changed" for c in failing)

