"""Figures in tool output, read by digits and separators irrespective of the speaker's language.
Keep each well-formed reading (1.234 can mean 1.234 or 1234). Words are not numeric evidence.
"""
from __future__ import annotations

from i18n.langs import SENTENCE_END as TERMINAL_MARKS

GROUP = "\u0020\u00a0\u202f'\u2019"   # characters that only group thousands: a space, two no-break spaces, two quotes
MARKS = ".,"
MINUS = ("-", "−")


def _runs(text: str) -> list[tuple[str, bool]]:
    out, i, n = [], 0, len(text)
    while i < n:
        if not text[i].isdigit():
            i += 1
            continue
        neg = i > 0 and text[i - 1] in MINUS and (i < 2 or not text[i - 2].isdigit())
        j = i
        while j < n and (text[j].isdigit() or (text[j] in MARKS + GROUP and j + 1 < n and text[j + 1].isdigit())):
            j += 1
        out.append((text[i:j], neg))
        i = j
    return out


def preview(text: str, chars: int, marker: str) -> str:
    """A clipped number could otherwise become evidence for its prefix."""
    if len(text) <= chars:
        return text
    end = chars - len(marker)
    # Look ahead past a possible grouping mark. Only a run crossing the cut is incomplete.
    sample = text[:end + 2]
    if runs := _runs(sample):
        run, negative = runs[-1]
        start = sample.rfind(run)
        if start < end < start + len(run):
            end = start - int(negative)
    return text[:end] + marker


def _read(run: str, decimal: str) -> float | None:
    """`run` with `decimal` as the decimal mark; None when it is not well formed that way."""
    group = "," if decimal == "." else "."
    head, _, tail = run.rpartition(decimal) if decimal in run else (run, "", "")
    if decimal in run:
        if run.count(decimal) > 1 or any(c in MARKS + GROUP for c in tail):
            return None
    else:
        head, tail = run, ""
    parts = head
    for g in (group, *GROUP):
        parts = parts.replace(g, "|")
    chunks = parts.split("|")
    if len(chunks) > 1 and (not 1 <= len(chunks[0]) <= 3 or any(len(c) != 3 for c in chunks[1:])):
        return None
    digits = "".join(chunks)
    if not digits.isdigit() or (tail and not tail.isdigit()):
        return None
    return float(digits + ("." + tail if tail else ""))


def _readings(run: str) -> set[float]:
    got = {x for x in (_read(run, "."), _read(run, ",")) if x is not None}
    if got or not any(g in run for g in GROUP):
        return got
    pieces = run                                     # «5 10» is two figures, not a malformed thousand
    for g in GROUP:
        pieces = pieces.replace(g, "|")
    return {x for p in pieces.split("|") if p for x in _readings(p)}


#: an IDENTIFIER: at least this many digits in groups joined as a phone is written — a space, a point, a dash, a
#: parenthesis (`ID_JOINS`, at most `ID_GAP` of them between two groups) — that is not a number written as one
#: («3.223.000 inhabitants», «1,5»: only points or commas, well formed), a date («2026-11-25», «25.11.2026») nor a
#: range («1936-1939», «9.00-14.00»: one dash between two numbers — a phone with dashes carries two or more; a lone
#: «611-000777» is lost, a known limit).
#: A phone, an account, a code: never general knowledge. A run of its own, apart from `_runs`, which reads numbers.
ID_DIGITS, ID_JOINS, ID_GAP = 7, " .-()\u00a0", 3


def identifiers(text: str) -> tuple[str, ...]:
    """The identifiers a text carries, each as its digits only: «611 00 01 11», «611.00.01.11», «611-000-111»,
    «(611) 00 01 11» → «611000111»; «+34 611 00 01 11» → «34611000111» (a source holds it when one contains the
    other, `claims.unsourced`)."""
    text, out, i = str(text or ""), [], 0
    while i < len(text):
        if not text[i].isdigit():
            i += 1
            continue
        groups, j = [], i
        while True:
            k = j
            while k < len(text) and text[k].isdigit():
                k += 1
            groups.append(text[j:k])
            m = k
            while m < len(text) and text[m] in ID_JOINS and m - k < ID_GAP:
                m += 1
            if not (k < m < len(text) and text[m].isdigit()):
                break
            j = m
        run, digits = text[i:k], "".join(groups)
        if (len(digits) >= ID_DIGITS and not _a_number(run) and not _a_date(groups) and not _a_range(run)
                and digits not in out):
            out.append(digits)
        i = k
    return tuple(out)


def _a_number(run: str) -> bool:
    """A run written as a number: its only marks are points or commas, and it reads well formed one way."""
    marks = {c for c in run if not c.isdigit()}
    return bool(marks) and marks <= set(MARKS) and any(_read(run, d) is not None for d in MARKS)


def _a_range(run: str) -> bool:
    """One dash between two numbers: each half up to four digits (a year, an hour) or a number written as one."""
    halves = run.split("-")
    return len(halves) == 2 and all(
        (h.strip().isdigit() and len(h.strip()) <= 4) or (_a_number(h.strip())) for h in halves)


def _a_date(groups: list[str]) -> bool:
    """Three groups, a year of four digits at one end, a day and a month of one or two."""
    if len(groups) != 3:
        return False
    sizes = [len(g) for g in groups]
    return (sizes[0] == 4 and sizes[1] <= 2 and sizes[2] <= 2) or (sizes[2] == 4 and sizes[0] <= 2 and sizes[1] <= 2)


def sentences(text: str) -> list[str]:
    """A text in its sentences, by the marks the ear reads as a sentence's end (`i18n.langs.SENTENCE_END`): a mark ends
    one only before a space or the end, so «3.5» or «1.889» never cut one."""
    out, start, text = [], 0, str(text or "")
    for i, c in enumerate(text):
        if c in TERMINAL_MARKS and (i + 1 == len(text) or text[i + 1].isspace()):
            out.append(text[start:i + 1].strip())
            start = i + 1
    rest = text[start:].strip()
    return [s for s in out + ([rest] if rest else []) if s]


def figures(text: str) -> tuple[float, ...]:
    out: list[float] = []
    for run, neg in _runs(str(text or "")):
        for v in sorted(_readings(run)):
            v = -v if neg else v
            if v not in out:
                out.append(v)
    for v in durations(text):                        # a duration is also the same time in its other units
        if v not in out:
            out.append(v)
    return tuple(out)


#: a duration's units in seconds, in the order of the packs' `duration_units`: hours, minutes, seconds
SECONDS = (3600.0, 60.0, 1.0)
#: what may stand between one part of a duration and the next («1 h 20 min», «1 hora y 20 minutos», «1h, 20m»)
JOIN_MAX = 5
_units_cache: list = []


def _units() -> tuple:
    """The unit names of every pack, by unit: a source is read whatever its language (`LangSpec.duration_units`)."""
    if not _units_cache:
        from i18n import langs
        names: tuple = (set(), set(), set())
        for spec in langs.supported():
            for i, group in enumerate(tuple(getattr(spec, "duration_units", ()) or ())[:3]):
                names[i].update(str(w).casefold() for w in group)
        _units_cache.append(tuple(frozenset(n) for n in names))
    return _units_cache[0]


def _word_after(text: str, j: int) -> tuple[str, int]:
    """The word right after position `j` (spaces and a dot skipped): its letters, and where it ends."""
    n = len(text)
    while j < n and (text[j] in GROUP or text[j] == " "):
        j += 1
    k = j
    while k < n and text[k].isalpha():
        k += 1
    return text[j:k].casefold(), k


def durations(text: str) -> tuple[float, ...]:
    """Every duration the text writes with its units — «1 h 20 min», «80 minutos», «1,5 horas» — as the same time in
    hours, minutes and seconds. Characters only: a figure, then a word the packs name as a unit."""
    text, units = str(text or ""), _units()
    out: list[float] = []
    total, last_unit, end = 0.0, -1, -1
    i = 0
    for run, _neg in _runs(text):
        at = text.find(run, i)
        i = at + len(run)
        word, k = _word_after(text, i)
        unit = next((u for u, names in enumerate(units) if word and word in names), None)
        values = sorted(_readings(run))
        if unit is None or not values:
            continue
        if end >= 0 and unit > last_unit and at - end <= JOIN_MAX:
            total += values[0] * SECONDS[unit]      # the next part of the same duration
        else:
            if end >= 0:
                out.extend(_as_units(total))
            total = values[0] * SECONDS[unit]
        last_unit, end = unit, k
    if end >= 0:
        out.extend(_as_units(total))
    return tuple(dict.fromkeys(out))


def _as_units(seconds: float) -> tuple[float, ...]:
    return tuple(round(seconds / s, 6) for s in SECONDS)


def percents(text: str) -> tuple[float, ...]:
    """The figures the text wrote as a percent: a `%` right after the figure (a space between them allowed)."""
    text = str(text or "")
    out: list[float] = []
    i, n = 0, len(text)
    for run, neg in _runs(text):
        at = text.find(run, i)
        j = at + len(run)
        i = j
        while j < n and text[j] in GROUP:
            j += 1
        if j < n and text[j] == "%":
            for v in sorted(_readings(run)):
                v = -v if neg else v
                if v not in out:
                    out.append(v)
    return tuple(out)


def structured(data, id_field="id", prose="") -> dict:
    """Read values before rendering. Keys, row identities and summaries are not measurements."""
    from widgets.rows import quantity, unit_of

    numbers = list(figures(prose))
    ids = list(identifiers(prose))
    percentages = list(percents(prose))

    def add(number, percent):
        if number is not None:
            numbers.append(number)
            if percent:
                percentages.append(number)

    def visit(value, locale=""):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ("id", id_field):
                    ids.extend(identifiers(str(child)))
                elif key == "value" and (unit := unit_of(value)):
                    add(quantity(value), unit == "%")
                elif key not in ("unit", "source_locale"):
                    visit(child, value.get("source_locale", locale))
        elif isinstance(value, list):
            for child in value:
                visit(child, locale)
        else:
            percent = isinstance(value, str) and value.rstrip().endswith("%")
            number = quantity(value.rstrip()[:-1] if percent else value, locale)
            if number is None:
                if isinstance(value, str):
                    ids.extend(identifiers(value))
                return
            add(number, percent)

    visit(data)
    return dict(numbers=tuple(dict.fromkeys(numbers)), percents=tuple(dict.fromkeys(percentages)),
                identifiers=tuple(dict.fromkeys(ids)))


def evidence_numbers(values):
    """The evidence schema accepts JSON numbers. Never attest a rounded substitute."""
    from decimal import Decimal
    from math import isfinite

    for value in values:
        if not isinstance(value, Decimal):
            yield value
        elif isfinite(value):
            if value == value.to_integral_value():
                yield int(value)
            elif Decimal(str(number := float(value))) == value:
                yield number
