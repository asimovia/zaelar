"""Cycling — the ONE naming rule of the widget: how a ride, a segment or a bike said by name becomes a row.

The row whose name IS what was said (case and accents aside) wins. With none, the rows whose name holds every word of
it as a WORD (never a piece of one: «1» is not in «Stretch 12»): one is it; several are a question, answered with the
candidates (`Ambiguous`), never the first in store order. The same `fold` says when two names are the same name
(`taken`), for the collections a name is the only handle of.
"""
from __future__ import annotations

import functools
import re
import unicodedata


class Ambiguous(LookupError):
    """More than one row could be what was said: the act refuses and names them (`data.apply_action`)."""

    def __init__(self, what: str, said: str, names: list):
        super().__init__(f"«{said}» could be more than one {what}")
        self.what, self.said, self.names = what, said, names


def fold(v) -> str:
    n = unicodedata.normalize("NFKD", str(v or ""))
    return " ".join("".join(c for c in n if not unicodedata.combining(c)).lower().split())


def words(v) -> set:
    return set(re.findall(r"\w+", fold(v)))


def taken(rows: list, name, but=None) -> dict | None:
    """Another row (not `but`) already called `name`. Segments and bikes are said ONLY by name, so two of one name could
    never be told apart; rides are not under it — they are said by name, town, day or «last», are born unnamed and
    repeat («Morning ride»), so for them the question with candidates is the answer."""
    want = fold(name)
    return next((r for r in rows if r.get("id") != but and want and fold(r.get("name")) == want), None)


def pick(rows: list, said, labels, what: str) -> dict | None:
    """The row `said` names. `labels(row)` gives the names a row answers to (a ride: its name, town, day and its full
    label; a segment or a bike: its name), the last being the one a question shows."""
    want = fold(said)
    if not want:
        return None
    exact = [r for r in rows if want in {fold(x) for x in labels(r) if x}]
    said_words = words(said)
    hits = exact or [r for r in rows if said_words and any(said_words <= words(x) for x in labels(r) if x)]
    if len(hits) > 1:
        raise Ambiguous(what, str(said), [str(labels(r)[-1]) for r in hits[:8]])
    return hits[0] if hits else None


def on_row(kind: str):
    """An act on ONE saved ride or segment: the row its `ride`/`segment` names is found in the store, and a name that
    names nothing is refused here, once for every such act. The act gets (db, row, p)."""
    def wrap(act):
        @functools.wraps(act)
        def run(action: str, p: dict) -> dict:
            from . import data as D                    # read at call time: data imports the acts
            db = D._load()
            row = (D.resolve_ride if kind == "ride" else D.resolve_segment)(db, p.get(kind))
            return act(db, row, p) if row else {"ok": False, "error": kind + "_not_found"}
        return run
    return wrap
