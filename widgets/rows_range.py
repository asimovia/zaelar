"""widgets/rows_range.py — what `rows.list` ANSWERS: the rows, how many, whether that was all, and what was read.

The class (V2-967, 2026-12-12): a reader answered about a widget from a bounded or partial read and said «none» or
«free» — it read one collection of a day, or the card's horizon, or the first page, and the answer did not say so.
So every list answers in one shape, and the shape says how complete it is:

    {rows, n, truncated, more, range_read: {from, to, clipped} | None, complete, answered}

  · `n` is how many rows matched; `rows` the first `limit` of them, never more than the collection's `max_rows`;
    `truncated`/`more` say what was left out, and `answered` says how to narrow.
  · A collection that declares `range` (`{"field": "date", "max_days": N, "default": "today"}`) holds rows that are
    COMPUTED over a span of days (a calendar's occurrences, its tasks with an hour): its rows come from the widget's
    `data.read_rows(collection, lo, hi)` seam, with lo/hi read from the expression's own `<field>>=` / `<field><=` /
    `<field>` keys (absent: `default`). A span over `max_days` is read up to its limit and `range_read.clipped` says so.
  · `complete` is true only when nothing was truncated or clipped: an answer without it is never «nothing».

Nothing here parses words: the model writes the expression (the collection's manifest says how), this reads it.
"""
from __future__ import annotations

import datetime as _dt

#: When a collection declares no `max_rows`, the door's own bound (`rows.MAX_ROWS`).
_DEFAULT_MAX = 60


def _day(v) -> _dt.date | None:
    day = None
    try:
        day = _dt.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        day = None             # the parser's answer «no day», not a failure
    return day


def span(cspec: dict, where: dict, today: str) -> tuple[str, str, bool]:
    """(lo, hi, clipped): the days the expression asks for, bounded by the collection's declared `max_days`."""
    rng = cspec.get("range") if isinstance(cspec.get("range"), dict) else {}
    f = str(rng.get("field") or "date")
    w = where if isinstance(where, dict) else {}
    t = _day(today) or _dt.date.today()
    lo = _day(w.get(f + ">=")) or _day(w.get(f + ">")) or _day(w.get(f))
    hi = _day(w.get(f + "<=")) or _day(w.get(f + "<")) or _day(w.get(f))
    lo = lo or (hi if hi and hi < t else t)
    hi = hi if hi and hi >= lo else lo
    most = max(1, int(rng.get("max_days") or 366))
    clipped = (hi - lo).days + 1 > most
    if clipped:
        hi = lo + _dt.timedelta(days=most - 1)
    return lo.isoformat(), hi.isoformat(), clipped


def ranged_rows(widget_id: str, coll: str, cspec: dict, where: dict, today: str):
    """(rows, range_read) of a ranged collection; (None, None) when it declares no range or its seam answers nothing."""
    if not isinstance(cspec.get("range"), dict):
        return None, None
    lo, hi, clipped = span(cspec, where, today)
    from widgets import hooks
    got = hooks.call(str(widget_id).split("::", 1)[0], "read_rows", coll, lo, hi, wait=hooks.READ_S)
    if got is hooks.NONE or not isinstance(got, list):
        return None, None
    return [r for r in got if isinstance(r, dict)], {"from": lo, "to": hi, "clipped": clipped}


def unknown_fields(cspec: dict, rows: list[dict], clauses) -> list[str]:
    """The fields an expression filters on that neither the collection declares nor any of its rows carries. A clause
    on such a field matches no row, and «0 rows» over it would read as a complete «none» (measured: `start>=` on rows
    that keep `date`). Empty when the collection is empty and declares no fields: nothing to tell it by."""
    known = {str(f) for f in cspec.get("fields") or [] if isinstance(f, str)} | {k for r in rows for k in r}
    if not known:
        return []
    keys = [k for c in clauses if isinstance(c, dict) for k in c]
    from widgets.rows import _split
    asked = [f for k in keys for f in _split(k)[0].split("|") if f]
    return sorted({f for f in asked if f not in known})


def abouts(cols: dict) -> dict:
    """What each collection that says so holds (`about`): how the model picks the one its question is about."""
    return {c: str(v.get("about")) for c, v in (cols or {}).items() if isinstance(v, dict) and v.get("about")}


def answer(coll: str, cspec: dict, matched: list[dict], limit, range_read: dict | None) -> dict:
    """The one shape every `rows.list` answers (see the module's note)."""
    cap = max(1, int(cspec.get("max_rows") or _DEFAULT_MAX))
    if str(limit if limit is not None else "").strip().isdigit():
        cap = max(1, min(cap, int(str(limit).strip())))
    n = len(matched)
    rows = matched[:cap]
    more = n - len(rows)
    clipped = bool(range_read and range_read.get("clipped"))
    complete = not more and not clipped
    kinds = sorted({str(r.get("kind")) for r in matched if r.get("kind")})
    where_ = f" {range_read['from']}..{range_read['to']}" if range_read else ""
    said = (f"{coll}{where_}: {n} row(s)" + (f" ({', '.join(kinds)})" if kinds else "")
            + (" — complete: every row of what was asked" if complete else "")
            + (f" — showing {len(rows)}, {more} more: narrow by date or by terms to see them" if more else "")
            + (f" — the range was CLIPPED at {range_read['to']} (at most {cspec['range'].get('max_days')} days a read):"
               " read the rest as another range; nothing is known past it" if clipped else ""))
    return {"rows": rows, "n": n, "truncated": bool(more), "more": more, "range_read": range_read,
            "complete": complete, "answered": said}
