"""Cycling — the ONE naming rule of the widget: how a ride, a segment or a bike said by name becomes a row.

The row whose name IS what was said (case and accents aside) wins. With none, the rows whose name holds every word of
it: one is it; several are a question, answered with the candidates (`Ambiguous`), never the first in store order.
"""
from __future__ import annotations

import unicodedata


class Ambiguous(LookupError):
    """More than one row could be what was said: the act refuses and names them (`data.apply_action`)."""

    def __init__(self, what: str, said: str, names: list):
        super().__init__(f"«{said}» could be more than one {what}")
        self.what, self.said, self.names = what, said, names


def fold(v) -> str:
    n = unicodedata.normalize("NFKD", str(v or ""))
    return " ".join("".join(c for c in n if not unicodedata.combining(c)).lower().split())


def pick(rows: list, said, labels, what: str) -> dict | None:
    """The row `said` names. `labels(row)` gives the names a row answers to (a ride: its name, town, day and its full
    label; a segment or a bike: its name), the last being the one a question shows."""
    want = fold(said)
    if not want:
        return None
    exact = [r for r in rows if want in {fold(x) for x in labels(r) if x}]
    words = want.split()
    hits = exact or [r for r in rows if any(all(w in fold(x) for w in words) for x in labels(r) if x)]
    if len(hits) > 1:
        raise Ambiguous(what, str(said), [str(labels(r)[-1]) for r in hits[:8]])
    return hits[0] if hits else None
