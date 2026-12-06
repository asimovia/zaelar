"""widgets/check/sentinel.py — what a widget's declared reads of the person's data return INSIDE the check.

The check never holds his data (its child runs in an empty workspace), so a widget built from what he told the
assistant could pass it with his values COPIED into its files: the view shows them, nothing reads them (INI-083,
fire test, «copied seed»). Here `access.of(<id>).rows(...)` answers rows whose every text field carries `MARK`, and
`.recall(...)` lines that carry it; level 1 then requires `MARK` in what the widget shows or its actions return. A
widget that shows his data from the read passes; one that shows a copy does not. Its criteria name these values.
"""
from __future__ import annotations

import json

MARK = "zq7-sentinel"
ROWS = 2


def rows(holder: str, collection: str) -> list[dict]:
    """The rows of `holder`'s `collection` as the check hands them: its label, `name` and each declared field `<MARK> <field> <n>`, the id
    field `<MARK>-<n>`. `where` is not applied: the check hands the same rows whatever the widget asks for."""
    from widgets import rows as _rows
    cspec = _rows.spec(holder, collection)
    idf = str(cspec.get("id") or "id")
    from widgets.access import his_fields
    named = [str(cspec.get("label") or "title"), "name"] + [str(f) for f in (cspec.get("fields") or []) if isinstance(f, str)]
    flat = list(dict.fromkeys(named + [f for f in his_fields(cspec) if "." not in f]))
    deep = [f.split(".", 1) for f in his_fields(cspec) if "." in f]       # `phones.value`: a list of rows, as stored

    def row(n: int) -> dict:
        r = {f: f"{MARK} {f} {n}" for f in flat}
        for top, leaf in deep:
            r[top] = [{leaf: f"{MARK} {top} {n}"}]
        return {**r, idf: f"{MARK}-{n}"}
    return [row(n) for n in range(1, ROWS + 1)]


def lines(_query: str) -> list[str]:
    """What `recall` answers inside the check: lines that carry `MARK`, whatever the query."""
    return [f"{MARK} fact {n}" for n in range(1, ROWS + 1)]


class Source:
    """What `widgets.access` reads from while this check runs (`access.SOURCE`)."""
    rows = staticmethod(rows)
    lines = staticmethod(lines)


def reached(*answers) -> bool:
    """Does anything the widget answered carry a value the check handed it?"""
    return any(MARK in json.dumps(a, default=str, ensure_ascii=False) for a in answers if a is not None)
